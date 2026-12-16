#!/bin/sh
# Production fail-closed startup gate (S23, ADR 0029).
# Run production-tagged Django checks (including the capability-map check)
# before exec'ing when APP_ENV=production OR production settings are selected,
# so an unset/other APP_ENV cannot bypass the gate. Development, test and e2e
# keep their existing startup path.
set -eu

SCRIPT_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
SETTINGS_MODULE="${DJANGO_SETTINGS_MODULE:-}"

if [ "${APP_ENV:-}" = "production" ] || [ "$SETTINGS_MODULE" = "config.settings.production" ]; then
    python "$SCRIPT_DIR/manage.py" check --tag production --fail-level ERROR
fi

exec "$@"
