#!/usr/bin/env bash
# End-to-end restore verification using a disposable scratch database (S24, ADR 0030).
#
# Creates a uniquely named scratch database (never an existing database),
# restores a backup bundle (latest or explicit) into it, verifies row counts and
# media checksums with verify_restore, then always tries to drop ONLY that
# scratch database and its temporary media directory in an EXIT trap.
# Teardown failures override a successful run; script failures are never masked.
#
# Usage:
#   scripts/restore_test.sh [--scratch-db NAME] [--bundle DIR] [--timestamp TS]
#                           [--dump FILE --summary FILE] [--media-manifest FILE]
#                           [--media-archive FILE] [--bundle-manifest FILE]
#                           [--seed-if-missing] [--help]
#
# Safety:
#   - The scratch database name must be scratch-looking:
#       renovation_restore_test_*  or  *_restore_test  (or *_restore_test_*)
#     Names such as production, prod, main, live, postgres, template0/1 are refused.
#   - A pre-existing scratch database is refused and never dropped.
#   - The configured source database is never dropped or targeted.
#   - SCRATCH_MEDIA_DIR is a mktemp directory removed only when it still matches
#     the expected renovation-restore-test-media-* prefix.
#
# Environment:
#   SCRATCH_DB       optional scratch database name (default generated)
#   BACKUP_DIR       bundle directory when neither --bundle nor --dump is given
#                    (default: ./backups)
#   DATABASE_URL or PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE  source connection
#   DB_MODE=local|compose (default local), COMPOSE_CMD, COMPOSE_DB_SERVICE,
#   COMPOSE_BACKEND_SERVICE (default app; legacy backend accepted)
#   PSQL_CMD, PG_RESTORE_CMD, MANAGE_CMD (host override; precedence), PYTHON_BIN
#                    (default backend/.venv/bin/python when present, else python3)
#   RESTORE_TEST_SEED_IF_MISSING=1  alternative to --seed-if-missing
#   APP_ENV, DJANGO_SETTINGS_MODULE, ...  required by manage.py in local mode;
#                    compose mode uses the backend service environment and
#                    temporarily bind-mounts summary/media paths
#   MEDIA_DIR/MEDIA_ROOT  used by backup.sh when --seed-if-missing creates a backup
#
# --seed-if-missing: when no backup dump exists, runs manage.py seed_demo (which
# itself refuses outside development/test) and then backup.sh, leaving the
# non-destructive backup files in place. Without it, a missing backup is an error.
# No secrets or connection URLs are printed.

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/_backup_common.sh
. "$SCRIPT_DIR/_backup_common.sh"

SCRATCH_DB="${SCRATCH_DB:-}"
BUNDLE_DIR=""
TIMESTAMP=""
DUMP=""
SUMMARY=""
MEDIA_MANIFEST=""
MEDIA_ARCHIVE=""
BUNDLE_MANIFEST=""
SEED_IF_MISSING=0
if [ "${RESTORE_TEST_SEED_IF_MISSING:-}" = "1" ]; then
  SEED_IF_MISSING=1
fi
POSITIONAL=()

CREATED_DB=0
SCRATCH_MEDIA_DIR=""
SOURCE_DB=""

usage() {
  cat <<'EOF'
Usage: scripts/restore_test.sh [OPTIONS]

Restore the latest (or specified) backup bundle into a fresh scratch database,
verify it with verify_restore, then drop only that scratch database.

Options:
  --scratch-db NAME         Scratch DB name (prefix renovation_restore_test_ or
                            suffix _restore_test; unsafe names are refused)
  --bundle DIR              Backup bundle directory (default: BACKUP_DIR or ./backups)
  --timestamp TS            Bundle timestamp (default: latest in bundle)
  --dump FILE               Explicit dump file (requires --summary)
  --summary FILE            Explicit row-count summary
  --bundle-manifest FILE    Bundle manifest (alias: --manifest)
  --media-manifest FILE     Media manifest for verify_restore
  --media-archive FILE      Media tar archive to restore into a temp media dir
  --seed-if-missing         If no dump exists, run seed_demo (dev/test only) and
                            backup.sh, then use the new bundle
  -h, --help                Show this help and exit

Environment:
  SCRATCH_DB, BACKUP_DIR, DATABASE_URL or PG* variables, DB_MODE=local|compose,
  COMPOSE_CMD, COMPOSE_DB_SERVICE, COMPOSE_BACKEND_SERVICE (default app; legacy backend accepted),
  PSQL_CMD, PG_RESTORE_CMD, MANAGE_CMD (host override), PYTHON_BIN (default
  backend/.venv/bin/python when present, else python3). Local mode needs
  DJANGO_SETTINGS_MODULE/APP_ENV and manage.py settings; compose mode uses the
  backend service environment. Host Python 3 (stdlib) is still required for
  manifest/checksum helpers.

Safety:
  - Refuses unsafe scratch names and pre-existing databases; never drops a source
    or operator database.
  - EXIT trap drops only the scratch database created by this run and removes
    only the temporary scratch media directory.
  - No secrets or connection URLs are printed.
EOF
}

cleanup() {
  local status=$?
  set +e
  if [ "$CREATED_DB" = "1" ]; then
    if is_valid_scratch_db_name "$SCRATCH_DB" && [ "$SCRATCH_DB" != "${SOURCE_DB:-}" ]; then
      if (drop_database "$SCRATCH_DB"); then
        printf 'restore_test: dropped scratch database %s\n' "$SCRATCH_DB"
      else
        printf 'restore_test: failed to drop scratch database %s\n' "$SCRATCH_DB" >&2
        if [ "$status" -eq 0 ]; then
          status=1
        fi
      fi
    else
      printf 'restore_test: refusing unsafe scratch database cleanup\n' >&2
      if [ "$status" -eq 0 ]; then
        status=1
      fi
    fi
  fi
  if [ -n "$SCRATCH_MEDIA_DIR" ] && [ -d "$SCRATCH_MEDIA_DIR" ]; then
    case "$SCRATCH_MEDIA_DIR" in
      */renovation-restore-test-media-*)
        if rm -rf -- "$SCRATCH_MEDIA_DIR"; then
          printf 'restore_test: removed scratch media directory\n'
        else
          printf 'restore_test: failed to remove scratch media directory\n' >&2
          if [ "$status" -eq 0 ]; then
            status=1
          fi
        fi
        ;;
      *)
        printf 'restore_test: refusing to remove unexpected media directory\n' >&2
        if [ "$status" -eq 0 ]; then
          status=1
        fi
        ;;
    esac
  fi
  exit "$status"
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --scratch-db)
      [ "$#" -ge 2 ] || fail "$1 requires a value"
      SCRATCH_DB="$2"
      shift 2
      ;;
    --bundle | --backup-dir)
      [ "$#" -ge 2 ] || fail "$1 requires a value"
      BUNDLE_DIR="$2"
      shift 2
      ;;
    --timestamp)
      [ "$#" -ge 2 ] || fail "$1 requires a value"
      TIMESTAMP="$2"
      shift 2
      ;;
    --dump)
      [ "$#" -ge 2 ] || fail "$1 requires a value"
      DUMP="$2"
      shift 2
      ;;
    --summary | --row-counts)
      [ "$#" -ge 2 ] || fail "$1 requires a value"
      SUMMARY="$2"
      shift 2
      ;;
    --media-manifest)
      [ "$#" -ge 2 ] || fail "$1 requires a value"
      MEDIA_MANIFEST="$2"
      shift 2
      ;;
    --media-archive)
      [ "$#" -ge 2 ] || fail "$1 requires a value"
      MEDIA_ARCHIVE="$2"
      shift 2
      ;;
    --bundle-manifest | --manifest)
      [ "$#" -ge 2 ] || fail "$1 requires a value"
      BUNDLE_MANIFEST="$2"
      shift 2
      ;;
    --seed-if-missing)
      SEED_IF_MISSING=1
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    --)
      shift
      while [ "$#" -gt 0 ]; do
        POSITIONAL+=("$1")
        shift
      done
      ;;
    -*)
      fail "unknown option: $1 (use --help)"
      ;;
    *)
      POSITIONAL+=("$1")
      shift
      ;;
  esac
done

if [ "${#POSITIONAL[@]}" -gt 0 ]; then
  for value in "${POSITIONAL[@]}"; do
    if [ -z "$DUMP" ]; then
      DUMP="$value"
    elif [ -z "$SUMMARY" ]; then
      SUMMARY="$value"
    else
      fail "unexpected extra positional argument: $value (use --help)"
    fi
  done
fi

if [ -z "$SCRATCH_DB" ]; then
  require_command date
  SCRATCH_DB="renovation_restore_test_$(date -u +%Y%m%dT%H%M%SZ)_$$"
fi
if ! is_valid_scratch_db_name "$SCRATCH_DB"; then
  fail "refusing unsafe scratch database name '$SCRATCH_DB' (use renovation_restore_test_* or *_restore_test)"
fi

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

load_pg_connection
SOURCE_DB="${PGDATABASE:-}"

if [ -z "$DUMP" ] || [ -n "$BUNDLE_DIR" ]; then
  if [ -z "$BUNDLE_DIR" ]; then
    BUNDLE_DIR="${BACKUP_DIR:-./backups}"
  fi
  BUNDLE_DIR="$(abs_path "$BUNDLE_DIR")"
  if [ -z "$TIMESTAMP" ] && [ -d "$BUNDLE_DIR" ]; then
    TIMESTAMP="$(latest_backup_timestamp "$BUNDLE_DIR" || true)"
  fi
  if [ -z "$TIMESTAMP" ]; then
    if [ "$SEED_IF_MISSING" = "1" ] && [ -z "$DUMP" ]; then
      [ -n "$SOURCE_DB" ] || fail "set DATABASE_URL or PGDATABASE before --seed-if-missing"
      printf 'restore_test: no backup found; seeding demo data and creating a backup\n'
      SOURCE_URL="$(database_url_for_db "$SOURCE_DB")"
      (
        export DATABASE_URL="$SOURCE_URL"
        manage_exec seed_demo
      )
      bash "$SCRIPT_DIR/backup.sh" --backup-dir "$BUNDLE_DIR"
      TIMESTAMP="$(latest_backup_timestamp "$BUNDLE_DIR" || true)"
    fi
    [ -n "$DUMP" ] || [ -n "$TIMESTAMP" ] \
      || fail "no backup bundle found in $BUNDLE_DIR (run backup.sh or pass --dump/--summary)"
  fi
  if [ -n "$TIMESTAMP" ]; then
    is_valid_timestamp "$TIMESTAMP" || fail "invalid bundle timestamp: $TIMESTAMP"
    if [ -z "$BUNDLE_MANIFEST" ]; then
      BUNDLE_MANIFEST="$BUNDLE_DIR/manifest-$TIMESTAMP.json"
    fi
    if [ -z "$DUMP" ]; then
      DUMP="$BUNDLE_DIR/db-$TIMESTAMP.dump"
    fi
    if [ -z "$SUMMARY" ]; then
      SUMMARY="$BUNDLE_DIR/row-counts-$TIMESTAMP.json"
    fi
    if [ -z "$MEDIA_MANIFEST" ]; then
      MEDIA_MANIFEST="$BUNDLE_DIR/media-manifest-$TIMESTAMP.json"
    fi
    if [ -z "$MEDIA_ARCHIVE" ] && path_exists "$BUNDLE_DIR/media-$TIMESTAMP.tar"; then
      MEDIA_ARCHIVE="$BUNDLE_DIR/media-$TIMESTAMP.tar"
    fi
  fi
fi

if [ -n "$BUNDLE_MANIFEST" ] || [ -n "$BUNDLE_DIR" ]; then
  if [ -z "$BUNDLE_MANIFEST" ]; then
    BUNDLE_MANIFEST="$BUNDLE_DIR/manifest-$TIMESTAMP.json"
  fi
  [ -f "$BUNDLE_MANIFEST" ] || fail "bundle manifest not found: $BUNDLE_MANIFEST"
  verify_bundle_manifest "$BUNDLE_MANIFEST"
  MANIFEST_BASE="$(cd -- "$(dirname -- "$BUNDLE_MANIFEST")" && pwd)"
  MANIFEST_DUMP_REL="$(manifest_get "$BUNDLE_MANIFEST" database_dump)"
  [ -n "$MANIFEST_DUMP_REL" ] || fail "bundle manifest does not name a database_dump"
  MANIFEST_DUMP="$(abs_path "$MANIFEST_BASE/$MANIFEST_DUMP_REL")"
  if [ -n "$DUMP" ] && [ "$(abs_path "$DUMP")" != "$MANIFEST_DUMP" ]; then
    fail "--dump does not match the bundle manifest"
  fi
  DUMP="$MANIFEST_DUMP"

  MANIFEST_SUMMARY_REL="$(manifest_get "$BUNDLE_MANIFEST" row_counts)"
  [ -n "$MANIFEST_SUMMARY_REL" ] || fail "bundle manifest does not name row_counts"
  MANIFEST_SUMMARY="$(abs_path "$MANIFEST_BASE/$MANIFEST_SUMMARY_REL")"
  if [ -n "$SUMMARY" ] && [ "$(abs_path "$SUMMARY")" != "$MANIFEST_SUMMARY" ]; then
    fail "--summary does not match the bundle manifest"
  fi
  SUMMARY="$MANIFEST_SUMMARY"

  MANIFEST_MEDIA_MANIFEST_REL="$(manifest_get "$BUNDLE_MANIFEST" media_manifest)"
  [ -n "$MANIFEST_MEDIA_MANIFEST_REL" ] || fail "bundle manifest does not name media_manifest"
  MANIFEST_MEDIA_MANIFEST="$(abs_path "$MANIFEST_BASE/$MANIFEST_MEDIA_MANIFEST_REL")"
  if [ -n "$MEDIA_MANIFEST" ] && [ "$(abs_path "$MEDIA_MANIFEST")" != "$MANIFEST_MEDIA_MANIFEST" ]; then
    fail "--media-manifest does not match the bundle manifest"
  fi
  MEDIA_MANIFEST="$MANIFEST_MEDIA_MANIFEST"

  MANIFEST_MEDIA_ARCHIVE_REL="$(manifest_get "$BUNDLE_MANIFEST" media_archive || true)"
  if [ -n "$MANIFEST_MEDIA_ARCHIVE_REL" ]; then
    MANIFEST_MEDIA_ARCHIVE="$(abs_path "$MANIFEST_BASE/$MANIFEST_MEDIA_ARCHIVE_REL")"
    if [ -n "$MEDIA_ARCHIVE" ] && [ "$(abs_path "$MEDIA_ARCHIVE")" != "$MANIFEST_MEDIA_ARCHIVE" ]; then
      fail "--media-archive does not match the bundle manifest"
    fi
    MEDIA_ARCHIVE="$MANIFEST_MEDIA_ARCHIVE"
  elif [ -n "$MEDIA_ARCHIVE" ]; then
    fail "--media-archive is not listed in the bundle manifest"
  fi
fi

[ -n "$DUMP" ] || fail "restore dump path is required"
[ -n "$SUMMARY" ] || fail "restore_test requires a row-count summary (--summary or bundle)"
[ -f "$DUMP" ] || fail "dump file not found: $DUMP"
preflight_check_summary "$SUMMARY"

if [ -n "$MEDIA_MANIFEST" ]; then
  [ -f "$MEDIA_MANIFEST" ] || fail "media manifest not found: $MEDIA_MANIFEST"
  preflight_check_media_manifest "$MEDIA_MANIFEST"
fi
if [ -n "$MEDIA_ARCHIVE" ]; then
  [ -n "$MEDIA_MANIFEST" ] || fail "--media-archive requires --media-manifest"
  [ -f "$MEDIA_ARCHIVE" ] || fail "media archive not found: $MEDIA_ARCHIVE"
  validate_tar_archive "$MEDIA_ARCHIVE"
fi

if [ -n "$SOURCE_DB" ] && [ "$SOURCE_DB" = "$SCRATCH_DB" ]; then
  fail "refusing to use the configured source database as scratch database: $SCRATCH_DB"
fi
if database_exists "$SCRATCH_DB"; then
  fail "scratch database already exists; refusing to reuse or drop it: $SCRATCH_DB"
fi

if [ -n "$MEDIA_MANIFEST" ]; then
  require_command mktemp
  SCRATCH_MEDIA_DIR="$(mktemp -d "${TMPDIR:-/tmp}/renovation-restore-test-media-XXXXXX")"
fi

create_database "$SCRATCH_DB"
CREATED_DB=1
printf 'restore_test: created scratch database %s\n' "$SCRATCH_DB"

RESTORE_ARGS=(
  --target-db "$SCRATCH_DB"
  --dump "$DUMP"
  --summary "$SUMMARY"
)
if [ -n "$BUNDLE_MANIFEST" ]; then
  RESTORE_ARGS+=(--bundle-manifest "$BUNDLE_MANIFEST")
fi
if [ -n "$MEDIA_MANIFEST" ]; then
  RESTORE_ARGS+=(--media-manifest "$MEDIA_MANIFEST")
fi
if [ -n "$MEDIA_ARCHIVE" ]; then
  RESTORE_ARGS+=(--media-archive "$MEDIA_ARCHIVE")
fi
if [ -n "$SCRATCH_MEDIA_DIR" ]; then
  RESTORE_ARGS+=(--media-dir "$SCRATCH_MEDIA_DIR")
fi

printf 'restore_test: restoring backup into scratch database %s\n' "$SCRATCH_DB"
if ! bash "$SCRIPT_DIR/restore.sh" "${RESTORE_ARGS[@]}"; then
  fail "restore.sh failed for scratch database '$SCRATCH_DB'"
fi

VERIFY_ARGS=(verify_restore --summary "$SUMMARY")
if [ -n "$SCRATCH_MEDIA_DIR" ]; then
  VERIFY_ARGS+=(--manifest "$MEDIA_MANIFEST" --media-dir "$SCRATCH_MEDIA_DIR")
fi
TARGET_URL="$(database_url_for_db "$SCRATCH_DB")"
printf 'restore_test: verifying scratch database with verify_restore\n'
if ! (
  export DATABASE_URL="$TARGET_URL"
  if [ -n "$SCRATCH_MEDIA_DIR" ]; then
    export MEDIA_ROOT="$SCRATCH_MEDIA_DIR"
  fi
  manage_exec "${VERIFY_ARGS[@]}"
); then
  fail "verify_restore failed for scratch database '$SCRATCH_DB'"
fi

printf 'restore_test: PASS (scratch database and media verified)\n'
