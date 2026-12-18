#!/usr/bin/env bash
# Restore a verified backup bundle into an explicitly named target database.
# The target must already exist and be empty unless --force --confirm-force is
# supplied. This script never drops a database and never touches the source DB.
# (plan 14.1, ADR 0030)
#
# Usage:
#   scripts/restore.sh --target-db NAME --bundle DIR [--timestamp TS] [OPTIONS]
#   scripts/restore.sh --target-db NAME --dump FILE --summary FILE [OPTIONS]
#   scripts/restore.sh DUMP_FILE TARGET_DB [OPTIONS]
#
# Options:
#   --target-db NAME          Explicit target database (must exist and be empty)
#   --bundle DIR              Backup bundle directory produced by backup.sh
#   --timestamp TS            Bundle timestamp (default: latest db-*.dump in bundle)
#   --dump FILE               PostgreSQL custom-format dump
#   --summary FILE            Row-count summary for verify_restore (required)
#   --bundle-manifest FILE    Bundle manifest with sizes/sha256 (alias: --manifest)
#   --media-manifest FILE     Media manifest for verify_restore
#   --media-archive FILE      Media tar archive to restore (requires --media-dir)
#   --media-dir DIR           Target media directory (restore and/or verify)
#   --force                   Allow a non-empty target (requires confirmation)
#   --confirm-force           Explicit confirmation for --force
#   -h, --help                Show this help and exit
#
# Environment:
#   DATABASE_URL or PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE
#   DB_MODE=local|compose (default local), COMPOSE_CMD, COMPOSE_DB_SERVICE,
#   COMPOSE_BACKEND_SERVICE (default app; legacy backend accepted)
#   PSQL_CMD, PG_RESTORE_CMD, MANAGE_CMD (host override; precedence), PYTHON_BIN
#   (host default backend/.venv/bin/python when present, else python3)
#   RESTORE_CONFIRM_FORCE=YES  Environment alternative to --confirm-force
#   APP_ENV, DJANGO_SETTINGS_MODULE, ...  required by manage.py in local mode;
#   compose mode uses COMPOSE_BACKEND_SERVICE's environment. Host bind mounts
#   make summary/media paths available to the one-off backend container.
#
# Safety:
#   - A bundle directory requires its manifest-<TS>.json; sizes and sha256 are
#     verified before any database or media change.
#   - A non-empty target database or media directory is refused unless --force
#     and --confirm-force (or RESTORE_CONFIRM_FORCE=YES) are both supplied.
#   - Target equal to the configured source database is refused.
#   - Archive members with absolute paths, traversal, symlinks or special files
#     are refused before extraction.
#   - verify_restore runs after restore and any failure exits non-zero.
#   - No secrets or connection URLs are printed.

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/_backup_common.sh
. "$SCRIPT_DIR/_backup_common.sh"

TARGET_DB="${TARGET_DB:-}"
BUNDLE_DIR=""
TIMESTAMP=""
DUMP=""
SUMMARY=""
MEDIA_MANIFEST=""
MEDIA_ARCHIVE=""
BUNDLE_MANIFEST=""
MEDIA_DIR=""
FORCE=0
CONFIRM_FORCE=0
POSITIONAL=()

usage() {
  cat <<'EOF'
Usage: scripts/restore.sh --target-db NAME (--bundle DIR | --dump FILE --summary FILE) [OPTIONS]

Restore a verified backup into an explicitly named, empty target database.

Options:
  --target-db NAME          Explicit target database (must exist and be empty)
  --bundle DIR              Backup bundle directory produced by backup.sh
  --timestamp TS            Bundle timestamp (default: latest in bundle)
  --dump FILE               PostgreSQL custom-format dump
  --summary FILE            Row-count summary for verify_restore (required)
  --manifest FILE           Bundle manifest with sizes/sha256
                            (alias: --bundle-manifest)
  --media-manifest FILE     Media manifest for verify_restore
  --media-archive FILE      Media tar archive (requires --media-dir)
  --media-dir DIR           Target media directory (restored and verified)
  --force                   Allow restoring into a non-empty target
  --confirm-force           Required confirmation for --force
                            (or RESTORE_CONFIRM_FORCE=YES)
  -h, --help                Show this help and exit

Positional form: scripts/restore.sh DUMP_FILE TARGET_DB [OPTIONS]

Environment:
  DATABASE_URL or PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE
  DB_MODE=local|compose (default local), COMPOSE_CMD, COMPOSE_DB_SERVICE,
  COMPOSE_BACKEND_SERVICE (default app; legacy backend accepted), PSQL_CMD, PG_RESTORE_CMD,
  MANAGE_CMD (host override), PYTHON_BIN (default backend/.venv/bin/python
  when present, else python3), RESTORE_CONFIRM_FORCE=YES.
  In local mode set APP_ENV/DJANGO_SETTINGS_MODULE and other manage.py settings;
  in compose mode manage.py runs through COMPOSE_BACKEND_SERVICE using that
  service's environment and temporarily bind-mounts host summary/media paths.
  Host Python 3 (stdlib) is still required for manifest/checksum checks.

Notes:
  - The target database must already exist; it is never created or dropped.
  - The source database (from DATABASE_URL/PGDATABASE) is never modified.
  - Checksums are verified before restore when a bundle manifest is used.
  - verify_restore runs after restore and its failure is fatal.
  - No secrets or connection URLs are printed.
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --target-db | --target)
      [ "$#" -ge 2 ] || fail "$1 requires a value"
      TARGET_DB="$2"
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
    --media-dir)
      [ "$#" -ge 2 ] || fail "$1 requires a value"
      MEDIA_DIR="$2"
      shift 2
      ;;
    --force)
      FORCE=1
      shift
      ;;
    --confirm-force)
      CONFIRM_FORCE=1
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
    elif [ -z "$TARGET_DB" ]; then
      TARGET_DB="$value"
    else
      fail "unexpected extra positional argument: $value (use --help)"
    fi
  done
fi

[ -n "$TARGET_DB" ] || fail "target database is required (--target-db NAME)"
is_valid_db_name "$TARGET_DB" || fail "invalid target database name: $TARGET_DB"
case "$TARGET_DB" in
  postgres | template0 | template1)
    fail "refusing to restore into system database: $TARGET_DB"
    ;;
esac
if [ "$FORCE" = "1" ]; then
  if [ "$CONFIRM_FORCE" != "1" ] && [ "${RESTORE_CONFIRM_FORCE:-}" != "YES" ]; then
    fail "--force requires --confirm-force or RESTORE_CONFIRM_FORCE=YES"
  fi
fi
if [ -z "$BUNDLE_DIR" ] && [ -z "$DUMP" ]; then
  fail "provide --dump FILE or --bundle DIR (use --help)"
fi

if [ -n "$BUNDLE_DIR" ]; then
  BUNDLE_DIR="$(abs_path "$BUNDLE_DIR")"
  [ -d "$BUNDLE_DIR" ] || fail "backup bundle directory not found: $BUNDLE_DIR"
  if [ -z "$TIMESTAMP" ]; then
    TIMESTAMP="$(latest_backup_timestamp "$BUNDLE_DIR")" \
      || fail "no db-<timestamp>.dump found in bundle: $BUNDLE_DIR"
  fi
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

if [ -n "$BUNDLE_MANIFEST" ]; then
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
elif [ -n "$BUNDLE_DIR" ]; then
  fail "bundle manifest not found: $BUNDLE_DIR/manifest-$TIMESTAMP.json"
fi

[ -n "$DUMP" ] || fail "restore dump path is required"
[ -f "$DUMP" ] || fail "dump file not found: $DUMP"
[ -n "$SUMMARY" ] || fail "restore requires --summary FILE to verify restored data"
preflight_check_summary "$SUMMARY"

if [ -n "$MEDIA_MANIFEST" ]; then
  [ -f "$MEDIA_MANIFEST" ] || fail "media manifest not found: $MEDIA_MANIFEST"
  preflight_check_media_manifest "$MEDIA_MANIFEST"
fi

if [ -n "$MEDIA_DIR" ]; then
  MEDIA_DIR="$(abs_path "$MEDIA_DIR")"
  if path_exists "$MEDIA_DIR" && [ ! -d "$MEDIA_DIR" ]; then
    fail "media directory path exists but is not a directory: $MEDIA_DIR"
  fi
fi
if [ -n "$MEDIA_ARCHIVE" ]; then
  [ -n "$MEDIA_DIR" ] || fail "--media-archive requires --media-dir"
  [ -n "$MEDIA_MANIFEST" ] || fail "--media-archive requires --media-manifest"
  [ -f "$MEDIA_ARCHIVE" ] || fail "media archive not found: $MEDIA_ARCHIVE"
  validate_tar_archive "$MEDIA_ARCHIVE"
fi
if [ -n "$MEDIA_DIR" ] && [ -z "$MEDIA_MANIFEST" ]; then
  fail "--media-dir requires --media-manifest for verification"
fi
if [ -n "$MEDIA_DIR" ] && path_exists "$MEDIA_DIR" && directory_has_entries "$MEDIA_DIR"; then
  if [ "$FORCE" != "1" ]; then
    fail "media directory is not empty: $MEDIA_DIR (use --force --confirm-force)"
  fi
fi

load_pg_connection
if [ -n "${PGDATABASE:-}" ] && [ "$PGDATABASE" = "$TARGET_DB" ]; then
  fail "refusing to restore into the configured source database: $TARGET_DB"
fi

database_exists "$TARGET_DB" \
  || fail "target database does not exist: $TARGET_DB (create an empty database first)"
TARGET_OBJECTS="$(target_object_count "$TARGET_DB")"
if [ "$TARGET_OBJECTS" != "0" ]; then
  if [ "$FORCE" != "1" ]; then
    fail "target database '$TARGET_DB' is not empty; refusing without --force"
  fi
  printf 'restore: target database is not empty; --force with confirmation supplied\n'
fi

printf 'restore: restoring %s into target database %s\n' "$(basename -- "$DUMP")" "$TARGET_DB"
run_pg_restore "$DUMP" "$TARGET_DB" "$FORCE"

if [ -n "$MEDIA_ARCHIVE" ]; then
  printf 'restore: extracting media archive into %s\n' "$MEDIA_DIR"
  safe_extract_tar "$MEDIA_ARCHIVE" "$MEDIA_DIR"
elif [ -n "$MEDIA_DIR" ]; then
  mkdir -p -- "$MEDIA_DIR"
fi

VERIFY_ARGS=(verify_restore --summary "$SUMMARY")
if [ -n "$MEDIA_MANIFEST" ] && [ -n "$MEDIA_DIR" ]; then
  VERIFY_ARGS+=(--manifest "$MEDIA_MANIFEST" --media-dir "$MEDIA_DIR")
fi
TARGET_DATABASE_URL="$(database_url_for_db "$TARGET_DB")"
printf 'restore: verifying restored data (verify_restore)\n'
if ! (
  export DATABASE_URL="$TARGET_DATABASE_URL"
  if [ -n "$MEDIA_DIR" ]; then
    export MEDIA_ROOT="$MEDIA_DIR"
  fi
  manage_exec "${VERIFY_ARGS[@]}"
); then
  fail "verify_restore failed for restored target database '$TARGET_DB'"
fi

printf 'restore: OK (target database %s)\n' "$TARGET_DB"
