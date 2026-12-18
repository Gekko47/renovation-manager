# ADR 0050 — Consolidation Phase 7: combined `app` runner, importer isolation and GO/GO topology

Status: Accepted for implementation (2026-12-18). Implements the Phase 7
requirements in `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` with ADR 0041
decisions 3, 5 and 6 and the accepted spike outcomes:

- Phase 5 GO: [ADR 0046](0046-consolidation-phase5-queue-spike-go.md)
  (Procrastinate on PostgreSQL + `DatabaseCache`; Redis/Celery/beat removed);
- Phase 6 GO: [ADR 0048](0048-consolidation-phase6-spike-go.md) and
  [ADR 0049](0049-consolidation-phase6b-implementation.md) (static export served
  by Django on the single app origin; Node frontend/proxy removed).

## Topology decision (four-outcome matrix row)

The Phase 5 GO × Phase 6 GO row is selected:

| Phase 5 | Phase 6 | Published port owner | Services / images shipped | Queue/cache |
|---|---|---|---|---|
| GO | GO | `app` (`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`) | `app` (Django web + Procrastinate `default` worker + static frontend) + `db` (+ optional profile-gated `importer`); single app image | Procrastinate + `DatabaseCache` (no Redis) |

The Phase 6 interim `worker` service is merged into the single `app`
container. Final release Compose services are `db`, `app` and optional
`importer` (profile `imports`). There is no `frontend`, `redis` or `beat`
service; no fallback topology is active. The NO-GO matrix rows remain
documented in the consolidation plan and are not applied.

## Decisions

### 1. Fail-together non-root runner (S39)

- `backend/runner.py` is the app container's default `CMD`. It starts exactly
  two child processes:
  - web: `gunicorn --config /app/gunicorn.conf.py config.wsgi:application`;
  - worker: `python manage.py worker --queue default --concurrency 2 --name worker`.
- The runner is not a root supervisor: it runs as the image user
  `10001:10001`, never installs suid binaries/capabilities, and Compose adds
  Docker's `init: true` for PID-1 signal forwarding/reaping. Compose sets
  `stop_grace_period: 60s`; the runner's internal grace is **55s**, leaving
  headroom to reap children and exit before Docker's forced SIGKILL.
- On child failure the runner terminates the sibling, waits the internal
  grace period, escalates to `SIGKILL` for survivors, and exits non-zero so
  Compose (`restart: unless-stopped`) restarts the container. A clean
  `SIGTERM`/`SIGINT` to the runner is forwarded to both children, waited with
  the same 55s grace, and exits zero when both children stop in time; if
  `SIGKILL` escalation was required it exits 1 (a child failing unexpectedly
  also exits non-zero).
- `backend/entrypoint.sh` keeps its existing ordering: production preflight,
  `manage.py bootstrap` (migrations, pre-migration backup, bootstrap admin)
  then `manage.py check --tag production --fail-level ERROR` run **once**
  before `exec runner.py`, so both children start after the single bootstrap.
  `RUN_BOOTSTRAP` remains honoured only for `backend`/`app`.
- The app container remains non-root, read-only root filesystem, `cap_drop:
  [ALL]`, `no-new-privileges:true`, `/tmp` + `/dev/shm` tmpfs, pids/CPU/memory
  limits and the only approved loopback-default published port. Runtime
  `docker inspect` assertions (`scripts/prod_boot.sh`) verify these properties
  and that killing the `default` worker child exits/restarts the app container
  and restores health. The runner is covered by mocked unit tests plus a real
  subprocess signal/fail-together integration test.

### 2. Importer isolation and separate secret (S40)

- `importer` reuses the same image, stays profile-gated (`imports`) and off by
  default, has `init: true`, `stop_grace_period: 60s`, non-root/read-only/
  cap-drop/no-new-privileges, no `/data` or media volume, no published ports,
  and joins `private` (database) + non-internal `egress` only. It runs only
  `manage.py worker --queue imports --concurrency 1 --name importer`; the
  role-aware Procrastinate hook prevents it from registering the periodic
  deferrer, so it only consumes `imports`.
- The importer uses its own secret. `config/settings/base.py` resolves the
  key source for the active role only: for `APP_SERVICE_ROLE=importer` it
  resolves `IMPORTER_SECRET_KEY`/`IMPORTER_SECRET_KEY_FILE` (env wins;
  non-empty `_FILE` is validated 0600 fail-closed) and derives `SECRET_KEY`
  from that separate key only; it never falls back to or reads
  `DJANGO_SECRET_KEY[_FILE]`. Non-importer roles resolve only the main key and
  never read `IMPORTER_SECRET_KEY[_FILE]`, so a bad `_FILE` for one role cannot
  break the other. `config/checks.py` `core.E002` validates the importer key
  for the importer role (non-empty, ≥50 chars, non-placeholder) and emits an
  importer-specific message. Non-importer roles keep requiring the main key
  and do not require an importer key.
- Compose keeps `IMPORTER_SECRET_KEY`/`_FILE` (optional interpolation
  `${VAR:-}`, never `:?`) on the `importer` service only — never in the shared
  `x-backend-env` anchor — and blanks `DJANGO_SECRET_KEY`/`_FILE` on `importer`,
  so `app` never receives the importer key and `importer` never receives the
  main app signing key. Profile-off rendering and non-importer runs do not
  require it; the operator supplies it through `.env` or a mounted 0600 secret
  file when starting the `imports` profile. `FEATURE_URL_IMPORT` remains false
  by default.
- The importer healthcheck remains the durable queue heartbeat
  `manage.py worker_heartbeat --queue imports --max-age 900`. Named
  `test_s40_*` tests cover profile-off render, no media/ports, networks,
  command/queue, separate-secret E002 behavior and `_FILE` fail-closed paths.

### 3. Health, compatibility aliases and resources

- Canonical paths remain `/api/v1/health/live`, `/api/v1/health/ready` and the
  `/healthz` liveness alias; no `/health/ready` alias is added. Readiness
  continues to check DB + pending migrations + production media marker and
  intentionally excludes worker liveness (ADR 0047). Because `app` now owns
  the web and `default` worker children, the app Compose healthcheck runs the
  canonical `GET /api/v1/health/ready` probe **and**
  `manage.py worker_heartbeat --queue default --max-age 900`; this is the
  combined web+worker liveness gate.
- Complementing the Phase 6 rename: `COMPOSE_BACKEND_SERVICE` defaults to
  `app` and legacy `backend` maps to `app` in `scripts/_backup_common.sh`;
  named S24 tests pin both the legacy alias and unsafe-name rejection. Release,
  prod-boot, e2e, fresh-clone and security tooling operate on the single
  `APP_IMAGE`/`app` service; no `worker` service references remain in active
  scripts/Compose/tests.
- Resource limits: the combined app container runs gunicorn (2 workers × 4
  threads) plus one Procrastinate worker child. Measured Phase 5 spike data
  (worker VmRSS ≈ 63.9 MiB) plus the expected web/upload headroom set the app
  `mem_limit` to `1g` (the original plan's expected ~1 GiB) while `db` and
  `importer` stay at 512m; CPU stays `1.0`. The sandboxed decode semaphore is
  capped at `UPLOAD_DECODE_CONCURRENCY=2` and forwarded from Compose, so a
  photo batch cannot exhaust the web/worker container. The documented
  measurement path (`docs/DEPLOYMENT.md` §Consolidation Phase 7, `docs/HANDOVER.md`
  §10b) is `docker stats --no-stream app db` under a 50-photo batch when upload
  limits, decode concurrency or image contents change; no separate load script
  is required by the plan ("`scripts/load-smoke.*` or documented measurement").
  Local measurement limitations are recorded in `docs/BLOCKERS.md`/`docs/PROGRESS.md`.

## Register

S39 and S40 rows are added identically to the canonical `## 11.2` table and
`docs/SECURITY.md`; `scripts/check_register.py` `EXPECTED_IDS` becomes
S01–S40 + S42–S45 (S41 remains reserved for Phase 8) and
`backend/tests/infra/test_check_register.py` self-tests are updated. Named
`test_s39_*` and `test_s40_*` tests land in the same change.

## Consequences and risks

- A crash in either the web or worker child restarts the whole app container.
  This is the intended fail-together contract; graceful stop has a 55 s
  internal runner grace under Compose's 60 s stop grace, and a wedged child is
  killed by the runner/Compose. Supervisor status is
  inferred from container healthchecks (ready + worker heartbeat) and restart
  policy.
- Combining workers with the web process requires enough memory for both;
  the 1 GiB app limit covers the measured worker plus gunicorn/upload headroom
  and is re-measurable with the documented `docker stats` 50-photo load check.
  Decode concurrency stays capped at 2.
- Importer secret rotation is separate from the main app key; rotating the
  importer key requires restarting only the `importer` profile. Missing or
  weak importer keys fail closed at production startup.
- The legacy `backend` backup-service alias remains for operator compatibility;
  canonical documentation and tests use `app`.
