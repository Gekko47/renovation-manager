# ADR 0046 — Consolidation Phase 5A/5B: PostgreSQL task queue spike GO, Procrastinate + DatabaseCache adoption

Status: Accepted for implementation (2026-12-18).

Scope: Consolidation Phase 5A/5B under
`docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` and ADR 0041 decisions 4/5/6.
Records the time-boxed P5 spike outcome (**GO**), the observed PoC evidence,
the enumerated task entry points, and the implementation decisions for the
Phase 5A/5B work. Adds conditional register ID **S42** (Phase 5 GO only) to
the canonical register/`docs/SECURITY.md`/`scripts/check_register.py` together
with named `test_s42_*` tests.

## Decision

**P5 spike result: GO** to replace Celery/Redis/beat with **Procrastinate
3.12.0** (PostgreSQL-backed queue, `procrastinate[django]==3.12` range pinned
to 3.12.0 in the lockfile) and **Django `DatabaseCache`** (extended with an
atomic backend) for cache/throttles.

Time-box: P5-T0 one day total. Procrastinate was evaluated first and satisfied
every mandatory PoC criterion within the time-box; the optional bounded
`django-tasks` evaluation was therefore not started (per the plan it is only
triggered if Procrastinate fails a mandatory criterion). **Timebox expiry =
NO-GO** was not reached.

The P5 spike was a minimal PoC in a throwaway virtualenv/minimal Django
project against a scratch PostgreSQL database (real PostgreSQL on
`127.0.0.1:55432`); no production code was changed during the spike itself.

## Spike evidence (observed 2026-12-18)

### 1. Library install + task/periodic/retry PoC (PASS)

- Installed in a fresh Python 3.13 venv: `procrastinate[django]==3.12.0`,
  `Django==5.2.20`, `djangorestframework==3.18.3`, `psycopg[binary]==3.3.10`.
  Resolved deps: `asgiref 3.14.0`, `attrs 26.1.0`, `croniter 8.0.0`,
  `packaging 26.4`, `psycopg-pool 3.3.4`, `python-dateutil 4.0.0`,
  `sqlparse 0.6.1`, `typing-extensions 4.16.0`, `tzdata 2026.6`.
- Licence/maintenance: MIT
  (`License :: OSI Approved :: MIT License`), release 3.12.0 published
  2026-11-19, GitHub repository active (1,484 stars, last push 2026-11-30,
  not archived). No external service: queue/worker/periodic state lives only
  in PostgreSQL; no broker/cache daemon is required.
- PoC tasks executed against real PostgreSQL with the worker CLI
  (`manage.py procrastinate worker`):
  - `spike.default_task` on `default` executed by the default worker;
  - `spike.imports_task` on `imports` left `todo` by the default worker and
    executed only after starting the `imports` worker (strict queue
    isolation; only a worker listening on `imports` drains it);
  - output events recorded `{"event": "default_task", ...}` and
    `{"event": "imports_task", ...}` from separate worker processes;
  - periodic `@app.periodic(cron="* * * * *", periodic_id="spike-periodic")`
    task was deferred/executed by the worker's built-in periodic deferrer
    (row in `procrastinate_periodic_defers`, job `succeeded`);
  - retry: `RetryStrategy(max_attempts=3, wait=1)` task failed twice, then
    succeeded on the third attempt; `RetryStrategy(max_attempts=2, wait=1)`
    always-failing task retried and ended in status `failed` (events
    `deferred_for_retry`, `succeeded`/`failed`; `attempts=3` after two
    retries). Note: `RetryStrategy.max_attempts` counts retries after the
    first attempt; retry pickup latency is bounded by
    `fetch_job_polling_interval` (default 5 s).

### 2. Queue schema / bootstrap idempotence (PASS)

- Procrastinate's Django contrib ships 47 migrations; `manage.py migrate`
  applied them to a fresh PostgreSQL database and created
  `procrastinate_jobs`, `procrastinate_events`,
  `procrastinate_periodic_defers`, `procrastinate_workers` with no manual
  operator step. A second `manage.py migrate` reported
  `No migrations to apply.`; `manage.py migrate --check` exited 0.
- `manage.py procrastinate healthchecks` reported
  `Database connection: OK / Migrations: OK / Default Django Procrastinate
  App: OK / Worker App: OK`.
- Django test database creation (`manage.py test`) applied the Procrastinate
  migrations automatically; the test asserted all four tables exist. No
  `config/__init__.py` Celery-style import is needed; wiring is
  `procrastinate.contrib.django` in `INSTALLED_APPS` + `tasks` autodiscovery,
  with `PROCRASTINATE_*` settings.
- `manage.py createcachetable` created the test cache table and was idempotent
  on a second run (`Cache table ... already exists.`).

### 3. Queues, enqueue-after-commit, eager/sync execution, retry (PASS)

- Queue isolation as above: default worker consumed `default` only; imports
  worker consumed `imports` only. Observation/caveat: every Procrastinate
  worker runs the periodic deferrer, so an `imports`-only worker also defers
  periodic jobs registered on the global app into the `default` queue (it
  does not consume them). Phase 5 implementation prevents importer workers
  from registering periodic tasks (role-aware `PROCRASTINATE_ON_APP_READY`
  hook) so the importer only drains `imports` and never schedules `default`
  work.
- Enqueue-after-commit:
  - `transaction.on_commit` callback rolled back with its transaction →
    Procrastinate `procrastinate_jobs` row count unchanged;
  - direct `.defer()` inside `transaction.atomic()` rolled back → row count
    unchanged (Django connector performs the INSERT on the Django connection);
  - committed `on_commit` callback → row inserted after commit.
- Sync/eager test execution:
  - `procrastinate.testing.InMemoryConnector` replaced on the Django app;
    deferred job stored in memory; `app.run_worker(queues=["default"],
    wait=False)` executed synchronously in the test process and recorded the
    task effect.
  - Minimal eager adapter path (run the task function inline when
    `TASK_ALWAYS_EAGER=True`) executed immediately; `transaction.on_commit`
    callback did not run before commit and ran after commit.
- Retry/backoff/retry-failure path observed as in criterion 1.

### 4. All task entry points + plain-token design (PASS)

Enumerated from code at spike start (`backend/apps/*/tasks.py`): **19 entry
points** (baseline 11 + Phase 4B additions present):

| # | Task entry point | Queue | Payload |
|---|---|---|---|
| 1 | `apps.imports.tasks.process_import_job` | `imports` | `job_id` |
| 2 | `apps.imports.tasks.apply_import_job_retention` | `default` | none |
| 3 | `apps.media.tasks.process_asset` | `default` | `asset_id` |
| 4 | `apps.media.tasks.purge_deleted_assets` | `default` | none |
| 5 | `apps.media.tasks.reject_stale_pending_assets` | `default` | none |
| 6 | `apps.media.tasks.finalize_pending_assets` | `default` | none |
| 7 | `apps.media.tasks.verify_media_report` | `default` | none |
| 8 | `apps.media.tasks.media_audit_report` | `default` | none |
| 9 | `apps.media.tasks.storage_check_report` | `default` | none |
| 10 | `apps.accounts.tasks.send_email` | `default` | `token_id` (redesigned) |
| 11 | `apps.accounts.tasks.purge_security_events` | `default` | none |
| 12 | `apps.core.tasks.health_task` | `default` | none (periodic gets `timestamp`) |
| 13 | `apps.core.tasks.purge_idempotency_keys` | `default` | none |
| 14 | `apps.core.tasks.scheduled_backup` | `default` | none |
| 15 | `apps.core.tasks.verify_latest_backup` | `default` | none |
| 16 | `apps.core.tasks.clear_sessions` | `default` | none |
| 17 | `apps.projects.tasks.send_invitation_email` | `default` | `invitation_id` (redesigned) |
| 18 | `apps.projects.tasks.note_expired_memberships` | `default` | none |
| 19 | `apps.exports.tasks.generate_revision_files` | `default` | `revision_id` |

All 17 non-email tasks are id-only (id argument or no payload) and keep their
reload + recheck + idempotent contract. The two email tasks are redesigned to
id-only so no plaintext reset/invitation token is stored in the PostgreSQL
queue:

- **Token derivation design (PoC proven):** each reset token / invitation
  row stores a random non-secret `token_nonce` plus the existing SHA-256
  `token_hash`. The plain token is derived deterministically as
  `urlsafe_b64(HMAC_SHA256(SECRET_KEY, "<purpose>:<row id>:<nonce>"))` (43
  chars, 256-bit HMAC output; domain-separated for reset/invitation). The
  service returns/emails the derived token only in memory; the queue payload
  is only the row id. The worker reloads the row, re-derives and verifies
  `sha256(plain) == token_hash`, then sends; it never logs the token.
  - Observed: queue row `args` was `{"row_id": "<uuid>"}`; the plain token
    was not present in the queue JSON nor in the token DB row (only nonce +
    hash); a worker re-derived the token, verified the hash, marked the row
    sent, and recorded only `token_len=43`/row id.
  - Security notes: a database-only compromise cannot derive pending tokens
    without `SECRET_KEY`; `SECRET_KEY` compromise already allows session
    forgery. `SECRET_KEY` rotation invalidates pending tokens (users request a
    new reset; invitations are re-sent/re-created). Migration adds nullable
    `token_nonce`; legacy pending rows without a nonce fail closed and require
    re-issue. No plaintext token is stored at rest or in the queue.

### 5. DatabaseCache + createcachetable + throttle concurrency/trusted IP (PASS with atomic backend)

- `DatabaseCache` + `createcachetable`/migration-created cache table works on
  real PostgreSQL and in the Django test DB (kernel tables present; cache
  `set/get/add` worked).
- **Finding:** stock Django 5.2 `DatabaseCache` does not override `incr`;
  `BaseCache.incr` is a non-atomic get+set. Concurrent probe (8 threads × 25
  increments) ended at **25 instead of 200** (lost updates), which would
  break concurrent account throttles that rely on `cache.incr`. DRF
  `SimpleRateThrottle` get/set history is likewise racy.
- **PoC solution:** `AtomicDatabaseCache(DatabaseCache)` overrides `incr`
  with `SELECT ... FOR UPDATE` in a transaction, preserving the existing
  expiry/TTL. Probe result: **200/200** exact with 8 concurrent threads;
  concurrent `cache.add` had exactly one winner (16 threads).
- **Throttle design:** `TrustedClientIPMixin` becomes an atomic fixed-window
  throttle using `cache.add` + the atomic `cache.incr` on the trusted-client
  key (same DRF scopes/rates, trusted `get_ident`, rate-limited `429` and
  `Retry-After` via TTL). Probe result with 20 concurrent requests and limit
  5: **exactly 5 allowed**, 15 denied; trusted-IP buckets distinct and
  spoofed values ignored. Accounts `check_throttle`/`increment_throttle`
  keep the same cache keys/limits and gain atomic increments.
- Cache table strategy: a migration in `apps/core` creates the cache table
  with `CREATE TABLE IF NOT EXISTS` (same columns/index as
  `createcachetable`) so fresh DBs, upgrades and Django's test DB all have it
  without a manual step; `manage.py createcachetable` remains an idempotent
  no-op/repair command. `LOCATION` is the fixed table name `renovation_cache`.

### 6. Memory / performance measurement (PASS)

On the spike workstation (real PostgreSQL, single Procrastinate worker,
concurrency 1):

- Enqueue 200 jobs via Django connector: **0.183 s** total (~**0.91 ms/job**).
- Table sizes after 200 jobs: `procrastinate_jobs` 155,648 bytes,
  `procrastinate_events` 73,728 bytes, `procrastinate_periodic_defers`
  24,576 bytes, `procrastinate_workers` 40,960 bytes.
- Worker process (`manage.py procrastinate worker`): **VmRSS ≈ 63.9 MiB**
  (VmPeak 230.8 MiB virtual) while processing 200 jobs.
- Dependency set is small and MIT-licensed; no new external service
  (PostgreSQL only). No memory regression risk identified for the 512 MiB
  container limit; worker concurrency is capped at 2 in Compose.

### 7. Heartbeat storage/command design (PASS)

- PoC model `WorkerHeartbeat(queue PK, last_seen_at, worker_name)` with a
  migration persisted across processes/restarts.
- `manage.py worker_heartbeat --queue default --max-age 900` observed:
  missing row → exit 1 (`heartbeat missing`); row 1000 s old → exit 1
  (`stale ... 1000.4s > 900s`); fresh row → exit 0 (`ok ... 0.5s old`);
  row survived process restart (`DURABLE_HEARTBEAT_ROW_AFTER_PROCESS_RESTART`).
- Implementation: a dedicated worker management command updates the
  heartbeat row for each queue its process serves (DB-backed, interval
  ~30 s); `worker_heartbeat --queue <name> --max-age 900` is the container
  healthcheck; `core-health` periodic task remains. Worker shares
  Procrastinate's own `procrastinate_workers` heartbeat; the durable model
  carries queue identity for healthchecks and restart-safe freshness.

## Implementation decisions for Phase 5A/5B (GO)

1. **Dependencies/wiring:** remove `celery` and `redis`; add
   `procrastinate[django]` pinned to 3.12.x (lock 3.12.0) and
   `psycopg[binary,pool]`. Add `procrastinate.contrib.django` to
   `INSTALLED_APPS`, remove `config/celery.py` and the
   `config/__init__.py` import, remove Celery settings/beat schedule and the
   Redis cache branch/`REDIS_URL`/`REDIS_HEALTH_REQUIRED`. Queue names:
   `default` (all non-import tasks, including `apply_import_job_retention`)
   and `imports` (only `process_import_job`; the `importer` role consumes
   only `imports` and does not run the periodic deferrer).
2. **Periodic scheduling:** replace Celery beat entries with Procrastinate
   `@app.periodic(cron=..., periodic_id=...)` registrations on the same task
   names (deterministic crons; `scheduled-backup` uses `BACKUP_SCHEDULE`
   when set, empty disables). Procrastinate deduplicates periodic defers in
   `procrastinate_periodic_defers`. Add a `retry-stalled-jobs` periodic task
   using `job_manager.get_stalled_jobs()`/`retry_job()`.
3. **Task adapter:** a thin layer-0 adapter (`apps/core/tasking.py`) keeps
   task functions thin, provides positional-compatible `.delay()`/defer
   helpers, `TASK_ALWAYS_EAGER=True` synchronous execution in tests, and no
   change to id-only reload/recheck contracts. All enqueue sites run after
   commit (accounts `request_password_reset` included).
4. **Retries/timeouts:** Procrastinate has no per-task soft/hard time limits.
   Retry policies are declared per task: email 5 retries with exponential
   backoff; `process_asset` 3 retries then
   `Rejected(processing_failed)` (new `RejectReason.PROCESSING_FAILED` +
   migration/OpenAPI/frontend); imports 2 retries only for transient network
   failures (validation/SSRF terminal, no retry); revision generation 3
   retries; idempotent maintenance/backup tasks use safe retries and
   `queueing_lock`/advisory locks. Time bounding relies on `EMAIL_TIMEOUT`,
   safe_http's monotonic 10 s deadline, sandbox memory/CPU/wall limits,
   worker-only PostgreSQL `statement_timeout` (separate worker process env,
   not web), and stalled-job recovery; documented in `docs/OPERATIONS.md`.
5. **S42:** GO-only security register row added identically in
   `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` §11.2 and `docs/SECURITY.md`;
   `scripts/check_register.py` expects S01–S36 + S42–S45 (S37–S39 reserved);
   named `test_s42_*` tests cover DatabaseCache table/migrations, atomic
   increments, throttle limits/rates/trusted-IP buckets under concurrency on
   real PostgreSQL. S37/S38 remain reserved for Phase 6 GO only.

## Consequences and risks

- Redis and beat are removed from Compose/CI/dependencies on GO; failed jobs
  and queue state live in PostgreSQL (backup/restore covers them with the
  database). The `imports` queue isolation remains: only the importer role
  consumes `imports`, and periodic default scheduling is disabled for that
  role.
- Procrastinate retries require handler-level decisions; the failed-job
  events table grows until the library's cleanup task prunes old jobs. The
  `builtin:procrastinate.builtin_tasks.remove_old_jobs` task is scheduled
  periodically (or the worker `delete_jobs` policy is set) so completed jobs
  do not grow without bound.
- Token derivation ties pending reset/invitation links to `SECRET_KEY`;
  rotation invalidates them (re-issue required), and legacy pending rows
  need re-issue — documented in `docs/OPERATIONS.md`/`docs/HANDOVER.md`.
- AtomicDatabaseCache uses PostgreSQL `SELECT ... FOR UPDATE`; the target is
  PostgreSQL-only (ADR 0041 decision 4). It preserves cache TTL on `incr`
  and provides `ttl()` for `Retry-After`.
- Unobserved until CI: fresh Docker build with Procrastinate, Compose worker
  healthchecks, CI integration job queue isolation. All local PostgreSQL
  tests/gates are observed and recorded in `docs/PROGRESS.md`.
