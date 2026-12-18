#!/bin/sh
# Release pipeline wrapper (Phase 3A, ADR 0041 decision 7, D-18/C-07).
# CI calls Makefile targets only; each target delegates here. Builds images
# once, binds scan/push/sign/verify to the exact built image ID and pushed
# digest, enforces Trivy + allowlist BEFORE push, authenticates to GHCR without
# printing credentials, pushes the scanned image, attaches provenance + SBOM
# attestations, signs by digest with keyless cosign and prepares release
# assets. Release mode (RELEASE_MODE=release, default when GITHUB_ACTIONS=true)
# fails closed on missing buildx/trivy/cosign/scan evidence/digests; local mode
# may skip verification cleanly but never claims unverified success. Every
# command validates the release tag before doing any work.
# Never touches legacy tags phase-15 / v1.0.0-rc1.
set -eu

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"
export PATH="$ROOT/.tools/security/bin:$ROOT/.tools/node/bin:$ROOT/.tools/bin:$PATH"

RELEASE_MODE="${RELEASE_MODE:-}"
if [ -z "$RELEASE_MODE" ]; then
  if [ "${GITHUB_ACTIONS:-}" = "true" ]; then
    RELEASE_MODE=release
  else
    RELEASE_MODE=local
  fi
fi
case "$RELEASE_MODE" in
  release|local) ;;
  *)
    echo "release: ERROR: RELEASE_MODE must be 'release' or 'local' (got '$RELEASE_MODE')" >&2
    exit 1
    ;;
esac

VERSION="${RELEASE_VERSION:-${GITHUB_REF_NAME:-v1.0.0-rc2}}"
REGISTRY="${RELEASE_REGISTRY:-ghcr.io/renovation-manager}"
REGISTRY_HOST="${REGISTRY%%/*}"
PLATFORM="${RELEASE_PLATFORM:-linux/amd64}"
BACKEND_IMAGE="$REGISTRY/renovation-backend:$VERSION"
FRONTEND_IMAGE="$REGISTRY/renovation-frontend:$VERSION"
REPORT_DIR="${RELEASE_REPORT_DIR:-$ROOT/security-reports/release}"
ARTIFACT_DIR="$ROOT/release-artifacts"
PYTHON3_BIN="${PYTHON3_BIN:-python3}"
TRIVY_BIN=""

RAW_DIRS=""
register_raw_dir() {
  RAW_DIRS="$RAW_DIRS $1"
}
cleanup_raw_dirs() {
  for d in $RAW_DIRS; do
    case "$d" in
      "$REPORT_DIR"/.raw-*) rm -rf -- "$d" || true ;;
    esac
  done
  RAW_DIRS=""
}
cleanup_stale_raw_dirs() {
  if [ -d "$REPORT_DIR" ]; then
    for d in "$REPORT_DIR"/.raw-*; do
      [ -d "$d" ] || continue
      rm -rf -- "$d" || true
    done
  fi
}
trap cleanup_raw_dirs EXIT
trap 'cleanup_raw_dirs; exit 130' INT
trap 'cleanup_raw_dirs; exit 143' TERM

validate_version() {
  "$PYTHON3_BIN" "$ROOT/scripts/release.py" validate-tag "$VERSION"
}

image_id_for() {
  docker image inspect --format '{{.Id}}' "$1" 2>/dev/null || true
}

find_trivy() {
  if [ -n "${TRIVY_BIN:-}" ] && [ -x "${TRIVY_BIN:-}" ]; then
    return 0
  fi
  TRIVY_BIN="$(command -v trivy 2>/dev/null || true)"
  if [ -z "$TRIVY_BIN" ] && [ -x "$ROOT/.tools/security/bin/trivy" ]; then
    TRIVY_BIN="$ROOT/.tools/security/bin/trivy"
  fi
  return 0
}

login_registry() {
  token="${GHCR_TOKEN:-${GITHUB_TOKEN:-}}"
  user="${GHCR_USERNAME:-${GITHUB_ACTOR:-}}"
  if [ -z "$token" ] || [ -z "$user" ]; then
    echo "release: ERROR: GHCR_TOKEN/GITHUB_TOKEN and GHCR_USERNAME/GITHUB_ACTOR are required for registry login" >&2
    exit 1
  fi
  if ! printf '%s' "$token" | docker login "$REGISTRY_HOST" -u "$user" --password-stdin >/dev/null 2>&1; then
    echo "release: ERROR: registry login failed for $REGISTRY_HOST" >&2
    exit 1
  fi
  echo "release: logged in to $REGISTRY_HOST as $user"
}

build_images() {
  mkdir -p "$REPORT_DIR"
  build_evidence="$REPORT_DIR/build-evidence.env"
  rm -f "$REPORT_DIR/scan-evidence.env" "$REPORT_DIR/digests.env" "$REPORT_DIR/digests.env.tmp"
  buildx_ok=0
  if docker buildx version >/dev/null 2>&1; then
    buildx_ok=1
  fi
  if [ "$RELEASE_MODE" = "release" ] && [ "$buildx_ok" -ne 1 ]; then
    echo "release: ERROR: docker buildx is required in release mode (fail closed)" >&2
    exit 1
  fi
  : > "$build_evidence"
  cleanup_stale_raw_dirs
  iid_dir=$(mktemp -d "$REPORT_DIR/.raw-XXXXXX")
  register_raw_dir "$iid_dir"
  build_one() {
    name="$1"; image="$2"; context="$3"; upper="$4"
    iid_file="$iid_dir/${name}.iid"
    if [ "$buildx_ok" -eq 1 ]; then
      docker buildx build --platform "$PLATFORM" \
        --build-arg APP_VERSION="$VERSION" \
        --build-arg APP_REVISION="${GITHUB_SHA:-unknown}" \
        --iidfile "$iid_file" --load -t "$image" "$context"
    else
      docker build --platform "$PLATFORM" \
        --build-arg APP_VERSION="$VERSION" \
        --build-arg APP_REVISION="${GITHUB_SHA:-unknown}" \
        -t "$image" "$context"
    fi
    image_id=$(image_id_for "$image")
    if [ -z "$image_id" ]; then
      echo "release: ERROR: could not inspect built image $image" >&2
      return 1
    fi
    if [ -s "$iid_file" ]; then
      expected_id=$(tr -d '\r\n' < "$iid_file")
      if [ "$expected_id" != "$image_id" ]; then
        echo "release: ERROR: buildx image ID mismatch for $image (expected $expected_id, got $image_id)" >&2
        return 1
      fi
    fi
    printf '%s_IMAGE_ID=%s\n' "$upper" "$image_id" >> "$build_evidence"
    echo "release: built $image ($image_id)"
  }
  build_one backend "$BACKEND_IMAGE" ./backend BACKEND
  build_one frontend "$FRONTEND_IMAGE" ./frontend FRONTEND
}

render_artifacts() {
  "$PYTHON3_BIN" - "$VERSION" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, str(Path("scripts").resolve()))
from release import render_compose
path = render_compose(sys.argv[1])
print(f"release: rendered {path}")
PY
}

scan_images() {
  if [ ! -f "$REPORT_DIR/build-evidence.env" ] || [ ! -s "$REPORT_DIR/build-evidence.env" ]; then
    echo "release: ERROR: $REPORT_DIR/build-evidence.env missing or empty; run release-build first" >&2
    exit 1
  fi
  # shellcheck disable=SC1090
  . "$REPORT_DIR/build-evidence.env"
  find_trivy
  if [ -z "$TRIVY_BIN" ]; then
    echo "release: ERROR: trivy is required to scan images before push" >&2
    exit 1
  fi
  mkdir -p "$REPORT_DIR"
  rm -f "$REPORT_DIR/scan-evidence.env"
  cleanup_stale_raw_dirs
  raw_dir=$(mktemp -d "$REPORT_DIR/.raw-XXXXXX")
  register_raw_dir "$raw_dir"
  meta="$raw_dir/meta.tsv"
  : > "$meta"
  trivy_version="$("$TRIVY_BIN" --version 2>/dev/null | head -n 1 | tr -d '\r' || true)"
  scan_one() {
    name="$1"; image="$2"; expected_id="$3"
    raw="$raw_dir/trivy-${name}.json"
    log="$raw_dir/trivy-${name}.log"
    current_id=$(image_id_for "$image")
    if [ -z "$current_id" ]; then
      echo "release: ERROR: image $image is not built locally (build before scan)" >&2
      return 1
    fi
    if [ -z "$expected_id" ] || [ "$current_id" != "$expected_id" ]; then
      echo "release: ERROR: local image $image ($current_id) does not match build evidence (${expected_id:-missing}); rebuild before scan" >&2
      return 1
    fi
    "$TRIVY_BIN" image --quiet --format json --output "$raw" --scanners vuln \
      --exit-code 0 --timeout 10m --image-src docker "$current_id" >"$log" 2>&1
    if [ ! -s "$raw" ]; then
      echo "release: ERROR: trivy produced no report for $image" >&2
      return 1
    fi
    printf 'trivy-image-%s\tran\t%s\t%s\t\n' "$name" "$trivy_version" "$raw" >> "$meta"
  }
  scan_one backend "$BACKEND_IMAGE" "${BACKEND_IMAGE_ID:-}"
  scan_one frontend "$FRONTEND_IMAGE" "${FRONTEND_IMAGE_ID:-}"
  "$PYTHON3_BIN" "$ROOT/scripts/security_report.py" \
    --report-dir "$REPORT_DIR" \
    --allowlist "$ROOT/docs/security-allowlist.md" \
    --meta "$meta" \
    --ci
  # Record digest-bound scan evidence only after the allowlist gate passed.
  scan_evidence="$REPORT_DIR/scan-evidence.env"
  : > "$scan_evidence"
  record_scan_evidence() {
    name="$1"; image="$2"; upper="$3"; expected_id="$4"
    current_id=$(image_id_for "$image")
    if [ -z "$current_id" ] || [ -z "$expected_id" ] || [ "$current_id" != "$expected_id" ]; then
      echo "release: ERROR: image $image changed during scan (expected ${expected_id:-missing}, got ${current_id:-missing}); refusing to record scan evidence" >&2
      return 1
    fi
    printf '%s_SCANNED_IMAGE_ID=%s\n' "$upper" "$current_id" >> "$scan_evidence"
  }
  record_scan_evidence backend "$BACKEND_IMAGE" BACKEND "${BACKEND_IMAGE_ID:-}"
  record_scan_evidence frontend "$FRONTEND_IMAGE" FRONTEND "${FRONTEND_IMAGE_ID:-}"
}

attach_attestations() {
  name="$1"; image="$2"; digest="$3"; image_id="$4"; work_dir="$5"
  cosign_bin="$(command -v cosign 2>/dev/null || true)"
  if [ -z "$cosign_bin" ] && [ -x "$ROOT/.tools/security/bin/cosign" ]; then
    cosign_bin="$ROOT/.tools/security/bin/cosign"
  fi
  if [ -z "$cosign_bin" ] || [ -z "$TRIVY_BIN" ]; then
    if [ "$RELEASE_MODE" = "release" ]; then
      echo "release: ERROR: cosign and trivy are required to attach provenance+SBOM attestations in release mode" >&2
      exit 1
    fi
    echo "release: WARNING: cosign/trivy unavailable; skipping provenance+SBOM attestations for $image (local mode only)"
    return 0
  fi
  sbom="$REPORT_DIR/sbom-${name}.cdx.json"
  if ! "$TRIVY_BIN" image --quiet --format cyclonedx --output "$sbom" \
    --image-src docker "$image_id" >/dev/null 2>&1 || [ ! -s "$sbom" ]; then
    if [ "$RELEASE_MODE" = "release" ]; then
      echo "release: ERROR: SBOM generation failed for $image" >&2
      return 1
    fi
    echo "release: WARNING: SBOM generation failed for $image (local mode only)"
    return 0
  fi
  predicate="$work_dir/provenance-${name}.json"
  cat > "$predicate" <<EOF
{
  "buildDefinition": {
    "buildType": "https://renovation-manager.local/release/single-build-digest-bound",
    "externalParameters": {
      "image": "${image}@${digest}",
      "version": "${VERSION}",
      "revision": "${GITHUB_SHA:-unknown}"
    },
    "internalParameters": {
      "image_id": "${image_id}",
      "platform": "${PLATFORM}"
    }
  },
  "runDetails": {
    "builder": {
      "id": "https://github.com/${GITHUB_REPOSITORY:-local}/.github/workflows/release.yml"
    },
    "metadata": {
      "invocationId": "${GITHUB_RUN_ID:-local}"
    }
  }
}
EOF
  if ! "$cosign_bin" attest --yes --type cyclonedx --predicate "$sbom" "${image}@${digest}" >/dev/null; then
    if [ "$RELEASE_MODE" = "release" ]; then
      echo "release: ERROR: could not attach SBOM attestation for $image@$digest" >&2
      return 1
    fi
    echo "release: WARNING: could not attach SBOM attestation for $image (local mode only)"
  fi
  if ! "$cosign_bin" attest --yes --type slsaprovenance --predicate "$predicate" "${image}@${digest}" >/dev/null; then
    if [ "$RELEASE_MODE" = "release" ]; then
      echo "release: ERROR: could not attach provenance attestation for $image@$digest" >&2
      return 1
    fi
    echo "release: WARNING: could not attach provenance attestation for $image (local mode only)"
  fi
}

push_images() {
  if [ ! -f "$REPORT_DIR/scan-evidence.env" ] || [ ! -s "$REPORT_DIR/scan-evidence.env" ]; then
    echo "release: ERROR: $REPORT_DIR/scan-evidence.env missing or empty; run release-scan and ensure it passed before pushing" >&2
    exit 1
  fi
  # shellcheck disable=SC1090
  . "$REPORT_DIR/scan-evidence.env"
  if [ -z "${BACKEND_SCANNED_IMAGE_ID:-}" ] || [ -z "${FRONTEND_SCANNED_IMAGE_ID:-}" ]; then
    echo "release: ERROR: scan evidence incomplete in $REPORT_DIR/scan-evidence.env" >&2
    exit 1
  fi
  find_trivy
  mkdir -p "$REPORT_DIR"
  cleanup_stale_raw_dirs
  push_dir=$(mktemp -d "$REPORT_DIR/.raw-XXXXXX")
  register_raw_dir "$push_dir"
  digests_tmp="$REPORT_DIR/digests.env.tmp"
  : > "$digests_tmp"
  push_one() {
    name="$1"; image="$2"; upper="$3"; expected_id="$4"
    current_id=$(image_id_for "$image")
    if [ -z "$current_id" ]; then
      echo "release: ERROR: image $image is not built locally; build and scan before push" >&2
      return 1
    fi
    if [ -z "$expected_id" ] || [ "$current_id" != "$expected_id" ]; then
      echo "release: ERROR: local image $image ($current_id) does not match scanned evidence (${expected_id:-missing}); refusing to push" >&2
      return 1
    fi
    log="$push_dir/push-${name}.log"
    if ! docker push "$image" >"$log" 2>&1; then
      echo "release: ERROR: docker push failed for $image" >&2
      tail -n 10 "$log" >&2 || true
      return 1
    fi
    digest=$(sed -n 's/.*digest: \(sha256:[0-9a-f]*\).*/\1/p' "$log" | tail -n 1)
    if [ -z "$digest" ]; then
      digest=$(docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$image" | sed -n 's/.*@\(sha256:[0-9a-f]*\)/\1/p' | head -n 1)
    fi
    if [ -z "$digest" ]; then
      echo "release: ERROR: could not resolve pushed digest for $image" >&2
      return 1
    fi
    if ! docker image inspect --format '{{range .RepoDigests}}{{println .}}{{end}}' "$image" | grep -q "@${digest}$"; then
      echo "release: ERROR: pushed digest $digest is not recorded for local image $image" >&2
      return 1
    fi
    printf '%s_IMAGE=%s\n%s_DIGEST=%s\n%s_IMAGE_ID=%s\n' \
      "$upper" "$image" "$upper" "$digest" "$upper" "$current_id" >> "$digests_tmp"
    echo "release: pushed $image@$digest (image ID $current_id)"
    attach_attestations "$name" "$image" "$digest" "$current_id" "$push_dir"
  }
  push_one backend "$BACKEND_IMAGE" BACKEND "${BACKEND_SCANNED_IMAGE_ID:-}"
  push_one frontend "$FRONTEND_IMAGE" FRONTEND "${FRONTEND_SCANNED_IMAGE_ID:-}"
  mv "$digests_tmp" "$REPORT_DIR/digests.env"
}

need_digests() {
  if [ ! -f "$REPORT_DIR/digests.env" ]; then
    echo "release: ERROR: $REPORT_DIR/digests.env missing; run release-push first" >&2
    exit 1
  fi
  # shellcheck disable=SC1090
  . "$REPORT_DIR/digests.env"
  if [ -z "${BACKEND_IMAGE:-}" ] || [ -z "${BACKEND_DIGEST:-}" ] \
    || [ -z "${FRONTEND_IMAGE:-}" ] || [ -z "${FRONTEND_DIGEST:-}" ]; then
    echo "release: ERROR: $REPORT_DIR/digests.env is incomplete; run release-push again" >&2
    exit 1
  fi
}

check_pushed_images_match_scan() {
  if [ ! -f "$REPORT_DIR/scan-evidence.env" ] || [ ! -s "$REPORT_DIR/scan-evidence.env" ]; then
    echo "release: ERROR: $REPORT_DIR/scan-evidence.env missing or empty; scan evidence is required" >&2
    exit 1
  fi
  # shellcheck disable=SC1090
  . "$REPORT_DIR/scan-evidence.env"
  if [ -z "${BACKEND_SCANNED_IMAGE_ID:-}" ] || [ -z "${FRONTEND_SCANNED_IMAGE_ID:-}" ]; then
    echo "release: ERROR: scan evidence incomplete in $REPORT_DIR/scan-evidence.env" >&2
    exit 1
  fi
  if [ "${BACKEND_IMAGE_ID:-}" != "$BACKEND_SCANNED_IMAGE_ID" ] \
    || [ "${FRONTEND_IMAGE_ID:-}" != "$FRONTEND_SCANNED_IMAGE_ID" ]; then
    echo "release: ERROR: pushed image IDs do not match scanned image IDs; refusing to continue" >&2
    exit 1
  fi
}

sign_images() {
  need_digests
  check_pushed_images_match_scan
  cosign_bin="$(command -v cosign 2>/dev/null || true)"
  if [ -z "$cosign_bin" ] && [ -x "$ROOT/.tools/security/bin/cosign" ]; then
    cosign_bin="$ROOT/.tools/security/bin/cosign"
  fi
  if [ -z "$cosign_bin" ]; then
    echo "release: ERROR: cosign is required to sign release images" >&2
    exit 1
  fi
  "$cosign_bin" sign --yes "${BACKEND_IMAGE}@${BACKEND_DIGEST}"
  "$cosign_bin" sign --yes "${FRONTEND_IMAGE}@${FRONTEND_DIGEST}"
}

verify_images() {
  if [ ! -f "$REPORT_DIR/digests.env" ]; then
    if [ "$RELEASE_MODE" = "release" ]; then
      echo "release: ERROR: $REPORT_DIR/digests.env missing; signatures cannot be verified in release mode" >&2
      exit 1
    fi
    echo "release: signature verification skipped (no release artifacts/digests; local mode)"
    return 0
  fi
  need_digests
  check_pushed_images_match_scan
  identity="${RELEASE_COSIGN_CERTIFICATE_IDENTITY:-}"
  if [ -z "$identity" ] && [ -n "${GITHUB_REPOSITORY:-}" ] && [ -n "${GITHUB_REF:-}" ]; then
    identity="https://github.com/${GITHUB_REPOSITORY}/.github/workflows/release.yml@${GITHUB_REF}"
  fi
  issuer="${RELEASE_COSIGN_OIDC_ISSUER:-https://token.actions.githubusercontent.com}"
  for ref in "${BACKEND_IMAGE}@${BACKEND_DIGEST}" "${FRONTEND_IMAGE}@${FRONTEND_DIGEST}"; do
    set +e
    status="$("$PYTHON3_BIN" "$ROOT/scripts/release.py" verify-signature --mode "$RELEASE_MODE" --identity "$identity" --issuer "$issuer" "$ref")"
    rc=$?
    set -e
    echo "release: verify $ref -> $status"
    if [ "$rc" -ne 0 ]; then
      echo "release: ERROR: signature verification failed for $ref" >&2
      exit 1
    fi
    verdict="$("$PYTHON3_BIN" -c '
import json, sys
mode, raw = sys.argv[1], sys.argv[2]
try:
    data = json.loads(raw)
except ValueError:
    data = None
state = data.get("status") if isinstance(data, dict) else None
if mode == "local" and state == "skipped":
    print("skipped")
elif state != "verified":
    print("unverified")
elif data.get("by_digest") is not True:
    print("not_digest")
else:
    print("verified")
' "$RELEASE_MODE" "$status")" || verdict="invalid"
    if [ "$verdict" = "skipped" ]; then
      echo "release: signature verification skipped for $ref"
      continue
    fi
    if [ "$verdict" = "not_digest" ]; then
      echo "release: ERROR: signature for $ref is not digest-bound" >&2
      exit 1
    fi
    if [ "$verdict" != "verified" ]; then
      echo "release: ERROR: signature not verified for $ref ($status)" >&2
      exit 1
    fi
  done
  return 0
}

upload_assets() {
  render_artifacts
  if [ "$RELEASE_MODE" = "release" ]; then
    need_digests
    check_pushed_images_match_scan
  fi
  gh_bin="$(command -v gh 2>/dev/null || true)"
  if [ -z "$gh_bin" ]; then
    echo "release: ERROR: gh CLI is required to upload release assets" >&2
    exit 1
  fi
  "$gh_bin" release create "$VERSION" \
    --title "Renovation Manager $VERSION" \
    --notes "Release $VERSION (images signed by digest; compose.yaml + .env.example + README.md attached)." \
    "$ARTIFACT_DIR/compose.yaml" "$ARTIFACT_DIR/.env.example" "$ARTIFACT_DIR/README.md"
}

CMD="${1:-}"
case "$CMD" in
  validate|login|build|scan|push|sign|verify|render-compose|upload|dry-run) ;;
  *)
    echo "usage: scripts/release.sh {validate|login|build|scan|push|sign|verify|render-compose|upload|dry-run}" >&2
    exit 2
    ;;
esac
# Every command validates the release tag before touching images/registry/artifacts.
validate_version
case "$CMD" in
  validate)
    if docker buildx version >/dev/null 2>&1; then
      docker buildx create --name rm-release --use >/dev/null 2>&1 || true
      docker buildx inspect --bootstrap >/dev/null
    elif [ "$RELEASE_MODE" = "release" ]; then
      echo "release: ERROR: docker buildx is required in release mode (fail closed)" >&2
      exit 1
    else
      echo "release: local docker buildx unavailable; local mode continues without attestations"
    fi
    ;;
  login) login_registry ;;
  build) build_images ;;
  scan) scan_images ;;
  push) push_images ;;
  sign) sign_images ;;
  verify) verify_images ;;
  render-compose) render_artifacts ;;
  upload) upload_assets ;;
  dry-run)
    build_images
    render_artifacts
    echo "release: dry-run complete for $VERSION (no push, sign or upload performed)"
    ;;
esac
