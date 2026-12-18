#!/bin/sh
# Production fail-closed startup gate (S23, ADR 0029) plus first-boot
# bootstrap/secret ordering (ADR 0041 decision 8, ADR 0044, ADR 0050).
#
# Production semantics apply when APP_ENV=production OR production settings are
# selected, so an unset/other APP_ENV cannot bypass the gate. Development,
# test and e2e keep their existing startup path, except that the normal dev
# runner launch auto-runs the stdlib preflight and migrations (ADR 0053).
#
# First-boot sequence for backend/app when RUN_BOOTSTRAP=true (the combined
# web+worker app runner starts both children only after this single sequence;
# the optional importer never bootstraps and still runs its own checks):
#   1. preflight resolves/generates the secret key and creates /data layout +
#      media marker BEFORE any settings/production check is evaluated;
#   2. manage.py bootstrap (dirs, lock, migrations, bootstrap admin);
#   3. manage.py check --tag production --fail-level ERROR;
#   4. exec the service command (app: python runner.py).
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-}"
DATA_DIR_VALUE="${DATA_DIR:-/data}"
ROLE="${APP_SERVICE_ROLE:-backend}"
RUN_BOOTSTRAP_VALUE="${RUN_BOOTSTRAP:-false}"

PRODUCTION=0
if [ "${APP_ENV:-}" = "production" ] || [ "$SETTINGS_MODULE" = "config.settings.production" ]; then
    PRODUCTION=1
fi

# Development-only default-runner auto-migrate (ADR 0053). Test/e2e and
# operator commands keep their existing startup path.
DEVELOPMENT=0
if [ "$PRODUCTION" != "1" ]; then
    if [ "${APP_ENV:-}" = "development" ] || [ "$SETTINGS_MODULE" = "config.settings.development" ]; then
        DEVELOPMENT=1
    fi
fi

is_runner_command() {
    [ "$#" -eq 2 ] || return 1
    case "$1" in
        python|python3|python3.*|*/python|*/python3|*/python3.*)
            ;;
        *)
            return 1
            ;;
    esac
    case "$2" in
        runner.py|./runner.py|*/runner.py)
            return 0
            ;;
        *)
            return 1
            ;;
    esac
}

resolve_generated_key_file() {
    if [ -z "${DJANGO_SECRET_KEY:-}" ] && [ -z "${DJANGO_SECRET_KEY_FILE:-}" ] \
        && [ -f "$DATA_DIR_VALUE/secrets/secret_key" ]; then
        DJANGO_SECRET_KEY_FILE="$DATA_DIR_VALUE/secrets/secret_key"
        export DJANGO_SECRET_KEY_FILE
    fi
}

# Operator CLI verbs that must run even on a fresh/partial stack where the S23
# production checks or bootstrap preflight/bootstrap would otherwise block
# startup (Phase 4A, ADR 0045). Only an explicit `manage.py <verb>` invocation
# matches; no listener process is bypassed.
is_manage_py() {
    case "$1" in
        manage.py|*/manage.py)
            return 0
            ;;
        *)
            return 1
            ;;
    esac
}

is_operator_maintenance_command() {
    for arg in "$@"; do
        if is_manage_py "$arg"; then
            next=0
            for candidate in "$@"; do
                if [ "$next" = "1" ]; then
                    case "$candidate" in
                        restore_bundle|maintenance_mode|backup_bundle|backup_verify|backup_status|backup_prune)
                            return 0
                            ;;
                        *)
                            return 1
                            ;;
                    esac
                fi
                if [ "$candidate" = "$arg" ]; then
                    next=1
                fi
            done
            return 1
        fi
    done
    return 1
}

IS_OPERATOR=0
if is_operator_maintenance_command "$@"; then
    IS_OPERATOR=1
fi

if [ "$PRODUCTION" = "1" ]; then
    if [ "$IS_OPERATOR" = "1" ]; then
        echo "entrypoint: operator backup/restore/maintenance command; skipping bootstrap preflight/bootstrap and deferring S23 production checks to the command" >&2
    else
        case "$RUN_BOOTSTRAP_VALUE" in
            1|true|TRUE|yes|on)
                case "$ROLE" in
                    backend|app)
                        PYTHONPATH="$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}" \
                            python -m apps.core.bootstrap_preflight
                        resolve_generated_key_file
                        python "$SCRIPT_DIR/manage.py" bootstrap --noinput
                        ;;
                    *)
                        echo "entrypoint: RUN_BOOTSTRAP ignored for role '$ROLE' (only backend/app run bootstrap)" >&2
                        ;;
                esac
                ;;
            *)
                :
                ;;
        esac
    fi
    resolve_generated_key_file
    if [ "$IS_OPERATOR" != "1" ]; then
        python "$SCRIPT_DIR/manage.py" check --tag production --fail-level ERROR
    fi
fi

# Development default-runner pre-exec path (ADR 0053): run the shared stdlib
# preflight (data layout + media marker; secret-key file only if neither key env
# nor file is supplied) and apply migrations before the fail-together runner
# starts web/worker. Explicit manage.py/operator commands and non-runner
# commands are never hijacked; test and importer roles are unchanged. No
# production bootstrap/admin/backup actions run in development. set -e makes
# any failure abort before exec.
if [ "$PRODUCTION" != "1" ] && [ "$DEVELOPMENT" = "1" ] && is_runner_command "$@"; then
    case "$RUN_BOOTSTRAP_VALUE" in
        1|true|TRUE|yes|on)
            case "$ROLE" in
                backend|app)
                    echo "entrypoint: development startup; running bootstrap preflight and migrations" >&2
                    PYTHONPATH="$SCRIPT_DIR${PYTHONPATH:+:$PYTHONPATH}" \
                        python -m apps.core.bootstrap_preflight
                    python "$SCRIPT_DIR/manage.py" migrate --noinput
                    ;;
                *)
                    echo "entrypoint: RUN_BOOTSTRAP ignored for role '$ROLE' (only backend/app run bootstrap)" >&2
                    ;;
            esac
            ;;
        *)
            :
            ;;
    esac
fi

exec "$@"
