#!/usr/bin/env bash
# Shared helpers for backup.sh, restore.sh and restore_test.sh.
# This file is sourced, not executed directly. It never prints secrets or
# connection URLs; errors only mention command names, files and identifiers.
#
# Environment resolution:
# - PYTHON_BIN defaults to backend/.venv/bin/python when that executable exists,
#   otherwise python3. Host Python 3 (stdlib only) is always required for URL,
#   manifest and checksum helpers.
# - DB_MODE=local runs database tools and `manage.py` on the host; manage.py
#   uses PYTHON_BIN and requires DJANGO_SETTINGS_MODULE/APP_ENV as appropriate.
# - DB_MODE=compose runs pg_dump/psql/pg_restore inside COMPOSE_DB_SERVICE and
#   (unless MANAGE_CMD overrides it) runs management commands through
#   COMPOSE_BACKEND_SERVICE (default `app`) via `docker compose run --rm --no-deps` using that
#   service's environment. Host output/input paths are bind-mounted only for
#   the command duration; no connection URL is ever passed in argv.
# - MANAGE_CMD, when set, always takes precedence and runs on the host.

# shellcheck shell=bash

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd -- "$SCRIPT_DIR/.." && pwd)"

DB_MODE="${DB_MODE:-local}" # local | compose
PG_DUMP_CMD="${PG_DUMP_CMD:-pg_dump}"
PG_RESTORE_CMD="${PG_RESTORE_CMD:-pg_restore}"
PSQL_CMD="${PSQL_CMD:-psql}"
if [ -z "${PYTHON_BIN:-}" ]; then
  if [ -x "$ROOT_DIR/backend/.venv/bin/python" ]; then
    PYTHON_BIN="$ROOT_DIR/backend/.venv/bin/python"
  else
    PYTHON_BIN="python3"
  fi
fi
COMPOSE_CMD="${COMPOSE_CMD:-docker compose}"
COMPOSE_DB_SERVICE="${COMPOSE_DB_SERVICE:-db}"
COMPOSE_BACKEND_SERVICE="${COMPOSE_BACKEND_SERVICE:-app}"
# Phase 7 transition alias: legacy `backend` maps to the single `app` service.
if [ "$COMPOSE_BACKEND_SERVICE" = "backend" ]; then
  COMPOSE_BACKEND_SERVICE="app"
fi
PG_MAINTENANCE_DB="${PG_MAINTENANCE_DB:-postgres}"
MANAGE_CMD="${MANAGE_CMD:-}"

fail() {
  printf 'ERROR: %s\n' "$*" >&2
  exit 1
}

path_exists() {
  [ -e "$1" ] || [ -L "$1" ]
}

abs_path() {
  "$PYTHON_BIN" -c 'import os, sys; print(os.path.abspath(sys.argv[1]))' "$1"
}

is_valid_db_name() {
  local value="${1:-}"
  [[ "$value" =~ ^[A-Za-z_][A-Za-z0-9_]{0,62}$ ]]
}

is_valid_timestamp() {
  [[ "${1:-}" =~ ^[0-9]{8}T[0-9]{6}Z$ ]]
}

is_valid_scratch_db_name() {
  local value="${1:-}"
  is_valid_db_name "$value" || return 1
  case "$value" in
    production | prod | main | live | postgres | template0 | template1)
      return 1
      ;;
    production_* | prod_* | main_* | live_*)
      return 1
      ;;
  esac
  case "$value" in
    renovation_restore_test_* | *_restore_test | *_restore_test_*)
      return 0
      ;;
  esac
  return 1
}

split_command() {
  local cmd_str="$1"
  local -n _backup_cmd_parts="$2"
  _backup_cmd_parts=()
  if [ -z "$cmd_str" ]; then
    fail "empty command configuration"
  fi
  read -r -a _backup_cmd_parts <<< "$cmd_str"
  if [ "${#_backup_cmd_parts[@]}" -eq 0 ]; then
    fail "empty command configuration"
  fi
}

require_command() {
  local name="$1"
  command -v "$name" >/dev/null 2>&1 || fail "required command not found: $name"
}

run_cmd_string() {
  local cmd_str="$1"
  shift
  local -a parts=()
  split_command "$cmd_str" parts
  require_command "${parts[0]}"
  "${parts[@]}" "$@"
}

is_valid_compose_service() {
  [[ "${1:-}" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]]
}

is_safe_compose_mount() {
  local path="${1:-}"
  [ -n "$path" ] || return 1
  case "$path" in
    *:* | *$'\n'* | *$'\r'*) return 1 ;;
  esac
  return 0
}

_compose_mount_src=()
_compose_mount_dst=()
_compose_mount_mode=()

compose_register_mount() {
  local src="$1"
  local mode="$2"
  local outvar="$3"
  local i
  for i in "${!_compose_mount_src[@]}"; do
    if [ "${_compose_mount_src[$i]}" = "$src" ]; then
      if [ "$mode" = "rw" ] && [ "${_compose_mount_mode[$i]}" != "rw" ]; then
        _compose_mount_mode[$i]="rw"
      fi
      printf -v "$outvar" '%s' "${_compose_mount_dst[$i]}"
      return 0
    fi
  done
  local idx="${#_compose_mount_src[@]}"
  local dst="/tmp/rm-host-mount-$idx"
  _compose_mount_src+=("$src")
  _compose_mount_dst+=("$dst")
  _compose_mount_mode+=("$mode")
  printf -v "$outvar" '%s' "$dst"
}

compose_map_manage_path() {
  local option="$1"
  local host_path="$2"
  local outvar="$3"
  local abs dir base mapped_dir mapped_path mode
  abs="$(abs_path "$host_path")"
  case "$option" in
    --media-dir)
      mode="ro"
      dir="$abs"
      base=""
      ;;
    --write-manifest | --write-summary)
      mode="rw"
      dir="$(dirname -- "$abs")"
      base="$(basename -- "$abs")"
      ;;
    --summary | --manifest)
      mode="ro"
      dir="$(dirname -- "$abs")"
      base="$(basename -- "$abs")"
      ;;
    *)
      fail "compose manage: unsupported file option: $option"
      ;;
  esac
  [ -d "$dir" ] || fail "compose manage: directory does not exist for $option: $dir"
  is_safe_compose_mount "$dir" \
    || fail "compose manage: unsafe mount path for $option (colon/newline unsupported): $dir"
  compose_register_mount "$dir" "$mode" mapped_dir
  if [ -n "$base" ]; then
    mapped_path="$mapped_dir/$base"
  else
    mapped_path="$mapped_dir"
  fi
  printf -v "$outvar" '%s' "$mapped_path"
}

compose_database_name_from_url() {
  local outvar="$1"
  printf -v "$outvar" '%s' ""
  [ -n "${DATABASE_URL:-}" ] || return 0
  local parsed
  parsed="$("$PYTHON_BIN" - <<'PY'
import os
import sys
import urllib.parse

url = os.environ.get("DATABASE_URL", "").strip()
if not url:
    raise SystemExit(0)
parsed = urllib.parse.urlsplit(url)
if parsed.scheme not in ("postgres", "postgresql") or not parsed.hostname:
    raise SystemExit(1)
name = urllib.parse.unquote((parsed.path or "").lstrip("/"))
if not name:
    raise SystemExit(0)
if any(ch in name for ch in ("\n", "\r", "\x00")):
    raise SystemExit(1)
sys.stdout.write(name)
PY
)" || fail "DATABASE_URL is not a valid PostgreSQL URL"
  printf -v "$outvar" '%s' "$parsed"
}

COMPOSE_MANAGE_WRAPPER='
import os, sys, urllib.parse
db = os.environ.pop("RM_TARGET_DB", "")
media_root = os.environ.pop("RM_TARGET_MEDIA_ROOT", "")
if media_root:
    os.environ["MEDIA_ROOT"] = media_root
if db:
    url = os.environ.get("DATABASE_URL", "")
    if url:
        parsed = urllib.parse.urlsplit(url)
        if parsed.scheme in ("postgres", "postgresql") and parsed.hostname:
            os.environ["DATABASE_URL"] = urllib.parse.urlunsplit(
                (parsed.scheme, parsed.netloc, "/" + urllib.parse.quote(db, safe=""), parsed.query, parsed.fragment)
            )
os.execv(sys.executable, [sys.executable, "manage.py", *sys.argv[1:]])
'

compose_run_manage() {
  local compose_service="$COMPOSE_BACKEND_SERVICE"
  is_valid_compose_service "$compose_service" \
    || fail "COMPOSE_BACKEND_SERVICE is invalid: $compose_service"
  local -a compose_parts=()
  split_command "$COMPOSE_CMD" compose_parts
  require_command "${compose_parts[0]}"
  require_command id
  _compose_mount_src=()
  _compose_mount_dst=()
  _compose_mount_mode=()

  local -a input_args=("$@")
  local -a mapped_args=()
  local arg opt val mapped attached n=0
  while [ "$n" -lt "${#input_args[@]}" ]; do
    arg="${input_args[$n]}"
    opt=""
    val=""
    attached=0
    case "$arg" in
      --write-manifest | --write-summary | --summary | --manifest | --media-dir)
        [ $((n + 1)) -lt "${#input_args[@]}" ] \
          || fail "compose manage: $arg requires a value"
        opt="$arg"
        val="${input_args[$((n + 1))]}"
        n=$((n + 2))
        ;;
      --write-manifest=* | --write-summary=* | --summary=* | --manifest=* | --media-dir=*)
        opt="${arg%%=*}"
        val="${arg#*=}"
        attached=1
        n=$((n + 1))
        ;;
      *)
        mapped_args+=("$arg")
        n=$((n + 1))
        continue
        ;;
    esac
    compose_map_manage_path "$opt" "$val" mapped
    if [ "$attached" = "1" ]; then
      mapped_args+=("$opt=$mapped")
    else
      mapped_args+=("$opt" "$mapped")
    fi
  done

  local mapped_media_root="" media_abs
  if [ -n "${MEDIA_ROOT:-}" ]; then
    media_abs="$(abs_path "$MEDIA_ROOT")"
    [ -d "$media_abs" ] || fail "compose manage: MEDIA_ROOT is not a directory: $media_abs"
    is_safe_compose_mount "$media_abs" \
      || fail "compose manage: unsafe MEDIA_ROOT mount path: $media_abs"
    compose_register_mount "$media_abs" "ro" mapped_media_root
  fi

  local target_db=""
  compose_database_name_from_url target_db

  local -a cmd=(
    "${compose_parts[@]}" run --rm --no-deps -T
    --user "$(id -u):$(id -g)"
  )
  local i
  for i in "${!_compose_mount_src[@]}"; do
    cmd+=(-v "${_compose_mount_src[$i]}:${_compose_mount_dst[$i]}:${_compose_mount_mode[$i]}")
  done
  if [ -n "$mapped_media_root" ]; then
    cmd+=(-e "RM_TARGET_MEDIA_ROOT=$mapped_media_root")
  fi
  if [ -n "$target_db" ]; then
    cmd+=(-e "RM_TARGET_DB=$target_db")
  fi
  cmd+=("$compose_service" python -c "$COMPOSE_MANAGE_WRAPPER" "${mapped_args[@]}")
  (cd "$ROOT_DIR" && "${cmd[@]}")
}

manage_exec() {
  if [ -n "$MANAGE_CMD" ]; then
    run_cmd_string "$MANAGE_CMD" "$@"
  elif [ "$DB_MODE" = "compose" ]; then
    compose_run_manage "$@"
  else
    require_command "$PYTHON_BIN"
    "$PYTHON_BIN" "$ROOT_DIR/backend/manage.py" "$@"
  fi
}

load_pg_connection() {
  # Environment-only connection resolution. Never echo URLs or passwords.
  if [ -z "${PGDATABASE:-}" ] && [ -n "${POSTGRES_DB:-}" ]; then
    export PGDATABASE="$POSTGRES_DB"
  fi
  if [ -z "${PGUSER:-}" ] && [ -n "${POSTGRES_USER:-}" ]; then
    export PGUSER="$POSTGRES_USER"
  fi
  if [ -z "${PGPASSWORD:-}" ] && [ -n "${POSTGRES_PASSWORD:-}" ]; then
    export PGPASSWORD="$POSTGRES_PASSWORD"
  fi
  if [ -n "${DATABASE_URL:-}" ]; then
    local parsed
    parsed="$("$PYTHON_BIN" - <<'PY'
import os
import shlex
import urllib.parse

url = os.environ.get("DATABASE_URL", "").strip()
if not url:
    raise SystemExit(0)
parsed = urllib.parse.urlsplit(url)
if parsed.scheme not in ("postgres", "postgresql"):
    raise SystemExit(1)
values = {
    "PGHOST": parsed.hostname or "",
    "PGPORT": str(parsed.port or ""),
    "PGUSER": urllib.parse.unquote(parsed.username or ""),
    "PGPASSWORD": urllib.parse.unquote(parsed.password or ""),
    "PGDATABASE": urllib.parse.unquote((parsed.path or "").lstrip("/")),
}
query = urllib.parse.parse_qs(parsed.query)
sslmode = (query.get("sslmode") or [""])[0]
if sslmode:
    values["PGSSLMODE"] = sslmode
for key, value in values.items():
    if value:
        print(f"{key}={shlex.quote(value)}")
PY
)" || fail "DATABASE_URL is not a valid PostgreSQL URL"
    if [ -n "$parsed" ]; then
      # Values are generated and shell-quoted by the Python helper above.
      eval "$parsed"
      export PGHOST PGPORT PGUSER PGPASSWORD PGDATABASE
      if [ -n "${PGSSLMODE:-}" ]; then
        export PGSSLMODE
      fi
    fi
  fi
}

database_url_for_db() {
  local dbname="$1"
  is_valid_db_name "$dbname" || fail "invalid database name: $dbname"
  "$PYTHON_BIN" - "$dbname" <<'PY'
import os
import sys
import urllib.parse

db = sys.argv[1]
url = os.environ.get("DATABASE_URL", "").strip()
if url:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in ("postgres", "postgresql"):
        raise SystemExit(1)
    path = "/" + urllib.parse.quote(db, safe="")
    rebuilt = urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, path, parsed.query, parsed.fragment)
    )
    print(rebuilt)
else:
    user = urllib.parse.quote(os.environ.get("PGUSER", ""), safe="")
    password = urllib.parse.quote(os.environ.get("PGPASSWORD", ""), safe="")
    host = os.environ.get("PGHOST", "") or "localhost"
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port = os.environ.get("PGPORT", "") or "5432"
    netloc = f"{host}:{port}"
    if user:
        if password:
            netloc = f"{user}:{password}@{netloc}"
        else:
            netloc = f"{user}@{netloc}"
    database = urllib.parse.quote(db, safe="")
    print(urllib.parse.urlunsplit(("postgres", netloc, "/" + database, "", "")))
PY
}

is_path_within() {
  local child parent
  child="$(abs_path "$1")"
  parent="$(abs_path "$2")"
  "$PYTHON_BIN" - "$child" "$parent" <<'PY'
import os
import sys

child = os.path.realpath(sys.argv[1])
parent = os.path.realpath(sys.argv[2])
inside = child == parent or child.startswith(parent + os.sep)
raise SystemExit(0 if inside else 1)
PY
}

directory_has_entries() {
  local dir="$1"
  "$PYTHON_BIN" - "$dir" <<'PY'
import os
import sys

try:
    with os.scandir(sys.argv[1]) as entries:
        found = next(entries, None) is not None
except OSError:
    found = False
raise SystemExit(0 if found else 1)
PY
}

latest_backup_timestamp() {
  local dir="$1"
  [ -d "$dir" ] || return 1
  local files=()
  shopt -s nullglob
  files=("$dir"/db-*.dump)
  shopt -u nullglob
  [ "${#files[@]}" -gt 0 ] || return 1
  local best="" file base ts
  for file in "${files[@]}"; do
    base="$(basename -- "$file")"
    ts="${base#db-}"
    ts="${ts%.dump}"
    is_valid_timestamp "$ts" || continue
    if [ -z "$best" ] || [[ "$ts" > "$best" ]]; then
      best="$ts"
    fi
  done
  [ -n "$best" ] || return 1
  printf '%s\n' "$best"
}

compose_exec_db() {
  local -a compose_parts=()
  split_command "$COMPOSE_CMD" compose_parts
  require_command "${compose_parts[0]}"
  (cd "$ROOT_DIR" && "${compose_parts[@]}" exec -T "$COMPOSE_DB_SERVICE" "$@")
}

psql_query_db() {
  local dbname="$1"
  local sql="$2"
  is_valid_db_name "$dbname" || fail "invalid database name: $dbname"
  case "$DB_MODE" in
    local)
      run_cmd_string "$PSQL_CMD" -X -v ON_ERROR_STOP=1 -At -d "$dbname" -c "$sql"
      ;;
    compose)
      compose_exec_db sh -c 'psql -U "$POSTGRES_USER" -d "$1" -X -v ON_ERROR_STOP=1 -At -c "$2"' sh "$dbname" "$sql"
      ;;
    *)
      fail "DB_MODE must be local or compose (got: $DB_MODE)"
      ;;
  esac
}

database_exists() {
  local dbname="$1"
  is_valid_db_name "$PG_MAINTENANCE_DB" || fail "invalid PG_MAINTENANCE_DB name"
  local out
  out="$(psql_query_db "$PG_MAINTENANCE_DB" "SELECT 1 FROM pg_database WHERE datname = '$dbname'")" \
    || fail "could not query database catalog"
  out="$(printf '%s' "$out" | tr -d '[:space:]')"
  [ "$out" = "1" ]
}

create_database() {
  local dbname="$1"
  is_valid_db_name "$dbname" || fail "invalid database name: $dbname"
  psql_query_db "$PG_MAINTENANCE_DB" "CREATE DATABASE \"$dbname\"" >/dev/null
}

drop_database() {
  local dbname="$1"
  is_valid_db_name "$dbname" || fail "invalid database name: $dbname"
  psql_query_db "$PG_MAINTENANCE_DB" "DROP DATABASE IF EXISTS \"$dbname\" WITH (FORCE)" >/dev/null
}

target_object_count() {
  local dbname="$1"
  local out
  out="$(psql_query_db "$dbname" "SELECT count(*) FROM pg_catalog.pg_class c JOIN pg_catalog.pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname NOT LIKE 'pg_%' AND n.nspname <> 'information_schema' AND c.relkind IN ('r','p','v','m','S','f')")" \
    || fail "could not inspect target database '$dbname'"
  out="$(printf '%s' "$out" | tr -d '[:space:]')"
  case "$out" in
    '' | *[!0-9]*) fail "unexpected object count for target database '$dbname'" ;;
  esac
  printf '%s\n' "$out"
}

run_pg_dump() {
  local outfile="$1"
  case "$DB_MODE" in
    local)
      run_cmd_string "$PG_DUMP_CMD" --format=custom --file "$outfile"
      ;;
    compose)
      local -a compose_parts=()
      split_command "$COMPOSE_CMD" compose_parts
      require_command "${compose_parts[0]}"
      (
        cd "$ROOT_DIR" && "${compose_parts[@]}" exec -T "$COMPOSE_DB_SERVICE" \
          sh -c 'pg_dump -U "$POSTGRES_USER" --format=custom -d "$POSTGRES_DB"'
      ) >"$outfile"
      ;;
    *)
      fail "DB_MODE must be local or compose (got: $DB_MODE)"
      ;;
  esac
}

run_pg_restore() {
  local dump="$1"
  local target="$2"
  local force="$3"
  is_valid_db_name "$target" || fail "invalid target database name: $target"
  local -a flags=(--exit-on-error --no-owner --no-privileges)
  if [ "$force" = "1" ]; then
    flags=(--clean --if-exists --exit-on-error --no-owner --no-privileges)
  fi
  case "$DB_MODE" in
    local)
      local -a parts=()
      split_command "$PG_RESTORE_CMD" parts
      require_command "${parts[0]}"
      PGDATABASE="$target" "${parts[@]}" "${flags[@]}" --dbname="$target" "$dump"
      ;;
    compose)
      local -a compose_parts=()
      split_command "$COMPOSE_CMD" compose_parts
      require_command "${compose_parts[0]}"
      (
        cd "$ROOT_DIR" && "${compose_parts[@]}" exec -T -e TARGET_DB="$target" \
          "$COMPOSE_DB_SERVICE" sh -c 'pg_restore -U "$POSTGRES_USER" -d "$TARGET_DB" --no-owner --no-privileges "$@"' \
          sh "${flags[@]}"
      ) <"$dump"
      ;;
    *)
      fail "DB_MODE must be local or compose (got: $DB_MODE)"
      ;;
  esac
}

preflight_check_summary() {
  local file="$1"
  [ -f "$file" ] || fail "summary file not found: $file"
  "$PYTHON_BIN" - "$file" <<'PY'
import json
import sys

try:
    with open(sys.argv[1], encoding="utf-8") as handle:
        data = json.load(handle)
except Exception as exc:
    raise SystemExit(f"summary check failed: {exc}")
if not isinstance(data, dict):
    raise SystemExit("summary check failed: root must be an object")
version = data.get("schema_version")
if isinstance(version, bool) or version != 1:
    raise SystemExit("summary check failed: schema_version must be 1")
counts = data.get("counts")
if not isinstance(counts, dict):
    raise SystemExit("summary check failed: counts must be an object")
for key, value in counts.items():
    if (
        not isinstance(key, str)
        or not key
        or isinstance(value, bool)
        or not isinstance(value, int)
        or value < 0
    ):
        raise SystemExit("summary check failed: invalid counts entry")
print(f"summary OK: {len(counts)} row-count keys")
PY
}

preflight_check_media_manifest() {
  local file="$1"
  [ -f "$file" ] || fail "media manifest file not found: $file"
  "$PYTHON_BIN" - "$file" <<'PY'
import json
import re
import sys
from pathlib import Path

try:
    with open(sys.argv[1], encoding="utf-8") as handle:
        data = json.load(handle)
except Exception as exc:
    raise SystemExit(f"media manifest check failed: {exc}")
if not isinstance(data, dict):
    raise SystemExit("media manifest check failed: root must be an object")
version = data.get("schema_version")
if isinstance(version, bool) or version != 1:
    raise SystemExit("media manifest check failed: schema_version must be 1")
assets = data.get("assets")
if not isinstance(assets, list):
    raise SystemExit("media manifest check failed: assets must be a list")
sha_re = re.compile(r"^[0-9a-f]{64}$")
for index, entry in enumerate(assets):
    if not isinstance(entry, dict):
        raise SystemExit(f"media manifest check failed: asset #{index} must be an object")
    asset_id = entry.get("id")
    rel = entry.get("path")
    size = entry.get("size_bytes")
    sha = entry.get("sha256")
    if not isinstance(asset_id, str) or not asset_id:
        raise SystemExit(f"media manifest check failed: asset #{index} invalid id")
    if not isinstance(rel, str) or not rel:
        raise SystemExit(f"media manifest check failed: asset #{index} invalid path")
    relative = Path(rel)
    if relative.is_absolute() or ".." in relative.parts or "\\" in rel:
        raise SystemExit(f"media manifest check failed: asset #{index} unsafe path")
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        raise SystemExit(f"media manifest check failed: asset #{index} invalid size_bytes")
    if not isinstance(sha, str) or not sha_re.fullmatch(sha):
        raise SystemExit(f"media manifest check failed: asset #{index} invalid sha256")
print(f"media manifest OK: {len(assets)} assets")
PY
}

write_bundle_manifest() {
  local manifest="$1"
  local ts="$2"
  local created="$3"
  local base="$4"
  shift 4
  "$PYTHON_BIN" - "$manifest" "$ts" "$created" "$base" "$@" <<'PY'
import hashlib
import json
import os
import sys

manifest_path, ts, created, base = sys.argv[1:5]
base_abs = os.path.abspath(base)
specs = sys.argv[5:]
files = []
entries = {}
required_kinds = ("database_dump", "row_counts", "media_manifest")
for spec in specs:
    if "=" not in spec:
        raise SystemExit(f"invalid manifest entry: {spec!r}")
    kind, path = spec.split("=", 1)
    path_abs = os.path.abspath(path)
    if os.path.dirname(path_abs) != base_abs:
        raise SystemExit(f"file is outside backup directory: {path}")
    if not os.path.isfile(path_abs):
        raise SystemExit(f"manifest source file missing: {path}")
    name = os.path.basename(path_abs)
    digest = hashlib.sha256()
    with open(path_abs, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    size = os.path.getsize(path_abs)
    files.append(
        {
            "kind": kind,
            "name": name,
            "size_bytes": size,
            "sha256": digest.hexdigest(),
        }
    )
    entries[kind] = name
missing = [kind for kind in required_kinds if kind not in entries]
if missing:
    raise SystemExit(f"manifest missing required entries: {', '.join(missing)}")
# Host mode never includes the secret key and never prunes (ADR 0041 decision 2).
payload = {
    "schema_version": 1,
    "backup_timestamp": ts,
    "created_at": created,
    "database_dump": entries["database_dump"],
    "row_counts": entries["row_counts"],
    "media_manifest": entries["media_manifest"],
    "media_archive": entries.get("media_archive"),
    "notes": entries.get("notes"),
    "secret_key": None,
    "secret_key_included": False,
    "extra_archive": None,
    "pre_migration": False,
    "files": files,
}
try:
    with open(manifest_path, "x", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2, sort_keys=True)
        handle.write("\n")
except FileExistsError:
    raise SystemExit(f"manifest destination already exists: {manifest_path}")
print(f"manifest written: {manifest_path}")
PY
}

verify_bundle_manifest() {
  local manifest="$1"
  [ -f "$manifest" ] || fail "bundle manifest not found: $manifest"
  "$PYTHON_BIN" - "$manifest" <<'PY'
import hashlib
import json
import os
import re
import sys

manifest_path = os.path.abspath(sys.argv[1])
base = os.path.dirname(manifest_path)
name_re = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
sha_re = re.compile(r"^[0-9a-f]{64}$")


def fail(message: str) -> None:
    raise SystemExit(f"bundle manifest check failed: {message}")


try:
    with open(manifest_path, encoding="utf-8") as handle:
        data = json.load(handle)
except Exception as exc:
    fail(f"cannot read manifest: {exc}")
if not isinstance(data, dict):
    fail("root must be an object")
version = data.get("schema_version")
if isinstance(version, bool) or version != 1:
    fail("unsupported schema_version (expected 1)")
timestamp = data.get("backup_timestamp")
if not isinstance(timestamp, str) or not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z", timestamp):
    fail("invalid backup_timestamp")
files = data.get("files")
if not isinstance(files, list) or not files:
    fail("files must be a non-empty list")
by_name = {}
for index, entry in enumerate(files):
    if not isinstance(entry, dict):
        fail(f"files[{index}] must be an object")
    kind = entry.get("kind")
    name = entry.get("name")
    size = entry.get("size_bytes")
    sha = entry.get("sha256")
    if not isinstance(kind, str) or not kind:
        fail(f"files[{index}] invalid kind")
    if not isinstance(name, str) or not name_re.fullmatch(name):
        fail(f"files[{index}] unsafe or invalid name")
    if isinstance(size, bool) or not isinstance(size, int) or size < 0:
        fail(f"files[{index}] invalid size_bytes")
    if not isinstance(sha, str) or not sha_re.fullmatch(sha):
        fail(f"files[{index}] invalid sha256")
    if name in by_name:
        fail(f"duplicate manifest entry for {name}")
    path = os.path.join(base, name)
    if not os.path.isfile(path):
        fail(f"missing file {name}")
    actual_size = os.path.getsize(path)
    if actual_size != size:
        fail(f"size mismatch for {name} ({actual_size} != {size})")
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    if digest.hexdigest() != sha:
        fail(f"sha256 mismatch for {name}")
    by_name[name] = entry
for field in ("database_dump", "row_counts", "media_manifest"):
    ref = data.get(field)
    if not isinstance(ref, str) or ref not in by_name:
        fail(f"{field} is not listed in manifest files")
media_archive = data.get("media_archive")
if media_archive is not None:
    if not isinstance(media_archive, str) or media_archive not in by_name:
        fail("media_archive is not listed in manifest files")
notes = data.get("notes")
if notes is not None:
    if not isinstance(notes, str) or notes not in by_name:
        fail("notes is not listed in manifest files")
print(f"manifest OK: {len(files)} files verified")
PY
}

manifest_get() {
  local manifest="$1"
  local field="$2"
  "$PYTHON_BIN" - "$manifest" "$field" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as handle:
    data = json.load(handle)
value = data.get(sys.argv[2])
if value is not None:
    print(value)
PY
}

validate_tar_archive() {
  local archive="$1"
  [ -f "$archive" ] || fail "media archive not found: $archive"
  "$PYTHON_BIN" - "$archive" <<'PY'
import sys
import tarfile

try:
    with tarfile.open(sys.argv[1], "r:*") as archive:
        members = archive.getmembers()
except Exception as exc:
    raise SystemExit(f"media archive check failed: {exc}")
if not members:
    raise SystemExit("media archive check failed: archive is empty")
for member in members:
    name = member.name
    if not name or name.startswith("/") or "\\" in name:
        raise SystemExit(f"unsafe archive member: {name!r}")
    parts = [part for part in name.split("/") if part not in ("", ".")]
    if any(part == ".." for part in parts):
        raise SystemExit(f"unsafe archive member: {name!r}")
    if not (member.isreg() or member.isdir()):
        raise SystemExit(f"unsafe archive member type: {name!r}")
print(f"archive OK: {len(members)} members")
PY
}

safe_extract_tar() {
  local archive="$1"
  local dest="$2"
  "$PYTHON_BIN" - "$archive" "$dest" <<'PY'
import os
import shutil
import sys
import tarfile
from pathlib import Path

archive_path = sys.argv[1]
dest = Path(sys.argv[2]).resolve()
dest.mkdir(parents=True, exist_ok=True)
try:
    with tarfile.open(archive_path, "r:*") as archive:
        members = archive.getmembers()
        if not members:
            raise SystemExit("media archive check failed: archive is empty")
        for member in members:
            name = member.name
            if not name or name.startswith("/") or "\\" in name:
                raise SystemExit(f"unsafe archive member: {name!r}")
            parts = [part for part in name.split("/") if part not in ("", ".")]
            if any(part == ".." for part in parts):
                raise SystemExit(f"unsafe archive member: {name!r}")
            if not (member.isreg() or member.isdir()):
                raise SystemExit(f"unsafe archive member type: {name!r}")
            target = (dest / name).resolve()
            try:
                target.relative_to(dest)
            except ValueError:
                raise SystemExit(f"archive member escapes destination: {name!r}")
        for member in members:
            target = (dest / member.name).resolve()
            mode = member.mode & 0o777
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                os.chmod(target, (mode or 0o700) & ~0o002)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                source = archive.extractfile(member)
                if source is None:
                    raise SystemExit(f"cannot read archive member: {member.name!r}")
                with source, open(target, "wb") as handle:
                    shutil.copyfileobj(source, handle)
                os.chmod(target, (mode or 0o600) & ~0o002)
except SystemExit:
    raise
except Exception as exc:
    raise SystemExit(f"media extraction failed: {exc}")
print(f"archive extracted: {len(members)} members")
PY
}
