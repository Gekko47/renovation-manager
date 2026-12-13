#!/bin/sh
# Real e2e (Phase 1): test compose stack + seeded operator user + Playwright.
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$ROOT"
export PATH="$ROOT/.tools/node/bin:$ROOT/.tools/bin:$PATH"
# Absolute compose paths: cleanup must work even though the script ends in frontend/.
COMPOSE="docker compose -f $ROOT/compose.yaml -f $ROOT/compose.test.yaml -f $ROOT/compose.e2e.yaml"
E2E_EMAIL="${E2E_EMAIL:-e2e@example.com}"
E2E_PASSWORD="${E2E_PASSWORD:-e2e-password-12345}"
cleanup() {
  _status=$?
  cd "$ROOT" || exit 1
  if ! $COMPOSE down; then
    echo "e2e: cleanup failed: '$COMPOSE down' exited non-zero; e2e stack may still be running" >&2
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
$COMPOSE up -d --build
echo "e2e: waiting for frontend..."
i=0
until curl -fsS http://localhost:3000/healthz >/dev/null 2>&1; do
  i=$((i+1))
  if [ "$i" -gt 60 ]; then echo "e2e: frontend did not become healthy" >&2; $COMPOSE logs --tail=50 frontend backend; exit 1; fi
  sleep 5
done
$COMPOSE exec -T backend python manage.py migrate --noinput
if ! $COMPOSE exec -T -e E2E_PASSWORD="$E2E_PASSWORD" backend python manage.py create_user "$E2E_EMAIL" "E2E User" --password-env E2E_PASSWORD; then
  $COMPOSE exec -T -e E2E_PASSWORD="$E2E_PASSWORD" backend python manage.py set_password "$E2E_EMAIL" --password-env E2E_PASSWORD
fi
# Reruns: clear any MFA devices from a previous journey so sign-in lands on /account.
$COMPOSE exec -T -e E2E_EMAIL="$E2E_EMAIL" backend python manage.py shell -c 'import os; from apps.accounts.models import User; from django_otp.plugins.otp_totp.models import TOTPDevice; from django_otp.plugins.otp_static.models import StaticDevice; u=User.objects.get(email=os.environ["E2E_EMAIL"]); TOTPDevice.objects.filter(user=u).delete(); StaticDevice.objects.filter(user=u).delete()'
cd frontend
npx playwright install chromium >/dev/null 2>&1 || true
E2E_EMAIL="$E2E_EMAIL" E2E_PASSWORD="$E2E_PASSWORD" PLAYWRIGHT_BASE_URL=http://localhost:3000 npx playwright test
