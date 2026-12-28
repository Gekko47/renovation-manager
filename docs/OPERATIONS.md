# Operations runbook

This document covers day-to-day operation of a self-hosted Renovation Manager deployment:
health checks, logs, Procrastinate workers/imports profiles, media/storage checks, audit and history
guarantees, monitoring signals, throttles, backup scheduling, incident/restore steps,
account offboarding and the optional URL import feature. Commands use placeholders only;
never put real secrets, hostnames or personal data in operational notes or commits.

Related: [`DEPLOYMENT.md`](DEPLOYMENT.md), [`BACKUP_AND_RECOVERY.md`](BACKUP_AND_RECOVERY.md),
[`HANDOVER.md`](HANDOVER.md), [`SECURITY.md`](SECURITY.md) and
[`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md).

## 1. Health checks and readiness

| Endpoint / check | Where | Meaning |
|---|---|---|
| `GET /healthz` (public `https://<host>/healthz`) | Django app :8000 (liveness JSON alias) | Process alive; same payload as `/api/v1/health/live` |
| `GET /api/v1/health/live` (also slash variant) | Django app :8000 | Process liveness |
| `GET /api/v1/health/ready` (also slash variant) | Django app :8000 (same origin as the SPA/API) | `200 {"status":"ok"}` only when the PostgreSQL database, pending migrations and (for `APP_ENV=production`) the media marker are available; otherwise `503 {"status":"unavailable"}`. No Redis (Phase 5 GO); no configuration details returned |
| Compose `healthcheck` on `db` | `pg_isready ...` | PostgreSQL accepting connections (also holds Procrastinate queue + `renovation_cache`) |
| Compose `healthcheck` on `app` | `healthcheck.py`, every 30 s: fetches `/api/v1/health/ready` **and** checks the age of the file the worker touches with each heartbeat. No Django, so it costs almost nothing (ADR 0072) | Gunicorn process up and ready (API + static SPA) **and** the heartbeat of the combined `default` queue worker is fresh |
| Compose `healthcheck` on `importer` | `healthcheck.py imports 900` | Heartbeat for queue `imports` is fresh |

Production startup is separate from readiness: `backend/entrypoint.sh` runs
`manage.py check --tag production --fail-level ERROR` before executing the app
runner or importer when `APP_ENV=production` **or**
`DJANGO_SETTINGS_MODULE=config.settings.production`. A misconfigured process refuses to
start rather than serving with a weak secret, rejected `SCAN_BACKEND` (`eicar_stub`/empty/unknown, or `clamav` without an explicit non-default `CLAMAV_HOST`), missing media marker or unsafe hosts. Default `SCAN_BACKEND=none` logs one startup line and still enforces image-only validation and sandbox decode. `APP_SERVICE_ROLE` is set per Compose service; only `importer` (no
`/data` or media mount) skips the media marker/writability checks (`E010`/`E012`), while every other
production check is enforced for all roles (unknown/unset/case-variant roles fail closed).
`GET /api/v1/health/ready` is an availability probe and does not replace startup validation.

Useful checks:

```sh
docker compose ps
docker compose exec -T app python -c \
  "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/api/v1/health/ready').read().decode())"
docker compose exec -T app python -c \
  "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/healthz').read().decode())"
```

## 2. Logs

- Application/app/importer logs are structured JSON to stdout; Compose captures
  them as container logs. There are no log files inside containers (read-only root
  filesystems).
- `LOG_LEVEL` controls the root level (default `INFO`). Logs include `request_id` for
  request correlation.
- A redaction filter masks keys named `password`, `token`, `secret`, `authorization`,
  `cookie`, `csrf` and `session`. Task payloads/logs carry ids only (email/invitation
  tasks never receive or log plaintext tokens; workers re-derive and verify them). Audit
  metadata also contains ids/enums/amounts only, never note text, tokens, passwords or
  URLs from URL import.
- Do not paste raw logs containing user data into public issues; report suspected
  vulnerabilities privately and never include live secrets or personal data.

Commands:

```sh
# Development stack (compose.yaml + compose.dev.yaml):
make logs
docker compose logs -f --tail=200 app

# Production-style stack:
docker compose logs -f --tail=200 app db
docker compose --profile imports logs -f --tail=200 importer
```

## 3. Procrastinate workers and profiles

| Service | Queue / role | Notes |
|---|---|---|
| `app` (combined runner child) | `default` (`--concurrency 2`) | Default queue: media processing scans/purge/stale tasks, exports, email, invitations, expiry, maintenance and periodic schedule tasks (Procrastinate periodic deferrer). Updates `core.WorkerHeartbeat(queue="default")` every ~30 s while the Procrastinate worker loop/job liveness is fresh; a hung loop stops refreshing (Phase 5 review, ADR 0047). The app healthcheck checks both readiness and `manage.py worker_heartbeat --queue default --max-age 900`. The runner starts `gunicorn` + this worker as children; if either exits, the sibling is terminated and the container exits non-zero for automatic restart. Runs through the S23 entrypoint gate in production with `DB_STATEMENT_TIMEOUT_MS=60000`. |
| `importer` | `imports` (`--concurrency 1`), Compose profile `imports` | Optional URL import worker only. Separate `IMPORTER_SECRET_KEY[_FILE]` (required when the profile runs; E002 rejects missing/weak). Joins `private` + non-internal `egress`, has **no `/data` or media mount**, no published ports and is off unless the `imports` profile is started. Only `apps.imports.tasks.process_import_job` uses queue `imports`; the importer role does not register/run the periodic deferrer, so it never schedules `default` tasks. Healthcheck uses queue `imports` heartbeat. |
| external ClamAV (optional) | external daemon | Not bundled/profile-gated; configure `SCAN_BACKEND=clamav` with an explicit non-default `CLAMAV_HOST`. Default production `SCAN_BACKEND=none` is explicit and recorded. |

There is no Redis broker and no Celery beat process (Phase 5 GO, ADR 0046). Queue
schema/migrations live in PostgreSQL (`procrastinate_*` tables); `manage.py migrate`
applies them on bootstrap/upgrade and Django's test DB setup applies them automatically.
Periodic schedules are `@task(periodic_cron=..., periodic_id=...)` registrations in each
app's `tasks.py` (see §6/§8); Procrastinate deduplicates them in
`procrastinate_periodic_defers`. Successful jobs are deleted on completion
(`delete_jobs: successful`); failed/aborted/cancelled jobs remain for inspection for
`TASK_FAILED_JOB_RETENTION_HOURS` (default 168 h) and are then removed by the periodic
`purge_old_jobs` task (bounded retention, Phase 5 review ADR 0047).
`retry-stalled-jobs` periodically requeues `doing` jobs whose worker heartbeat is stale.
Worker `healthcheck` rows (`core.WorkerHeartbeat`) are refreshed only while the
Procrastinate loop/job liveness timestamp is fresh; a hung loop stops refreshing and
both `healthcheck.py` and `manage.py worker_heartbeat --queue ... --max-age 900` exit non-zero. Backend
`/api/v1/health/ready` intentionally does not include worker liveness (ADR 0047
deviation: the combined app and importer healthchecks are the worker gate).

Restarting services safely:

```sh
# Restart the combined app (web + default worker children; keeps media/DB):
docker compose restart app

# If URL import is enabled and its worker is running:
docker compose --profile imports restart importer

# Restart app-family processes after changing environment/secret values:
docker compose up -d --force-recreate app
```

The app runner and importer are safe to restart: tasks are idempotent/re-runnable and reload
state by id (media processing, export generation and URL import worker check current state).
Avoid starting `importer` without the operator enablement review in §12. If the app or
importer appears unhealthy, inspect `docker compose ps` (`unhealthy`/heartbeat failures),
database health and container logs; ensure the `/data` bind mount is mounted on `app`; if assets are stuck in
scanning and `SCAN_BACKEND=clamav`, confirm the external scanner is reachable (default
`SCAN_BACKEND=none` still runs validation/sandbox decode).

## 4. Media and storage operations

Commands are Django management commands; in production run them inside the `app`
container (which has the media bind mount `/data` and environment):

```sh
docker compose exec app python manage.py storage_check
docker compose exec app python manage.py media_audit
docker compose exec app python manage.py verify_media
docker compose exec app python manage.py verify_media --write-manifest /tmp/media-manifest.json
docker compose exec app python manage.py report_legacy_pdfs   # read-only legacy PDF listing
```

- **`storage_check`** verifies the media marker `.renovation-media-ok` exists, `MEDIA_ROOT`
  is writable via a temporary probe cleaned up afterwards, and free space is at least
  `MEDIA_MIN_FREE_MB` (default 1024 MiB). It exits non-zero with a clear message on failure
  and is the first check when uploads or startup fail on media.
- **`media_audit`** is report-only: lists missing storage keys, orphaned files under
  `assets/`, and `deleted-pending-purge` files (soft-deleted assets awaiting purge), with
  counts. It never modifies data; investigate and fix through normal operations/backups.
- **`verify_media`** verifies every ready non-deleted asset's stored size and sha256
  against the database and exits non-zero on mismatch. `--write-manifest PATH` writes a
  schema version 1 manifest `{id, path, size_bytes, sha256}`; `PATH` must be outside
  `MEDIA_ROOT`. It fails if any ready asset's bytes are missing or unreadable. Used by
  backups and restore verification.
- **`init_media_marker`** creates `.renovation-media-ok`. If the marker is missing in
  production, the entrypoint gate refuses startup; create it using the bootstrap override
  in [`DEPLOYMENT.md`](DEPLOYMENT.md) or by restoring a media archive that includes it.
- **Uploads are fail-closed:** assets move `pending_scan` → `ready` or `rejected`
  (`malware`, `scan_unavailable`, `invalid_image`, `stale_pending`,
  `processing_failed`). `ready` assets only are served; purge deletes bytes after the
  retention delay and skips assets referenced by issued schedule revisions. Soft-deleted
  rows remain; there is no hard-delete UI.

### Project exports

An owner's "Download everything" writes `<MEDIA_ROOT>/exports/<id>.zip`, about as large as the
project's photos. It is removed after 7 days or when a newer one is ready; an hourly task does this.
Exports are left out of backups. `not_enough_space` means the disk could not hold the file and keep
`MEDIA_MIN_FREE_MB` free.

### Stuck upload / scan investigation

1. Confirm the configured `SCAN_BACKEND` (ADR 0042): `none` is the accepted production
   default and needs no scanner; `clamav` is optional and points at an operator-managed
   external daemon via an explicit non-default `CLAMAV_HOST`/`CLAMAV_PORT`; `eicar_stub`
   is development/test/e2e only and is rejected at production startup. Compose ships no
   `clamav` service, profile, volume or `clamdcheck.sh` healthcheck; only check an external
   daemon you deployed yourself. With `SCAN_BACKEND=none`, mandatory image-only validation
   and sandboxed decode/re-encode still run before an asset becomes `ready`.
2. Check `app` health/logs (including `worker_heartbeat --queue default --max-age
   900`), Docker status and PostgreSQL connectivity. The media worker child consumes queue
   `default`. With `SCAN_BACKEND=clamav`, an unreachable or failing daemon makes the
   `process_asset` task retry up to 3 times with 30 s linear backoff; when retries are
   exhausted the asset is rejected as `processing_failed` and its bytes are removed — it
   is never served unscanned and scanning never silently falls back to `none`.
3. Separately, the hourly periodic task `reject-stale-pending-assets` rejects any asset
   still `pending_scan` more than 24 hours after upload as `stale_pending` (removing
   quarantine bytes). That path indicates a stuck worker or queue, not a scanner outage;
   check that `app` (its worker child) is healthy and processing the `default` queue (and that the database
   is reachable). `manage.py worker_heartbeat --queue default --max-age 900` reports
   missing/stale heartbeats.
4. Run `storage_check` (marker, writability, free space) and `media_audit` (missing/orphan
   files). Check project upload quota (`PROJECT_UPLOAD_QUOTA_BYTES`, default 5 GiB) and
   per-file limits (`UPLOAD_MAX_BYTES` 25 MiB, `UPLOAD_MAX_PIXELS`, `ASSET_PURGE_DELAY_DAYS`).
5. After fixing the scanner/worker/storage, retry the upload from the UI and confirm the
   asset reaches `ready`; use `verify_media` if database/media consistency is in doubt.
   Operators who deploy the optional external daemon must verify clean/EICAR verdicts in
   their own deployment before relying on scanning (see [`HANDOVER.md`](HANDOVER.md) and
   [`BLOCKERS.md`](BLOCKERS.md)). CI keeps a separate optional `clamav-integration` job
   (pinned `clamav/clamav:1.4.7`, `clamdcheck.sh`, `REQUIRE_CLAMAV=1`); the default
   `integration` job runs with `SCAN_BACKEND=eicar_stub`.

## 5. Audit, history and read-only guarantees

- **Audit log** (`audit.AuditEvent`) is append-only, enforced by a database trigger
  (PostgreSQL and SQLite) that rejects `UPDATE` and `DELETE`. Events record project-scoped
  changes with ids/enums/amounts only; never free-text notes, tokens or secret values.
  `audit.record()` is called in the same transaction as the change.
- Read audit history from the project **Audit** page (owner/`audit.view`) or
  `GET /api/v1/projects/{pid}/audit-events/`. Security events (login success/failure, MFA,
  logout, password change/reset, sessions revoked, user anonymised) are stored separately in
  accounts `SecurityEvent` with an HMAC email hash (never the raw email) and are purged
  after `SECURITY_EVENT_RETENTION_DAYS` (default 180).
- **Archives, not deletes:** business records are archived with `archived_at`/`archived_by`
  and restorable; rejected options, decisions, comments, orders, allocations and revisions
  remain. Exceptions are soft-delete of assets, asset-link removal, draft purchase-order
  line removal (audited), and asset byte purge. Users are deactivated/anonymised, never
  hard-deleted.
- **Issued schedule revisions are immutable:** the snapshot, `snapshot_sha256`, number,
  price-inclusion flag, issue time/sharing/issuer columns are protected by a database
  trigger; only worker status/file references/error code are mutable. Corrections are new
  revisions. PDF/CSV are generated from the snapshot only, never live data, with formula-
  safe CSV cells. Revisions and their system-generated assets are skipped by media purge.
- **Other append-only history:** `OfferPrice` and status events are append-only by service
  discipline (no PATCH/DELETE endpoints); decisions keep their full history. `IdempotencyKey`
  response rows purge after 48 hours; `PasswordResetToken` rows purge 7 days after
  expiry/use.
- Avoid manual database edits. Never attempt to edit or delete audit rows, price history or
  issued revision snapshots; such operations are blocked and would break verification.

## 6. Monitoring and alerting expectations

There is no built-in telemetry or third-party monitoring call. Wire the following signals
into the operator's own monitoring/alerting system:

- **Health:** `/api/v1/health/ready` returning 503 or slow (DB/migrations/media marker),
  `/healthz` or `/api/v1/health/live` failing, Docker/Compose container health status
  `unhealthy`, app/importer healthcheck failures (including
  `manage.py worker_heartbeat --queue default|imports --max-age 900`), any health
  monitoring you configure for an optional external ClamAV daemon, and
  `docker compose ps` unexpected restarts.
- **Storage:** `storage_check` non-zero exit, free space approaching `MEDIA_MIN_FREE_MB`,
  `verify_media` mismatches, growing counts from `media_audit` (missing/orphan), media
  volume errors, upload failures.
- **Backups:** scheduled `backup.sh`/`make backup` non-zero exit, missing new timestamped
  bundle, manifest/checksum verification failures, offsite copy failures, periodic
  `restore_test.sh` failures. See [`BACKUP_AND_RECOVERY.md`](BACKUP_AND_RECOVERY.md).
- **Workers/tasks:** durable worker heartbeat rows stale/missing, Procrastinate job
  failures/retries and `retry-stalled-jobs` recovery logs (sanitised error codes), growing
  `procrastinate_jobs`/`procrastinate_events` tables or database connection pressure,
  stale `generating` revisions or `pending`/`running` import jobs.
- **Security/availability signals:** spikes in `429` (`throttled`) responses, repeated login
  failures/security events, unexpected external requests/egress when URL import is disabled,
  scanner/allowlist expiry review dates (residual Debian advisories expire 2027-01-15;
  gitleaks fixture entry 2027-06-16), TLS certificate/ACME renewal failures, host firewall/
  port exposure changes.
- **Log routing:** forward container stdout JSON logs to the operator's log collector with
  access controls/retention; keep request IDs for incident correlation. Do not send logs to
  a third party without considering the private-data defaults in [`SECURITY.md`](SECURITY.md).

## 7. Throttles and limits

Application throttles and account fixed-window counters use the PostgreSQL-backed
`AtomicDatabaseCache` (`renovation_cache` table; row-locked atomic `add`/`incr` plus
Django-compatible max-entry/expired-row culling with explicit
`CACHE_MAX_ENTRIES`/`CACHE_CULL_FREQUENCY`, no Redis since Phase 5 GO, ADR 0046/0047)
and return `429` with code `throttled` and `Retry-After`; keys are hashed, never raw
emails. Account security counters fail closed (deny as `429`) if the cache backend
errors instead of treating the count as zero:

- anonymous: 60/min per IP;
- authenticated: 600/min per user;
- uploads: 300/hour per user;
- adding photos to sort: 300/hour per user;
- exports/reports/downloads: 30/hour per user;
- reading text from photos, POST: 60/hour per user;
- URL import POST: 20/hour per user (GET detail unthrottled; when the feature is disabled
  the view returns 404 before throttle evaluation).

Account/MFA/login/reset/invitation endpoints also have dedicated throttles; repeated 429s
should be investigated as possible abuse or a misbehaving client rather than disabled.
Other defaults: `UPLOAD_MAX_BYTES` 25 MiB, `UPLOAD_MAX_PIXELS`, `PROJECT_UPLOAD_QUOTA_BYTES`
5 GiB, `SESSION_IDLE_SECONDS` 12 h, `SESSION_ABSOLUTE_SECONDS` 30 days
(14 days for guests, `SESSION_EXTERNAL_ABSOLUTE_SECONDS`),
`ASSET_PURGE_DELAY_DAYS` 30, `MEDIA_MIN_FREE_MB` 1024. Request bodies larger than
`MAX_REQUEST_BODY_BYTES` (`UPLOAD_MAX_BYTES` + 1 MiB) are rejected with `413`
`payload_too_large` before parsing; gunicorn runs `gthread` (2 workers × 4 threads,
120 s timeout, 30 s graceful, 5 s keepalive, request line/field limits, `/dev/shm`
tmpdir) and the reverse proxy must set body/timeout limits above those values.

## 8. Backups in daily operations (Phase 4A/4B, ADR 0045)

Follow [`BACKUP_AND_RECOVERY.md`](BACKUP_AND_RECOVERY.md). The release stack runs
in-container scheduled backups in the `app` worker child:
`apps.core.tasks.scheduled_backup` uses `BACKUP_SCHEDULE` (cron default `0 3 * * *`,
empty disables), creates the flat-layout bundle under `/data/backups` (0700, files 0600,
optional 0600 secret-key entry), verifies the new bundle in the same run, then calls the
safety-gated `backup_prune --run-id` only if the new backup and its verification both
succeeded. Any backup/verify failure, no-new-bundle result, stale/replayed status or
mismatched run id refuses pruning and is recorded in `/data/backups/.backup-status.json`.

Operator commands (run through the service entrypoint; see Make wrappers too):

```sh
docker compose exec app python manage.py backup_bundle
docker compose exec app python manage.py backup_verify
docker compose exec app python manage.py backup_status
docker compose exec app python manage.py backup_prune --dry-run      # status-only report
docker compose exec app python manage.py backup_prune                # same-run gated only
```

Retention keeps the newest verified bundle, daily/weekly/monthly representatives
(`BACKUP_KEEP_DAILY=7`, `BACKUP_KEEP_WEEKLY=4`, `BACKUP_KEEP_MONTHLY=3`), all
pre-migration bundles (`pre_migration: true`) and never deletes invalid/missing-manifest
bundles, `BACKUP_EXTRA_PATH`, symlinks or paths outside the backup root (reported instead).
`BACKUP_RETENTION_ENABLED=false` disables deletion only. `--now` is accepted only with
`backup_prune --dry-run`/`--status-only` for deterministic reporting; a real prune rejects
`--now`, uses the scheduled run's completion time, and refuses future completion timestamps
beyond a small 60 s clock-skew tolerance. `BACKUP_MIN_FREE_GB` (default 5) guards the
backup destination; `MEDIA_MIN_FREE_MB` (default 1024) guards media storage.
Host `scripts/backup.sh`/`restore.sh` remain supported, are non-destructive, never prune
and never include the secret key; copy media bytes and encrypted offsite bundles as
before. Backups contain private data (and in-container bundles may include the generated
key) — restrict access, encrypt offsite copies and keep env/secret-store keys separately
controlled.

Weekly `backup-verify-weekly`, daily `clearsessions`, `verify_media`, `media_audit` and
`apply_import_job_retention`, hourly `storage_check` and 30-minute
`finalize_pending_assets` tasks are also scheduled as Procrastinate periodic
registrations on the `default` queue (no Celery beat, Phase 5 GO ADR 0046; schedule
registry in each app's `tasks.py`). `clearsessions` removes expired non-business Django
session rows only; `verify_media`/`media_audit` never auto-delete orphans;
`apply_import_job_retention` soft-redacts terminal ImportJob payloads older than
`IMPORT_JOB_RETENTION_DAYS` (default 90) in place without hard delete; read-only
`manage.py export_audit --before DATE` writes CSV with `csv_safe`.

### Maintenance mode and restore (Phase 4A)

`manage.py maintenance_mode --enable|--disable|--status` creates/removes the 0600
`/data/maintenance` flag. While present, the API returns the standard 503
`maintenance_mode` envelope (with request id and `Retry-After`) for every route except
`/api/v1/health/live` and `/api/v1/health/ready` (slash forms included). Restore with:

```sh
docker compose run --rm app python manage.py restore_bundle /data/backups \
  --timestamp <TS> --confirm [--restore-secret] [--force-secret] [--force --confirm-force]
```

`restore_bundle` verifies the bundle, enables maintenance mode, and validates every
refusal precondition before invoking `pg_restore`: non-empty database/media require
`--force --confirm-force`; `MEDIA_ROOT` must be configured and not a symlink;
`--restore-secret` requires the bundle secret entry (regular non-symlink 0600 file), a
non-symlink target directory and no existing target key unless `--force-secret`. It then
restores database/media, restores the secret key only with explicit `--restore-secret`,
runs `verify_restore`/migration checks, and clears maintenance mode on success only
(failure leaves it enabled and refusal paths leave targets unchanged). The entrypoint
skips the entire `RUN_BOOTSTRAP` preflight/bootstrap sequence and S23 startup check only
for the explicit operator `manage.py` backup/restore/maintenance verbs above; normal
listener/worker startup still runs both.

### Upgrade drain/maintenance for Phase 5

Upgrading to Phase 5 GO (Celery/Redis/beat -> Procrastinate + DatabaseCache) requires a
maintenance window: stop the old Celery `worker`/`importer`/`beat`, let in-flight tasks
finish or drain, enable maintenance mode if a restore/rollback is possible, take and
verify a manual pre-migration bundle, then stop the old stack (including Redis). Start
the new release stack with the same PostgreSQL database: `manage.py migrate` applies the
Procrastinate schema migrations plus `core/0002` (worker heartbeat) and `core/0003`
(`renovation_cache`); `createcachetable` remains available as an idempotent repair.
Pending reset/invitation rows created before Phase 5 have an empty `token_nonce` and
fail closed (re-issue them). Pre-migration bundles created by bootstrap (now default
true when pending migrations run on an existing schema) are tagged `pre_migration: true`
and never auto-pruned.

## 9. Account and access runbooks

### Create a user (no open registration)

```sh
# Production container (the media marker/startup checks already passed at container start):
docker compose exec -it app python manage.py create_user admin@example.invalid 'Operator Name'
```

The command prompts for and confirms the password without echo, runs Django password
validators, and refuses duplicate emails. `--password-env` is intended for CI/e2e only; do
not use it with a production secret in shared shell history. `create_user`-created users
have `can_create_projects`; project membership is granted by invitation/owner actions.
Never run `seed_demo` in production — it requires an explicit `APP_ENV` of exactly
`development` or `test` and refuses production, any other value or an unset environment
(an unset `APP_ENV` refuses even when Django settings default to development). It is for
development/test only.

### Reset a password / revoke sessions

- Self-service: users use `/reset-password/` when SMTP email is configured; reset tokens
  are single-use, expire, are stored hashed and are audited through security events. If SMTP
  is disabled, use the operator fallback.
- Operator fallback (prompts without echo, validates, increments `session_epoch`, records
  `password_changed`):

  ```sh
  docker compose exec -it app python manage.py set_password user@example.invalid
  ```

- Revoke sessions for a user (increments `session_epoch`, records `sessions_revoked`):

  ```sh
  docker compose exec -T app python manage.py revoke_sessions user@example.invalid
  ```

  Users can also use “Sign out everywhere” / `POST /api/v1/auth/sessions/revoke-all/`.
  Session expiry/revocation takes effect on the next request.

### Unlock a sign-in

Wrong passwords lock an address for 1 minute from the fifth failure, 5 minutes from the eighth and
15 minutes from the tenth (ADR 0067). Waiting, a password reset or this command ends the lock:

```sh
docker compose exec app python manage.py unlock_account user@example.invalid
```

Many `login_locked` security events for one address mean someone is guessing, or keeping that
person out. People who are already signed in are not affected.

### Deactivate/anonymise a user (never delete)

There is no separate deactivation command in this release; offboard with `anonymise_user`
(email or UUID identifier). It never deletes the user row or historical/business records:

```sh
docker compose exec -it app python manage.py anonymise_user user@example.invalid
# or by UUID:
docker compose exec -it app python manage.py anonymise_user <user-uuid>
```

Effects (ADR 0035 / `backend/apps/accounts/services.py` and `projects/services.py`): sets
`is_active=False` and `anonymised_at`, replaces email/display name with unique
non-identifying placeholders, sets an unusable password, increments `session_epoch` to
revoke sessions, invalidates unused password-reset tokens, deletes TOTP/static MFA devices,
revokes the user's memberships (except an active sole-owner membership, which is preserved
so the project keeps an active owner), revokes pending invitations addressed to the old
email, records a `user_anonymised` security event and `user.anonymised` audit events in
affected projects, and is idempotent on re-run. No PII or secrets are printed. Transfer
project ownership before offboarding an owner if you want another owner; the last active
owner membership is intentionally kept.

### Read audit events

Use the project Audit page (owner/`audit.view`) or the API with filters. Audit metadata
contains ids, old/new enum values and amounts only; free-text notes, message bodies, tokens
and file contents are not recorded. For security events, query the accounts `SecurityEvent`
store through your approved operator/Django process; it uses HMAC email hashes and is
retained per `SECURITY_EVENT_RETENTION_DAYS` (default 180 days).

## 10. Restart and incident response

### Restart workers/stack

```sh
docker compose restart app
docker compose up -d --force-recreate app
# Start or restart the optional importer with its profile only:
docker compose --profile imports up -d importer
```

Check `docker compose ps`, `/api/v1/health/live`, `/api/v1/health/ready`, the worker
heartbeat (`docker compose exec -T app python manage.py worker_heartbeat --queue
default --max-age 900`) and recent logs after any restart. A production container that
exits immediately at startup is failing the S23 check; read its logs for the check ID
(E001–E012) and fix configuration rather than bypassing the gate.

### Rotate the application secret key and other secrets

1. Generate a new `DJANGO_SECRET_KEY` of at least 50 random characters (not a placeholder
   or marker string) and update your secret store / `.env` (mode 600).
2. Recreate all app-family processes so every one uses the same new value:
   `docker compose up -d --force-recreate app` (and `importer` if running).
   The production startup gate validates the new secret on each process.
3. Rotating `DJANGO_SECRET_KEY` invalidates existing Django authenticated sessions and
   pending email-link tokens (derived from `SECRET_KEY` + row nonce; Phase 5 ADR 0046).
   Ask users to sign in again, re-issue pending password resets/invitations, and reset
   MFA as needed. Verify `/api/v1/health/ready` and a sign-in smoke test.
4. For PostgreSQL/SMTP credentials, rotate in the external service/secret store and
   update `.env`, then recreate dependent processes. Note that the Compose
   `POSTGRES_PASSWORD` variable initialises the role on first database creation; changing
   it later requires an operator `ALTER ROLE ... PASSWORD` (or equivalent) inside PostgreSQL
   and updating `.env` consistently.
5. Record the rotation date and reason in operator notes; do not paste secret values into
   tickets, logs or documentation.

### Restore runbook (summary)

1. Declare the incident and stop application writes/services if data integrity is at risk.
2. Identify the latest verified backup bundle and check its manifest/sha256; if files are
   corrupt, try an earlier retained bundle.
3. Follow [`BACKUP_AND_RECOVERY.md`](BACKUP_AND_RECOVERY.md): create a **named empty
   target database** (never drop the production database via a script), restore with
   `scripts/restore.sh` into that target, restore media into an empty target directory or
   use the bundle media archive, and require `verify_restore` to pass.
4. Point the deployment at the verified target database/media (or promote per your runbook),
   start the stack with the S23 checks enabled, verify `/healthz`, `/api/v1/health/ready`,
   sign-in and key records.
5. Preserve old database/media and logs per incident policy until resolved; document the
   timeline and root cause. If malware/leak is suspected, also review `media_audit`,
   `verify_media`, security events and audit events.

### Suspected compromise or data leak

1. Isolate the host/network: block inbound access and, if needed, stop containers while
   preserving volumes/logs. Do not destroy evidence.
2. Preserve logs, database/backups and audit/security records; note UTC timestamps and
   request IDs. Do not include secrets/personal data in external communications.
3. Rotate all potentially exposed secrets (`DJANGO_SECRET_KEY`, PostgreSQL/SMTP
   credentials, TLS/ACME keys, backup/encryption keys) using the secret-rotation steps;
   recreate services and verify health.
4. Revoke affected access: external memberships/invitations via owner actions, sessions via
   `revoke_sessions`/“Sign out everywhere”, passwords via `set_password`/reset, and
   `anonymise_user` for compromised accounts as appropriate. Review audit/security events
   for scope.
5. If integrity is uncertain, restore from a known-good verified backup into a clean
   environment per the restore runbook; verify media checksums and application behaviour.
6. Apply containment/monitoring changes, document the incident and coordinate notification
   with your own policy/legal obligations. Escalate scanner/allowlist findings through the
   repository security process; never publish live secrets or personal data.

## 11. Optional URL import (off by default)

`FEATURE_URL_IMPORT` defaults to `false`. When disabled, routes are registered but return
404 after normal authentication/membership/capability checks (owner/editor 404 fail-closed;
anonymous 401; non-member/revoked/expired 404; builder/viewer 403), before archived-project
409 and throttle evaluation. No external fetches occur and the `importer` profile is
not started.

To enable (operator decision after reviewing egress isolation):

1. Set `FEATURE_URL_IMPORT=true` and keep explicit `URL_IMPORT_MAX_BYTES` (default
   `2097152`) and `URL_IMPORT_TIMEOUT_SECONDS` (default `10`) in `.env`/secret config.
2. Start the profile-gated worker with exactly its queue/network posture (private + egress,
   no `/data` or media mount, no ports):

   ```sh
   docker compose --profile imports up -d importer
   ```

3. Verify the worker consumes queue `imports` (and only `imports`; it does not register the
   periodic deferrer or consume `default`), network egress is isolated from private/LAN
   destinations (apply the `DOCKER-USER` rules and run
   `scripts/check-egress-isolation.sh --confirm`, then test DNS forwarding per
   [`NETWORKING.md`](NETWORKING.md)), and jobs complete as suggestions only (no product
   fields change without an explicit user action; audit event `import.requested` is
   ids-only and never stores the URL).
4. To disable: set `FEATURE_URL_IMPORT=false`, stop/remove the `importer` service and
   restart `app`; pending jobs fail closed (`feature_disabled`), API returns
   404, and no fetches occur. See [`API.md`](API.md), ADR 0027 and [`HANDOVER.md`](HANDOVER.md).

## 12. Reading text from photos (off by default)

Set `FEATURE_OCR_IMPORT=true` and recreate the `app` container. The existing worker reads the
photos, so there is no extra service. To switch it off, set `false` and recreate the container;
waiting jobs end without reading.

Try it on your own photos first, in a folder called `label-photos`. This prints the suggestions, saves nothing in the project and works
while the switch is off:

```bash
tar -cf - label-photos | docker compose exec -T app tar -xf - -C /tmp
docker compose exec app python manage.py ocr_try /tmp/label-photos
docker compose exec app python manage.py ocr_try /tmp/label-photos --target store
docker compose exec app rm -r /tmp/label-photos
```

Add `--store "Name on the label"` so that the shop's logo is not taken for a product. In the app, the
stores of the project are used for that.

Reading needs about 400 MB of memory for a few seconds. Keep `mem_limit: 1g` or more on `app`. "We
couldn't read this photo" on every photo usually means too little memory: look for a stopped process
with `docker stats` and in the host log. Results are cleared with their photo and after 7 days (task `redact-ocr-results`).

"Many photos" on the Add product page uses the same reader. Photos are read one at a time in the background,
about 5 to 8 seconds each on a fast processor core and 30 to 45 seconds on a small one such as an
Intel N5095. Other jobs are not held up, and web requests come first. One photo may take at most
`OCR_TIMEOUT_SECONDS` (default 180). A photo that cannot be
read stays on the list to be sorted by eye. Text of photos that nobody sorted is cleared after 7 days
(task `redact-sort-photos`).

## Consolidation Phase 3 operations notes

- Health paths stay canonical: `GET /api/v1/health/live` and
  `GET /api/v1/health/ready` (Phase 5 GO: readiness checks PostgreSQL, pending
  migrations and the production media marker; no Redis). The published web origin
  serves `/api/v1/...` on the same origin; the app healthcheck probes
  `/api/v1/health/ready` and `/healthz` is the liveness alias.
  App/importer healthchecks run `healthcheck.py` for their queue
  (the app gate also checks canonical readiness).
- Bootstrap/secret ordering and `RUN_BOOTSTRAP` (app only), generated
  `/data/secrets/secret_key`, one-time bootstrap credentials
  (`/data/secrets/bootstrap/admin-credentials.txt`, 0700/0600, consumed on first
  password change) and the forced `/change-password` flow are documented in
  README/HANDOVER. `bootstrap` waits for the DB, takes a PostgreSQL advisory
  lock, detects pending migrations and, with `BOOTSTRAP_PREMIGRATE_BACKUP=true`
  (default), takes and verifies a pinned pre-migration bundle before pending
  migrations when the database already has schema (fresh databases skip it;
  backup/verification failure refuses migration).
- `entrypoint.sh` skips the entire `RUN_BOOTSTRAP` preflight/bootstrap block and
 S23 production check for explicit operator `manage.py` backup/restore/
 maintenance verbs (`restore_bundle`, `maintenance_mode`, `backup_bundle`,
 `backup_verify`, `backup_status`, `backup_prune`); normal listener/worker
 startup still runs bootstrap (app only) and all production checks.
- `app` runs bootstrap once before both runner children; `importer` depends on app
 health and never runs bootstrap, and still runs its production checks with its own
 `IMPORTER_SECRET_KEY[_FILE]`. `beat`, `redis` and the separate `worker` service no
 longer exist (Phase 5/7 GO, ADR 0046/0050).
- Compose storage is the Docker volumes `app-data` and `db-data`, or local-disk
  folders when `DATA_LOCATION`/`DB_DATA_LOCATION` are set (ADR 0064). Verify with `make compose-check`,
  `make test-infra` and `make prod-boot`.

## Consolidation Phase 7 operations notes (ADR 0050, S39/S40)
- **Combined app runner:** `app` runs `backend/runner.py` (image CMD) as the non-root
  container process with Compose `init: true` and `stop_grace_period: 60s` (internal
  runner grace 55 s). It starts Gunicorn + one Procrastinate `default` worker child
  (concurrency 2). A requested shutdown exits 0 only when both children stop in time and
  exits 1 if SIGKILL escalation was needed. If either child exits unexpectedly, the
  runner stops the sibling, escalates to SIGKILL after the grace period and exits
  non-zero so Compose restarts the container. `docker compose restart app`
  or `up -d --force-recreate app` restarts both children together; expect a brief outage
  while the container restarts.
- **Health:** `docker compose ps` app health is `healthy` only when
  `/api/v1/health/ready` (DB, pending migrations, production media marker) and
  the worker heartbeat both pass. `docker compose exec -T app
  python manage.py worker_heartbeat --queue default --max-age 900` checks the heartbeat
  directly. Importer health uses `--queue imports`.
- **Importer secret:** set a strong separate `IMPORTER_SECRET_KEY` (or a 0600
  `IMPORTER_SECRET_KEY_FILE`) before starting the `imports` profile. Missing/short/placeholder
  values fail production startup with `core.E002`; the main app key is not reused. Rotate
  the importer key separately and restart only the importer profile. Never commit or log
  either key.
- **Resource limits/measurement:** `app` has `mem_limit: 1g` / `cpus: 1.0` and
  `UPLOAD_DECODE_CONCURRENCY=2`; `importer`/`db` are 512m. For a load check, run the
  normal stack and a 50-photo upload batch while sampling
  `docker stats --no-stream app db`; if peak app memory exceeds ~75% of 1g or decode
  concurrency starves web requests, lower `UPLOAD_DECODE_CONCURRENCY` or raise the limit
  deliberately and record the measurement in `docs/PROGRESS.md`. The Phase 5 spike measured
  worker VmRSS ≈ 63.9 MiB; local sandbox measurement limitations are recorded in
  `docs/BLOCKERS.md`.
- **Backup/service aliases:** `COMPOSE_BACKEND_SERVICE` defaults to `app`; legacy
  `backend` maps to `app` for `scripts/backup.sh`/`restore*.sh`/`prod_boot.sh`/release
  tooling. Canonical operator commands use `app`; `worker` no longer exists.

## Consolidation Phase 6 operations notes (ADR 0048/0049)

- **Single origin:** the `app` service serves the exported static frontend and
  `/api/v1/...` on `${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`; the Node
  `frontend` service/proxy is gone. `docker compose exec app ...` replaces the
  old `backend` service in operator commands (`importer` is unchanged; backup
  scripts default `COMPOSE_BACKEND_SERVICE=app` with a legacy `backend` alias).
- **Health:** `/api/v1/health/live`, `/api/v1/health/ready` and the `/healthz`
  liveness alias are Django JSON responses; `/health/ready` does not exist.
  HTML/API responses on the app port carry the CSP nonce and security headers;
  `/_next/static/*` is immutable-cached by WhiteNoise and HTML is `no-store`.
- **Limits:** gunicorn (`backend/gunicorn.conf.py`) uses `gthread` 2×4 with a
  120 s timeout/30 s graceful/5 s keepalive, request line/field limits and
  `/dev/shm`; bodies over `MAX_REQUEST_BODY_BYTES` return the 413 envelope
  before parsing. Keep the reverse proxy's body limit `>= UPLOAD_MAX_BYTES` and
  proxy timeouts above gunicorn's timeout.
- **Rebuilds:** frontend changes require rebuilding the single app image (or
  `make frontend-build` before `make up` in dev) so `frontend/.dist` is refreshed;
  there is no Node runtime in the app image. Security scans skip generated
  `.dist`/`out` directories and the app-image allowlist has 16 reviewed entries
  (including the no-fix krb5 advisory pulled by `postgresql-client-17` and the
  glibc advisory reclassified between Trivy DB updates, ADR 0054, expiry
  2027-01-15).

## Consolidation Phase 8 operations notes (ADR 0051, S41, release candidate `v1.0.0-rc2`)

- **Egress isolation (optional URL import, S41):** `private`
  (`${PRIVATE_NETWORK_SUBNET:-172.30.0.0/24}`, `internal: true`) carries `db`,
  `app` and `importer`; the pinned non-internal `egress` network
  (`${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}`, no published ports) is joined
  only by the profile-gated `importer`. Apply the `DOCKER-USER` drop rules in
  [`NETWORKING.md`](NETWORKING.md) for RFC1918 (`10.0.0.0/8`, `172.16.0.0/12`,
  `192.168.0.0/16`), CGNAT (`100.64.0.0/10`), link-local/metadata
  (`169.254.0.0/16`, `169.254.169.254`) and IPv6 ULA/link-local (`fc00::/7`,
  `fe80::/10`). Then test DNS forwarding from the egress network (a host
  resolver on a private/LAN address may need an explicit allow) and run the
  operator-only check:
  `scripts/check-egress-isolation.sh --dry-run` then
  `scripts/check-egress-isolation.sh --confirm [--network <project>_egress]`.
  The script uses explicit confirmation, creates/removes only its own throwaway
  network/container without privileged/host-net/host mounts/Docker socket,
  prints `NOT VERIFIED` in dry-run, and fails closed on any reachable target or
  untestable probe. NAS/OS firewalls may restrict `iptables`;
  the app-level SSRF client (`safe_http.py`, S25) remains the primary control
  and `FEATURE_URL_IMPORT` stays false unless explicitly enabled.
- **Consolidated security verification:** run `make security-verify` (also the
  `security-verify` CI job) to exercise the cross-cutting security suites
  (S11–S14, S20–S23, S25–S34, S37–S41), register completeness, Compose/runtime
  posture and SBOM/Trivy report verification. The CI `security-verify` job runs
  with `SECURITY_VERIFY_RELEASE_VERIFY=0` and does not run release-mode
  verification on tag pushes (where release digests are absent and it fails
  closed); `.github/workflows/release.yml` owns `make release-verify`. Runtime
  `docker inspect`, SBOM reports and cosign checks report `skipped`/`not claimed`
  when their prerequisites (built image, `security-reports`, release
  artifacts/tag) are absent; full host/live checks remain `make prod-boot`, the
  release workflow and operator steps.
- **Release candidate `v1.0.0-rc2`:** the tree is the Phase 8 release-candidate
  tree; the tag is created by the orchestrator/operator only after review and
  observed green gates. Tag policy: create new tag `v1.0.0-rc2` on the verified
  commit and push; never move, delete, re-create or rewrite legacy tags
  `phase-15` (`deda1b1`) or `v1.0.0-rc1` (`12e0902`); the release workflow
  excludes both by name and runs `make release-verify` before upload.
- **Cleanup/retention:** the host-mode compatibility scripts
  `scripts/backup.sh`, `scripts/restore.sh`, `scripts/restore_test.sh` and
  `scripts/_backup_common.sh` are retained in Phase 8 (not deleted). They stay
  non-destructive, never auto-prune and never include the secret key; the
  in-container `backup_bundle`/`backup_verify`/`backup_prune` pipeline remains
  the scheduled/default path. `COMPOSE_BACKEND_SERVICE` defaults to `app` with
  legacy `backend` mapped to `app`. No required script, S24 test or register
  row was removed.

## Updating an existing installation to v1.0.0-rc3

`v1.0.0-rc3` cannot make its automatic backup on a database from an earlier release and restarts
with `bootstrap: failed: ProgrammingError`. It stops before it changes the database. New
installations are not affected, and later releases contain the fix. To get rc3 running:

1. Stop the app and make a backup yourself. Check that the file is not empty.

   ```bash
   docker compose stop app
   docker compose exec -T db sh -c 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > before-rc3.dump
   ls -lh before-rc3.dump
   ```

2. In `compose.yaml`, add this line under `app:` → `environment:`, then run `docker compose up -d`.

   ```yaml
      BOOTSTRAP_PREMIGRATE_BACKUP: "false"
   ```

3. When `docker compose ps` shows the app as healthy, remove the line and run
   `docker compose up -d` again. Automatic backups before later updates then work as usual.

Each failed start left a `db-<time>.dump` and a `media-manifest-<time>.json` in `/data/backups`.
They are not complete backups, and the app does not remove them. You may delete those that have
no `manifest-<time>.json` with the same time.
