#!/bin/sh
# Real e2e (Phase 1): test compose stack + seeded operator user + Playwright.
# PostgreSQL-only (ADR 0041 decision 4): compose.yaml supplies the PostgreSQL
# DATABASE_URL to the test-settings services; config.settings.test fails closed
# if it is not PostgreSQL, and the guard below verifies the container env.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"
export PATH="$ROOT/.tools/node/bin:$ROOT/.tools/bin:$PATH"
E2E_EMAIL="${E2E_EMAIL:-e2e@example.com}"
E2E_PASSWORD="${E2E_PASSWORD:-e2e-password-12345}"
# Phase 3B e2e user for the forced first-login password change journey.
E2E_CHANGE_EMAIL="${E2E_CHANGE_EMAIL:-change@example.com}"
E2E_CHANGE_PASSWORD="${E2E_CHANGE_PASSWORD:-change-password-12345}"
# Phase 6 single-origin SPA journey user (no MFA; sorts after auth.spec.ts).
E2E_SPA_EMAIL="${E2E_SPA_EMAIL:-spa@example.com}"
E2E_SPA_PASSWORD="${E2E_SPA_PASSWORD:-spa-password-12345}"

# Quote every path through a function so workspace paths with spaces work.
compose() {
  docker compose \
    -f "$ROOT/compose.yaml" \
    -f "$ROOT/compose.build.yaml" \
    -f "$ROOT/compose.test.yaml" \
    -f "$ROOT/compose.e2e.yaml" \
    "$@"
}

cleanup() {
  _status=$?
  cd "$ROOT" || exit 1
  if ! compose down; then
    echo "e2e: cleanup failed: 'docker compose ... down' exited non-zero; e2e stack may still be running" >&2
    if [ "$_status" -eq 0 ]; then
      echo "e2e: teardown failure overrides successful test run" >&2
      exit 1
    fi
    exit "$_status"
  fi
  exit "$_status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
# Migrations must run before the full stack starts: the app readiness probe
# (/api/v1/health/ready) returns 503 while migrations are pending, and the
# optional importer waits on app: service_healthy. `app` runs the combined
# web + Procrastinate default worker runner (Phase 7, ADR 0050).
compose build
compose up -d --wait db
compose run --rm --no-deps app python manage.py migrate --noinput
compose up -d
echo "e2e: waiting for single-origin app..."
i=0
until curl -fsS --max-time 5 http://localhost:3000/healthz >/dev/null 2>&1; do
  i=$((i+1))
  if [ "$i" -gt 60 ]; then echo "e2e: app did not become healthy" >&2; compose logs --tail=50 app; exit 1; fi
  sleep 5
done
compose exec -T app sh -c 'case "${DATABASE_URL:-}" in postgres://*|postgresql://*) exit 0 ;; *) echo "e2e: app DATABASE_URL must be PostgreSQL (ADR 0041 decision 4)" >&2; exit 1 ;; esac'
compose exec -T app python manage.py migrate --noinput
if compose exec -T app sh -c 'command -v node >/dev/null 2>&1'; then echo "e2e: runtime image must not contain node" >&2; exit 1; fi
if ! compose exec -T -e E2E_PASSWORD="$E2E_PASSWORD" app python manage.py create_user "$E2E_EMAIL" "E2E User" --password-env E2E_PASSWORD; then
  compose exec -T -e E2E_PASSWORD="$E2E_PASSWORD" app python manage.py set_password "$E2E_EMAIL" --password-env E2E_PASSWORD
fi
if ! compose exec -T -e E2E_PASSWORD="$E2E_SPA_PASSWORD" app python manage.py create_user "$E2E_SPA_EMAIL" "E2E SPA User" --password-env E2E_PASSWORD; then
  compose exec -T -e E2E_PASSWORD="$E2E_SPA_PASSWORD" app python manage.py set_password "$E2E_SPA_EMAIL" --password-env E2E_PASSWORD
fi
# Reruns: clear any MFA devices from a previous journey so sign-in lands on /account.
compose exec -T -e E2E_EMAIL="$E2E_EMAIL" app python manage.py shell -c 'import os; from apps.accounts.models import User; from django_otp.plugins.otp_totp.models import TOTPDevice; from django_otp.plugins.otp_static.models import StaticDevice; u=User.objects.get(email=os.environ["E2E_EMAIL"]); TOTPDevice.objects.filter(user=u).delete(); StaticDevice.objects.filter(user=u).delete()'
# Phase 3B: deterministic forced-first-login change user, reset every run.
compose exec -T -e E2E_CHANGE_EMAIL="$E2E_CHANGE_EMAIL" -e E2E_CHANGE_PASSWORD="$E2E_CHANGE_PASSWORD" app python manage.py shell -c 'import os; from apps.accounts.models import User; from django_otp.plugins.otp_totp.models import TOTPDevice; from django_otp.plugins.otp_static.models import StaticDevice; email=os.environ["E2E_CHANGE_EMAIL"].lower(); u=User.objects.filter(email=email).first(); u=u or User(email=email, display_name="Change Me"); u.email=email; u.display_name="Change Me"; u.is_active=True; u.can_create_projects=True; u.must_change_password=True; u.set_password(os.environ["E2E_CHANGE_PASSWORD"]); u.save(); TOTPDevice.objects.filter(user=u).delete(); StaticDevice.objects.filter(user=u).delete()'
cd frontend
# Never mask browser provisioning failures: CI runs make e2e-deps before this.
if ! npx playwright install chromium; then
  echo "e2e: Playwright Chromium install failed; run 'make e2e-deps' (or install Chromium) and retry" >&2
  exit 1
fi
E2E_EMAIL="$E2E_EMAIL" E2E_PASSWORD="$E2E_PASSWORD" \
  E2E_CHANGE_EMAIL="$E2E_CHANGE_EMAIL" E2E_CHANGE_PASSWORD="$E2E_CHANGE_PASSWORD" \
  E2E_SPA_EMAIL="$E2E_SPA_EMAIL" E2E_SPA_PASSWORD="$E2E_SPA_PASSWORD" \
  PLAYWRIGHT_BASE_URL=http://localhost:3000 npx playwright test
