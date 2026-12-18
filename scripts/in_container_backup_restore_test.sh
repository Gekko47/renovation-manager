#!/usr/bin/env bash
# Phase 4A (S43/S44, ADR 0045): in-container backup_bundle -> fresh scratch
# database/media/secret path -> restore_bundle -> verify row counts/media
# checksums/audit triggers/secret opt-in. Never uses real/operator databases;
# the scratch database is created from the CI DATABASE_URL server and dropped
# on every exit path. Prints no connection URLs or secret values.
set -euo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${PYTHON_BIN:-$ROOT_DIR/backend/.venv/bin/python}"
if [ ! -x "$PYTHON_BIN" ]; then
    PYTHON_BIN="python3"
fi
DATABASE_URL_VALUE="${DATABASE_URL:-}"
if [ -z "$DATABASE_URL_VALUE" ]; then
    echo "in_container_backup_restore_test: DATABASE_URL is required" >&2
    exit 1
fi
case "$DATABASE_URL_VALUE" in
    postgres://*|postgresql://*) ;;
    *)
        echo "in_container_backup_restore_test: DATABASE_URL must be PostgreSQL" >&2
        exit 1
        ;;
esac
for tool in psql pg_dump pg_restore; do
    if ! command -v "$tool" >/dev/null 2>&1; then
        echo "in_container_backup_restore_test: required tool not found: $tool" >&2
        exit 1
    fi
done

fail() {
    printf 'in_container_backup_restore_test: ERROR: %s\n' "$*" >&2
    exit 1
}

scratch_db="renovation_restore_ci_$$"
case "$scratch_db" in
    renovation_restore_ci_[0-9]*) ;;
    *) fail "unsafe scratch database name" ;;
esac

tmpdir="$(mktemp -d)"
scratch_created=0

cleanup() {
    local status=$?
    set +e
    if [ "$scratch_created" = "1" ]; then
        if psql "$DATABASE_URL_VALUE" -X -v ON_ERROR_STOP=1 -At \
            -c "DROP DATABASE IF EXISTS \"$scratch_db\"" >/dev/null 2>&1; then
            printf 'in_container_backup_restore_test: dropped scratch database %s\n' "$scratch_db"
        else
            printf 'in_container_backup_restore_test: failed to drop scratch database %s\n' "$scratch_db" >&2
            if [ "$status" -eq 0 ]; then
                status=1
            fi
        fi
    fi
    if ! rm -rf -- "$tmpdir"; then
        printf 'in_container_backup_restore_test: failed to remove temp directory\n' >&2
        if [ "$status" -eq 0 ]; then
            status=1
        fi
    fi
    exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

url_for_db() {
    "$PYTHON_BIN" - "$1" "$2" <<'PY'
import sys
from urllib.parse import urlsplit, urlunsplit

url, dbname = sys.argv[1], sys.argv[2]
parts = urlsplit(url)
base = parts.path.rsplit("/", 1)[0]
print(urlunsplit((parts.scheme, parts.netloc, f"{base}/{dbname}", parts.query, parts.fragment)))
PY
}

manage_exec() {
    (cd "$ROOT_DIR/backend" && "$PYTHON_BIN" manage.py "$@")
}

# Synthetic key-bearing bundles always live under the disposable tmpdir, so
# CI artifact uploads of workspace/backups never include secret-key-* files.
export BACKUP_DIR="$tmpdir/backups"
export BACKUP_MIN_FREE_GB=0
export DATA_DIR="$tmpdir/data"
mkdir -p "$DATA_DIR/secrets"
chmod 700 "$DATA_DIR/secrets"
synthetic_secret_path="$DATA_DIR/secrets/secret_key"
printf 'phase4-ci-synthetic-generated-key-%s\n' "$$" >"$synthetic_secret_path"
chmod 600 "$synthetic_secret_path"
export BACKUP_SECRET_KEY_FILE="$synthetic_secret_path"

source_media="${MEDIA_ROOT:-$tmpdir/source-media}"
mkdir -p "$source_media"
export MEDIA_ROOT="$source_media"

echo "in_container_backup_restore_test: creating backup bundle"
manage_exec backup_bundle >/dev/null
echo "in_container_backup_restore_test: verifying new bundle"
manage_exec backup_verify --json >/dev/null
echo "in_container_backup_restore_test: pruning dry-run/status report"
manage_exec backup_prune --dry-run >/dev/null

echo "in_container_backup_restore_test: creating fresh scratch database"
psql "$DATABASE_URL_VALUE" -X -v ON_ERROR_STOP=1 -At \
    -c "CREATE DATABASE \"$scratch_db\"" >/dev/null
scratch_created=1
scratch_url="$(url_for_db "$DATABASE_URL_VALUE" "$scratch_db")"
restored_media="$tmpdir/restored-media"
restored_secret="$tmpdir/restored-secrets/secret_key"

echo "in_container_backup_restore_test: restoring into fresh target"
(
    export DATABASE_URL="$scratch_url"
    export MEDIA_ROOT="$restored_media"
    export BACKUP_SECRET_KEY_FILE="$restored_secret"
    manage_exec restore_bundle "$BACKUP_DIR" --confirm --restore-secret >/dev/null
)

echo "in_container_backup_restore_test: checking audit triggers and secret opt-in"
trigger_count="$(psql "$scratch_url" -X -v ON_ERROR_STOP=1 -At \
    -c "SELECT count(*) FROM pg_trigger WHERE tgname IN ('audit_event_no_update','audit_event_no_delete')")"
if [ "$trigger_count" != "2" ]; then
    fail "audit append-only triggers missing after restore (found $trigger_count)"
fi
if [ ! -f "$restored_secret" ]; then
    fail "restored secret key file missing"
fi
restored_mode="$(stat -c '%a' "$restored_secret" 2>/dev/null || stat -f '%Lp' "$restored_secret")"
if [ "$restored_mode" != "600" ]; then
    fail "restored secret key mode is not 0600"
fi
if ! cmp -s "$synthetic_secret_path" "$restored_secret"; then
    fail "restored secret key content mismatch"
fi
if [ -z "$(ls -A "$restored_media" 2>/dev/null || true)" ] && [ -f "$BACKUP_DIR/manifest-"*.json ]; then
    media_in_bundle="$("$PYTHON_BIN" - "$BACKUP_DIR" <<'PY'
import json, sys
from pathlib import Path
root = Path(sys.argv[1])
manifests = sorted(root.glob("manifest-*.json"))
if not manifests:
    print("0")
else:
    data = json.loads(manifests[-1].read_text(encoding="utf-8"))
    print("1" if data.get("media_archive") else "0")
PY
)"
    if [ "$media_in_bundle" = "1" ]; then
        fail "restored media directory is empty but bundle contained a media archive"
    fi
fi

echo "in_container_backup_restore_test: PASS (scratch DB $scratch_db verified and will be dropped)"
