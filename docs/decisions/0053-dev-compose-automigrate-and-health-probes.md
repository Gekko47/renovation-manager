# ADR 0053 — Dev Compose startup auto-migrate and fail-closed public health probes

Status: Accepted for implementation (2026-12-18).

Scope: the local development Compose stack (`make up`: `compose.yaml` +
`compose.build.yaml` + `compose.dev.yaml`) after the consolidation runtime moved
to the combined `app` runner and PostgreSQL-backed queue/cache (ADR 0046/0050),
and the public health probes (`/healthz`, `/api/v1/health/live`,
`/api/v1/health/ready` and the slash variants). Production startup/checks and
all non-health endpoints keep their existing authentication, throttling,
permissions and access-control posture; the public health probes intentionally
bypass DRF authentication/throttling and session/password-required checks as
described in §2. The S01 public endpoint set is unchanged.

## Context and root cause

- `make up` (`Makefile`) runs `make frontend-build` and then
  `docker compose -f compose.yaml -f compose.build.yaml -f compose.dev.yaml up --build`.
  It never applied migrations to a fresh dev database.
- `backend/entrypoint.sh` set `PRODUCTION=1` only for `APP_ENV=production` or
  `DJANGO_SETTINGS_MODULE=config.settings.production`; the stdlib preflight,
  bootstrap, migrate and production-check block lives inside that production
  branch, so development fell straight through to `exec "$@"`.
- `backend/runner.py` starts Gunicorn plus the Procrastinate `default` worker
  immediately. Against an unmigrated database the worker failed
  (`function procrastinate_prune_stalled_workers_v1 ... does not exist`), the
  runner terminated Gunicorn, and `restart: unless-stopped` restart-looped
  `app`.
- During the brief Gunicorn windows, requests reached missing tables:
  `SessionTimeoutMiddleware` evaluated lazy `request.user`/session and hit
  `django_session`; `/api/v1/health/live` and `/api/v1/health/ready` still used
  DRF's default session authentication and `AtomicDatabaseCache` throttling,
  which hit the missing `renovation_cache` table, so probes/auth flows returned
  500 `server_error` instead of liveness 200/readiness 503.
- E2E and fresh-clone verification masked this: `scripts/e2e.sh` runs
  `compose run --rm --no-deps app python manage.py migrate --noinput` and
  `scripts/fresh_clone_test.sh` migrates manually after boot. The earlier
  `make up`/fresh-clone observations were pre-consolidation or post-boot
  explicit migrations; the post-consolidation `make up` fresh-boot path was not
  verified locally until this change. Those historical observations remain
  historical evidence and are not proof that fresh `make up` auto-migrated.

## Decisions

### 1. Guarded development-only startup preflight + migrate (entrypoint)

`backend/entrypoint.sh` keeps the production branch, operator-command skips,
S23 production checks and secret-ordering behavior exactly intact, and adds a
development-only pre-exec path that runs only when all of the following hold:

- not production (`APP_ENV != production` and settings are not production);
- development mode (`APP_ENV=development` or
  `DJANGO_SETTINGS_MODULE=config.settings.development`);
- `RUN_BOOTSTRAP` is truthy (`1|true|TRUE|yes|on`); and
- the command is the normal runner launch (exactly `python`/`python3`
  executable plus `runner.py`) and the role is `app`/`backend` (unknown/other
  roles, including `importer`, are ignored with a warning).

It runs the shared stdlib preflight (`python -m apps.core.bootstrap_preflight`:
`/data` layout + media marker, and shared key-file behavior only if neither a
key env nor key file is supplied) and then
`python "$SCRIPT_DIR/manage.py" migrate --noinput` before `exec "$@"`. `set -e`
ensures any preflight/migration failure exits non-zero before Gunicorn or the
worker starts (fail closed). Development does not run production bootstrap
admin/credential generation, backup or ownership/chown actions. Explicit
`manage.py`/operator commands and non-runner commands are never hijacked;
`APP_ENV=test`/e2e and the optional `importer` remain unchanged.

`compose.dev.yaml` explicitly sets `RUN_BOOTSTRAP: "true"` for `app` so the dev
contract is visible in raw and rendered Compose. The base `app` default is also
`true`; the `importer` remains `false`.

### 2. Public health probes fail closed without session/cache/schema

- `apps/core/middleware.py` exposes `is_public_health_path()` matching exactly
  `/healthz`, `/api/v1/health/live`, `/api/v1/health/live/`,
  `/api/v1/health/ready`, `/api/v1/health/ready/` (no prefix/wildcard matching).
- `SessionTimeoutMiddleware` and `PasswordChangeRequiredMiddleware` return
  through without evaluating the lazy user/session for those exact paths, so a
  stale `sessionid` cookie or a missing `django_session` table cannot turn a
  probe into 500. This does not exempt any non-health route or change auth
  rules elsewhere.
- All four DRF health views (`health_live`, `health_live_slash`,
  `health_ready`, `health_ready_slash`) set `authentication_classes([])` and
  `throttle_classes([])` while keeping `permission_classes([AllowAny])` and
  the public schema (`auth=[]`). `/healthz` remains the plain Django liveness
  alias. `/api/v1/health/ready` keeps its DB + pending-migration + production
  media-marker checks, catches connection/migration errors, and returns the
  documented `503 {"status":"unavailable"}` envelope; `/healthz` and
  `/api/v1/health/live` remain `200 {"status":...}` liveness checks.
- Default authentication/throttling, permissions, public endpoint set and all
  other routes are untouched. The S27 real-socket throttle tests now hit the
  public default-throttled `/api/v1/auth/csrf/` endpoint (HTTP 204) instead of
  `/api/v1/health/live/`, because health probes are intentionally unthrottled;
  the trusted-proxy client-IP, spoof-resistance, 429 and bucket-isolation
  assertions remain the same.

### 3. Tests and docs

- Added `backend/tests/infra/test_entrypoint_dev_startup.py` for the dev
  preflight→migrate→runner order, operator/manage.py/non-runner/importer/test/
  `RUN_BOOTSTRAP=false` skips, preflight and migration failure aborting before
  runner exec, production startup not running dev auto-migrate, and the static
  script guard.
- Added `backend/tests/security/test_health_probe_resilience.py` for the exact
  path helper, empty DRF auth/throttle on all health views, and `/healthz` 200 /
  `/live` 200 / `/ready` 503 with missing `django_session`, cache methods and
  `django_migrations`, no session/cache calls and stale session cookies, plus
  DB connection failure. These tests have no `test_sNN_*` names, so the
  canonical S01–S45 register counts/rows are unchanged.
- Extended `backend/tests/infra/test_compose_render.py` dev raw/rendered
  assertions (`APP_ENV`, settings, app `RUN_BOOTSTRAP=true`, importer false).
- Added this ADR; updated README dev-stack instructions, `docs/TESTING.md`,
  `docs/PROGRESS.md` and `CHANGELOG.md` with observed results and the masking
  history.

## Verification (observed 2026-12-18, working tree before commit)

- Targeted suites (PostgreSQL via `make test-db-up`): entrypoint dev startup +
  health probe resilience + Compose render + S23 + S27 + maintenance + health
  envelope -> **156 passed**.
- `make compose-check`, `make test-infra` **(61 passed)**, `make check-register`
  (**S01–S45, 45/45, 427 occurrences**), `make check-production`,
  `make migrations-check`, `make schema-check`, `make layers` (2 kept/0
  broken), `bash -n backend/entrypoint.sh`, `git diff --check` -> exit 0.
- Isolated fresh dev Compose project `rm-devfix-verify-2202` (unique name,
  `--env-file .env.dev.example`, fresh named volumes, no contact with the
  existing test DB or user volumes): `app` auto-ran preflight + all migrations
  before the runner, became **healthy** with **RestartCount=0**, and returned
  `/` SPA HTML 200 (title `Renovation Manager`), `/healthz` 200,
  `/api/v1/health/live` 200 and `/api/v1/health/ready` 200; DB table check
  found `django_session`, `renovation_cache`, `procrastinate_jobs`. An
  unmigrated one-off Gunicorn container returned `/healthz` 200, `/live` 200
  and `/ready` 503 `{"status":"unavailable"}` with a stale `sessionid` cookie.
  A one-off dev runner with a nonexistent DB exited 1 in migration and never
  logged `runner: started`. Project containers/volumes/network and temp files
  were torn down; the user's `renovation-test-db` was untouched.
- `make ci` -> **exit 0** (backend **2172 passed, 2 skipped**, 90.78% overall
  coverage / 98% required paths; frontend **25 files, 185 passed**; lint/mypy/
  tsc/layers/schema/compose/register/production/migrations clean; security
  PASS `entries=15 matched=15 unused=0`).

Not observed: pushed GitHub CI for this change, `make e2e` (frontend/runtime
unchanged and e2e explicitly migrates), production deployment, tag or push.
No production startup or public-set behavior was weakened; all non-health
endpoints keep their existing authentication, throttling, permissions and
access-control posture, while the public health probes intentionally bypass DRF
authentication/throttling and session/password-required checks as described in
§2. Historical tags remain untouched.
