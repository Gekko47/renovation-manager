#!/usr/bin/env bash
# Fresh-clone verification for Renovation Manager (plan 15; ADR 0034).
#
# Clones committed HEAD (or --ref / FRESH_CLONE_REF) of this repository into an
# empty temporary directory with no .env, .tools or caches, then runs:
#   git clone -> make setup -> dev stack up (detached) -> migrate + seed_demo
#   -> dev stack down -> make e2e-deps -> make e2e (full Playwright/axe suite
#   in its own stack)
#
# The dev stack uses compose.yaml + compose.build.yaml + compose.dev.yaml in detached mode with an
# isolated Compose project name. The e2e stack uses scripts/e2e.sh via make e2e
# with a second isolated project name so it starts from a clean database.
# Both stacks are PostgreSQL-only (ADR 0041 decision 4); make setup must create
# a PostgreSQL DATABASE_URL in .env (checked below) and local backend tests use
# the pinned local PostgreSQL started with `make test-db-up`.
#
# Teardown always attempts `docker compose ... down` for both stacks, captures
# dev-stack logs on failure, and never masks a teardown failure: if any step
# or cleanup fails the script exits non-zero. No secrets or env values are
# printed; only placeholder configuration from .env.dev.example is used.

set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd -P)"

usage() {
  cat <<'EOF'
Usage: scripts/fresh_clone_test.sh [OPTIONS]

Verify that a clean clone of this repository can be set up, started, seeded
with fictional demo data, and pass the full e2e suite from scratch.

Steps:
  1. git clone the source into an empty work directory
  2. make setup (copies .env.dev.example to .env, frozen uv sync + npm ci)
  3. start the dev stack detached (compose.yaml + compose.dev.yaml), wait
     for http://localhost:3000/healthz
  4. apply migrations and run manage.py seed_demo through the app service
     (combined web + worker runner; development/test only; fictional data)
  5. tear down the dev stack so localhost:3000 is free
  6. make e2e-deps (Playwright Chromium + OS dependencies)
  7. make e2e (scripts/e2e.sh starts its own test/e2e stack and Playwright)

Teardown and cleanup:
  - The EXIT trap always attempts `docker compose ... down` for both stacks.
  - A teardown failure is reported and overrides a successful run (exit != 0).
  - Dev-stack logs are saved into the work directory when a step fails.
  - An auto-created temporary work directory is kept on failure for diagnosis
    and removed on success; a --workdir directory is never deleted.

Options:
  --source PATH_OR_URL  Git repository path or URL to clone
                        (default: FRESH_CLONE_SOURCE or this repo root)
  --ref REF             Optional branch, tag or commit to check out after clone
                        (default: cloned HEAD)
  --workdir DIR         Empty directory to clone into (refused if non-empty,
                        inside/containing the source repo, or unsafe)
                        (default: new mktemp -d directory)
  --keep-workdir        Keep an auto-created work directory even on success
  -h, --help            Show this help and exit

Environment:
  FRESH_CLONE_SOURCE        Default for --source
  FRESH_CLONE_REF           Default for --ref
  FRESH_CLONE_PROJECT       Base Compose project name (lowercase letters,
                            digits, '-' and '_'; default generated per run)
  TMPDIR                    Parent directory for auto-created work directories

Requirements:
  git, make, curl, Docker Engine with Compose v2, uv, Node.js 24 with npm on
  PATH (or documented host-provisioned .tools/ toolchain in the source tree;
  tools are never copied into the clone). Port 3000 must be free. PostgreSQL is
  required (consolidated PostgreSQL-only target; ADR 0041 decision 4): the
  dev/e2e stacks use the Compose db service and local backend tests use
  `make test-db-up`.

Safety:
  - Refuses a workdir inside, equal to, or containing the source/script repo.
  - Refuses a non-empty --workdir and never overwrites an existing clone.
  - Uses two isolated Compose project names and removes only those stacks.

Examples:
  scripts/fresh_clone_test.sh
  scripts/fresh_clone_test.sh --source /path/to/renovation-manager
  scripts/fresh_clone_test.sh --source https://example.invalid/repo.git --ref v1.0.0-rc1
EOF
}

usage_error() {
  printf 'fresh_clone_test: %s\n' "$*" >&2
  printf 'Run scripts/fresh_clone_test.sh --help for usage.\n' >&2
  exit 2
}

fail() {
  printf 'fresh_clone_test: ERROR: %s\n' "$*" >&2
  exit 1
}

log() {
  local line
  line="$(date -u +%Y-%m-%dT%H:%M:%SZ) [fresh-clone] $*"
  printf '%s\n' "$line"
  if [ -n "${LOG_FILE:-}" ]; then
    printf '%s\n' "$line" >>"$LOG_FILE"
  fi
}

# Run an external command while also appending its combined output to the log.
# Preserves the command's exit status under `set -euo pipefail`.
run_cmd() {
  local rc=0
  local -a statuses=()
  set +e
  "$@" 2>&1 | tee -a "$LOG_FILE"
  statuses=("${PIPESTATUS[@]}")
  rc="${statuses[0]}"
  if [ "${statuses[1]:-0}" -ne 0 ] && [ "$rc" -eq 0 ]; then
    rc="${statuses[1]}"
  fi
  set -e
  if [ "$rc" -ne 0 ]; then
    log "command failed (exit $rc): $1"
  fi
  return "$rc"
}

resolve_path() {
  local path="$1"
  if command -v realpath >/dev/null 2>&1; then
    realpath -m -- "$path"
  else
    python3 -c 'import os, sys; print(os.path.realpath(sys.argv[1]))' "$path"
  fi
}

path_is_within() {
  # $1 is equal to or inside $2
  case "$1" in
    "$2" | "$2"/*) return 0 ;;
    *) return 1 ;;
  esac
}

# --- argument parsing ------------------------------------------------------
SOURCE="${FRESH_CLONE_SOURCE:-$REPO_ROOT}"
REF="${FRESH_CLONE_REF:-}"
WORKDIR_ARG=""
WORKDIR_PROVIDED=0
KEEP_WORKDIR=0

while [ "$#" -gt 0 ]; do
  case "$1" in
    --source)
      [ "$#" -ge 2 ] || usage_error "--source requires a value"
      SOURCE="$2"
      shift 2
      ;;
    --source=*)
      SOURCE="${1#*=}"
      shift
      ;;
    --ref)
      [ "$#" -ge 2 ] || usage_error "--ref requires a value"
      REF="$2"
      shift 2
      ;;
    --ref=*)
      REF="${1#*=}"
      shift
      ;;
    --workdir)
      [ "$#" -ge 2 ] || usage_error "--workdir requires a value"
      WORKDIR_ARG="$2"
      WORKDIR_PROVIDED=1
      shift 2
      ;;
    --workdir=*)
      WORKDIR_ARG="${1#*=}"
      WORKDIR_PROVIDED=1
      shift
      ;;
    --keep-workdir)
      KEEP_WORKDIR=1
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      usage_error "unknown argument: $1"
      ;;
  esac
done

[ -n "$SOURCE" ] || usage_error "--source must not be empty"
[ -n "$WORKDIR_ARG" ] || [ "$WORKDIR_PROVIDED" = 0 ] || usage_error "--workdir must not be empty"

# --- state and cleanup trap ------------------------------------------------
WORKDIR=""
WORKDIR_SET=0
AUTO_WORKDIR=0
CLONE_DIR=""
LOG_FILE=""
SOURCE_REAL=""
SOURCE_IS_LOCAL=0
DEV_PROJECT=""
E2E_PROJECT=""
DEV_UP_ATTEMPTED=0
E2E_ATTEMPTED=0
DEV_COMPOSE=()
E2E_COMPOSE=()

dev_compose() {
  COMPOSE_PROJECT_NAME="$DEV_PROJECT" "${DEV_COMPOSE[@]}" "$@"
}

e2e_compose() {
  COMPOSE_PROJECT_NAME="$E2E_PROJECT" "${E2E_COMPOSE[@]}" "$@"
}

capture_dev_logs() {
  [ "$DEV_UP_ATTEMPTED" = 1 ] || return 0
  [ "$WORKDIR_SET" = 1 ] || return 0
  local out="$WORKDIR/dev-stack-logs.txt"
  if dev_compose logs --no-color --tail=200 >"$out" 2>&1; then
    printf '[fresh-clone] saved dev stack logs to %s\n' "$out"
  else
    printf '[fresh-clone] warning: could not capture dev stack logs\n' >&2
  fi
}

cleanup() {
  local status=$?
  local rc
  trap - EXIT INT TERM
  set +e
  if [ "$status" -ne 0 ]; then
    printf '[fresh-clone] FAILED (exit %s); tearing down stacks\n' "$status" >&2
    capture_dev_logs
  fi
  if [ "$DEV_UP_ATTEMPTED" = 1 ]; then
    if dev_compose down --remove-orphans --volumes; then
      printf '[fresh-clone] dev stack torn down\n'
      DEV_UP_ATTEMPTED=0
    else
      rc=$?
      printf '[fresh-clone] ERROR: teardown failed: dev docker compose down exited %s; containers may still be running\n' "$rc" >&2
      if [ "$status" -eq 0 ]; then
        status=1
      fi
    fi
  fi
  if [ "$E2E_ATTEMPTED" = 1 ]; then
    if e2e_compose down --remove-orphans --volumes; then
      printf '[fresh-clone] e2e stack inspected/torn down\n'
      E2E_ATTEMPTED=0
    else
      rc=$?
      printf '[fresh-clone] ERROR: teardown failed: e2e docker compose down exited %s; containers may still be running\n' "$rc" >&2
      if [ "$status" -eq 0 ]; then
        status=1
      fi
    fi
  fi
  if [ "$WORKDIR_SET" = 1 ]; then
    if [ "$status" -eq 0 ] && [ "$AUTO_WORKDIR" = 1 ] && [ "$KEEP_WORKDIR" = 0 ]; then
      case "$WORKDIR" in
        */renovation-fresh-clone.*)
          if rm -rf -- "$WORKDIR"; then
            printf '[fresh-clone] removed temporary workdir %s\n' "$WORKDIR"
          else
            printf '[fresh-clone] ERROR: failed to remove temporary workdir %s\n' "$WORKDIR" >&2
            status=1
          fi
          ;;
        *)
          printf '[fresh-clone] ERROR: refusing to remove unexpected workdir %s\n' "$WORKDIR" >&2
          status=1
          ;;
      esac
    else
      printf '[fresh-clone] kept workdir %s (log: %s)\n' "$WORKDIR" "$LOG_FILE"
    fi
  fi
  exit "$status"
}

trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

# --- source and workdir validation ----------------------------------------
resolve_source() {
  if [ -d "$SOURCE" ]; then
    SOURCE_REAL="$(cd -- "$SOURCE" && pwd -P)"
    git -C "$SOURCE_REAL" rev-parse --git-dir >/dev/null 2>&1 ||
      fail "source is not a git repository: $SOURCE_REAL"
    SOURCE_IS_LOCAL=1
  elif [ -e "$SOURCE" ]; then
    fail "source exists but is not a directory: $SOURCE"
  else
    case "$SOURCE" in
      *://* | *@*:*) ;;
      *) fail "source is not a local directory or git URL: $SOURCE" ;;
    esac
    SOURCE_IS_LOCAL=0
  fi
}

validate_workdir_path() {
  local wd="$1"
  local home_real=""
  [ -n "$wd" ] || fail "workdir must not be empty"
  [ "$wd" != "/" ] || fail "refusing to use / as workdir"
  if [ -n "${HOME:-}" ]; then
    home_real="$(resolve_path "$HOME")"
    [ "$wd" != "$home_real" ] || fail "refusing to use HOME as workdir"
  fi
  if [ "$SOURCE_IS_LOCAL" = 1 ]; then
    if path_is_within "$wd" "$SOURCE_REAL"; then
      fail "refusing workdir inside/equal to the source repository: $wd"
    fi
    if path_is_within "$SOURCE_REAL" "$wd"; then
      fail "refusing workdir that contains the source repository: $wd"
    fi
  fi
  if path_is_within "$wd" "$REPO_ROOT"; then
    fail "refusing workdir inside/equal to the script repository: $wd"
  fi
  if path_is_within "$REPO_ROOT" "$wd"; then
    fail "refusing workdir that contains the script repository: $wd"
  fi
}

prepare_workdir() {
  if [ "$WORKDIR_PROVIDED" = 1 ]; then
    WORKDIR="$(resolve_path "$WORKDIR_ARG")"
    validate_workdir_path "$WORKDIR"
    if [ -e "$WORKDIR" ]; then
      [ -d "$WORKDIR" ] || fail "--workdir exists and is not a directory: $WORKDIR"
      if [ -n "$(find "$WORKDIR" -mindepth 1 -maxdepth 1 -print -quit 2>/dev/null)" ]; then
        fail "--workdir must be empty: $WORKDIR"
      fi
    else
      mkdir -p -- "$WORKDIR" || fail "could not create workdir: $WORKDIR"
    fi
  else
    WORKDIR="$(mktemp -d "${TMPDIR:-/tmp}/renovation-fresh-clone.XXXXXX")"
    WORKDIR="$(resolve_path "$WORKDIR")"
    AUTO_WORKDIR=1
    WORKDIR_SET=1
    validate_workdir_path "$WORKDIR"
  fi
  WORKDIR_SET=1
  LOG_FILE="$WORKDIR/fresh_clone_test.log"
  : >"$LOG_FILE"
  if [ -e "$WORKDIR/renovation-manager" ]; then
    fail "clone target already exists in workdir: $WORKDIR/renovation-manager"
  fi
}

# --- toolchain and preflight ----------------------------------------------
ensure_host_tools() {
  local extra=""
  if ! command -v uv >/dev/null 2>&1 && [ -x "$REPO_ROOT/.tools/bin/uv" ]; then
    extra="$REPO_ROOT/.tools/bin"
    log "using host-provisioned uv from source .tools (not copied into the clone)"
  fi
  if ! command -v node >/dev/null 2>&1 && [ -x "$REPO_ROOT/.tools/node/bin/node" ]; then
    extra="${extra:+$extra:}$REPO_ROOT/.tools/node/bin"
    log "using host-provisioned Node from source .tools (not copied into the clone)"
  fi
  if [ -n "$extra" ]; then
    PATH="$PATH:$extra"
    export PATH
  fi
}

require_tools() {
  local missing=0
  local cmd
  for cmd in git make curl docker uv node npm; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
      printf 'fresh_clone_test: ERROR: required tool not found on PATH: %s\n' "$cmd" >&2
      missing=1
    fi
  done
  if [ "$missing" -ne 0 ]; then
    fail "required tools missing (see README prerequisites and scripts/preflight.sh)"
  fi
  if ! docker compose version >/dev/null 2>&1; then
    fail "Docker Compose v2 plugin is required (docker compose version failed)"
  fi
  if ! docker info >/dev/null 2>&1; then
    fail "Docker daemon is not available (docker info failed)"
  fi
}

validate_project_name() {
  case "$1" in
    '' | *[!a-z0-9_-]*)
      usage_error "FRESH_CLONE_PROJECT must contain only lowercase letters, digits, '-' or '_'"
      ;;
  esac
}

setup_projects() {
  local run_id
  run_id="$(date -u +%Y%m%d%H%M%S)-$$"
  local base="${FRESH_CLONE_PROJECT:-renovation-fresh-clone-$run_id}"
  validate_project_name "$base"
  DEV_PROJECT="${base}-dev"
  E2E_PROJECT="${base}-e2e"
}

init_compose() {
  DEV_COMPOSE=(
    docker compose
    --project-directory "$CLONE_DIR"
    --env-file "$CLONE_DIR/.env"
    -f "$CLONE_DIR/compose.yaml"
    -f "$CLONE_DIR/compose.build.yaml"
    -f "$CLONE_DIR/compose.dev.yaml"
  )
  E2E_COMPOSE=(
    docker compose
    --project-directory "$CLONE_DIR"
    --env-file "$CLONE_DIR/.env"
    -f "$CLONE_DIR/compose.yaml"
    -f "$CLONE_DIR/compose.test.yaml"
    -f "$CLONE_DIR/compose.e2e.yaml"
  )
}

wait_for_health() {
  local url="$1"
  local attempts="${2:-60}"
  local delay="${3:-5}"
  local i=0
  until curl -fsS --max-time 5 "$url" >/dev/null 2>&1; do
    i=$((i + 1))
    if [ "$i" -ge "$attempts" ]; then
      log "ERROR: $url did not become healthy after $attempts attempts"
      return 1
    fi
    sleep "$delay"
  done
  log "health check passed: $url"
}

teardown_dev() {
  [ "$DEV_UP_ATTEMPTED" = 1 ] || return 0
  log "stopping dev stack (Compose project $DEV_PROJECT)"
  if run_cmd dev_compose down --remove-orphans --volumes; then
    DEV_UP_ATTEMPTED=0
    log "dev stack torn down"
  else
    local rc=$?
    log "ERROR: dev stack teardown failed (exit $rc); not masking failure"
    return "$rc"
  fi
}

# --- main -----------------------------------------------------------------
setup_projects
resolve_source
prepare_workdir
ensure_host_tools
require_tools

log "fresh-clone verification starting (workdir: $WORKDIR)"
if [ "$SOURCE_IS_LOCAL" = 1 ]; then
  log "source repository: $SOURCE_REAL"
  if [ -n "$(git -C "$SOURCE_REAL" status --porcelain 2>/dev/null)" ]; then
    log "warning: source working tree has uncommitted/untracked changes; only committed HEAD is cloned"
  fi
else
  log "source repository: remote URL"
fi

log "phase 1/7: cloning repository"
if [ "$SOURCE_IS_LOCAL" = 1 ]; then
  run_cmd git clone --quiet --no-local "$SOURCE_REAL" "$WORKDIR/renovation-manager"
else
  run_cmd git clone --quiet "$SOURCE" "$WORKDIR/renovation-manager"
fi
CLONE_DIR="$WORKDIR/renovation-manager"

if [ -n "$REF" ]; then
  run_cmd git -C "$CLONE_DIR" checkout --quiet "$REF"
fi

for forbidden in .env .tools backend/.venv frontend/node_modules; do
  if [ -e "$CLONE_DIR/$forbidden" ]; then
    fail "fresh clone unexpectedly contains $forbidden: $CLONE_DIR/$forbidden"
  fi
done
if [ -n "$(git -C "$CLONE_DIR" status --porcelain)" ]; then
  fail "fresh clone working tree is not clean after checkout"
fi
CLONE_COMMIT="$(git -C "$CLONE_DIR" rev-parse HEAD)"
log "cloned commit: $CLONE_COMMIT"
init_compose

log "phase 2/7: make setup"
run_cmd make -C "$CLONE_DIR" setup
if [ ! -f "$CLONE_DIR/.env" ]; then
  fail "make setup did not create .env from .env.dev.example"
fi
if ! grep -Eq '^DATABASE_URL=postgres(ql)?://' "$CLONE_DIR/.env"; then
  fail "make setup .env is not PostgreSQL-only (ADR 0041 decision 4): expected DATABASE_URL=postgres://..."
fi
log "PostgreSQL-only .env verified (ADR 0041 decision 4)"

log "phase 3/7: building frontend static export + starting dev stack detached (compose.yaml + compose.dev.yaml, project $DEV_PROJECT)"
run_cmd make -C "$CLONE_DIR" frontend-build
DEV_UP_ATTEMPTED=1
run_cmd dev_compose up -d --build
log "waiting for http://localhost:3000/healthz"
wait_for_health "http://localhost:3000/healthz" 60 5

log "phase 4/7: applying migrations and seeding fictional demo data"
run_cmd dev_compose exec -T app python manage.py migrate --noinput
run_cmd dev_compose exec -T app python manage.py seed_demo

log "phase 5/7: tearing down dev stack before e2e"
teardown_dev

log "phase 6/7: installing Playwright browser dependencies (make e2e-deps)"
run_cmd make -C "$CLONE_DIR" e2e-deps

log "phase 7/7: running full e2e suite (make e2e, project $E2E_PROJECT)"
E2E_ATTEMPTED=1
export COMPOSE_PROJECT_NAME="$E2E_PROJECT"
run_cmd make -C "$CLONE_DIR" e2e

log "fresh-clone verification PASSED (commit $CLONE_COMMIT)"
