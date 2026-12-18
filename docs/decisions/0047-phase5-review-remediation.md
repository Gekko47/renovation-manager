# ADR 0047 — Phase 5 review remediation: fail-closed token verification, atomic throttles, bounded cache/DNS/queue, loop-derived heartbeat

Status: Accepted (2026-12-18).

Scope: fixes for the Phase 5 review findings B1–B6 and related accuracy/hardening
items under `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` and ADR 0046. No new
security-register ID is added; S42 named tests are extended/strengthened and S23
named tests cover the new production check.

## Decisions

### B1/B2 — Shared constant-time token verification (fail closed)

- `apps/core/tokens.py::verify_email_token(purpose, entity_id, nonce, stored_hash)`
  re-derives the link token from the row id + `token_nonce` + the current
  `SECRET_KEY`, rejects blank/legacy nonces, and compares
  `sha256(derived)` with the stored hash using `hmac.compare_digest`. It returns
  the plain token only on match and `None` otherwise.
- Used by the worker email tasks (`send_email`, `send_invitation_email`) and by
  consumption paths: password-reset confirm (checked before validation and again
  under a row lock inside the transaction), invitation preview and invitation
  accept.
- Consequences: legacy blank-nonce rows, tampered nonce/hash rows and links
  minted under a rotated `SECRET_KEY` fail closed at both send and consumption;
  replay/expiry behaviour is unchanged. Tests cover each case plus the worker
  tamper regression.

### B3 — Atomic account throttles, fail closed

- `apps/accounts/services.py::reserve_throttle` performs an atomic consume
  (`cache.add` + `AtomicDatabaseCache.incr`, with one retry when a key expires
  between add and incr) and compares the resulting count with the limit in one
  operation. `increment_throttle` remains an atomic increment primitive; no
  helper treats a cache error as `0` or a successful no-op.
- Login (email/IP), reset request (email/IP), password-reset confirm,
  MFA verify and invitation accept reserve their slots before the protected
  operation; login/MFA/invite-accept still clear on success. Cache-backend
  failures deny the request with `Throttled` (429) rather than allowing it.
- Real PostgreSQL concurrency tests assert at most the configured limit is
  allowed for login email, login IP, reset request, MFA verify and invitation
  accept.

### B4 — Bounded `renovation_cache` volume

- `AtomicDatabaseCache.add`/`incr` now call the inherited culling semantics
  (`_cull`) when the row count exceeds `MAX_ENTRIES`, removing expired rows and
  reducing the oldest keys; a PostgreSQL transaction advisory lock serializes
  culling passes. `config/settings/base.py` declares explicit
  `CACHE_MAX_ENTRIES` (default 10000) and `CACHE_CULL_FREQUENCY` (default 3) in
  `CACHES["default"]["OPTIONS"]`.
- S42 tests pin the explicit options and prove row volume stays bounded and
  expired rows are removed after many unique adds and concurrent increments.

### B5 — Bounded DNS resolver concurrency

- `apps/imports/safe_http.py` keeps the bounded-wait daemon resolver thread but
  gates every lookup with a process-wide semaphore
  (`MAX_CONCURRENT_DNS_LOOKUPS = 4`). A lookup that times out holds its slot
  until the abandoned libc `getaddrinfo` returns; when all slots are held, new
  lookups fail fast with `timeout` instead of spawning unbounded threads.
- Residual risk (documented in `safe_http.py`): at most four abandoned resolution
  threads per process can outlive their request until the OS resolver gives up;
  worker restart/limits remain the operator control. The removed Celery hard
  time-limit claim is not assumed anywhere.
- Stale Celery references in `apps/core/logging.py` and `config/checks.py` were
  cleaned; tests prove repeated timeout retries cannot accumulate unbounded
  resolver threads and slots are reusable after release.

### B6 — Durable heartbeat derived from worker loop liveness

- `apps/core/worker_heartbeat.py::LoopLiveness` tracks a monotonic tick; the
  worker management command runs a `LivenessWorker` (Procrastinate `Worker`
  subclass) that ticks from `_fetch_and_process_jobs` and a worker middleware
  that ticks while a job runs. `heartbeat_loop` writes `WorkerHeartbeat` rows
  only while the tracker is fresh (`WORKER_LOOP_STALE_SECONDS`, default 120) and
  stops refreshing once it is stale.
- An integration test starts a real `manage.py worker` subprocess, observes the
  heartbeat row, kills the process, waits past `--max-age`, and verifies
  `manage.py worker_heartbeat` exits non-zero with `stale`.
- **Explicit healthcheck deviation:** backend `/api/v1/health/ready` remains
  DB + pending migrations + production media marker and does not include worker
  liveness. The Compose `worker`/`importer` healthchecks
  (`worker_heartbeat --queue ... --max-age 900`) are the worker-liveness gate, so
  a worker outage does not make the web app unready (web availability remains
  independent; operators see worker health via Compose). A blocked `worker` or
  `importer` service becomes unhealthy and is restarted by Compose policy.

### Related hardening and accuracy

- **Failed-job retention:** successful jobs are deleted on completion
  (`delete_jobs=successful`); a new periodic `apps.core.tasks.purge_old_jobs`
  task (daily 04:35, `TASK_FAILED_JOB_RETENTION_HOURS` default 168) removes
  failed/cancelled/aborted terminal jobs older than the window. Failed jobs
  remain inspectable within the window. CHANGELOG/PROGRESS claims corrected.
- **S42 test quality:** removed the vacuous subclass assertion; exercised
  `TrustedScopedRateThrottle` with a real scoped view (`ImportJobViewSet` create
  path) and added a middleware-bound trusted-IP spoof test instead of injecting
  `client_ip` directly.
- **Production hardening:** `core.E014` rejects `TASK_ALWAYS_EAGER=true` in
  production so tasks never run inline in the web process.
- **Dependency hygiene:** `croniter` is declared directly in
  `backend/pyproject.toml`/`backend/uv.lock` because `config/settings/base.py`
  imports it for `BACKUP_SCHEDULE` validation.
- **Docs drift:** DATA_MODEL records `WorkerHeartbeat`, `token_nonce` and
  `RejectReason.PROCESSING_FAILED`; SECURITY describes the Django P5 spike;
  S23 parameterization drops the removed `beat` role; active `.roo` rules/skills
  remove Celery/beat references; `compose.yaml` trailing blank line removed.

## Consequences and risks

- Cache max-entry culling is still key-count based; a very large burst of unique
  keys can temporarily sit above `MAX_ENTRIES` by the number of in-flight
  writers before culling catches up, then is reduced below the cap.
- Failed jobs retained for 168 hours still occupy database space; the periodic
  task bounds that retention and is backed up with the database like queue state.
- The DNS semaphore bounds per-process abandoned resolver threads; a permanently
  stuck libc resolver still consumes a slot until process restart (bounded, not
  eliminated) — documented residual risk.
- Worker liveness is exposed via `WorkerHeartbeat`/Compose healthchecks, not via
  backend `/health/ready` (explicit deviation above); operator monitoring should
  check the Compose service healthchecks.
