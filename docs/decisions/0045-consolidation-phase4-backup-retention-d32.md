# ADR 0045 — Consolidation Phase 4A/4B: in-container backup/verify/restore, scheduled retention and D-32 ImportJob soft-retention

Status: Accepted for implementation (2026-12-18).

Scope: Consolidation Phase 4A/4B under
`docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` and ADR 0041 decisions 2/6, plus the
D-32 ImportJob retention gate. Adds S43–S45 to the canonical security register
and amends S24 test expectations without changing the S24 register row.

## Decisions

1. **Flat-layout in-container bundle (Phase 4A, ADR 0041 decision 2).**
   - `manage.py backup_bundle` lives in layer 0 (`apps/core`) and writes the
     current flat layout under `BACKUP_DIR` (default `<DATA_DIR>/backups`):
     `db-<TS>.dump`, `media-manifest-<TS>.json`, `row-counts-<TS>.json`,
     optional `media-<TS>.tar`, optional `secret-key-<TS>`, optional
     `extra-<TS>.tar` (from `BACKUP_EXTRA_PATH`, copy-only), `README-<TS>.txt`
     and `manifest-<TS>.json`. It reuses `verify_media --write-manifest`,
     `verify_restore --write-summary` and `pg_dump -Fc`; PostgreSQL 17 client
     tools are installed in the runtime image (Debian 13 trixie native
     `postgresql-client-17`, non-root runtime preserved).
   - Manifest schema stays `schema_version: 1` and compatible with the host
     script manifest; it adds `secret_key`, `secret_key_included`,
     `secret_key_mode`, `extra_archive`, `pre_migration` and an optional
     `mode: "0600"` on the secret entry. Host entries for required fields are
     unchanged.
   - `BACKUP_INCLUDE_MEDIA` (default true), `BACKUP_INCLUDE_SECRET_KEY`
     (default true when the generated key exists), `BACKUP_MIN_FREE_GB`
     (default 5; backup-destination free space, distinct from
     `MEDIA_MIN_FREE_MB` used by `storage_check`). Failures fail closed; no
     secret value or connection URL is printed, logged or stored in status.
   - `/data/backups` (and `BACKUP_DIR`) and bundle files are created 0700/0600.

2. **Secret-key inclusion, opt-in restore and host-mode exclusion.**
   - With `BACKUP_INCLUDE_SECRET_KEY=true`, a present generated
     `<DATA_DIR>/secrets/secret_key` (or `BACKUP_SECRET_KEY_FILE`) that is a
     regular non-symlink mode-0600 non-empty file is copied to
     `secret-key-<TS>` at 0600 and listed as manifest kind `secret_key` with
     its checksum and `mode: 0600`. If the key is supplied only via env/secret
     store, or inclusion is disabled, the manifest records
     `secret_key_included: false` and no secret entry; docs require separate
     key backup.
   - `manage.py restore_bundle <bundle> --confirm` requires `--confirm`,
     verifies the manifest/checksums/`pg_restore --list`/row counts, and
     validates every refusal precondition before `pg_restore`: a non-empty
     database; `MEDIA_ROOT` configured, not a symlink, not a non-directory and
     non-empty even when the bundle has no media archive (refused without
     `--force --confirm-force`); and, with `--restore-secret`, bundle secret
     inclusion plus a regular non-symlink non-empty 0600 source and a target
     that is not a symlink/existing (unless `--force-secret`) with a
     non-symlink parent. It enables maintenance mode during the restore
     (cleared only on success; failures leave it enabled), restores the
     database/media safely (extracting the archive only when present), runs
     `verify_restore` and a migrate-pending check, and restores the secret key
     only with explicit `--restore-secret`; restored key/dir are 0600/0700.
   - Host `scripts/backup.sh`/`restore.sh`/`_backup_common.sh` remain supported
     compatibility tools, stay non-destructive, never prune and never include
     the secret key (manifest records `secret_key_included: false`); this is
     documented in `docs/BACKUP_AND_RECOVERY.md` and `docs/OPERATIONS.md`.
   - Bundles are sensitive; `/data/backups` is 0700 and offsite copies must be
     encrypted by the operator. ADR 0030 is superseded only for the approved
     secret-inclusion and automated-retention points.

3. **Verify, durable status, maintenance and entrypoint.**
   - `manage.py backup_verify [bundle] [--timestamp]` verifies manifest/sha256,
     `pg_restore --list`, row-count summary, media-manifest structure, sampled
     media checksums inside the media archive and the 0600 secret entry when
     present; `manage.py backup_status` prints the durable
     `.backup-status.json` (0600, atomic temp+replace, no secrets/URLs, locked
     updates) with `last_backup`, `last_verify`, `last_prune` and
     `last_scheduled_run`. No `AuditEvent` is fabricated (no project id).
   - Maintenance mode is a 0600 `MAINTENANCE_FLAG_PATH` (default
     `<DATA_DIR>/maintenance`) managed by `manage.py maintenance_mode`
     (`--enable`/`--disable`/`--status`); `MaintenanceModeMiddleware` returns
     the standard 503 `maintenance_mode` envelope (request id header/body,
     `Retry-After`) except `/api/v1/health/live|ready` (slash and no-slash).
     Symlinks at the flag path count as enabled and are never followed. The
     S01 public set is unchanged.
   - `entrypoint.sh` skips the entire `RUN_BOOTSTRAP` preflight/bootstrap
     sequence AND the S23 startup production check only for an explicit
     operator `manage.py` verb in
     `restore_bundle|maintenance_mode|backup_bundle|backup_verify|backup_status|backup_prune`
     (explicit `manage.py` basename match; no listener process is bypassed);
     this bypass is documented in `docs/OPERATIONS.md`/`docs/DEPLOYMENT.md`.
     Restore preconditions are validated before `pg_restore` runs.

4. **Scheduled backup, same-run verify and safety-gated retention (Phase 4B).**
   - Settings: `BACKUP_SCHEDULE` (cron default `0 3 * * *`, empty disables,
     invalid fails settings load), `BACKUP_RETENTION_ENABLED=true`,
     `BACKUP_KEEP_DAILY=7`/`WEEKLY=4`/`MONTHLY=3`, `BACKUP_RUN_MAX_AGE_SECONDS=3600`.
     Beat entries: `scheduled-backup` (cron), weekly `backup-verify-weekly`,
     daily `clearsessions-daily`, daily `verify-media-daily`/`media-audit-daily`,
     hourly `storage-check-hourly`, daily `import-job-retention-daily`, and
     30-minute `finalize-pending-assets`. Tasks are time-limited and the
     scheduled backup holds a PostgreSQL advisory lock (`pg_try_advisory_lock`)
     so overlapping runs skip.
   - Scheduled run: `backup_bundle` creates a new bundle → `backup_verify` of
     that new bundle in the same run → only if both succeeded and retention is
     enabled, `backup_prune --run-id <run>` is invoked. Status records
     `run_id`, `backup_timestamp`, `backup_ok`, `verify_ok`,
     `new_bundle_created`, `completed_at`, `consumed`. Any backup failure,
     verify failure, no-new-bundle, stale status (older than
     `BACKUP_RUN_MAX_AGE_SECONDS`), run-id mismatch/replay (consumed) or
     missing/mismatched `last_backup`/`last_verify` refuses pruning without
     deleting anything and records the failure/skip.
   - Retention deletes only complete, integrity-verified flat-layout bundle
     sets under the backup root, only files listed in the manifest plus the
     manifest itself, after the same-run gate. It keeps the newest verified
     bundle, daily/weekly/monthly bucket representatives, all pre-migration
     bundles, and reports invalid/missing-manifest/stray bundles instead of
     deleting them. It never deletes `BACKUP_EXTRA_PATH` content, anything
     outside the backup root, symlinks or traversal/unsafe paths (pre-validated
     per set before any deletion). `--dry-run`/`--status-only` reports without
     deleting; `BACKUP_RETENTION_ENABLED=false` disables deletion (backup and
     verify still run). Partial deletion failures are recorded; the scheduled
     run is consumed on any executed gated prune to prevent replay.
   - Pre-migration backup default flips to `BOOTSTRAP_PREMIGRATE_BACKUP=true`:
     bootstrap takes and verifies a pinned (`pre_migration: true`) bundle
     before pending migrations when the database already has schema; a fresh
     database skips it; backup/verification failure refuses migration.
     Pre-migration bundles are never auto-pruned.

5. **D-32 ImportJob retention (soft-retention/redaction, no hard delete).**
   - No owner-approved hard-delete exception ADR exists, so `ImportJob` rows
     are never hard-deleted. Migration `imports/0002` adds
     `redacted_at` (nullable, indexed). `services.apply_import_job_retention`
     redacts terminal jobs older than `IMPORT_JOB_RETENTION_DAYS` (default 90)
     in place: sets `redacted_at`, replaces `url` with the synthetic
     `redacted://import-job`, clears `result`, keeps the row and audit links
     and is idempotent/boundary-safe; pending/running jobs are untouched.
     `selectors.visible_to` excludes redacted rows by default.
   - `apps.imports.tasks.apply_import_job_retention` is explicitly routed to
     the default `celery` queue so it runs even when the optional `imports`
     profile is off; other import tasks stay on the isolated `imports` queue.
     Daily beat entry + `manage.py apply_import_job_retention`. No
     `purge_import_jobs` task/command exists.

6. **Integrity/data-step commands and database flags.**
   - `manage.py export_audit --before DATE [--output FILE]` is read-only CSV
     with `csv_safe` formula neutralisation and refuses to overwrite output;
     audit rows are never edited (append-only trigger verified after restore).
   - `manage.py finalize_pending_assets` (and scheduled task + bootstrap call)
     idempotently re-enqueues old `pending_scan` assets before stale-rejection
     without mutating rows; `report_legacy_pdfs` is retained.
   - `compose.yaml` keeps the digest-pinned PostgreSQL 17.4 image and adds
     conservative `postgres -c max_connections=100 -c shared_buffers=128MB`
     reconciled with `mem_limit: 512m`; major-upgrade procedure is documented.
   - Upgrade safety: forward-only/expand-contract checklist updated in
     `docs/DEPLOYMENT.md`; Celery in-flight drain/maintenance for the Phase 5
     upgrade documented in `docs/OPERATIONS.md`.

7. **Registration, CI verification and tests.**
   - Canonical plan §11.2 and `docs/SECURITY.md` add identical S43–S45 rows;
     `scripts/check_register.py` expects S01–S36 plus S43–S45 (S37/S38 and
     S39–S42 remain unallocated/reserved) and self-tests reject reserved ids.
   - Named tests: `test_s43_*` (`backend/tests/security/test_s43_backup_restore_container.py`),
     `test_s44_*` (`test_s44_backup_secret.py`), `test_s45_*`
     (`test_s45_backup_retention.py`), plus D-32 retention tests
     (`apps/imports/tests/test_retention.py`), maintenance, audit export and
     finalize-pending-assets tests. S24 scripts tests remain green and S44
     asserts host-mode non-destructiveness/secret exclusion.
   - The CI `backup-restore` job calls `make ci-backup-restore-container`
     (`scripts/in_container_backup_restore_test.sh`): in-container
     `backup_bundle` → `backup_verify` → dry-run prune → fresh scratch
     database/media/secret path → `restore_bundle --confirm --restore-secret`
     → audit trigger presence + secret 0600/content + row/media verification;
     the scratch database is dropped on every exit path. CI calls Make targets
     only and prints no connection URLs or secret values.

## Consequences and risks

- In-container backups now include the generated secret key by default and
  automated retention can delete old verified bundles; both are sensitive.
  Mitigations are explicit opt-in restore/overwrite refusal, 0600/0700 modes,
  no logging/status leakage, offsite encryption documentation, same-run
  verified-bundle gating, dry-run/status reporting, pinned pre-migration and
  newest bundles, symlink/path/extra-path confinement, and a non-destructive,
  secret-excluding host script.
- Fixed retention cannot recover deleted operator bundles; operators keep
  offsite copies and can set `BACKUP_RETENTION_ENABLED=false` to disable
  deletion.
- ImportJob retention retains redacted rows (small, no payload) so audit links
  and foreign keys remain valid; storage growth is bounded by terminal row
  metadata only.
- Unobserved until CI runs: GitHub CI `backup-restore` in-container step and
  real Docker `compose.yaml` pull/render/build with the new PostgreSQL client
  package and database command flags. Local tests use mocked pg tools and the
  local PostgreSQL test database.
