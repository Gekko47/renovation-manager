"""S35 release supply-chain controls (static/mocked; no registries required)."""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]

_STRIPPED_ENV = (
    "RELEASE_MODE",
    "RELEASE_VERSION",
    "RELEASE_REGISTRY",
    "RELEASE_PLATFORM",
    "RELEASE_REPORT_DIR",
    "RELEASE_COSIGN_CERTIFICATE_IDENTITY",
    "RELEASE_COSIGN_OIDC_ISSUER",
    "RELEASE_SKIP_SIGNATURE_VERIFY",
    "GITHUB_ACTIONS",
    "GITHUB_REF_NAME",
    "GITHUB_REF",
    "GITHUB_REPOSITORY",
    "GITHUB_SHA",
    "GITHUB_RUN_ID",
    "GHCR_TOKEN",
    "GITHUB_TOKEN",
    "GHCR_USERNAME",
    "GITHUB_ACTOR",
)


def _release_module() -> ModuleType:
    script = ROOT / "scripts" / "release.py"
    spec = importlib.util.spec_from_file_location("release_under_test", script)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _workflow() -> dict[str, Any]:
    data = yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text())
    assert isinstance(data, dict)
    return data


def _steps() -> list[dict[str, Any]]:
    steps = _workflow()["jobs"]["release"]["steps"]
    assert isinstance(steps, list)
    return steps


def _step(name: str) -> dict[str, Any]:
    for step in _steps():
        if step.get("name") == name:
            return step
    raise AssertionError(f"workflow step {name!r} missing")


def _step_index(name: str) -> int:
    for index, step in enumerate(_steps()):
        if step.get("name") == name:
            return index
    raise AssertionError(f"workflow step {name!r} missing")


def _run_release(*args: str, **env_overrides: str) -> subprocess.CompletedProcess[str]:
    env = {key: value for key, value in os.environ.items() if key not in _STRIPPED_ENV}
    env.update(env_overrides)
    return subprocess.run(
        ["sh", str(ROOT / "scripts" / "release.sh"), *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        env=env,
    )


def test_s35_release_workflow_pins_checkout_v6_make_wrappers_and_excludes_legacy_tags() -> None:
    text = (ROOT / ".github" / "workflows" / "release.yml").read_text()
    workflow = _workflow()
    # Trigger only on v*.*.* tags plus manual dry-run dispatch; never legacy-only.
    on = workflow.get("on") or workflow.get(True)  # type: ignore[arg-type]
    assert isinstance(on, dict)
    assert on["push"]["tags"] == ["v*.*.*"]
    dispatch = on["workflow_dispatch"]["inputs"]
    assert dispatch["version"]["required"] is True
    assert dispatch["version"]["default"] == "v1.0.0-rc2"
    assert "dry_run" not in text
    assert "phase-15" in text and "v1.0.0-rc1" in text
    job = workflow["jobs"]["release"]
    assert "github.ref_name != 'v1.0.0-rc1'" in job["if"]
    assert "github.ref_name != 'phase-15'" in job["if"]
    assert (
        "!contains(fromJSON('[\"phase-15\", \"v1.0.0-rc1\"]'), github.event.inputs.version || '')"
        in job["if"]
    )
    steps = job["steps"]
    uses = [step["uses"] for step in steps if "uses" in step]
    assert "actions/checkout@v6" in uses
    assert any(step.get("with", {}).get("version") == "0.13.15" for step in steps)
    assert any(step.get("with", {}).get("node-version") == "24.24.0" for step in steps)
    # CI calls Makefile wrappers only (no direct docker/cosign/trivy/gh commands).
    for step in steps:
        if "run" in step:
            run_text = str(step["run"]).strip()
            assert run_text.startswith("make "), run_text
    makefile = (ROOT / "Makefile").read_text()
    for target in (
        "release-validate:",
        "release-login:",
        "release-build:",
        "release-scan:",
        "release-push:",
        "release-sign:",
        "release-verify:",
        "release-compose:",
        "release-upload:",
        "release-dry-run:",
    ):
        assert target in makefile, target
    # No moving latest/release tag is published.
    assert "latest" not in (ROOT / "scripts" / "release.sh").read_text()
    assert ":latest" not in (ROOT / "compose.yaml").read_text()
    # Next version is v1.0.0-rc2 everywhere.
    assert (
        'APP_VERSION = env_str("APP_VERSION", "v1.0.0-rc2")'
        in (ROOT / "backend" / "config" / "settings" / "base.py").read_text()
    )
    # Release job pins release mode, explicit version and cosign identity/issuer.
    job_env = job["env"]
    assert job_env["RELEASE_MODE"] == "release"
    assert "github.event.inputs.version" in job_env["RELEASE_VERSION"]
    assert "/.github/workflows/release.yml@" in job_env["RELEASE_COSIGN_CERTIFICATE_IDENTITY"]
    assert job_env["RELEASE_COSIGN_OIDC_ISSUER"] == ("https://token.actions.githubusercontent.com")


def test_s35_release_dispatch_is_dry_run_only_and_login_is_wired_before_push() -> None:
    # Privileged publish steps only run on tag pushes.
    privileged = (
        "Build images",
        "Scan and enforce allowlist before push",
        "Login to GHCR",
        "Push images and resolve digests",
        "Sign images by digest (keyless)",
        "Verify signatures",
        "Render compose and upload release assets",
    )
    for name in privileged:
        assert _step(name)["if"] == "github.event_name == 'push'", name
    dry = _step("Dry run")
    assert dry["if"] == "github.event_name == 'workflow_dispatch'"
    assert str(dry["run"]).strip() == "make release-dry-run"

    login = _step("Login to GHCR")
    assert str(login["run"]).strip() == "make release-login"
    assert login["env"]["GHCR_TOKEN"] == "${{ github.token }}"
    assert login["env"]["GHCR_USERNAME"] == "${{ github.actor }}"

    assert _step_index("Scan and enforce allowlist before push") < _step_index("Login to GHCR")
    assert _step_index("Login to GHCR") < _step_index("Push images and resolve digests")

    # Artifact upload contains sanitized outputs only (no raw scanner/push logs).
    upload = next(
        step
        for step in _steps()
        if str(step.get("uses", "")).startswith("actions/upload-artifact@")
    )
    assert upload["uses"] == "actions/upload-artifact@v4"
    assert upload["if"] == "always()"
    paths = [line.strip() for line in str(upload["with"]["path"]).splitlines() if line.strip()]
    assert paths == [
        "release-artifacts/",
        "security-reports/release/summary.json",
        "security-reports/release/summary.md",
        "security-reports/release/findings.json",
        "security-reports/release/versions.txt",
        "security-reports/release/sbom-*.cdx.json",
    ]
    assert all(".raw" not in path and not path.endswith(".log") for path in paths)


def test_s35_release_targets_scan_before_push_and_sign_by_digest() -> None:
    script = (ROOT / "scripts" / "release.sh").read_text()
    dispatch_idx = script.rindex('case "$CMD" in')
    # Every command validates the tag before dispatching.
    assert script.rindex("validate_version") < dispatch_idx
    assert "validate|login|build|scan|push|sign|verify|render-compose|upload|dry-run" in script
    case_block = script[dispatch_idx:]
    assert case_block.index("scan)") < case_block.index("push)") < case_block.index("sign)")
    assert case_block.index("login)") < case_block.index("push)")
    for function in (
        "login_registry()",
        "build_images()",
        "render_artifacts()",
        "scan_images()",
        "attach_attestations()",
        "push_images()",
        "need_digests()",
        "check_pushed_images_match_scan()",
        "sign_images()",
        "verify_images()",
        "upload_assets()",
    ):
        assert function in script, function
    assert 'cosign_bin" sign --yes "${BACKEND_IMAGE}@${BACKEND_DIGEST}"' in script
    assert 'cosign_bin" sign --yes "${FRONTEND_IMAGE}@${FRONTEND_DIGEST}"' in script
    assert "security_report.py" in script
    assert "--allowlist" in script
    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text()
    assert workflow.index("make release-validate") < workflow.index("make security-tools")
    assert workflow.index("make security-tools") < workflow.index("make release-build")
    assert workflow.index("make release-build") < workflow.index("make release-scan")
    assert workflow.index("make release-scan") < workflow.index("make release-login")
    assert workflow.index("make release-login") < workflow.index("make release-push")
    assert workflow.index("make release-push") < workflow.index("make release-sign")
    assert workflow.index("make release-sign") < workflow.index("make release-verify")
    assert workflow.index("make release-verify") < workflow.index("make release-upload")
    assert "sigstore/cosign-installer@v3" in workflow
    assert 'cosign-release: "v2.5.0"' in workflow
    assert "make security-tools" in workflow
    # Release artifacts are compose + minimal env + README (D-19).
    upload = script[script.index("upload_assets()") : dispatch_idx]
    for asset in ("compose.yaml", ".env.example", "README.md"):
        assert asset in upload


def test_s35_release_build_once_digest_bound_and_fail_closed() -> None:
    script = (ROOT / "scripts" / "release.sh").read_text()
    # A single buildx build invocation; push never rebuilds.
    assert script.count("buildx build") == 1
    assert "--push" not in script
    assert "--keyless" not in script
    assert "--iidfile" in script and "--load" in script

    build = script[script.index("build_images()") : script.index("render_artifacts()")]
    assert "--iidfile" in build
    assert "--load" in build
    assert "buildx image ID mismatch" in build
    assert "docker buildx is required in release mode" in build
    assert "build-evidence.env" in build
    assert "_IMAGE_ID=" in build

    scan = script[script.index("scan_images()") : script.index("attach_attestations()")]
    assert '--image-src docker "$current_id"' in scan
    assert "build-evidence.env missing or empty" in scan
    assert scan.index("security_report.py") < scan.index(
        'scan_evidence="$REPORT_DIR/scan-evidence.env"'
    )
    assert "SCANNED_IMAGE_ID=" in scan
    assert "does not match build evidence" in scan
    assert "refusing to record scan evidence" in scan

    attach = script[script.index("attach_attestations()") : script.index("push_images()")]
    assert (
        "cosign and trivy are required to attach provenance+SBOM attestations in release mode"
        in attach
    )
    assert (
        '"$cosign_bin" attest --yes --type cyclonedx --predicate "$sbom" "${image}@${digest}"'
        in attach
    )
    assert (
        '"$cosign_bin" attest --yes --type slsaprovenance --predicate "$predicate" '
        '"${image}@${digest}"' in attach
    )
    assert "SBOM generation failed" in attach

    push = script[script.index("push_images()") : script.index("need_digests()")]
    assert "buildx build" not in push
    assert "scan-evidence.env missing or empty" in push
    assert "scan evidence incomplete" in push
    assert 'docker push "$image"' in push
    assert "BACKEND_SCANNED_IMAGE_ID" in push and "FRONTEND_SCANNED_IMAGE_ID" in push
    assert "does not match scanned evidence" in push
    assert "pushed digest" in push
    assert "_DIGEST=" in push and "_IMAGE_ID=" in push

    need = script[script.index("need_digests()") : script.index("check_pushed_images_match_scan()")]
    assert "digests.env missing" in need
    assert "digests.env is incomplete" in need

    check = script[script.index("check_pushed_images_match_scan()") : script.index("sign_images()")]
    assert "pushed image IDs do not match scanned image IDs" in check

    sign = script[script.index("sign_images()") : script.index("verify_images()")]
    assert sign.index("need_digests") < sign.index("check_pushed_images_match_scan")
    assert sign.index("check_pushed_images_match_scan") < sign.index("sign --yes")
    assert "cosign is required to sign release images" in sign

    verify = script[script.index("verify_images()") : script.index("upload_assets()")]
    assert "signatures cannot be verified in release mode" in verify
    assert "signature not verified" in verify
    assert "is not digest-bound" in verify
    assert "verify-signature" in verify
    assert '--mode "$RELEASE_MODE" --identity "$identity" --issuer "$issuer"' in verify
    assert "signature verification skipped (no release artifacts/digests; local mode)" in verify

    login = script[script.index("login_registry()") : script.index("build_images()")]
    assert (
        'printf \'%s\' "$token" | docker login "$REGISTRY_HOST" -u "$user" --password-stdin'
        in login
    )
    assert "required for registry login" in login
    for line in login.splitlines():
        if "echo" in line:
            assert "$token" not in line, line

    # Raw report dirs are trapped and removed on every exit path.
    assert "trap cleanup_raw_dirs EXIT" in script
    assert "trap 'cleanup_raw_dirs; exit 130' INT" in script
    assert "trap 'cleanup_raw_dirs; exit 143' TERM" in script
    assert script.count("cleanup_stale_raw_dirs") >= 4
    assert 'rm -rf -- "$d"' in script
    assert ".raw-XXXXXX" in script
    assert "RELEASE_MODE" in script


def test_s35_render_compose_bakes_version_and_rejects_legacy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = _release_module()
    (tmp_path / "compose.yaml").write_text("image: x:v1.0.0-rc2\n")
    (tmp_path / ".env.example").write_text("APP_NAME=demo\nAPP_VERSION=v1.0.0-rc2\n")
    (tmp_path / "README.md").write_text("# demo\n")
    monkeypatch.setattr(release, "ROOT", tmp_path)
    out = release.render_compose("v1.0.0-rc3")
    assert out == tmp_path / "release-artifacts" / "compose.yaml"
    assert out.read_text() == "image: x:v1.0.0-rc3\n"
    assert "APP_VERSION=v1.0.0-rc3" in (tmp_path / "release-artifacts" / ".env.example").read_text()
    assert (tmp_path / "release-artifacts" / "README.md").read_text() == "# demo\n"
    for legacy in ("phase-15", "v1.0.0-rc1"):
        with pytest.raises(ValueError):
            release.render_compose(legacy)


def test_s35_third_party_images_digest_pinned_and_oci_metadata_steps_conditional() -> None:
    compose = (ROOT / "compose.yaml").read_text()
    for image in (
        "postgres:17.4-alpine@sha256:7062a2109c4b51f3c792c7ea01e83ed12ef9a980886e3b3d380a7d2e5f6ce3f5",
        "redis:7.4.2-alpine@sha256:02419de7eddf55aa5bcf49efb74e88fa8d931b4d77c07eff8a6b2144472b6952",
    ):
        assert image in compose
    dev = (ROOT / "compose.dev.yaml").read_text()
    assert "axllent/mailpit:v1.27.1@sha256:" in dev
    backend_dockerfile = (ROOT / "backend" / "Dockerfile").read_text()
    frontend_dockerfile = (ROOT / "frontend" / "Dockerfile").read_text()
    for text in (backend_dockerfile, frontend_dockerfile):
        froms = re.findall(r"^FROM\s+(\S+)", text, flags=re.MULTILINE)
        assert froms
        for image in froms:
            if image in {"base", "builder", "runtime", "dev", "deps"}:
                continue
            assert "@sha256:" in image, image
        assert "org.opencontainers.image.title" in text
        assert "org.opencontainers.image.version" in text
        assert "org.opencontainers.image.revision" in text
    assert "ghcr.io/astral-sh/uv:0.13.15@sha256:" in backend_dockerfile
    # Dependabot covers actions/docker/npm/uv.
    dependabot = yaml.safe_load((ROOT / ".github" / "dependabot.yml").read_text())
    ecosystems = {entry["package-ecosystem"] for entry in dependabot["updates"]}
    assert {"github-actions", "docker", "npm", "uv"} <= ecosystems
    # Release scan/sign steps are conditional.
    workflow = yaml.safe_load((ROOT / ".github" / "workflows" / "release.yml").read_text())
    steps = workflow["jobs"]["release"]["steps"]
    conditional_names = {
        "Scan and enforce allowlist before push",
        "Sign images by digest (keyless)",
    }
    conditional = [step for step in steps if step.get("name") in conditional_names]
    assert len(conditional) == 2
    assert all("if" in step for step in conditional)


class _Result:
    def __init__(self, returncode: int, stderr: str = "") -> None:
        self.returncode = returncode
        self.stderr = stderr


def test_s35_cosign_verify_local_skips_cleanly_without_registry_or_artifact() -> None:
    release = _release_module()
    assert release.validate_tag("v1.0.0-rc2") == "v1.0.0-rc2"
    for legacy in ("phase-15", "v1.0.0-rc1"):
        with pytest.raises(ValueError):
            release.validate_tag(legacy)
        assert release.is_legacy_tag(legacy)
    with pytest.raises(ValueError):
        release.validate_tag("latest")

    # No artifact/reference -> clean skip, never verified.
    assert release.verify_signature("", env={})["status"] == "skipped"

    # Missing cosign binary -> clean skip.
    def _missing(*_a: Any, **_k: Any) -> Any:
        raise FileNotFoundError("cosign")

    skipped = release.verify_signature("img@sha256:abc", runner=_missing, env={})
    assert skipped == {"status": "skipped", "reason": "cosign not installed"}

    # Unreachable registry -> clean skip.
    def _unreachable(*_a: Any, **_k: Any) -> Any:
        return _Result(1, "dial tcp: lookup registry: no such host")

    skipped = release.verify_signature("img@sha256:abc", runner=_unreachable, env={})
    assert skipped["status"] == "skipped"
    assert "unavailable" in skipped["reason"]

    # Timeout -> clean skip in local mode.
    def _timeout(*_a: Any, **_k: Any) -> Any:
        raise subprocess.TimeoutExpired(["cosign"], 60)

    skipped = release.verify_signature("img@sha256:abc", runner=_timeout, env={})
    assert skipped == {"status": "skipped", "reason": "registry unavailable (timeout)"}

    # Unauthorized -> clean skip in local mode.
    def _unauthorized(*_a: Any, **_k: Any) -> Any:
        return _Result(1, "UNAUTHORIZED: authentication required")

    skipped = release.verify_signature("img@sha256:abc", runner=_unauthorized, env={})
    assert skipped["status"] == "skipped"
    assert "unauthorized" in skipped["reason"]

    # Successful verification pins identity and issuer (no --keyless).
    calls: list[list[str]] = []

    def _ok(args: list[str], **_k: Any) -> Any:
        calls.append(args)
        return _Result(0)

    identity = "https://github.com/example/repo/.github/workflows/release.yml@refs/tags/v1.0.0-rc2"
    verified = release.verify_signature(
        "img@sha256:abc", runner=_ok, expected_identity=identity, env={}
    )
    assert verified == {"status": "verified", "reference": "img@sha256:abc", "by_digest": True}
    assert calls[0] == [
        "cosign",
        "verify",
        "--certificate-identity",
        identity,
        "--certificate-oidc-issuer",
        "https://token.actions.githubusercontent.com",
        "img@sha256:abc",
    ]
    assert "--keyless" not in calls[0]

    # Without an identity the verify call omits the identity flag; issuer is still pinned.
    calls.clear()
    release.verify_signature("img@sha256:abc", runner=_ok, env={})
    assert calls[0] == [
        "cosign",
        "verify",
        "--certificate-oidc-issuer",
        "https://token.actions.githubusercontent.com",
        "img@sha256:abc",
    ]

    # A real failure is not silently skipped.
    def _fail(*_a: Any, **_k: Any) -> Any:
        return _Result(1, "signature verification failed")

    failed = release.verify_signature("img@sha256:abc", runner=_fail, env={})
    assert failed["status"] == "failed"
    assert failed["returncode"] == 1
    # Explicit skip switch is honored only in local mode.
    assert (
        release.verify_signature(
            "img@sha256:abc",
            runner=_fail,
            env={"RELEASE_SKIP_SIGNATURE_VERIFY": "1"},
        )["status"]
        == "skipped"
    )


def test_s35_cosign_verify_release_mode_fails_closed() -> None:
    release = _release_module()
    identity = "https://github.com/example/repo/.github/workflows/release.yml@refs/tags/v1.0.0-rc2"
    calls: list[list[str]] = []

    def _ok(args: list[str], **_k: Any) -> Any:
        calls.append(args)
        return _Result(0)

    def _fail(*_a: Any, **_k: Any) -> Any:
        raise AssertionError("runner must not be called")

    # Invalid mode raises.
    with pytest.raises(ValueError):
        release.verify_signature("img@sha256:abc", mode="bogus", env={})

    assert release.verify_signature("", mode="release", env={})["status"] == "failed"

    # Skip switch never allowed in release mode.
    blocked = release.verify_signature(
        "img@sha256:abc",
        mode="release",
        expected_identity=identity,
        runner=_fail,
        env={"RELEASE_SKIP_SIGNATURE_VERIFY": "1"},
    )
    assert blocked["status"] == "failed"
    assert "not permitted in release mode" in blocked["reason"]

    # Non-digest ref rejected before calling cosign.
    blocked = release.verify_signature(
        "img:v1", mode="release", expected_identity=identity, runner=_fail, env={}
    )
    assert blocked["status"] == "failed"
    assert "digest reference" in blocked["reason"]

    # Missing identity rejected before calling cosign.
    blocked = release.verify_signature("img@sha256:abc", mode="release", runner=_fail, env={})
    assert blocked["status"] == "failed"
    assert "expected certificate identity is required" in blocked["reason"]

    # Missing cosign binary fails.
    def _missing(*_a: Any, **_k: Any) -> Any:
        raise FileNotFoundError("cosign")

    blocked = release.verify_signature(
        "img@sha256:abc",
        mode="release",
        expected_identity=identity,
        runner=_missing,
        env={},
    )
    assert blocked["status"] == "failed"
    assert blocked["reason"] == "cosign not installed"

    # Timeout fails.
    def _timeout(*_a: Any, **_k: Any) -> Any:
        raise subprocess.TimeoutExpired(["cosign"], 60)

    blocked = release.verify_signature(
        "img@sha256:abc",
        mode="release",
        expected_identity=identity,
        runner=_timeout,
        env={},
    )
    assert blocked["status"] == "failed"
    assert "timeout" in blocked["reason"]

    # Unauthorized fails with returncode.
    def _unauthorized(*_a: Any, **_k: Any) -> Any:
        return _Result(1, "UNAUTHORIZED: authentication required")

    blocked = release.verify_signature(
        "img@sha256:abc",
        mode="release",
        expected_identity=identity,
        runner=_unauthorized,
        env={},
    )
    assert blocked["status"] == "failed"
    assert "unauthorized" in blocked["reason"]
    assert blocked["returncode"] == 1

    # Unreachable registry fails with returncode.
    def _unreachable(*_a: Any, **_k: Any) -> Any:
        return _Result(1, "dial tcp: lookup registry: no such host")

    blocked = release.verify_signature(
        "img@sha256:abc",
        mode="release",
        expected_identity=identity,
        runner=_unreachable,
        env={},
    )
    assert blocked["status"] == "failed"
    assert blocked["reason"] == "registry unavailable"
    assert blocked["returncode"] == 1

    # Generic failure fails.
    def _fail_rc(*_a: Any, **_k: Any) -> Any:
        return _Result(1, "signature verification failed")

    blocked = release.verify_signature(
        "img@sha256:abc",
        mode="release",
        expected_identity=identity,
        runner=_fail_rc,
        env={},
    )
    assert blocked["status"] == "failed"
    assert blocked["returncode"] == 1

    # Success reports digest-bound verified and uses pinned identity/issuer.
    calls.clear()
    verified = release.verify_signature(
        "img@sha256:abc",
        mode="release",
        expected_identity=identity,
        oidc_issuer="https://issuer.example",
        runner=_ok,
        env={},
    )
    assert verified == {"status": "verified", "reference": "img@sha256:abc", "by_digest": True}
    assert calls[0] == [
        "cosign",
        "verify",
        "--certificate-identity",
        identity,
        "--certificate-oidc-issuer",
        "https://issuer.example",
        "img@sha256:abc",
    ]

    # CLI exit codes: release fails, local skipped succeeds, validate-tag maps errors to 2.
    assert release.main(["validate-tag", "v1.0.0-rc2"]) == 0
    assert release.main(["validate-tag", "phase-15"]) == 2
    assert release.main(["validate-tag", "v1.0.0-rc1"]) == 2
    assert release.main(["validate-tag", "latest"]) == 2
    assert release.main(["verify-signature", "--mode", "local", ""]) == 0


def test_s35_release_cli_release_verify_requires_identity_and_ignores_skip_switch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = _release_module()
    identity = "https://github.com/example/repo/.github/workflows/release.yml@refs/tags/v1.0.0-rc2"
    monkeypatch.setenv("RELEASE_SKIP_SIGNATURE_VERIFY", "1")
    # Even with the skip switch set, release mode refuses (no subprocess spawn).
    assert (
        release.main(
            ["verify-signature", "--mode", "release", "img@sha256:abc", "--identity", identity]
        )
        == 1
    )
    monkeypatch.delenv("RELEASE_SKIP_SIGNATURE_VERIFY")
    monkeypatch.delenv("RELEASE_COSIGN_CERTIFICATE_IDENTITY", raising=False)
    # No identity in release mode fails before invoking cosign.
    assert release.main(["verify-signature", "--mode", "release", "img@sha256:abc"]) == 1
    # Local mode with no ref still returns 0 (clean skip).
    assert release.main(["verify-signature", "--mode", "local", ""]) == 0


def test_s35_release_script_rejects_legacy_and_invalid_versions(tmp_path: Path) -> None:
    report = str(tmp_path / "report")
    for legacy in ("phase-15", "v1.0.0-rc1"):
        result = _run_release(
            "push",
            RELEASE_MODE="local",
            RELEASE_VERSION=legacy,
            RELEASE_REPORT_DIR=report,
        )
        assert result.returncode == 2, result.stderr
        assert "legacy published tag" in result.stderr
    result = _run_release(
        "push", RELEASE_MODE="local", RELEASE_VERSION="latest", RELEASE_REPORT_DIR=report
    )
    assert result.returncode == 2
    assert "not a supported v*.*.* version tag" in result.stderr
    result = _run_release("bogus", RELEASE_VERSION="v1.0.0-rc2")
    assert result.returncode == 2
    assert "usage: scripts/release.sh" in result.stderr
    result = _run_release("validate", RELEASE_MODE="yolo", RELEASE_VERSION="v1.0.0-rc2")
    assert result.returncode == 1
    assert "RELEASE_MODE must be 'release' or 'local'" in result.stderr


def test_s35_release_script_login_requires_token_and_never_prints_it(tmp_path: Path) -> None:
    result = _run_release(
        "login",
        RELEASE_MODE="local",
        RELEASE_VERSION="v1.0.0-rc2",
        RELEASE_REPORT_DIR=str(tmp_path / "report"),
    )
    assert result.returncode == 1
    assert "required for registry login" in result.stderr


def test_s35_release_script_requires_scan_evidence_and_matching_digests(tmp_path: Path) -> None:
    # Scan without build evidence fails closed.
    report = tmp_path / "scan-missing"
    report.mkdir()
    result = _run_release(
        "scan",
        RELEASE_MODE="local",
        RELEASE_VERSION="v1.0.0-rc2",
        RELEASE_REPORT_DIR=str(report),
    )
    assert result.returncode == 1
    assert "build-evidence.env missing or empty" in result.stderr

    # Push without scan evidence fails closed.
    report = tmp_path / "push-missing"
    report.mkdir()
    result = _run_release(
        "push",
        RELEASE_MODE="local",
        RELEASE_VERSION="v1.0.0-rc2",
        RELEASE_REPORT_DIR=str(report),
    )
    assert result.returncode == 1
    assert "scan-evidence.env missing or empty" in result.stderr

    # Verify local without digests skips cleanly; release fails closed.
    report = tmp_path / "verify-empty"
    report.mkdir()
    local = _run_release(
        "verify",
        RELEASE_MODE="local",
        RELEASE_VERSION="v1.0.0-rc2",
        RELEASE_REPORT_DIR=str(report),
    )
    assert local.returncode == 0, local.stderr
    assert "no release artifacts/digests; local mode" in local.stdout
    released = _run_release(
        "verify",
        RELEASE_MODE="release",
        RELEASE_VERSION="v1.0.0-rc2",
        RELEASE_REPORT_DIR=str(report),
    )
    assert released.returncode == 1
    assert "digests.env missing" in released.stderr

    # Pushed digests must match scanned image IDs.
    report = tmp_path / "verify-mismatch"
    report.mkdir()
    (report / "digests.env").write_text(
        "\n".join(
            [
                "BACKEND_IMAGE=ghcr.io/example/renovation-backend:v1.0.0-rc2",
                "BACKEND_DIGEST=sha256:backenddigest",
                "BACKEND_IMAGE_ID=sha256:aaa",
                "FRONTEND_IMAGE=ghcr.io/example/renovation-frontend:v1.0.0-rc2",
                "FRONTEND_DIGEST=sha256:frontenddigest",
                "FRONTEND_IMAGE_ID=sha256:bbb",
            ]
        )
        + "\n"
    )
    (report / "scan-evidence.env").write_text(
        "BACKEND_SCANNED_IMAGE_ID=sha256:different\nFRONTEND_SCANNED_IMAGE_ID=sha256:bbb\n"
    )
    identity = "https://github.com/example/repo/.github/workflows/release.yml@refs/tags/v1.0.0-rc2"
    mismatch = _run_release(
        "verify",
        RELEASE_MODE="release",
        RELEASE_VERSION="v1.0.0-rc2",
        RELEASE_REPORT_DIR=str(report),
        RELEASE_COSIGN_CERTIFICATE_IDENTITY=identity,
    )
    assert mismatch.returncode == 1
    assert "pushed image IDs do not match scanned image IDs" in mismatch.stderr

    # Matching evidence but missing identity fails before invoking cosign.
    (report / "scan-evidence.env").write_text(
        "BACKEND_SCANNED_IMAGE_ID=sha256:aaa\nFRONTEND_SCANNED_IMAGE_ID=sha256:bbb\n"
    )
    no_identity = _run_release(
        "verify",
        RELEASE_MODE="release",
        RELEASE_VERSION="v1.0.0-rc2",
        RELEASE_REPORT_DIR=str(report),
    )
    assert no_identity.returncode == 1
    assert "signature verification failed" in no_identity.stderr
    assert "expected certificate identity is required" in no_identity.stdout


def test_s35_release_script_verify_parses_json_result(tmp_path: Path) -> None:
    report = tmp_path / "report"
    report.mkdir()
    (report / "digests.env").write_text(
        "\n".join(
            [
                "BACKEND_IMAGE=ghcr.io/example/renovation-backend:v1.0.0-rc2",
                "BACKEND_DIGEST=sha256:backenddigest",
                "BACKEND_IMAGE_ID=sha256:aaa",
                "FRONTEND_IMAGE=ghcr.io/example/renovation-frontend:v1.0.0-rc2",
                "FRONTEND_DIGEST=sha256:frontenddigest",
                "FRONTEND_IMAGE_ID=sha256:bbb",
            ]
        )
        + "\n"
    )
    (report / "scan-evidence.env").write_text(
        "BACKEND_SCANNED_IMAGE_ID=sha256:aaa\nFRONTEND_SCANNED_IMAGE_ID=sha256:bbb\n"
    )
    identity = "https://github.com/example/repo/.github/workflows/release.yml@refs/tags/v1.0.0-rc2"
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake_cosign = bin_dir / "cosign"
    fake_cosign.write_text("#!/bin/sh\nexit 0\n")
    fake_cosign.chmod(0o755)
    base_env = {
        "RELEASE_VERSION": "v1.0.0-rc2",
        "RELEASE_REPORT_DIR": str(report),
        "RELEASE_COSIGN_CERTIFICATE_IDENTITY": identity,
        "PATH": f"{bin_dir}:{os.environ.get('PATH', '')}",
    }

    verified = _run_release("verify", RELEASE_MODE="release", **base_env)
    assert verified.returncode == 0, verified.stderr
    assert verified.stdout.count('"status": "verified"') == 2
    assert verified.stdout.count('"by_digest": true') == 2

    # Local mode accepts a clean skipped result when release.py exits 0.
    fake_cosign.write_text(
        "#!/bin/sh\necho 'dial tcp: lookup registry: no such host' >&2\nexit 1\n"
    )
    skipped = _run_release("verify", RELEASE_MODE="local", **base_env)
    assert skipped.returncode == 0, skipped.stderr
    assert skipped.stdout.count('"status": "skipped"') == 2

    # A failing cosign verification must fail closed in release mode.
    fake_cosign.write_text("#!/bin/sh\nexit 1\n")
    failed = _run_release("verify", RELEASE_MODE="release", **base_env)
    assert failed.returncode == 1
    assert "signature verification failed" in failed.stderr
