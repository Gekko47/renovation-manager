#!/usr/bin/env python3
"""Release helpers (Phase 3A, ADR 0041 decision 7, ADR 0044).

Deterministic, stdlib-only helpers used by ``scripts/release.sh`` and the
release workflow tests:
- refuse legacy published tags (``phase-15`` and ``v1.0.0-rc1``) and accept
  semver-like release tags (next revision: ``v1.0.0-rc2``);
- render release artifacts with the release version baked into compose;
- verify digest-bound keyless signatures, pinning the expected GitHub Actions
  certificate identity/issuer in release mode. Local mode may skip cleanly
  when there is no image reference, cosign binary or registry, but never
  claims verification that did not happen. Release mode is fail-closed: a
  missing tool, unreachable registry, authentication failure, non-digest
  reference, missing identity or the skip switch is reported as ``failed``
  and returns non-zero.
"""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
EXCLUDED_LEGACY_TAGS = frozenset({"phase-15", "v1.0.0-rc1"})
DEFAULT_VERSION = "v1.0.0-rc2"
DEFAULT_OIDC_ISSUER = "https://token.actions.githubusercontent.com"
SKIP_VERIFY_ENV = "RELEASE_SKIP_SIGNATURE_VERIFY"
IDENTITY_ENV = "RELEASE_COSIGN_CERTIFICATE_IDENTITY"
ISSUER_ENV = "RELEASE_COSIGN_OIDC_ISSUER"
TAG_RE = re.compile(r"^v\d+\.\d+\.\d+(?:-[0-9A-Za-z][0-9A-Za-z.-]*)?$")


def is_legacy_tag(tag: str) -> bool:
    return tag.strip() in EXCLUDED_LEGACY_TAGS


def validate_tag(tag: str) -> str:
    cleaned = tag.strip()
    if not cleaned:
        raise ValueError("release tag is empty")
    if is_legacy_tag(cleaned):
        raise ValueError(
            f"legacy published tag {cleaned!r} is immutable and excluded from the release "
            "workflow (ADR 0041 decision 7)"
        )
    if not TAG_RE.match(cleaned):
        raise ValueError(
            f"release tag {cleaned!r} is not a supported v*.*.* version tag "
            f"(next revision is {DEFAULT_VERSION})"
        )
    return cleaned


def image_refs(registry: str, version: str) -> dict[str, str]:
    base = registry.rstrip("/")
    return {
        "backend": f"{base}/renovation-backend:{version}",
        "frontend": f"{base}/renovation-frontend:{version}",
    }


def render_compose(version: str) -> Path:
    """Copy compose.yaml into release-artifacts with APP_VERSION baked in."""
    validate_tag(version)
    compose_text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    rendered = compose_text.replace("v1.0.0-rc2", version)
    out_dir = ROOT / "release-artifacts"
    out_dir.mkdir(parents=True, exist_ok=True)
    compose_path = out_dir / "compose.yaml"
    compose_path.write_text(rendered, encoding="utf-8")
    env_lines = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
    env_out = [
        f"APP_VERSION={version}"
        if line.startswith("APP_VERSION=")
        else line
        for line in env_lines
    ]
    (out_dir / ".env.example").write_text("\n".join(env_out) + "\n", encoding="utf-8")
    (out_dir / "README.md").write_text(
        (ROOT / "README.md").read_text(encoding="utf-8"), encoding="utf-8"
    )
    return compose_path


def main(argv: list[str] | None = None) -> int:
    import argparse
    import json
    import sys

    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate-tag")
    validate.add_argument("tag")
    verify = sub.add_parser("verify-signature")
    verify.add_argument(
        "--mode",
        choices=("local", "release"),
        default=os.environ.get("RELEASE_MODE") or "local",
    )
    verify.add_argument("--identity", default=None)
    verify.add_argument("--issuer", default=None)
    verify.add_argument("ref", nargs="?", default="")
    args = parser.parse_args(argv)
    if args.command == "validate-tag":
        try:
            cleaned = validate_tag(args.tag)
        except ValueError as exc:
            print(f"release: ERROR: {exc}", file=sys.stderr)
            return 2
        print(f"release: tag {cleaned} accepted")
        return 0
    if args.command == "verify-signature":
        result = verify_signature(
            args.ref,
            expected_identity=args.identity,
            oidc_issuer=args.issuer,
            mode=args.mode,
        )
        print(json.dumps(result))
        if result.get("status") == "verified":
            return 0
        if args.mode != "release" and result.get("status") == "skipped":
            return 0
        return 1
    return 2


def verify_signature(
    ref: str | None,
    *,
    expected_identity: str | None = None,
    oidc_issuer: str | None = None,
    mode: str = "local",
    runner: Any = subprocess.run,
    cosign: str = "cosign",
    env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Verify a keyless cosign signature by digest.

    Release mode (``mode="release"``) is fail-closed: every missing tool,
    registry/network/auth error, non-digest reference, missing expected
    certificate identity or skip switch request returns ``status="failed"``.
    Local mode may skip cleanly (never claiming success) when there is no
    image reference, cosign binary or registry, or the skip switch is set.
    """
    if mode not in {"local", "release"}:
        raise ValueError(f"mode must be 'local' or 'release', got {mode!r}")
    release_mode = mode == "release"
    environ = env if env is not None else os.environ
    reference = (ref or "").strip()

    def _blocked(reason: str, *, returncode: int | None = None) -> dict[str, Any]:
        if release_mode:
            result: dict[str, Any] = {
                "status": "failed",
                "reference": reference,
                "reason": reason,
            }
            if returncode is not None:
                result["returncode"] = returncode
            return result
        return {"status": "skipped", "reason": reason}

    if not reference:
        return _blocked("no image reference provided")
    if environ.get(SKIP_VERIFY_ENV) == "1":
        if release_mode:
            return _blocked(f"{SKIP_VERIFY_ENV}=1 is not permitted in release mode")
        return {"status": "skipped", "reason": f"{SKIP_VERIFY_ENV}=1"}
    by_digest = "@sha256:" in reference
    if release_mode and not by_digest:
        return _blocked("verification requires a digest reference (image@sha256:...)")
    identity = (expected_identity or environ.get(IDENTITY_ENV) or "").strip()
    if release_mode and not identity:
        return _blocked("expected certificate identity is required in release mode")
    issuer = (oidc_issuer or environ.get(ISSUER_ENV) or DEFAULT_OIDC_ISSUER).strip()
    command = [cosign, "verify"]
    if identity:
        command.extend(["--certificate-identity", identity])
    command.extend(["--certificate-oidc-issuer", issuer, reference])
    try:
        result = runner(
            command,
            capture_output=True,
            text=True,
            timeout=60,
            env=env,
        )
    except FileNotFoundError:
        return _blocked("cosign not installed")
    except subprocess.TimeoutExpired:
        return _blocked("registry unavailable (timeout)")
    except OSError as exc:
        return _blocked(f"cosign unavailable: {type(exc).__name__}")
    returncode = int(getattr(result, "returncode", 1))
    if returncode == 0:
        return {"status": "verified", "reference": reference, "by_digest": by_digest}
    stderr = str(getattr(result, "stderr", "") or "").lower()
    if any(marker in stderr for marker in ("unauthorized", "authentication required", "denied")):
        return _blocked("registry authentication failed (unauthorized)", returncode=returncode)
    for marker in ("no such host", "dial tcp", "connection refused", "timeout", "i/o timeout"):
        if marker in stderr:
            return _blocked("registry unavailable", returncode=returncode)
    return {
        "status": "failed",
        "reference": reference,
        "returncode": returncode,
    }


if __name__ == "__main__":
    raise SystemExit(main())
