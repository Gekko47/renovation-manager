#!/usr/bin/env bash
# Non-destructive backup bundle for Renovation Manager (plan 14.1, ADR 0030).
# Produces one UTC-timestamped bundle; never deletes or rotates existing backups.
#
# Usage:
#   scripts/backup.sh [--backup-dir DIR] [--timestamp YYYYMMDDTHHMMSSZ] [--help]
#
# Environment:
#   BACKUP_DIR       destination directory (default: ./backups); created if missing
#   DATABASE_URL     PostgreSQL URL for the source DB (or use standard PG* vars)
#   PGHOST/PGPORT/PGUSER/PGPASSWORD/PGDATABASE  libpq connection variables
#   DB_MODE          local (default) or compose
#   COMPOSE_CMD      compose command (default: docker compose), used with DB_MODE=compose
#   COMPOSE_DB_SERVICE       database service name (default: db)
#   COMPOSE_BACKEND_SERVICE  service for manage.py (default: app; legacy backend accepted)
#   PG_DUMP_CMD      local pg_dump command override (default: pg_dump)
#   MANAGE_CMD       host manage command override (takes precedence over both modes)
#   PYTHON_BIN       host Python for manage.py (local mode) and stdlib helpers;
#                    defaults to backend/.venv/bin/python when executable, else python3
#   MEDIA_DIR        optional host media directory to manifest/archive
#   MEDIA_ROOT       fallback if MEDIA_DIR is unset
#   APP_ENV, DJANGO_SETTINGS_MODULE, ...  required by manage.py in local mode;
#                    compose mode uses the backend service environment instead
#
# DB_MODE=compose runs pg_dump/psql/pg_restore inside COMPOSE_DB_SERVICE and
# manage.py commands through COMPOSE_BACKEND_SERVICE via docker compose run
# (host output/media paths are temporarily bind-mounted). Host Python 3
# (stdlib) is still required for URL parsing and manifest/checksum helpers.
#
# Files written for timestamp <TS>:
#   db-<TS>.dump                     PostgreSQL custom-format dump (pg_dump -Fc)
#   media-manifest-<TS>.json         verify_media --write-manifest output
#   row-counts-<TS>.json             verify_restore --write-summary output
#   media-<TS>.tar                   media archive, only when a media dir is set
#   README-<TS>.txt                  operator notes/reminder
#   manifest-<TS>.json               sizes + sha256 for every bundle file
#
# Copying media bytes/offsite copies and retention remain the operator's job.
# Host mode never includes the secret key (in-container Phase 4A/4B bundles may
# include the generated key as a mode-0600 manifest entry) and never prunes.
# Exit status is non-zero on any failure; existing files are never overwritten.

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/_backup_common.sh
. "$SCRIPT_DIR/_backup_common.sh"

BACKUP_DIR="${BACKUP_DIR:-./backups}"
TIMESTAMP=""
MEDIA_DIR_INPUT="${MEDIA_DIR:-${MEDIA_ROOT:-}}"

usage() {
  cat <<'EOF'
Usage: scripts/backup.sh [OPTIONS]

Build a timestamped, non-destructive backup bundle (database dump, media
manifest, row-count summary, optional media tar, README notes, sha256 manifest).

Options:
  --backup-dir DIR     Destination directory (default: BACKUP_DIR or ./backups)
  --timestamp TS       UTC timestamp YYYYMMDDTHHMMSSZ (default: current UTC time)
  -h, --help           Show this help and exit

Required environment (one of):
  DATABASE_URL         PostgreSQL URL for the source database, or
  PGDATABASE + PG*     standard libpq variables (PGHOST, PGPORT, PGUSER, PGPASSWORD)

Manage.py environment:
  local (default)      PYTHON_BIN with Django (default backend/.venv/bin/python
                       when present, else python3), DJANGO_SETTINGS_MODULE,
                       APP_ENV and other settings required by manage.py
  compose              Docker Compose services; the backend service environment
                       supplies DJANGO_SETTINGS_MODULE/APP_ENV/DATABASE_URL.
                       Set COMPOSE_CMD (e.g. "docker compose -f compose.yaml")
                       and optionally COMPOSE_BACKEND_SERVICE (default app).
                       Host Python 3 (stdlib) is still needed for manifest/checksum
                       helpers, but no host backend virtualenv is required.

Optional environment:
  DB_MODE=local|compose (default local), COMPOSE_CMD, COMPOSE_DB_SERVICE,
  COMPOSE_BACKEND_SERVICE, PG_DUMP_CMD, MANAGE_CMD (host override; takes
  precedence over both modes), PYTHON_BIN, MEDIA_DIR (or MEDIA_ROOT).
  In compose mode MEDIA_DIR is mounted read-only for verify_media; when unset
  the backend service's own MEDIA_ROOT (/data/media volume) is used.

Notes:
  - Existing files and backups are never deleted, pruned or overwritten.
  - Media bytes and offsite copies remain the operator's responsibility.
  - No secrets or connection URLs are printed.
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --backup-dir)
      [ "$#" -ge 2 ] || fail "--backup-dir requires a value"
      BACKUP_DIR="$2"
      shift 2
      ;;
    --timestamp)
      [ "$#" -ge 2 ] || fail "--timestamp requires a value"
      TIMESTAMP="$2"
      shift 2
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      fail "unknown argument: $1 (use --help)"
      ;;
  esac
done

[ -n "$BACKUP_DIR" ] || fail "BACKUP_DIR must not be empty"
if [ -n "$TIMESTAMP" ]; then
  is_valid_timestamp "$TIMESTAMP" || fail "invalid --timestamp (expected YYYYMMDDTHHMMSSZ)"
else
  require_command date
  TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
fi
require_command date
CREATED_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"

BACKUP_DIR="$(abs_path "$BACKUP_DIR")"
if path_exists "$BACKUP_DIR" && [ ! -d "$BACKUP_DIR" ]; then
  fail "BACKUP_DIR exists but is not a directory: $BACKUP_DIR"
fi

MEDIA_DIR_SRC=""
if [ -n "$MEDIA_DIR_INPUT" ]; then
  MEDIA_DIR_SRC="$(abs_path "$MEDIA_DIR_INPUT")"
  [ -d "$MEDIA_DIR_SRC" ] || fail "MEDIA_DIR does not exist or is not a directory: $MEDIA_DIR_SRC"
  if is_path_within "$BACKUP_DIR" "$MEDIA_DIR_SRC"; then
    fail "BACKUP_DIR must not be inside MEDIA_DIR"
  fi
fi

DB_DUMP="$BACKUP_DIR/db-$TIMESTAMP.dump"
MEDIA_MANIFEST="$BACKUP_DIR/media-manifest-$TIMESTAMP.json"
ROW_COUNTS="$BACKUP_DIR/row-counts-$TIMESTAMP.json"
MEDIA_ARCHIVE=""
if [ -n "$MEDIA_DIR_SRC" ]; then
  MEDIA_ARCHIVE="$BACKUP_DIR/media-$TIMESTAMP.tar"
fi
NOTES="$BACKUP_DIR/README-$TIMESTAMP.txt"
BUNDLE_MANIFEST="$BACKUP_DIR/manifest-$TIMESTAMP.json"

for destination in "$DB_DUMP" "$MEDIA_MANIFEST" "$ROW_COUNTS" "$NOTES" "$BUNDLE_MANIFEST"; do
  if path_exists "$destination"; then
    fail "backup destination already exists: $destination (choose a distinct timestamp)"
  fi
done
if [ -n "$MEDIA_ARCHIVE" ] && path_exists "$MEDIA_ARCHIVE"; then
  fail "backup destination already exists: $MEDIA_ARCHIVE (choose a distinct timestamp)"
fi

if [ -n "$MEDIA_DIR_SRC" ]; then
  require_command tar
fi

load_pg_connection
[ -n "${PGDATABASE:-}" ] || fail "set DATABASE_URL or PGDATABASE for the source database"

mkdir -p -- "$BACKUP_DIR"
[ -d "$BACKUP_DIR" ] || fail "could not create BACKUP_DIR: $BACKUP_DIR"

# Re-check after directory creation to fail closed on races.
for destination in "$DB_DUMP" "$MEDIA_MANIFEST" "$ROW_COUNTS" "$NOTES" "$BUNDLE_MANIFEST"; do
  if path_exists "$destination"; then
    fail "backup destination already exists: $destination"
  fi
done
if [ -n "$MEDIA_ARCHIVE" ] && path_exists "$MEDIA_ARCHIVE"; then
  fail "backup destination already exists: $MEDIA_ARCHIVE"
fi

printf 'backup: timestamp %s\n' "$TIMESTAMP"
printf 'backup: destination %s\n' "$BACKUP_DIR"

printf 'backup: dumping database with pg_dump custom format\n'
run_pg_dump "$DB_DUMP"
[ -s "$DB_DUMP" ] || fail "pg_dump produced an empty dump file"

SOURCE_DATABASE_URL="$(database_url_for_db "$PGDATABASE")"

printf 'backup: writing media manifest (verify_media --write-manifest)\n'
(
  export DATABASE_URL="$SOURCE_DATABASE_URL"
  if [ -n "$MEDIA_DIR_SRC" ]; then
    export MEDIA_ROOT="$MEDIA_DIR_SRC"
  fi
  manage_exec verify_media --write-manifest "$MEDIA_MANIFEST"
)
[ -s "$MEDIA_MANIFEST" ] || fail "verify_media did not write a media manifest"

printf 'backup: writing row-count summary (verify_restore --write-summary)\n'
(
  export DATABASE_URL="$SOURCE_DATABASE_URL"
  manage_exec verify_restore --write-summary "$ROW_COUNTS"
)
[ -s "$ROW_COUNTS" ] || fail "verify_restore did not write a row-count summary"

if [ -n "$MEDIA_ARCHIVE" ]; then
  printf 'backup: archiving media directory to %s\n' "$(basename -- "$MEDIA_ARCHIVE")"
  tar -cf "$MEDIA_ARCHIVE" -C "$MEDIA_DIR_SRC" .
  [ -s "$MEDIA_ARCHIVE" ] || fail "media archive is empty"
fi

printf 'backup: writing notes\n'
{
  printf 'Renovation Manager backup bundle\n'
  printf 'Timestamp: %s\n' "$TIMESTAMP"
  printf 'Created at (UTC): %s\n' "$CREATED_AT"
  printf '\n'
  printf 'Files in this bundle:\n'
  printf '  - %s (PostgreSQL custom-format dump)\n' "$(basename -- "$DB_DUMP")"
  printf '  - %s (media manifest: path, size, sha256)\n' "$(basename -- "$MEDIA_MANIFEST")"
  printf '  - %s (row-count summary)\n' "$(basename -- "$ROW_COUNTS")"
  if [ -n "$MEDIA_ARCHIVE" ]; then
    printf '  - %s (media bytes archive)\n' "$(basename -- "$MEDIA_ARCHIVE")"
  fi
  printf '  - %s (sha256 checksums and sizes)\n' "$(basename -- "$BUNDLE_MANIFEST")"
  printf '  - %s (this file)\n' "$(basename -- "$NOTES")"
  printf '\n'
  printf 'Restore example (target database must already exist and be empty):\n'
  printf '  scripts/restore.sh --bundle %s --target-db <empty_target_db>\n' "$BACKUP_DIR"
  printf '  scripts/restore.sh --bundle %s --timestamp %s --target-db <empty_target_db>\n' "$BACKUP_DIR" "$TIMESTAMP"
  printf '\n'
  printf 'Reminder: copying media bytes and keeping offsite/retained copies is the\n'
  printf 'operator responsibility. This script never deletes existing backups.\n'
  printf 'Host mode never includes the secret key; no secrets are stored in this file.\n'
  printf 'Keep backups protected and encrypt offsite copies.\n'
} >"$NOTES"

printf 'backup: writing bundle manifest with sha256 checksums\n'
MANIFEST_SPECS=(
  "database_dump=$DB_DUMP"
  "media_manifest=$MEDIA_MANIFEST"
  "row_counts=$ROW_COUNTS"
)
if [ -n "$MEDIA_ARCHIVE" ]; then
  MANIFEST_SPECS+=("media_archive=$MEDIA_ARCHIVE")
fi
MANIFEST_SPECS+=("notes=$NOTES")
write_bundle_manifest "$BUNDLE_MANIFEST" "$TIMESTAMP" "$CREATED_AT" "$BACKUP_DIR" "${MANIFEST_SPECS[@]}"

printf 'backup: OK (%s)\n' "$BUNDLE_MANIFEST"
printf 'backup: reminder: media bytes archive, offsite copies, retention and periodic restore tests are operator responsibilities.\n'
