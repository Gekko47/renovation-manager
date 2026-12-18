# Operations runbook

This document covers day-to-day operation of a self-hosted Renovation Manager deployment:
health checks, logs, workers/beat/imports profiles, media/storage checks, audit and history
guarantees, monitoring signals, throttles, backup scheduling, incident/restore steps,
account offboarding and the optional URL import feature. Commands use placeholders only;
never put real secrets, hostnames or personal data in operational notes or commits.

Related: [`DEPLOYMENT.md`](DEPLOYMENT.md), [`BACKUP_AND_RECOVERY.md`](BACKUP_AND_RECOVERY.md),
[`HANDOVER.md`](HANDOVER.md), [`SECURITY.md`](SECURITY.md) and
[`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md).

## 1. Health checks and readiness

| Endpoint / check | Where | Meaning |
|---|---|---|
| `GET /healthz` on frontend :3000 (public `https://<host>/healthz`) | Next.js frontend | Process alive; frontend healthcheck uses it |
| `GET /api/v1/health/live` (also slash variant) | Django backend :8000 | Process liveness; backend/worker healthchecks use process probes |
| `GET /api/v1/health/ready` (also slash variant) | Django backend; also reachable same-origin through the frontend proxy | `200 {"status":"ok"}` only when DB, Redis (when `REDIS_URL` set) and, for `APP_ENV=production`, the media marker are available; otherwise `503 {"status":"unavailable"}`. No configuration details are returned |
| Compose `healthcheck` on `db` | `pg_isready ...` | PostgreSQL accepting connections |
| Compose `healthcheck` on `redis` | `redis-cli ping` | Redis responding |
| Compose `healthcheck` on `backend` | Python urllib fetch of `/api/v1/health/live` | Gunicorn process up |
| Compose `healthcheck` on `frontend` | Node fetch of `/healthz` | Next.js standalone server up |
| Compose `healthcheck` on `worker`, `worker-imports` | `celery -A config inspect ping -d celery@$(hostname) --timeout 5` | Celery worker answers through broker |
| Compose `healthcheck` on `beat` | `test -f /tmp/celerybeat-schedule` | Beat created its schedule file on tmpfs; restart policy covers hangs |

Production startup is separate from readiness: `backend/entrypoint.sh` runs
`manage.py check --tag production --fail-level ERROR` before executing backend, worker,
beat and worker-imports when `APP_ENV=production` **or**
`DJANGO_SETTINGS_MODULE=config.settings.production`. A misconfigured process refuses to
start rather than serving with a weak secret, rejected `SCAN_BACKEND` (`eicar_stub`/empty/unknown, or `clamav` without an explicit non-default `CLAMAV_HOST`), missing media marker or unsafe hosts. Default `SCAN_BACKEND=none` logs one startup line and still enforces image-only validation and sandbox decode. `APP_SERVICE_ROLE` is set per Compose service; only `beat` and `worker-imports` (no
media volume) skip the media marker/writability checks (`E010`/`E012`), while every other
production check is enforced for all roles (unknown/unset/case-variant roles fail closed).
`GET /api/v1/health/ready` is an availability probe and does not replace startup validation.

Useful checks:

```sh
docker compose ps
docker compose ps
docker compose exec -T backend python -c \
  "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/api/v1/health/ready').read().decode())"
docker compose exec -T frontend node -e \
  "fetch('http://localhost:3000/healthz').then(r=>r.text()).then(console.log)"
```

## 2. Logs

- Application/backend/worker/beat logs are structured JSON to stdout; Compose captures them
  as container logs. There are no log files inside containers (read-only root filesystems).
- `LOG_LEVEL` controls the root level (default `INFO`). Logs include `request_id` for
  request correlation.
- A redaction filter masks keys named `password`, `token`, `secret`, `authorization`,
  `cookie`, `csrf` and `session`; Celery task-call extras are scrubbed wholesale so
  sensitive argument values are not interpolated into task-trace messages. Audit metadata
  also contains ids/enums/amounts only, never note text, tokens, passwords or URLs from URL
  import.
- Do not paste raw logs containing user data into public issues; report suspected
  vulnerabilities privately and never include live secrets or personal data.

Commands:

```sh
# Development stack (compose.yaml + compose.dev.yaml):
make logs
docker compose logs -f --tail=200 backend worker beat frontend

# Production-style stack:
docker compose logs -f --tail=200 backend worker beat frontend db redis
docker compose --profile imports logs -f --tail=200 worker-imports
```

## 3. Celery workers, beat and profiles

| Service | Queue / role | Notes |
|---|---|---|
| `worker` | `-Q celery` | Default queues: media processing scans/purge/stale tasks, exports, email, expiry task, cleanup tasks. Runs through the S23 entrypoint gate in production. |
| `beat` | Scheduler only | Runs scheduled cleanup/health/expiry tasks; schedule file at `/tmp/celerybeat-schedule` on tmpfs (read-only rootfs). Daily/hourly entries in `backend/config/settings/base.py`: `core-health` every 300 s; `purge-idempotency-keys`, `purge-security-events`, `purge-deleted-assets`, `note-expired-memberships` daily; `reject-stale-pending-assets` hourly. |
| `worker-imports` | `-Q imports`, Compose profile `imports` | Optional URL import worker only. Joins `private` + non-internal `egress`, has **no media volume**, no published ports and is off unless the `imports` profile is started. `CELERY_TASK_ROUTES` sends `apps.imports.tasks.*` to queue `imports`. |
| external ClamAV (optional) | external daemon | Not bundled/profile-gated; configure `SCAN_BACKEND=clamav` with an explicit non-default `CLAMAV_HOST`. Default production `SCAN_BACKEND=none` is explicit and recorded. |

Restarting services safely:

```sh
# Restart a single worker/beat (containers keep their mounted media/DB):
docker compose restart worker
docker compose restart beat

# If URL import is enabled and its worker is running:
docker compose --profile imports restart worker-imports

# Restart backend processes after changing environment/secret values:
docker compose up -d --force-recreate backend worker beat
```

Workers are safe to restart: tasks are idempotent/re-runnable and reload state by id
(media processing, export generation and URL import worker check current state). Avoid
starting `worker-imports` without the operator enablement review in §12. If workers appear
unhealthy, inspect `docker compose ps`, broker/db health, and worker logs; ensure the
`media` volume is mounted for `worker`; if assets are stuck in scanning and `SCAN_BACKEND=clamav`, confirm the external scanner is reachable (default `SCAN_BACKEND=none` still runs validation/sandbox decode).

## 4. Media and storage operations

Commands are Django management commands; in production run them inside the backend
container (which has the media volume and environment):

```sh
docker compose exec backend python manage.py storage_check
docker compose exec backend python manage.py media_audit
docker compose exec backend python manage.py verify_media
docker compose exec backend python manage.py verify_media --write-manifest /tmp/media-manifest.json
docker compose exec backend python manage.py report_legacy_pdfs   # read-only legacy PDF listing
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
  (`malware`, `scan_unavailable`, `invalid_image`, `stale_pending`). `ready` assets only are
  served; purge deletes bytes after the retention delay and skips assets referenced by
  issued schedule revisions. Soft-deleted rows remain; there is no hard-delete UI.

### Stuck upload / scan investigation

1. Confirm the configured `SCAN_BACKEND` (ADR 0042): `none` is the accepted production
   default and needs no scanner; `clamav` is optional and points at an operator-managed
   external daemon via an explicit non-default `CLAMAV_HOST`/`CLAMAV_PORT`; `eicar_stub`
   is development/test/e2e only and is rejected at production startup. Compose ships no
   `clamav` service, profile, volume or `clamdcheck.sh` healthcheck; only check an external
   daemon you deployed yourself. With `SCAN_BACKEND=none`, mandatory image-only validation
   and sandboxed decode/re-encode still run before an asset becomes `ready`.
2. Check `worker` health/logs and database/Redis reachability. The media worker consumes
   queue `celery`. With `SCAN_BACKEND=clamav`, an unreachable or failing daemon makes the
   `process_asset` task retry with backoff up to 10 times (about an hour); when retries are
   exhausted the asset is rejected as `scan_unavailable` and its bytes are removed — it is
   never served unscanned and scanning never silently falls back to `none`.
3. Separately, the hourly beat task `reject-stale-pending-assets` rejects any asset still
   `pending_scan` more than 24 hours after upload as `stale_pending` (removing quarantine
   bytes). That path indicates a stuck worker/beat or queue, not a scanner outage; check
   that `worker` and `beat` are running and consuming their schedules.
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

- **Health:** `/api/v1/health/ready` returning 503 or slow, frontend `/healthz` failing,
  Docker/Compose container health status `unhealthy`, backend/worker/beat/imports
  healthcheck failures, any health monitoring you configure for an optional external
  ClamAV daemon, and `docker compose ps` unexpected restarts.
- **Storage:** `storage_check` non-zero exit, free space approaching `MEDIA_MIN_FREE_MB`,
  `verify_media` mismatches, growing counts from `media_audit` (missing/orphan), media
  volume errors, upload failures.
- **Backups:** scheduled `backup.sh`/`make backup` non-zero exit, missing new timestamped
  bundle, manifest/checksum verification failures, offsite copy failures, periodic
  `restore_test.sh` failures. See [`BACKUP_AND_RECOVERY.md`](BACKUP_AND_RECOVERY.md).
- **Workers/tasks:** Celery worker health pings, failed task logs (sanitised error codes),
  growing queues/broker issues, stale `generating` revisions or `pending`/`running` import
  jobs.
- **Security/availability signals:** spikes in `429` (`throttled`) responses, repeated login
  failures/security events, unexpected external requests/egress when URL import is disabled,
  scanner/allowlist expiry review dates (residual Debian advisories expire 2027-01-15;
  gitleaks fixture entry 2027-06-16), TLS certificate/ACME renewal failures, host firewall/
  port exposure changes.
- **Log routing:** forward container stdout JSON logs to the operator's log collector with
  access controls/retention; keep request IDs for incident correlation. Do not send logs to
  a third party without considering the private-data defaults in [`SECURITY.md`](SECURITY.md).

## 7. Throttles and limits

Application throttles are cache-backed (Redis when configured) and return `429` with code
`throttled` and `Retry-After`; keys are hashed, never raw emails:

- anonymous: 60/min per IP;
- authenticated: 600/min per user;
- uploads: 60/hour per user;
- exports/reports/downloads: 30/hour per user;
- URL import POST: 20/hour per user (GET detail unthrottled; when the feature is disabled
  the view returns 404 before throttle evaluation).

Account/MFA/login/reset/invitation endpoints also have dedicated throttles; repeated 429s
should be investigated as possible abuse or a misbehaving client rather than disabled.
Other defaults: `UPLOAD_MAX_BYTES` 25 MiB, `UPLOAD_MAX_PIXELS`, `PROJECT_UPLOAD_QUOTA_BYTES`
5 GiB, `SESSION_IDLE_SECONDS` 12 h, `SESSION_ABSOLUTE_SECONDS` 30 days,
`ASSET_PURGE_DELAY_DAYS` 30, `MEDIA_MIN_FREE_MB` 1024.

## 8. Backups in daily operations (Phase 4A/4B, ADR 0045)

Follow [`BACKUP_AND_RECOVERY.md`](BACKUP_AND_RECOVERY.md). The release stack runs
in-container scheduled backups on the `worker` service:
`apps.core.tasks.scheduled_backup` uses `BACKUP_SCHEDULE` (cron default `0 3 * * *`,
empty disables), creates the flat-layout bundle under `/data/backups` (0700, files 0600,
optional 0600 secret-key entry), verifies the new bundle in the same run, then calls the
safety-gated `backup_prune --run-id` only if the new backup and its verification both
succeeded. Any backup/verify failure, no-new-bundle result, stale/replayed status or
mismatched run id refuses pruning and is recorded in `/data/backups/.backup-status.json`.

Operator commands (run through the service entrypoint; see Make wrappers too):

```sh
docker compose exec backend python manage.py backup_bundle
docker compose exec backend python manage.py backup_verify
docker compose exec backend python manage.py backup_status
docker compose exec backend python manage.py backup_prune --dry-run      # status-only report
docker compose exec backend python manage.py backup_prune                # same-run gated only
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
`finalize_pending_assets` tasks are also scheduled via beat. `clearsessions` removes
expired non-business Django session rows only; `verify_media`/`media_audit` never
auto-delete orphans; `apply_import_job_retention` soft-redacts terminal ImportJob payloads
older than `IMPORT_JOB_RETENTION_DAYS` (default 90) in place without hard delete; read-only
`manage.py export_audit --before DATE` writes CSV with `csv_safe`.

### Maintenance mode and restore (Phase 4A)

`manage.py maintenance_mode --enable|--disable|--status` creates/removes the 0600
`/data/maintenance` flag. While present, the API returns the standard 503
`maintenance_mode` envelope (with request id and `Retry-After`) for every route except
`/api/v1/health/live` and `/api/v1/health/ready` (slash forms included). Restore with:

```sh
docker compose run --rm backend python manage.py restore_bundle /data/backups \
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

Before the Phase 5 queue/cache migration, drain in-flight Celery tasks (stop `beat`, let
`worker`/`importer` finish or requeue), enable maintenance mode if a restore/rollback is
possible, take and verify a manual pre-migration bundle, then stop the stack for the
upgrade. Pre-migration bundles created by bootstrap (now default true when pending
migrations run on an existing schema) are tagged `pre_migration: true` and never
auto-pruned.

## 9. Account and access runbooks

### Create a user (no open registration)

```sh
# Production container (the media marker/startup checks already passed at container start):
docker compose exec -it backend python manage.py create_user admin@example.invalid 'Operator Name'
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
  docker compose exec -it backend python manage.py set_password user@example.invalid
  ```

- Revoke sessions for a user (increments `session_epoch`, records `sessions_revoked`):

  ```sh
  docker compose exec -T backend python manage.py revoke_sessions user@example.invalid
  ```

  Users can also use “Sign out everywhere” / `POST /api/v1/auth/sessions/revoke-all/`.
  Session expiry/revocation takes effect on the next request.

### Deactivate/anonymise a user (never delete)

There is no separate deactivation command in this release; offboard with `anonymise_user`
(email or UUID identifier). It never deletes the user row or historical/business records:

```sh
docker compose exec -it backend python manage.py anonymise_user user@example.invalid
# or by UUID:
docker compose exec -it backend python manage.py anonymise_user <user-uuid>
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
docker compose restart worker beat
docker compose up -d --force-recreate backend
# Start or restart optional exports/imports services with their profiles only:
docker compose --profile imports up -d
```

Check `docker compose ps`, `/api/v1/health/live`, `/api/v1/health/ready` and recent logs
after any restart. A production container that exits immediately at startup is failing the
S23 check; read its logs for the check ID (E001–E012) and fix configuration rather than
bypassing the gate.

### Rotate the application secret key and other secrets

1. Generate a new `DJANGO_SECRET_KEY` of at least 50 random characters (not a placeholder
   or marker string) and update your secret store / `.env` (mode 600).
2. Recreate all backend-family processes so every one uses the same new value:
   `docker compose up -d --force-recreate backend worker beat` (and
   `worker-imports` if running). The production startup gate validates the new secret on
   each process.
3. Rotating `DJANGO_SECRET_KEY` invalidates existing Django authenticated sessions (and
   any key-derived hashes/links); ask users to sign in again and reset password/MFA as
   needed. Verify `/api/v1/health/ready` and a sign-in smoke test.
4. For PostgreSQL/Redis/SMTP credentials, rotate in the external service/secret store and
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
3. Rotate all potentially exposed secrets (`DJANGO_SECRET_KEY`, database/Redis/SMTP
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
409 and throttle evaluation. No external fetches occur and the `worker-imports` profile is
not started.

To enable (operator decision after reviewing egress isolation):

1. Set `FEATURE_URL_IMPORT=true` and keep explicit `URL_IMPORT_MAX_BYTES` (default
   `2097152`) and `URL_IMPORT_TIMEOUT_SECONDS` (default `10`) in `.env`/secret config.
2. Start the profile-gated worker with exactly its queue/network posture (private + egress,
   no media volume, no ports):

   ```sh
   docker compose --profile imports up -d worker-imports
   ```

3. Verify the worker consumes queue `imports`, network egress is isolated from private/LAN
   destinations, and jobs complete as suggestions only (no product fields change without an
   explicit user action; audit event `import.requested` is ids-only and never stores the URL).
4. To disable: set `FEATURE_URL_IMPORT=false`, stop/remove the `worker-imports` service and
   restart API workers/backend; pending jobs fail closed (`feature_disabled`), API returns
   404, and no fetches occur. See [`API.md`](API.md), ADR 0027 and [`HANDOVER.md`](HANDOVER.md).

## Consolidation Phase 3 operations notes

- Health paths stay canonical: `GET /api/v1/health/live` and
  `GET /api/v1/health/ready` (backend readiness also checks the production media
  marker). The published web origin proxies `/api/v1/...`; the backend
  healthcheck now probes `/api/v1/health/ready`.
- Bootstrap/secret ordering and `RUN_BOOTSTRAP` (backend/app only), generated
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
 startup still runs bootstrap (backend/app only) and all production checks.
- `worker`, `beat` and the renamed `importer` depend on backend health and never
  run bootstrap; they still run their production checks with the generated key
  file (mounted `/data`) or `IMPORTER_SECRET_KEY[_FILE]`.
- Compose storage is local-disk only with `create_host_path: false`; `/data/`
  and `/postgres/` are gitignored. Verify with `make compose-check`,
  `make test-infra` and `make prod-boot`.
