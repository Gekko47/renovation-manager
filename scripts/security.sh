#!/usr/bin/env bash
# Central security scan wrapper for Renovation Manager (ADR 0032, plan 12.4/15).
#
# Runs: gitleaks, semgrep, pip-audit, npm audit --omit=dev, trivy filesystem
# scan, trivy image scans for the built backend/frontend images (docker
# available), and CycloneDX SBOM generation via trivy. Writes sanitized
# normalized reports and SBOMs to SECURITY_REPORT_DIR (default
# ./security-reports, gitignored), then scripts/security_report.py enforces
# the allowlist and exit status.
#
# Semantics:
# - High/critical findings fail unless listed in docs/security-allowlist.md
#   with tool, finding id, severity, reason, added date and (optional) expiry.
# - Medium/low findings are reported only.
# - Installed scanner failures are never ignored.
# - Outside CI (CI unset/false) a missing scanner is skipped with an explicit
#   message. In CI (CI=true) a missing scanner, skipped step, or scanner error
#   is a hard failure.
# - Raw scanner outputs live in a temporary directory that is deleted on exit;
#   gitleaks/trivy secret values are never printed or persisted.
# - No secrets or connection strings are printed.
set -u

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"
cd "$ROOT_DIR"

REPORT_DIR="${SECURITY_REPORT_DIR:-$ROOT_DIR/security-reports}"
ALLOWLIST="${SECURITY_ALLOWLIST:-$ROOT_DIR/docs/security-allowlist.md}"
GITLEAKS_CONFIG="$ROOT_DIR/scripts/security/gitleaks.toml"
SEMGREP_CONFIG="$ROOT_DIR/scripts/security/semgrep-rules.yml"
BACKEND_IMAGE="${SECURITY_BACKEND_IMAGE:-renovation-backend:ci}"
FRONTEND_IMAGE="${SECURITY_FRONTEND_IMAGE:-renovation-frontend:ci}"

# Prefer the pinned tool directory provisioned by `make security-tools`, then
# the documented local .tools/ node/uv provisioning, then PATH.
export PATH="$ROOT_DIR/.tools/security/bin:$ROOT_DIR/.tools/node/bin:$ROOT_DIR/.tools/bin:$PATH"

case "${CI:-}" in
  "" | 0 | false | FALSE | no | NO) IS_CI=0 ;;
  *) IS_CI=1 ;;
esac

PYTHON3_BIN="${PYTHON3_BIN:-python3}"
if ! command -v "$PYTHON3_BIN" >/dev/null 2>&1; then
  printf 'security: ERROR: python3 is required to parse reports and enforce the allowlist\n' >&2
  exit 2
fi

if [ -z "$REPORT_DIR" ] || [ "$REPORT_DIR" = "/" ]; then
  printf 'security: ERROR: SECURITY_REPORT_DIR must be a non-root directory\n' >&2
  exit 2
fi
mkdir -p "$REPORT_DIR" "$REPORT_DIR/sbom" || {
  printf 'security: ERROR: could not create report directory: %s\n' "$REPORT_DIR" >&2
  exit 2
}
REPORT_DIR="$(cd -- "$REPORT_DIR" && pwd)"

# Remove only known generated files from this wrapper; never delete arbitrary
# content in a user-supplied directory.
rm -f -- \
  "$REPORT_DIR/summary.json" \
  "$REPORT_DIR/summary.md" \
  "$REPORT_DIR/findings.json" \
  "$REPORT_DIR/versions.txt" \
  "$REPORT_DIR/meta.tsv" \
  "$REPORT_DIR/sbom/backend.cdx.json" \
  "$REPORT_DIR/sbom/frontend.cdx.json" \
  "$REPORT_DIR/sbom/backend-image.cdx.json" \
  "$REPORT_DIR/sbom/frontend-image.cdx.json"

RAW_DIR="$(mktemp -d "$REPORT_DIR/.raw-XXXXXX")" || {
  printf 'security: ERROR: could not create temporary raw report directory\n' >&2
  exit 2
}
chmod 700 "$RAW_DIR" 2>/dev/null || true
cleanup() {
  local status=$?
  rm -rf -- "$RAW_DIR" || printf 'security: warning: could not remove temporary raw report directory\n' >&2
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

META_FILE="$REPORT_DIR/meta.tsv"
: > "$META_FILE"

sanitize_field() {
  printf '%s' "$1" | tr '\t\r\n' '   '
}

meta_add() {
  # step, status, version, raw path, message
  printf '%s\t%s\t%s\t%s\t%s\n' \
    "$(sanitize_field "$1")" \
    "$(sanitize_field "$2")" \
    "$(sanitize_field "$3")" \
    "$(sanitize_field "$4")" \
    "$(sanitize_field "$5")" >> "$META_FILE"
}

missing_tool() {
  # step, display name
  if [ "$IS_CI" = "1" ]; then
    meta_add "$1" error "" "" "required scanner not installed in CI: $2"
    printf 'security: ERROR: %s is required in CI but was not found\n' "$2" >&2
  else
    meta_add "$1" skipped "" "" "$2 not installed (run 'make security-tools')"
    printf 'security: skipped: %s not installed (install with make security-tools; CI never skips)\n' "$2"
  fi
}

print_log_tail() {
  local label="$1" log="$2"
  if [ -s "$log" ]; then
    tail -n 5 -- "$log" | sed "s/^/security: $label: /" >&2
  fi
}

if [ "$IS_CI" = "1" ]; then
  printf 'security: CI mode (missing tools or skipped steps are failures)\n'
else
  printf 'security: local mode (missing tools are skipped with a clear message)\n'
fi

# --- gitleaks: repository secret scan (working tree; no secrets printed) ------
GITLEAKS_BIN="$(command -v gitleaks 2>/dev/null || true)"
if [ -z "$GITLEAKS_BIN" ]; then
  missing_tool gitleaks gitleaks
else
  gitleaks_version="$("$GITLEAKS_BIN" version 2>/dev/null | head -n 1 | tr -d '\r' || true)"
  raw="$RAW_DIR/gitleaks.json"
  log="$RAW_DIR/gitleaks.log"
  "$GITLEAKS_BIN" dir . \
    --no-banner \
    --config "$GITLEAKS_CONFIG" \
    --report-format json \
    --report-path "$raw" \
    --redact \
    --exit-code 9 \
    --log-level error >"$log" 2>&1
  rc=$?
  if [ "$rc" -eq 0 ]; then
    if [ ! -s "$raw" ]; then
      printf '[]\n' > "$raw"
    fi
    meta_add gitleaks ran "$gitleaks_version" "$raw" ""
  elif [ "$rc" -eq 9 ]; then
    if [ -s "$raw" ]; then
      meta_add gitleaks ran "$gitleaks_version" "$raw" ""
    else
      meta_add gitleaks error "$gitleaks_version" "" "gitleaks reported findings without a report file"
      printf 'security: ERROR: gitleaks reported findings without a report file\n' >&2
    fi
  else
    meta_add gitleaks error "$gitleaks_version" "" "gitleaks exited $rc"
    printf 'security: ERROR: gitleaks failed (exit %s)\n' "$rc" >&2
    print_log_tail gitleaks "$log"
  fi
fi

# --- semgrep: committed local ruleset, no registry fetch / metrics -----------
SEMGREP_BIN="$(command -v semgrep 2>/dev/null || true)"
if [ -z "$SEMGREP_BIN" ]; then
  missing_tool semgrep semgrep
else
  semgrep_version="$("$SEMGREP_BIN" --version 2>/dev/null | head -n 1 | tr -d '\r' || true)"
  raw="$RAW_DIR/semgrep.json"
  log="$RAW_DIR/semgrep.log"
  SEMGREP_SEND_METRICS=off SEMGREP_ENABLE_VERSION_CHECK=0 "$SEMGREP_BIN" scan \
    --config "$SEMGREP_CONFIG" \
    --json \
    --output "$raw" \
    --metrics off \
    --disable-version-check \
    --quiet \
    --exclude .git \
    --exclude .tools \
    --exclude backend/.venv \
    --exclude frontend/node_modules \
    --exclude frontend/.next \
    --exclude frontend/coverage \
    --exclude security-reports \
    --exclude backups \
    "$ROOT_DIR" >"$log" 2>&1
  rc=$?
  if [ "$rc" -eq 0 ] && [ -s "$raw" ]; then
    meta_add semgrep ran "$semgrep_version" "$raw" ""
  else
    meta_add semgrep error "$semgrep_version" "" "semgrep exited $rc"
    printf 'security: ERROR: semgrep failed (exit %s)\n' "$rc" >&2
    print_log_tail semgrep "$log"
  fi
fi

# --- pip-audit: backend pinned environment -----------------------------------
UV_BIN="${UV:-$(command -v uv 2>/dev/null || true)}"
if [ -z "$UV_BIN" ] || [ ! -x "$UV_BIN" ]; then
  missing_tool pip-audit pip-audit
else
  if ! (cd "$ROOT_DIR/backend" && "$UV_BIN" run --frozen python -c 'import pip_audit' >/dev/null 2>&1); then
    missing_tool pip-audit pip-audit
  else
    pip_audit_version="$(cd "$ROOT_DIR/backend" && "$UV_BIN" run --frozen pip-audit --version 2>/dev/null | head -n 1 | tr -d '\r' || true)"
    raw="$RAW_DIR/pip-audit.json"
    log="$RAW_DIR/pip-audit.log"
    (cd "$ROOT_DIR/backend" && "$UV_BIN" run --frozen pip-audit --format json --progress-spinner off --output "$raw") >"$log" 2>&1
    rc=$?
    if [ "$rc" -eq 0 ] && [ ! -s "$raw" ]; then
      printf '{"dependencies": [], "fixes": []}\n' > "$raw"
    fi
    if [ -s "$raw" ] && { [ "$rc" -eq 0 ] || [ "$rc" -eq 1 ]; }; then
      meta_add pip-audit ran "$pip_audit_version" "$raw" ""
    else
      meta_add pip-audit error "$pip_audit_version" "" "pip-audit exited $rc without a valid report"
      printf 'security: ERROR: pip-audit failed (exit %s)\n' "$rc" >&2
      print_log_tail pip-audit "$log"
    fi
  fi
fi

# --- npm audit --omit=dev: frontend production dependencies -------------------
NPM_BIN="$(command -v npm 2>/dev/null || true)"
if [ -z "$NPM_BIN" ]; then
  missing_tool npm-audit npm
else
  npm_version="$("$NPM_BIN" --version 2>/dev/null | head -n 1 | tr -d '\r' || true)"
  raw="$RAW_DIR/npm-audit.json"
  log="$RAW_DIR/npm-audit.log"
  (cd "$ROOT_DIR/frontend" && "$NPM_BIN" audit --omit=dev --json) >"$raw" 2>"$log"
  rc=$?
  if [ -s "$raw" ] && { [ "$rc" -eq 0 ] || [ "$rc" -eq 1 ]; }; then
    meta_add npm-audit ran "$npm_version" "$raw" ""
  else
    meta_add npm-audit error "$npm_version" "" "npm audit exited $rc without a valid report"
    printf 'security: ERROR: npm audit failed (exit %s)\n' "$rc" >&2
    print_log_tail npm-audit "$log"
  fi
fi

# --- trivy: filesystem scan, image scans, CycloneDX SBOMs --------------------
TRIVY_BIN="$(command -v trivy 2>/dev/null || true)"
DOCKER_BIN="$(command -v docker 2>/dev/null || true)"

scan_image() {
  local name="$1" image="$2" step="$3" sbom_step="$4" trivy_version="$5"
  local sbom="$REPORT_DIR/sbom/${name}-image.cdx.json"
  if [ -z "$DOCKER_BIN" ]; then
    if [ "$IS_CI" = "1" ]; then
      meta_add "$step" error "$trivy_version" "" "docker unavailable; cannot scan image $image in CI"
      meta_add "$sbom_step" error "$trivy_version" "" "docker unavailable; cannot generate SBOM for $image in CI"
      printf 'security: ERROR: docker unavailable for image scan in CI\n' >&2
    else
      meta_add "$step" skipped "$trivy_version" "" "docker not available (image $image not scanned)"
      meta_add "$sbom_step" skipped "$trivy_version" "" "docker not available (SBOM for $image not generated)"
      printf 'security: skipped: trivy image scan for %s (docker not available)\n' "$image"
    fi
    return
  fi
  if ! "$DOCKER_BIN" image inspect "$image" >/dev/null 2>&1; then
    if [ "$IS_CI" = "1" ]; then
      meta_add "$step" error "$trivy_version" "" "image $image not built (run make build-images)"
      meta_add "$sbom_step" error "$trivy_version" "" "image $image not built (run make build-images)"
      printf 'security: ERROR: image %s is not built in CI (run make build-images)\n' "$image" >&2
    else
      meta_add "$step" skipped "$trivy_version" "" "image $image not built (run make build-images)"
      meta_add "$sbom_step" skipped "$trivy_version" "" "image $image not built (run make build-images)"
      printf 'security: skipped: trivy image scan for %s (image not built; run make build-images)\n' "$image"
    fi
    return
  fi

  local tar="$RAW_DIR/${name}-image.tar"
  local save_log="$RAW_DIR/${name}-image-save.log"
  if ! "$DOCKER_BIN" save -o "$tar" "$image" >"$save_log" 2>&1; then
    meta_add "$step" error "$trivy_version" "" "docker save failed for $image"
    meta_add "$sbom_step" error "$trivy_version" "" "docker save failed for $image"
    printf 'security: ERROR: could not export image %s for trivy\n' "$image" >&2
    print_log_tail "docker-save-$name" "$save_log"
    rm -f -- "$tar"
    return
  fi

  local raw="$RAW_DIR/trivy-${name}.json"
  local scan_log="$RAW_DIR/trivy-${name}.log"
  "$TRIVY_BIN" image \
    --quiet \
    --input "$tar" \
    --format json \
    --output "$raw" \
    --scanners vuln \
    --exit-code 0 \
    --timeout 10m >"$scan_log" 2>&1
  local scan_rc=$?
  if [ "$scan_rc" -eq 0 ] && [ -s "$raw" ]; then
    meta_add "$step" ran "$trivy_version" "$raw" ""
  else
    meta_add "$step" error "$trivy_version" "" "trivy image exited $scan_rc"
    printf 'security: ERROR: trivy image scan failed for %s (exit %s)\n' "$image" "$scan_rc" >&2
    print_log_tail "trivy-$name" "$scan_log"
  fi

  local sbom_log="$RAW_DIR/trivy-${name}-sbom.log"
  rm -f -- "$sbom"
  "$TRIVY_BIN" image \
    --quiet \
    --input "$tar" \
    --format cyclonedx \
    --output "$sbom" \
    --scanners vuln \
    --timeout 10m >"$sbom_log" 2>&1
  local sbom_rc=$?
  rm -f -- "$tar"
  if [ "$sbom_rc" -eq 0 ] && [ -s "$sbom" ]; then
    meta_add "$sbom_step" ran "$trivy_version" "$sbom" ""
  else
    meta_add "$sbom_step" error "$trivy_version" "" "trivy image SBOM exited $sbom_rc"
    printf 'security: ERROR: trivy image SBOM generation failed for %s (exit %s)\n' "$image" "$sbom_rc" >&2
    print_log_tail "trivy-$name-sbom" "$sbom_log"
  fi
}

if [ -z "$TRIVY_BIN" ]; then
  missing_tool trivy-fs trivy
  missing_tool trivy-image-backend trivy
  missing_tool trivy-image-frontend trivy
  missing_tool sbom-backend trivy
  missing_tool sbom-frontend trivy
  missing_tool sbom-image-backend trivy
  missing_tool sbom-image-frontend trivy
else
  trivy_version="$("$TRIVY_BIN" --version 2>/dev/null | head -n 1 | tr -d '\r' || true)"

  # Trivy filesystem scan: vulnerabilities in lockfiles, misconfiguration and
  # secret checks over committed source/config. Generated dirs are skipped.
  fs_raw="$RAW_DIR/trivy-fs.json"
  fs_log="$RAW_DIR/trivy-fs.log"
  "$TRIVY_BIN" fs \
    --quiet \
    --format json \
    --output "$fs_raw" \
    --scanners vuln,misconfig,secret \
    --exit-code 0 \
    --timeout 10m \
    --skip-dirs .git \
    --skip-dirs .tools \
    --skip-dirs backend/.venv \
    --skip-dirs backend/media \
    --skip-dirs frontend/node_modules \
    --skip-dirs frontend/.next \
    --skip-dirs frontend/coverage \
    --skip-dirs security-reports \
    --skip-dirs backups . >"$fs_log" 2>&1
  fs_rc=$?
  if [ "$fs_rc" -eq 0 ] && [ -s "$fs_raw" ]; then
    meta_add trivy-fs ran "$trivy_version" "$fs_raw" ""
  else
    meta_add trivy-fs error "$trivy_version" "" "trivy fs exited $fs_rc"
    printf 'security: ERROR: trivy filesystem scan failed (exit %s)\n' "$fs_rc" >&2
    print_log_tail trivy-fs "$fs_log"
  fi

  # Filesystem CycloneDX SBOMs (backend and frontend) always when trivy exists,
  # so artifacts exist even when Docker images are not built locally.
  for pair in "backend:backend" "frontend:frontend"; do
    name="${pair%%:*}"
    target="${pair##*:}"
    sbom="$REPORT_DIR/sbom/${name}.cdx.json"
    sbom_log="$RAW_DIR/trivy-fs-${name}-sbom.log"
    rm -f -- "$sbom"
    if [ "$name" = "backend" ]; then
      "$TRIVY_BIN" fs \
        --quiet \
        --format cyclonedx \
        --output "$sbom" \
        --scanners vuln \
        --skip-dirs .venv \
        --skip-dirs media \
        --skip-dirs .pytest_cache \
        --skip-dirs __pycache__ \
        "$target" >"$sbom_log" 2>&1
    else
      "$TRIVY_BIN" fs \
        --quiet \
        --format cyclonedx \
        --output "$sbom" \
        --scanners vuln \
        --skip-dirs node_modules \
        --skip-dirs .next \
        --skip-dirs coverage \
        --skip-dirs test-results \
        "$target" >"$sbom_log" 2>&1
    fi
    sbom_rc=$?
    if [ "$sbom_rc" -eq 0 ] && [ -s "$sbom" ]; then
      meta_add "sbom-${name}" ran "$trivy_version" "$sbom" ""
    else
      meta_add "sbom-${name}" error "$trivy_version" "" "trivy fs SBOM exited $sbom_rc"
      printf 'security: ERROR: trivy filesystem SBOM failed for %s (exit %s)\n' "$name" "$sbom_rc" >&2
      print_log_tail "trivy-fs-$name-sbom" "$sbom_log"
    fi
  done

  scan_image backend "$BACKEND_IMAGE" trivy-image-backend sbom-image-backend "$trivy_version"
  scan_image frontend "$FRONTEND_IMAGE" trivy-image-frontend sbom-image-frontend "$trivy_version"
fi

# --- normalize findings, enforce allowlist, write summary, gate exit ---------
if [ "$IS_CI" = "1" ]; then
  "$PYTHON3_BIN" "$ROOT_DIR/scripts/security_report.py" \
    --report-dir "$REPORT_DIR" \
    --allowlist "$ALLOWLIST" \
    --meta "$META_FILE" \
    --ci
else
  "$PYTHON3_BIN" "$ROOT_DIR/scripts/security_report.py" \
    --report-dir "$REPORT_DIR" \
    --allowlist "$ALLOWLIST" \
    --meta "$META_FILE"
fi
exit $?
