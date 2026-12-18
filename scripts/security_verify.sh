#!/usr/bin/env bash
# Consolidated security verification suite (Consolidation Phase 8, 8.2, ADR 0051).
#
# Runs the cross-cutting security suites and posture checks that back the
# security test register (S01-S45) plus the deterministic parts of the Phase 8
# verification matrix:
#   - forwarded-header/spoof and local-mode/E013 checks (S27/S34);
#   - hostile uploads, media/export headers and scanner modes (S11-S14/S28-S31);
#   - SSRF-safe URL import suites (S25/S26);
#   - single-origin CSP/headers/health/request-limit checks (S20/S23/S30/S37/S38);
#   - log-secret, bootstrap-credential and secret-resolution checks (S21/S32/S33);
#   - network-level egress isolation checks (S41);
#   - register coverage (scripts/check_register.py).
# Optional/conditional stages report honestly instead of claiming success:
#   - runtime `docker inspect`/uid/no-Node assertions (when Docker and the app
#     image are available or SECURITY_VERIFY_RUNTIME=require);
#   - SBOM/Trivy report verification (when security-reports/summary.json exists
#     or SECURITY_VERIFY_REPORTS_REQUIRED=1);
#   - cosign release signature verification (opt-in only; release-mode
#     verification fails closed without release artifacts/digests, so
#     .github/workflows/release.yml owns `make release-verify` on tags and
#     CI sets SECURITY_VERIFY_RELEASE_VERIFY=0).
# Live host firewall/egress probes, real-host prod-boot and production scanner
# verification are operator-only steps documented in docs/HANDOVER.md.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
export PATH="$ROOT/.tools/security/bin:$ROOT/.tools/node/bin:$ROOT/.tools/bin:$PATH"

UV_BIN="${UV:-}"
if [ -z "$UV_BIN" ]; then
  UV_BIN="$(command -v uv 2>/dev/null || true)"
fi
if [ -z "$UV_BIN" ] && [ -x "$ROOT/.tools/bin/uv" ]; then
  UV_BIN="$ROOT/.tools/bin/uv"
fi
if [ -z "$UV_BIN" ]; then
  echo "security-verify: ERROR: uv not found; run make setup or install uv (see docs/TESTING.md)" >&2
  exit 2
fi
if ! command -v python3 >/dev/null 2>&1; then
  echo "security-verify: ERROR: python3 is required" >&2
  exit 2
fi

# PostgreSQL-only target (ADR 0041 decision 4): CI sets DATABASE_URL; local runs
# default to the pinned `make test-db-up` database.
export DATABASE_URL="${DATABASE_URL:-postgres://postgres:postgres@127.0.0.1:55432/renovation_test}"

WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/security-verify-XXXXXX")"
INSPECT_CONTAINER="security-verify-inspect-$$"
cleanup() {
  local status=$?
  trap - EXIT INT TERM
  if command -v docker >/dev/null 2>&1; then
    docker rm -f "$INSPECT_CONTAINER" >/dev/null 2>&1 || true
  fi
  rm -rf -- "$WORKDIR" 2>/dev/null || true
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

log() { printf 'security-verify: %s\n' "$*"; }

run_suite() {
  local label="$1"
  shift
  log "[suite] $label"
  (
    cd "$ROOT/backend"
    DATABASE_URL="$DATABASE_URL" "$UV_BIN" run pytest -q "$@"
  )
}

log "starting consolidated security verification (PostgreSQL via DATABASE_URL)"

# 1. Forwarded-header spoof/trusted-proxy model and local-mode/loopback posture.
run_suite "forwarded-headers + local-mode/loopback (S27/S34)" \
  tests/security/test_s27_trusted_proxy.py \
  tests/security/test_s34_local_mode_network.py

# 2. Hostile uploads, image-only validation, sandbox and serving headers.
run_suite "hostile uploads + media/export headers (S11-S14/S28-S31)" \
  tests/media/test_media_pipeline.py \
  tests/media/test_phase1_upload_hardening.py \
  tests/security/test_phase4_media_security.py \
  tests/media/test_media_unassigned.py

# 3. SSRF-safe URL import client and feature gating.
run_suite "SSRF-safe URL import (S25/S26)" \
  apps/imports/tests/test_s25_safe_http.py \
  tests/security/test_s26_url_import.py

# 4. Single-origin CSP/headers, canonical health paths, production startup
#    (including negative non-loopback bind without ALLOW_DIRECT_EXPOSURE) and
#    slow-client/request-limit settings.
run_suite "single-origin CSP/headers/health/startup/request-limits (S20/S23/S30/S34/S37/S38)" \
  tests/security/test_phase6_spa.py \
  tests/security/test_phase6_s38_server_hardening.py \
  apps/core/tests/test_health_and_envelope.py \
  tests/security/test_s23_production_startup.py

# 5. Log-secret/credential/secret-resolution checks (bootstrap credentials are
#    never emitted; logs and error responses contain no secrets).
run_suite "log secrets + bootstrap/secret resolution (S21/S32/S33)" \
  apps/core/tests/test_logging_redaction.py \
  apps/accounts/tests/test_auth_flow.py \
  apps/accounts/tests/test_password_reset.py \
  tests/security/test_s32_bootstrap_password_change.py \
  tests/security/test_s33_secret_resolution.py

# 6. Network-level egress isolation, Compose posture, runner/importer isolation
#    and register-checker self-tests (offline/static/mocked; no host firewall
#    privileges required).
run_suite "egress isolation + Compose/runtime posture (S22/S39/S40/S41)" \
  tests/security/test_s41_egress_isolation.py \
  tests/infra/test_compose_render.py \
  tests/infra/test_check_register.py \
  tests/security/test_phase7_s39_runner.py \
  tests/security/test_phase7_s40_importer_isolation.py

log "[register] scripts/check_register.py"
python3 scripts/check_register.py

# 7. Runtime `docker inspect` assertions (non-root, read-only, caps, init, only
#    the expected published port, no Docker socket, no Node runtime, runtime
#    uid/gid). Runs when Docker + the built app image are available; require
#    mode fails closed. Full live-stack assertions remain `make prod-boot`.
RUNTIME_MODE="${SECURITY_VERIFY_RUNTIME:-auto}"
IMAGE="${SECURITY_APP_IMAGE:-renovation-app:ci}"
case "$RUNTIME_MODE" in
  0 | skip | false | no)
    log "[runtime] skipped (SECURITY_VERIFY_RUNTIME=$RUNTIME_MODE; not claimed)"
    ;;
  *)
    if ! command -v docker >/dev/null 2>&1 || ! docker info >/dev/null 2>&1; then
      if [ "$RUNTIME_MODE" = "require" ]; then
        log "[runtime] ERROR: docker unavailable and runtime verification is required"
        exit 1
      fi
      log "[runtime] skipped (docker unavailable; not claimed)"
    elif ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
      if [ "$RUNTIME_MODE" = "require" ]; then
        log "[runtime] ERROR: image $IMAGE not built; run make build-images"
        exit 1
      fi
      log "[runtime] skipped (image $IMAGE not built; run make build-images)"
    else
      log "[runtime] docker inspect posture on $IMAGE"
      docker create --name "$INSPECT_CONTAINER" --read-only --cap-drop ALL \
        --security-opt no-new-privileges:true --init \
        --publish 127.0.0.1::8000 --tmpfs /tmp --tmpfs /dev/shm "$IMAGE" >/dev/null
      docker inspect "$INSPECT_CONTAINER" > "$WORKDIR/container-inspect.json"
      python3 - "$WORKDIR/container-inspect.json" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    data = json.load(handle)
container = data[0]
config = container["Config"]
host = container["HostConfig"]
assert config.get("User") in {"app", "10001:10001"}, config.get("User")
assert host.get("ReadonlyRootfs") is True, host.get("ReadonlyRootfs")
assert "ALL" in (host.get("CapDrop") or []), host.get("CapDrop")
assert host.get("Privileged") is not True, host.get("Privileged")
assert host.get("NetworkMode") != "host", host.get("NetworkMode")
assert host.get("Init") is True, host.get("Init")
assert "no-new-privileges:true" in (host.get("SecurityOpt") or []), host.get("SecurityOpt")
bindings = host.get("PortBindings") or {}
assert set(bindings) == {"8000/tcp"}, bindings
assert len(bindings["8000/tcp"]) == 1, bindings
assert bindings["8000/tcp"][0].get("HostIp") == "127.0.0.1", bindings
assert "docker.sock" not in json.dumps(container.get("Mounts") or [])
print(
    "security-verify: runtime inspect OK "
    "(non-root, read-only, cap-drop ALL, init, single loopback port, no Docker socket)"
)
PY
      docker rm -f "$INSPECT_CONTAINER" >/dev/null 2>&1 || true
      runtime_uid="$(docker run --rm --network none --read-only --cap-drop ALL \
        --security-opt no-new-privileges:true --user 10001:10001 --tmpfs /tmp \
        --entrypoint python3 "$IMAGE" -c 'import os; print(f"{os.getuid()}:{os.getgid()}")')"
      if [ "$runtime_uid" != "10001:10001" ]; then
        log "[runtime] ERROR: runtime uid/gid is $runtime_uid (expected 10001:10001)"
        exit 1
      fi
      node_status=0
      docker run --rm --network none --read-only --cap-drop ALL \
        --security-opt no-new-privileges:true --user 10001:10001 \
        --entrypoint sh "$IMAGE" -c 'if command -v node >/dev/null 2>&1 || command -v npm >/dev/null 2>&1; then exit 42; fi; exit 0' \
        || node_status=$?
      if [ "$node_status" -eq 42 ]; then
        log "[runtime] ERROR: node/npm present in runtime image"
        exit 1
      fi
      if [ "$node_status" -ne 0 ]; then
        log "[runtime] ERROR: no-Node runtime check could not run (exit $node_status); failing closed"
        exit 1
      fi
      log "[runtime] PASS (live prod-boot upstream stack assertions remain separate)"
    fi
    ;;
esac

# 8. SBOM/Trivy report verification from `make security`/CI security artifacts.
REPORT_DIR="${SECURITY_REPORT_DIR:-$ROOT/security-reports}"
REPORTS_REQUIRED="${SECURITY_VERIFY_REPORTS_REQUIRED:-0}"
if [ -f "$REPORT_DIR/summary.json" ]; then
  log "[reports] verifying SBOM/Trivy reports under $REPORT_DIR"
  python3 - "$REPORT_DIR" "$REPORTS_REQUIRED" <<'PY'
import json
import pathlib
import sys

report_dir = pathlib.Path(sys.argv[1])
required = sys.argv[2] == "1"
summary = json.loads((report_dir / "summary.json").read_text(encoding="utf-8"))
if summary.get("result") != "pass":
    raise SystemExit(f"security-verify: reports ERROR: security result is {summary.get('result')!r}")
if summary.get("errors"):
    raise SystemExit(f"security-verify: reports ERROR: gate errors: {summary['errors']}")
if summary.get("violations"):
    raise SystemExit(
        f"security-verify: reports ERROR: {len(summary['violations'])} unallowlisted finding(s)"
    )
steps = {step["step"]: step for step in summary.get("steps", [])}
incomplete = []
for step_name in ("trivy-fs", "trivy-image-app", "sbom-backend", "sbom-frontend", "sbom-image-app"):
    step = steps.get(step_name)
    if step is None or step.get("status") != "ran":
        incomplete.append(f"{step_name}={step.get('status') if step else 'missing'}")
if incomplete:
    message = "reports incomplete: " + ", ".join(incomplete)
    if required:
        raise SystemExit(f"security-verify: {message}")
    print(f"security-verify: warning: {message} (run make build-images then make security)")
    raise SystemExit(0)
if not (report_dir / "summary.md").is_file() or not (report_dir / "findings.json").is_file():
    raise SystemExit("security-verify: reports ERROR: summary.md or findings.json missing")
findings = json.loads((report_dir / "findings.json").read_text(encoding="utf-8"))
if not isinstance(findings, list):
    raise SystemExit("security-verify: reports ERROR: findings.json is not a list")
for finding in findings:
    if finding.get("severity") in {"CRITICAL", "HIGH"} and not finding.get("allowlisted"):
        raise SystemExit(
            f"security-verify: reports ERROR: unallowlisted {finding['severity']} finding "
            f"{finding.get('tool')} {finding.get('id')}"
        )
sboms = sorted((report_dir / "sbom").glob("*.cdx.json"))
if not sboms:
    raise SystemExit("security-verify: reports ERROR: no CycloneDX SBOMs found")
for sbom in sboms:
    data = json.loads(sbom.read_text(encoding="utf-8"))
    if data.get("bomFormat") != "CycloneDX":
        raise SystemExit(f"security-verify: reports ERROR: invalid SBOM {sbom.name}")
allowlist = summary.get("allowlist") or {}
print(
    "security-verify: reports OK "
    f"({len(sboms)} SBOM(s), allowlist entries={allowlist.get('entries')}, "
    f"matched={len(allowlist.get('matched') or [])})"
)
PY
else
  if [ "$REPORTS_REQUIRED" = "1" ]; then
    log "[reports] ERROR: $REPORT_DIR/summary.json missing (required)"
    exit 1
  fi
  log "[reports] skipped: no $REPORT_DIR/summary.json (run make security; not claimed)"
fi

# 9. Cosign verification of release images is conditional on release artifacts
#    and a tag; the release workflow runs `make release-verify`.
RELEASE_VERIFY="${SECURITY_VERIFY_RELEASE_VERIFY:-0}"
case "$RELEASE_VERIFY" in
  1)
    log "[cosign] conditional release signature verification (requires release artifacts/tag/digests; fails closed when absent; release workflow owns tag verification)"
    RELEASE_MODE=release ./scripts/release.sh verify
    ;;
  require)
    log "[cosign] required release signature verification"
    RELEASE_MODE=release ./scripts/release.sh verify
    ;;
  *)
    log "[cosign] skipped (conditional on release artifacts/tag; release workflow runs make release-verify; not claimed)"
    ;;
esac

log "PASS: security verification completed with stages as reported above (skipped/conditional stages are not claimed; operator-only host firewall, live prod-boot and production scanner checks remain in docs/HANDOVER.md)"
