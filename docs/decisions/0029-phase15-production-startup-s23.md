# ADR 0029 — Phase 15 production startup fail-closed (S23)

Status: Accepted (2026-12-16; updated after final review B1/B2).
Scope: Production startup validation for backend, worker, beat and
worker-imports (plan §12.3, §11.2 S23, §15). Closes the review B1/B11 gaps, the
final-review B1 (role-aware media checks) and B2 (production-settings gate)
fixes, and the earlier PROGRESS deferral of the capability-map check at startup.

## Context

`config/checks.py` defines production system checks, but gunicorn does not run
Django system checks, the WSGI and Celery loaders run none, and
`/api/v1/health/ready` only adds the media-marker probe in production. A
production process can therefore start and serve with a stub scanner, weak or
placeholder secret, wildcard hosts or an unchecked media marker. The production
example also contains a 50+ character placeholder that is not in the rejected
placeholder list. The plan requires production processes to run the checks at
startup and CI to run `manage.py check --deploy`.

## Decisions

1. **Single fail-closed entrypoint.** Add one production startup entrypoint
   (`backend/entrypoint.sh`) used by the Docker image and all production
   application services: backend (gunicorn), `worker`, `beat` and
   `worker-imports`. Before `exec`ing the requested command, it runs
   `python manage.py check --tag production --fail-level ERROR` (including the
   capability-map system check from `projects/checks.py`) whenever
   `APP_ENV=production` **or** `DJANGO_SETTINGS_MODULE=config.settings.production`.
   The settings-module condition means production settings cannot start
   unchecked when `APP_ENV` is unset or inherited as another value.
   `config/settings/production.py` forces `APP_ENV = "production"` and, when
   SMTP (`EMAIL_HOST`) is not configured, forces a non-console email backend
   (`locmem`, `EMAIL_CONFIGURED=False`) regardless of the base-settings
   evaluation order. A non-zero check prevents the process from starting and no
   secret values are printed. Development, test and e2e keep their existing
   startup path and remain green. Compose and S22 tests assert every production
   backend process uses this entrypoint; separate ad-hoc WSGI/Celery startup
   checks are not used as a second mechanism.
2. **Role-aware media checks (`APP_SERVICE_ROLE`).** Services declare their role
   through the `APP_SERVICE_ROLE` environment variable (`backend`, `worker`,
   `beat` or `worker-imports`; default `backend` in `config/settings/base.py`,
   set explicitly per service in `compose.yaml`). Only `beat` and
   `worker-imports` — the services with no mounted media volume by design
   (ADR 0033) — are exempt from the media marker/writability checks
   (`core.E010`/`core.E012`). Every other production check (`E001`–`E009`,
   `E011`, capability map) is still enforced for all roles, including the exempt
   roles. An unset, empty, unknown or case-variant role (for example `BEAT`,
   `imports`) is treated as non-exempt and fails closed on the media checks.
3. **Rejected production configurations.** The production-tagged checks fail
   with clear messages when:
   - `DEBUG` is on;
   - `DJANGO_SECRET_KEY` is missing, shorter than 50 characters, or a known
     placeholder (including the placeholder currently in
     `deploy/examples/env.production.example`, or that example is changed to a
     value caught by the placeholder list);
   - `DJANGO_ALLOWED_HOSTS` is empty or contains `*`;
   - `PUBLIC_APP_URL` is not `https://`;
   - `SCAN_BACKEND` is not `clamav`;
   - the media marker file is missing or not writable (for non-exempt roles);
   - `DATABASE_URL` or `REDIS_URL` is missing;
   - the secure CSRF/session cookie checks (E007–E009) fail;
   - the capability-map system check fails.
   Because `config/settings/production.py` hard-codes `DEBUG = False`, the DEBUG
   condition is covered both by the check function under production-shaped
   settings and by settings-module behavior in tests. Production settings also
   force `APP_ENV="production"` so the readiness media-marker probe and email
   wiring cannot fall back to development semantics.
4. **Health readiness remains an availability probe.** `/api/v1/health/ready`
   continues to report only `200`/`503` with `{"status": "ok"|"unavailable"}`
   for database, Redis and (in production) the media marker. It does not replace
   startup validation and does not expose configuration failure reasons. A
   process that fails the startup gate never serves traffic or reports ready.
5. **CI production/deploy check.** Add a make target (for example
   `check-production`) that runs the production-tagged check and
   `python manage.py check --deploy --fail-level ERROR` against a synthetic,
   non-secret CI-only production-shaped environment (valid-length non-placeholder
   secret, `https://example.invalid`, valid hosts, `SCAN_BACKEND=clamav`, a
   temporary media marker, dummy database/Redis URLs). Django deploy warnings are
   shown; `ERROR` fails the target. CI calls the make target only.
6. **Tests.** Add named `test_s23_*` tests for each rejection condition, a
   healthy production configuration that passes, a production-example placeholder
   rejection test, and subprocess/entrypoint refusal tests proving the process
   exits non-zero before the wrapped command starts. Role tests cover
   `backend`/`worker` requiring the media marker, `beat`/`worker-imports`
   skipping only `E010`/`E012` while still refusing other bad settings, and
   unset/empty/unknown/case-variant roles failing closed. Production-settings
   tests cover `APP_ENV` unset and `APP_ENV=development`, asserting forced
   production semantics and entrypoint refusal. No test prints or commits real
   secrets.

## Consequences

Misconfigured production containers — including services launched with
production settings but an unset/other `APP_ENV` — fail closed at startup
instead of serving with unsafe settings. Operators must set a real secret,
non-wildcard hosts, `SCAN_BACKEND=clamav`, database/Redis URLs and (for
media-using roles) the media marker before starting. `beat` and `worker-imports`
start without a media volume while still enforcing every other production check;
an unknown or missing role never bypasses the media checks. Development/test/e2e
behavior is unchanged, and the Phase 2 note deferring the capability-map startup
check is closed.
