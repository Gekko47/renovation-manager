# ADR 0030 — Phase 15 backup, restore and verification (S24)

Status: Accepted (2026-12-16).  
Scope: `scripts/backup.sh`, `scripts/restore.sh`, `scripts/restore_test.sh`,
`manage.py verify_restore`, the media manifest and storage checks (plan §14.1,
§11.2 S24, §15).

## Context

Plan §14.1 requires a non-destructive backup script, a restore script that only
targets a named empty database (unless `--force`), a scratch-database restore
test, and `verify_restore`. The Phase 15 review (B2/B13) found all three scripts
and `verify_restore` absent, no named S24 test or CI restore job, manifest
entries lacking asset paths and written inside `MEDIA_ROOT`, and `storage_check`
checking writability only. This ADR fixes the contracts before implementation.

## Decisions

1. **`backup.sh` never deletes.** Use `set -eu`, quote every path, require
   `BACKUP_DIR`, and create that directory if missing without touching or
   removing existing contents. Use one UTC timestamp (`YYYYMMDDTHHMMSSZ`) for
   the backup set:
   - `$BACKUP_DIR/db-<timestamp>.dump` from `pg_dump -Fc`;
   - `$BACKUP_DIR/media-manifest-<timestamp>.json` from
     `manage.py verify_media --write-manifest`;
   - `$BACKUP_DIR/row-counts-<timestamp>.json` from
     `manage.py verify_restore --write-summary`.
   Fail non-zero if any step fails or a destination already exists. The script
   contains no deletion/pruning (`rm`, `find -delete`, retention rotation);
   media bytes and offsite copies remain the operator's job and the script
   prints that reminder. No secrets are printed.
2. **Row-count summary format.** `verify_restore --write-summary FILE` writes
   JSON `{ "schema_version": 1, "generated_at": "<UTC ISO-8601>", "counts": {
   "<app_label>.<ModelName>": <integer>, ... } }`. The keys cover every model in
   local business apps plus the django-otp device/token tables, excluding Django
   infrastructure, auth, session and migration tables. Keys are deterministically
   ordered. Writing the summary is read-only against the database.
3. **Media manifest format.** `verify_media --write-manifest PATH` writes JSON
   `{ "schema_version": 1, "generated_at": "<UTC ISO-8601>", "assets": [ {
   "id": "<uuid>", "path": "<storage path relative to MEDIA_ROOT>",
   "size_bytes": <integer>, "sha256": "<lowercase hex>" } ] }` for every ready,
   non-deleted asset. `PATH` is required and must be outside `MEDIA_ROOT`; the
   command refuses a path inside the media root and fails non-zero if any ready
   asset's bytes are missing or unreadable.
4. **`restore.sh` targets only a named empty database.** Arguments include the
   dump path and an explicitly named target database. The script refuses to run
   against a non-empty target unless `--force` is given. Without `--force` it
   uses `pg_restore --exit-on-error`; with `--force` it may replace objects
   inside that target with `pg_restore --clean --if-exists --exit-on-error`.
   The script never drops a database and never touches the source database;
   usage and errors are clear and no secrets are logged.
5. **`restore_test.sh` uses a scratch database only.** It creates a uniquely
   named scratch database (for example `renovation_restore_test_<...>`), restores
   the latest backup set or an explicitly specified dump/summary/manifest into
   that scratch database, runs `manage.py verify_restore`, and always drops only
   that scratch database in a trap. It validates the scratch name before
   dropping and never drops a source, production or operator-named database.
   Any mismatch exits non-zero; no secrets are printed.
6. **`verify_restore` contract.** Read-only management command:
   - verification mode requires `--summary FILE`, accepts `--manifest FILE` and
     optional `--media-dir DIR`;
   - checks migrations are at head (no pending migrations);
   - checks every summary row count against the current database and fails on
     any mismatch or missing expected key;
   - when `--media-dir` is supplied, checks every manifest entry exists under
     that directory with matching `size_bytes` and `sha256`; when omitted, DB
     checks still run and media verification is reported as skipped;
   - clears errors are printed and the command exits non-zero on any failure;
   - `--write-summary FILE` writes the summary format above.
7. **Storage checks.** `storage_check` verifies the media marker exists, the
   storage directory is writable using a temporary probe that is cleaned up
   (never touching business data), and free space is at least
   `MEDIA_MIN_FREE_MB` (default 1024 MiB, operator-overridable and documented).
   It exits non-zero with a clear message on any failure. `media_audit` remains
   report-only.
8. **CI and tests for S24.** CI runs a restore job on a real PostgreSQL service
   with seeded demo data and a media fixture: `backup.sh`, `restore_test.sh` and
   `verify_restore` must pass. Add named `test_s24_*` tests covering restore
   verification, non-empty target refusal/`--force`, scratch-only cleanup and
   checksum mismatch. Local SQLite runs may skip PostgreSQL-backed assertions
   honestly per ADR 0005 and must not claim PostgreSQL verification. The CI
   `backup-restore` job sets `S24_REAL_POSTGRES_RESTORE=1`; local real PostgreSQL
   backup → scratch restore → `verify_restore` has been observed, while the CI
   job remains unobserved for this tree.
9. **Execution environment contract (final-review B5).** `PYTHON_BIN` defaults
   to `backend/.venv/bin/python` when executable, otherwise `python3`.
   `DB_MODE=compose` runs `manage.py` inside `COMPOSE_BACKEND_SERVICE` (default
   `backend`, validated against the Compose file) via
   `docker compose run --rm --no-deps -T` with the service environment and
   temporary bind mounts for host paths; the host still needs a stdlib Python
   interpreter, but no host backend venv or PostgreSQL client tools. `MANAGE_CMD`
   takes precedence and runs on the host. `DB_MODE=local` requires host
   PostgreSQL client tools plus `APP_ENV`/`DJANGO_SETTINGS_MODULE` for a
   Django-capable Python (documented in `docs/BACKUP_AND_RECOVERY.md`).

## Consequences

Backups are additive and never delete operator data; restore is explicit,
target-scoped and recoverable; S24 is verified in CI on real PostgreSQL with
seeded data and media checksums. Operators still own offsite media copies,
retention and periodic restore tests.
