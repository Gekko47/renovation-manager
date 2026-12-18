#!/bin/sh
# Production fail-closed startup gate (S23, ADR 0029) plus first-boot
# bootstrap/secret ordering (ADR 0041 decision 8, ADR 0044).
#
# Production semantics apply when APP_ENV=production OR production settings are
# selected, so an unset/other APP_ENV cannot bypass the gate. Development, test
# and e2e keep their existing startup path.
#
# First-boot sequence for backend/app when RUN_BOOTSTRAP=true (workers, beat
# and importer never bootstrap; they wait on the backend healthcheck/db and
# still run their own production checks):
#   1. preflight resolves/generates the secret key and creates /data layout +
#      media marker BEFORE any settings/production check is evaluated;
#   2. manage.py bootstrap (dirs, lock, migrations, bootstrap admin);
#   3. manage.py check --tag production --fail-level ERROR;
#   4. exec the service command.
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

resolve_generated_key_file() {
    if [ -z "${DJANGO_SECRET_KEY:-}" ] && [ -z "${DJANGO_SECRET_KEY_FILE:-}" ] \
        && [ -f "$DATA_DIR_VALUE/secrets/secret_key" ]; then
        DJANGO_SECRET_KEY_FILE="$DATA_DIR_VALUE/secrets/secret_key"
        export DJANGO_SECRET_KEY_FILE
    fi
}

if [ "$PRODUCTION" = "1" ]; then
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
    resolve_generated_key_file
    python "$SCRIPT_DIR/manage.py" check --tag production --fail-level ERROR
fi

exec "$@"
