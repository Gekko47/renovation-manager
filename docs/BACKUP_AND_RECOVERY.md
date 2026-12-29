# Backup and recovery

This document defines the backup/restore contract, script usage, verification commands and
operator responsibilities for Renovation Manager. It implements plan §14.1/§14.2 and security
register item **S24** (restoring a backup into an empty database passes `verify_restore`:
row counts, migrations at head and media checksums). Use placeholders only in commands and
notes; never store real secrets, hostnames or personal data in documentation or commits.

Related: [`DEPLOYMENT.md`](DEPLOYMENT.md), [`OPERATIONS.md`](OPERATIONS.md),
[`HANDOVER.md`](HANDOVER.md), ADR 0030 (`docs/decisions/0030-phase15-backup-restore-s24.md`)
and ADR 0035 (`docs/decisions/0035-phase15-operator-commands.md`).

## 1. What to back up

A recoverable deployment needs all of the following:

1. **PostgreSQL database** — `pg_dump -Fc` custom-format dump created by
   `scripts/backup.sh`.
2. **Media files** — the private media directory (`MEDIA_ROOT`, `/data/media` on the
   release `app-data` volume, in the `DATA_LOCATION` folder, or in the
   `${MEDIA_HOST_PATH}` media-bind example). In-container backups go to
   `/data/backups` in that same place, so copy them to another machine:
   `docker compose cp app:/data/backups/. ./backups-copy`. The script writes a manifest
   of every ready asset and can optionally archive the directory; copying media bytes and
   keeping offsite copies remain the operator's job.
3. **Configuration and release artifacts** — `.env`/secret-store entries, Compose and
   override files (including proxy/media-bind examples), and the release commit/tag.
   **Host-mode bundles never include secrets**; in-container Phase 4A bundles include
   the generated `/data/secrets/secret_key` by default as a mode-0600 manifest entry
   (ADR 0041 decision 2 / ADR 0045); an operator-supplied env/secret-store key is not
   included and must be backed up separately in your secret manager.
4. **Optional operational metadata** — reverse proxy configuration, TLS/ACME state,
   monitoring configuration and firewall rules managed by the operator.

Host `scripts/backup.sh` is additive and **never deletes, rotates or overwrites** existing
backups. In-container scheduled backups (`manage.py backup_bundle`) plus the safely gated
`manage.py backup_prune` implement the approved automatic retention path (ADR 0041 decision 2,
ADR 0045); encryption and offsite replication remain operator decisions.

## 2. Backup contract and bundle layout

`scripts/backup.sh` uses one UTC timestamp `YYYYMMDDTHHMMSSZ` (or a validated
`--timestamp`) for a bundle. It creates `BACKUP_DIR` if missing and fails if any destination
file already exists. It prints no secrets or connection URLs.

| File | Content |
|---|---|
| `db-<TS>.dump` | PostgreSQL custom-format dump from `pg_dump -Fc` |
| `media-manifest-<TS>.json` | `manage.py verify_media --write-manifest` output for every ready, non-deleted asset: `{id, path, size_bytes, sha256}` |
| `row-counts-<TS>.json` | `manage.py verify_restore --write-summary` output: deterministic row counts for local business models plus django-otp tables |
| `media-<TS>.tar` | Optional media-byte archive when `MEDIA_DIR` (or `MEDIA_ROOT`) is supplied; otherwise omitted |
| `README-<TS>.txt` | Human-readable bundle notes, restore example and the reminder that offsite media copies/retention are operator responsibilities; contains no secrets |
| `manifest-<TS>.json` | Bundle manifest with timestamp, kind→filename fields and `files[]` entries `{kind, name, size_bytes, sha256}` for every bundle file |

### JSON formats

**Media manifest** (`verify_media --write-manifest PATH`):

```json
{
  "schema_version": 1,
  "generated_at": "<UTC ISO-8601>",
  "assets": [
    {
      "id": "<uuid>",
      "path": "<storage path relative to MEDIA_ROOT>",
      "size_bytes": 0,
      "sha256": "<lowercase hex sha256>"
    }
  ]
}
```

- `PATH` is required, must be outside `MEDIA_ROOT` (the command refuses a path inside the
  media root), and the command fails non-zero if any ready asset's bytes are missing,
  unreadable, or size/sha256 mismatch the database.
- Only ready, non-deleted assets are included (`status="ready"`, `deleted_at` null). The
  path is the storage key relative to `MEDIA_ROOT`.

**Row-count summary** (`verify_restore --write-summary FILE`):

```json
{
  "schema_version": 1,
  "generated_at": "<UTC ISO-8601>",
  "counts": {
    "accounts.User": 0,
    "audit.AuditEvent": 0
  }
}
```

- Keys cover every model in local `apps.*` apps plus `otp_totp`/`otp_static` device/token
  tables, excluding Django infrastructure/auth/session/migration tables; keys are sorted.
- Writing the summary is read-only against the database.

**Bundle manifest** (`manifest-<TS>.json`):

```json
{
  "schema_version": 1,
  "backup_timestamp": "YYYYMMDDTHHMMSSZ",
  "created_at": "<UTC ISO-8601>",
  "database_dump": "db-<TS>.dump",
  "row_counts": "row-counts-<TS>.json",
  "media_manifest": "media-manifest-<TS>.json",
  "media_archive": "media-<TS>.tar or null",
  "notes": "README-<TS>.txt",
  "files": [
    {"kind": "database_dump", "name": "db-<TS>.dump", "size_bytes": 0, "sha256": "<hex>"}
  ]
}
```

Restore/restore-test verify bundle sizes and sha256 before changing a database or media
directory, and refuse a bundle with missing files, invalid names, duplicate entries,
mismatches or unlisted required fields.

## 3. Running `scripts/backup.sh`

Usage (also printed by `scripts/backup.sh --help`; verified during Phase 15 docs pass):

```sh
scripts/backup.sh [--backup-dir DIR] [--timestamp YYYYMMDDTHHMMSSZ] [--help]
```

Environment contract (from the script header):

- `BACKUP_DIR` — destination directory (default `./backups`); created if missing, never
  pruned.
- `DATABASE_URL` — PostgreSQL URL for the source DB, or standard libpq variables
  `PGHOST`/`PGPORT`/`PGUSER`/`PGPASSWORD`/`PGDATABASE` (or `POSTGRES_*` fallback in
  Compose mode).
- `DB_MODE` — `local` (default) or `compose`.
  - `local` runs database tools (`pg_dump`) and `manage.py` on the host. It needs host
    Python 3 with Django dependencies (normally `backend/.venv/bin/python` from
    `make setup`), PostgreSQL 17 client tools matching `postgres:17.12-alpine`, and
    `APP_ENV` / `DJANGO_SETTINGS_MODULE` plus the other settings required by `manage.py`.
  - `compose` runs `pg_dump`/`psql`/`pg_restore` inside `COMPOSE_DB_SERVICE` and, unless
    `MANAGE_CMD` overrides it, runs management commands through
    `COMPOSE_BACKEND_SERVICE` via `docker compose run --rm --no-deps -T` using that
    service's environment (which supplies `APP_ENV`/`DJANGO_SETTINGS_MODULE`/`DATABASE_URL`).
    Host summary/manifest/media paths are temporarily bind-mounted for the command
    duration; no connection URL is passed in argv. Host Python 3 (stdlib only) is still
    required for URL parsing, manifest and checksum helpers, but no host backend virtualenv
    or PostgreSQL client is required.
- `COMPOSE_CMD` — compose command (default `docker compose`); `COMPOSE_DB_SERVICE` —
  database service (default `db`); `COMPOSE_BACKEND_SERVICE` — app service used for
  manage.py in compose mode (default `app`; legacy `backend` is accepted and mapped to
  `app`). Service names are validated against a safe compose-service pattern and invalid
  values fail with an error.
- `PG_DUMP_CMD`, `MANAGE_CMD`, `PYTHON_BIN` — command overrides. `MANAGE_CMD`, when set,
  always takes precedence over both modes and runs on the host (it needs a host Python
  with Django and the manage.py environment). `PYTHON_BIN` defaults to
  `backend/.venv/bin/python` when that executable exists, otherwise `python3`; `make backup`
  explicitly sets it to `backend/.venv/bin/python`.
- `MEDIA_DIR` (optional) or `MEDIA_ROOT` fallback — host media directory to manifest and
  optionally archive. `BACKUP_DIR` must not be inside the media directory. In compose mode
  `MEDIA_DIR` is mounted read-only for `verify_media`; when unset the app service's own
  `MEDIA_ROOT` (`/data/media` bind mount) is used.
- `APP_ENV`, `DJANGO_SETTINGS_MODULE`, etc. are required by `manage.py` in local mode;
  compose mode uses the app service environment instead.

Make entry point:

```sh
make setup     # once: provides backend/.venv for make backup/restore-test
make backup                         # BACKUP_DIR defaults to <repo>/backups
make backup BACKUP_DIR=/srv/backups # operator-chosen directory
```

The `make backup`/`make restore-test` targets require an executable `backend/.venv/bin/python`
(create it with `make setup`) and fail with a clear message if it is missing.

Host-side example with local PostgreSQL client tools (placeholder values only; `make setup`
provides `backend/.venv`, or point `PYTHON_BIN` at a Django-capable Python):

```sh
DB_MODE=local \
APP_ENV=production \
DJANGO_SETTINGS_MODULE=config.settings.production \
PYTHON_BIN="$PWD/backend/.venv/bin/python" \
DATABASE_URL='postgres://app:<placeholder-password>@localhost:5432/app' \
MEDIA_DIR='<media-root>' \
BACKUP_DIR='<backup-dir>' \
scripts/backup.sh
```

Compose example (run from the deployment directory with `.env` present; database commands
execute inside the `db` service and `manage.py` runs through the `app` service with its own
environment, so no host PostgreSQL client or backend virtualenv is required; host Python 3
stdlib is still needed for manifest/checksum helpers):

```sh
DB_MODE=compose \
COMPOSE_CMD='docker compose -f compose.yaml' \
COMPOSE_DB_SERVICE=db \
COMPOSE_BACKEND_SERVICE=app \
DATABASE_URL='postgres://app:<placeholder-password>@db:5432/app' \
MEDIA_DIR='<host-media-dir-or-bind-mount>' \
BACKUP_DIR='<backup-dir>' \
scripts/backup.sh
```

The legacy service alias `COMPOSE_BACKEND_SERVICE=backend` is still accepted and mapped
to `app`.

The script prints a reminder that media byte archives, offsite copies, retention and
periodic restore tests are operator responsibilities. It never deletes old backups.

## 4. Restoring with `scripts/restore.sh`

`scripts/restore.sh` restores a dump into an **explicitly named target database that must
already exist and be empty** unless forced; it **never creates or drops a database** and
never touches the configured source database.

Usage forms:

```sh
scripts/restore.sh --target-db NAME --bundle DIR [--timestamp TS] [OPTIONS]
scripts/restore.sh --target-db NAME --dump FILE --summary FILE [OPTIONS]
scripts/restore.sh DUMP_FILE TARGET_DB [OPTIONS]
```

Key options:

- `--target-db NAME` — explicit target database (must exist; empty unless `--force`);
  system databases `postgres`, `template0`, `template1` are refused; the target equal to
  the configured source database is refused.
- `--bundle DIR` and optional `--timestamp TS` — use `manifest-<TS>.json`,
  `db-<TS>.dump`, `row-counts-<TS>.json` and `media-manifest-<TS>.json` from a backup bundle
  (default timestamp: latest dump in the bundle).
- `--dump FILE` / `--summary FILE` — explicit dump and required row-count summary; when a
  bundle manifest is supplied, paths must match the manifest.
- `--bundle-manifest FILE` (alias `--manifest`), `--media-manifest FILE`,
  `--media-archive FILE`, `--media-dir DIR` — verify and optionally restore media into an
  empty target media directory. `--media-archive` requires `--media-dir` and a media
  manifest; archive members with absolute paths, traversal, symlinks or special files are
  refused before extraction.
- `--force` — allow a non-empty target database or media directory. **Requires**
  `--confirm-force` or `RESTORE_CONFIRM_FORCE=YES`. With `--force`, `pg_restore` uses
  `--clean --if-exists --exit-on-error --no-owner --no-privileges`; without it it uses
  `--exit-on-error --no-owner --no-privileges` into an empty target.
- `-h, --help` — usage.

Environment contract:

- `DATABASE_URL` or `PGHOST`/`PGPORT`/`PGUSER`/`PGPASSWORD`/`PGDATABASE` for the source
  connection/catalog lookup; target database name is always taken from `--target-db`.
- `DB_MODE=local|compose`, `COMPOSE_CMD`, `COMPOSE_DB_SERVICE`, `COMPOSE_BACKEND_SERVICE`
  (default `app`; legacy `backend` accepted and mapped to `app`; validated), `PSQL_CMD`,
  `PG_RESTORE_CMD`, `MANAGE_CMD` (host override;
  takes precedence over both modes), `PYTHON_BIN` (defaults to
  `backend/.venv/bin/python` when executable, else `python3`).
- `RESTORE_CONFIRM_FORCE=YES` — environment alternative to `--confirm-force` for `--force`.
- In `local` mode, `APP_ENV`/`DJANGO_SETTINGS_MODULE` and other settings required by
  `manage.py`, plus a Django-capable Python (`make setup` provides `backend/.venv`). In
  `compose` mode `manage.py` runs through `COMPOSE_BACKEND_SERVICE` using that service's
  environment and temporarily bind-mounts host summary/media paths; host Python 3 stdlib is
  still required for manifest/checksum checks, but no host backend virtualenv or
  PostgreSQL client is required.

Safety behaviour:

1. A bundle directory requires its `manifest-<TS>.json`; sizes and sha256 for the dump,
   summary, media manifest, optional archive, notes are verified before any database or
   media change.
2. A non-empty target database or target media directory is refused unless `--force` and
   confirmation are both supplied.
3. The configured source database is refused as a target.
4. After `pg_restore`, optional safe media extraction, and restoration checks, the script
   runs `manage.py verify_restore --summary <summary>` (adding `--manifest <media-manifest>
   --media-dir <media-dir>` when media is supplied). Verification failure is fatal.
5. No secrets or connection URLs are printed.

Operator restore ordering (suggested; confirm for your environment):

1. Stop application services (or direct them away from the target) so no writes occur
   during restore. Keep the existing database and media untouched until verification passes.
2. Create a **new named empty target database** using your PostgreSQL administration
   process (for example a `CREATE DATABASE` statement or `createdb` with an operator role);
   the restore script deliberately does not create databases.
3. If restoring media, prepare an empty target media directory or use a fresh directory.
4. Run `scripts/restore.sh --target-db <empty_target_db> --bundle <backup-bundle>` (add
   `--media-dir <media-dir>` and the bundle's media archive when restoring media bytes).
5. Point the deployment at the verified target database/media directory (or promote it per
   your process), start services with the startup checks passing, verify `/healthz` and
   `/api/v1/health/ready`, and perform an application smoke test.
6. Do not delete the old database or old media until the new deployment has been verified
   and your retention policy allows it.

## 5. Scratch restore test: `scripts/restore_test.sh`

`scripts/restore_test.sh` proves restore end-to-end without touching production data. It
creates a **uniquely named scratch database**, restores the latest (or explicit) bundle
into it, runs `verify_restore`, and always drops **only that scratch database** (plus a
temporary scratch media directory) in an `EXIT` trap. Teardown failures override a
successful test exit and are never masked.

Usage (verified `--help` during Phase 15 docs pass):

```sh
scripts/restore_test.sh [--scratch-db NAME] [--bundle DIR] [--timestamp TS] \
  [--dump FILE --summary FILE] [--media-manifest FILE] [--media-archive FILE] \
  [--bundle-manifest FILE] [--seed-if-missing] [--help]
```

Safety:

- Scratch names must look disposable: `renovation_restore_test_*` or `*_restore_test`
  (or `*_restore_test_*`). Names such as `production`, `prod`, `main`, `live`, `postgres`,
  `template0`/`template1` and their prefixes are refused.
- A pre-existing scratch database is refused (never reused or dropped); the configured
  source database is never dropped or targeted.
- The temporary media directory uses a `mktemp -d` prefix and is removed only when it
  still matches the expected `renovation-restore-test-media-*` prefix.
- Exit status is non-zero on any restore/verification mismatch; no secrets are printed.

Environment: `SCRATCH_DB` (optional; otherwise generated), `BACKUP_DIR` (default
`./backups`), `DATABASE_URL` or `PG*` source connection, `DB_MODE`, `COMPOSE_CMD`,
`COMPOSE_DB_SERVICE`, `COMPOSE_BACKEND_SERVICE` (default `app`; legacy `backend` accepted
and mapped to `app`), `PSQL_CMD`, `PG_RESTORE_CMD`, `MANAGE_CMD` (host override;
precedence), `PYTHON_BIN` (defaults to `backend/.venv/bin/python` when present, else
`python3`), `RESTORE_TEST_SEED_IF_MISSING=1` (alternative to `--seed-if-missing`). In
local mode set `APP_ENV`, `DJANGO_SETTINGS_MODULE` and other `manage.py` settings; in
compose mode `manage.py` runs through `COMPOSE_BACKEND_SERVICE` using the app service
environment. Host Python 3 (stdlib) is still required for manifest/checksum helpers. Also
set `MEDIA_ROOT` (or configure the app service's own media bind mount at `/data`) when
`--seed-if-missing` invokes `backup.sh`.

`--seed-if-missing` is for development/test environments only: when no backup dump exists
it runs `manage.py seed_demo` (which itself refuses outside development/test), then
`backup.sh`, leaving the additive backup files in place. Without it, a missing backup is an
error.

Make entry point:

```sh
make setup
make backup
make restore-test
# With explicit arguments:
make restore-test BACKUP_DIR=/srv/backups RESTORE_TEST_ARGS="--timestamp 20260101T000000Z"
```

Local PostgreSQL example (placeholder values only; `make setup` must have created
`backend/.venv`, or set `PYTHON_BIN` to a Django-capable Python; PostgreSQL 17 client tools
and `APP_ENV`/`DJANGO_SETTINGS_MODULE` are required):

```sh
DB_MODE=local \
APP_ENV=production \
DJANGO_SETTINGS_MODULE=config.settings.production \
PYTHON_BIN="$PWD/backend/.venv/bin/python" \
DATABASE_URL='postgres://app:<placeholder-password>@localhost:5432/app' \
BACKUP_DIR='<backup-dir>' \
scripts/restore_test.sh
```

Alternatively use `make backup` / `make restore-test` (they require `backend/.venv` from
`make setup`). For a Compose deployment, use `DB_MODE=compose` with `COMPOSE_CMD` and
`COMPOSE_BACKEND_SERVICE` as in §3 so both database and `manage.py` commands execute in
containers with the service environment.

## 6. Verification and operations commands

Run these through the backend container/service in production (or the backend venv with
`manage.py` in development). They are read-only unless explicitly noted.

### `manage.py verify_restore`

```sh
manage.py verify_restore --summary FILE [--manifest FILE --media-dir DIR]
manage.py verify_restore --write-summary FILE
```

- Verification mode requires `--summary FILE`; `--manifest FILE` is required when
  `--media-dir DIR` is supplied. `--write-summary FILE` cannot be combined with the other
  options and writes the current row-count summary without mutating the database.
- Checks: no pending migrations (migrations at head); every expected summary key exists in
  the database and no extra key is unreported (local business models + OTP tables); each
  count equals the recorded summary; when `--media-dir` is supplied, every manifest path is
  relative and resolves inside the directory, the file exists, and its size and sha256 match
  the manifest.
- If `--manifest` is supplied without `--media-dir`, media verification is explicitly
  reported as skipped while database checks run. Failures print clear messages and exit
  non-zero. No database or media mutation.

### `manage.py verify_media`

```sh
manage.py verify_media
manage.py verify_media --write-manifest PATH
```

- Verifies every ready, non-deleted asset's stored file exists and matches the database's
  `size_bytes` and `sha256`; reports failures and exits non-zero on mismatch.
- `--write-manifest PATH` is required to write a manifest, must be **outside `MEDIA_ROOT`**
  (the command refuses a path inside the media root), and writes the schema version 1 JSON
  `{schema_version, generated_at, assets:[{id, path, size_bytes, sha256}]}`. It fails
  if ready asset bytes are missing or unreadable. The backup script uses this to create
  `media-manifest-<TS>.json`.

### `manage.py storage_check`

Checks three things and exits non-zero with a clear message on any failure:

1. the media marker `.renovation-media-ok` exists (under `MEDIA_ROOT`/storage);
2. the storage directory is writable using a temporary probe file that is always cleaned
   up (no business data touched);
3. free space is at least `MEDIA_MIN_FREE_MB` (default `1024` MiB; operator-adjustable).
   The production startup check also checks marker presence and writability; `storage_check`
   adds the free-space check and can be run before/after maintenance.

### `manage.py media_audit`

Report-only audit: prints `missing:`, `orphan:` and `deleted-pending-purge:` entries and a
summary count of missing files, orphaned files and soft-deleted-but-not-yet-purged files.
It never modifies storage or rows; use it to investigate media consistency and feed operator
monitoring. A missing `assets/` directory on a fresh install is reported cleanly.

### `manage.py init_media_marker`

Creates `.renovation-media-ok` in the media root. Required before production processes pass
the S23 entrypoint check; if a production process or bootstrap command reports a missing
marker, create it with the entrypoint override described in [`DEPLOYMENT.md`](DEPLOYMENT.md)
(until the marker exists, the default entrypoint refuses to execute the bootstrap command).

## 7. S24 tests and CI job

- Named `test_s24_*` tests live in `backend/tests/security/test_s24_backup_restore.py` and
  cover script syntax/non-destructive properties, bundle manifest checksums/never-deletes,
  restore target refusal/`--force` confirmation, scratch-only cleanup, checksum mismatch,
  and `verify_restore`/`verify_media`/`storage_check` behaviour. Run them with:

  ```sh
  make test-s24
  ```

- The consolidated target is PostgreSQL-only (ADR 0041 decision 4; ADR 0005 SQLite fallback
  superseded for consolidation): local S24/backend verification requires PostgreSQL started
  with `make test-db-up` (pinned `postgres:17.12-alpine` container on `127.0.0.1:55432`, URL
  `postgres://postgres:postgres@127.0.0.1:55432/renovation_test`); `config.settings.test`
  fails closed with the exact `make test-db-up` command/URL message without PostgreSQL.
  Historical SQLite-fallback observations below remain history only; do not claim live
  PostgreSQL restore verification from a SQLite-only local run.
- Local real PostgreSQL S24 verification was observed on 2026-12-16 in the final-review
  fix pass (backup → scratch restore → `verify_restore` with real PostgreSQL). The GitHub
  CI `backup-restore` job succeeded in observed runs #21 (head `deda1b1`), #24 and #25
  (head `2d88a58`, all 9 jobs success, ADR 0039).
- The CI `backup-restore` job (`.github/workflows/ci.yml`) runs against
  `postgres:17.12-alpine` with matching PostgreSQL 17 client tools
  (`make install-pg-client-17`), sets `S24_REAL_POSTGRES_RESTORE=1`, migrates, runs
  `make seed-demo` (fictional data plus media fixture under `MEDIA_ROOT`), then
  `make backup`, `make restore-test`, and `make test-s24` with an artifact upload of the
  backup bundle. Run #21 (`49938703249`, head `deda1b1`) observed the `backup-restore` job
  **success**; the CI-corrected tree's green run #25 (`50029838239`, head `2d88a58`,
  completed `2026-12-17T10:22:26Z`) observed all 9 jobs **success** (and scheduled run #24
  on `9e52df7` also passed; ADR 0039/PROGRESS).

## 8. Operator backup schedule, retention and key custody (suggestions)

The following are **suggestions for the operator to confirm**, not enforced by the
application:

- **RPO / RTO:** target data-loss window 24 hours (daily backups) and recovery time about
  4 hours; confirm against your tolerance.
- **Retention:** keep 30 daily restore points and 12 monthly restore points, with at least
  one copy offsite and protected from deletion/ransomware. The backup script never deletes
  old bundles; rotation is an operator job.
- **Schedule:** run `scripts/backup.sh`/`make backup` daily (or more often if acceptable),
  copy media bytes/offsite copies after the dump, and monitor job exit status and free
  space. Record the schedule in operator notes.
- **Restore drills:** run `scripts/restore_test.sh`/`make restore-test` against the latest
  bundle regularly and after configuration changes; perform a full restore rehearsal into
  an isolated target before upgrades and at least periodically. Verify the bundle manifest
  checksums and `verify_restore` output.
- **Key custody:** store secrets/`.env` and encryption keys separately from backups
  (secret manager or sealed offline storage), limit who can read backups (they contain
  private home data and photographs), protect encryption keys with separation of duties,
  and document who can restore. Host-mode scripts never include passwords or keys;
  in-container Phase 4A bundles can include the generated `/data/secrets/secret_key` as a
  mode-0600 manifest entry when `BACKUP_INCLUDE_SECRET_KEY=true` (ADR 0041 decision 2 /
  ADR 0045), while an operator-supplied env/secret-store key is not included and must be
  backed up separately.
- **Offsite copies:** the script prints a reminder that copying media bytes and keeping
  offsite/retained copies is the operator's responsibility; use your chosen tool
  (encrypted sync, NAS snapshots, restic, etc.) with integrity checks.

## 9. Security cautions

- **Secret handling in backups (host vs in-container):** `backup.sh`, `restore.sh`,
  `restore_test.sh` and the bundle README print no secrets or connection URLs and
  host-mode bundles exclude the secret key (`secret_key_included: false`). In-container
  bundles may include the generated secret key as a mode-0600 manifest entry when
  `BACKUP_INCLUDE_SECRET_KEY=true` (the default; ADR 0041 decision 2 / ADR 0045); an
  operator-supplied env/secret-store key is not included and must be backed up separately.
  Backups still contain private database/media content (and possibly the generated key) —
  restrict access, encrypt where supported and keep `.env`/secrets and key material
  separately controlled.
- **Media consistency:** the manifest describes ready, non-deleted assets and their
  original storage keys only; thumbnails/display variants are derived. Restore database and
  media from the same bundle timestamp. If media bytes are copied separately, verify with
  `manage.py verify_media`/`verify_restore --manifest … --media-dir …` before serving.
  Soft-deleted assets pending purge are expected until the purge task runs; use
  `media_audit` to distinguish them from orphans.
- **Restore safety:** `restore.sh` refuses non-empty targets without explicit
  `--force --confirm-force`/`RESTORE_CONFIRM_FORCE=YES`, never drops a database, never
  touches the source database and validates tar archives before extraction. Do not bypass
  these controls; never point a scratch/test target at production.
- **No destructive automation:** `backup.sh` contains no `rm`/`find -delete`/rotation;
  retention/deletion of old backups is deliberate operator action in accordance with your
  policy.
- **Operator responsibilities:** real ClamAV verification, restore-test execution, offsite
  replication, encryption-key custody, monitoring and incident response are described in
  [`HANDOVER.md`](HANDOVER.md) and [`OPERATIONS.md`](OPERATIONS.md).

## Consolidation Phase 3 secret key location

The backend preflight generates `/data/secrets/secret_key` (dir 0700, file 0600)
when neither `DJANGO_SECRET_KEY` nor `DJANGO_SECRET_KEY_FILE` is supplied. Phase 4
in-container backup bundles include this generated key as a 0600 manifest-listed
entry when `BACKUP_INCLUDE_SECRET_KEY=true`; an operator-supplied
environment/secret-store key is not in the bundle and must be backed up separately.
Losing the key breaks HMAC email correlation/throttle keys, CSRF and signing. Host
`scripts/backup.sh` remains non-destructive and never includes the secret key.


## Consolidation Phase 4 in-container backup, verification, restore and retention (ADR 0045)

This section supersedes the pre-Phase-4 wording above only for the approved
ADR 0041 decision 2 points (secret-key inclusion and automated retention under
safety controls). Host `scripts/backup.sh`/`restore.sh`/`restore_test.sh` remain
supported, non-destructive compatibility tools and still **never include the
secret key and never prune**.

### In-container commands and flat-layout bundle

The runtime image installs matching PostgreSQL 17 client tools
(`postgresql-client-17` on Debian 13 trixie) and keeps a non-root runtime.
`BACKUP_DIR` defaults to `<DATA_DIR>/backups` (`/data/backups` in Compose),
created mode 0700; bundle files are mode 0600.

| Command | Behaviour |
|---|---|
| `manage.py backup_bundle [--timestamp TS] [--pre-migration]` | Writes the flat layout: `db-<TS>.dump`, `media-manifest-<TS>.json`, `row-counts-<TS>.json`, optional `media-<TS>.tar` (`BACKUP_INCLUDE_MEDIA=true`), optional `secret-key-<TS>` (`BACKUP_INCLUDE_SECRET_KEY=true` when the generated key exists), optional `extra-<TS>.tar` (`BACKUP_EXTRA_PATH`, copy-only), `README-<TS>.txt`, `manifest-<TS>.json`. Refuses existing destinations, checks `BACKUP_MIN_FREE_GB`, fails closed and never logs secrets/URLs. `--pre-migration` sets `pre_migration: true`. |
| `manage.py backup_verify [bundle] [--timestamp TS]` | Verifies manifest/sizes/sha256, `pg_restore --list`, row-count summary schema, media-manifest schema, sampled media checksums in the archive, and the secret entry (must exist when included with mode 0600/checksum). Updates `last_verify` and logs ERROR on failure. |
| `manage.py backup_status` | Prints the durable `.backup-status.json` (0600, atomic temp+replace, locked updates, no secrets/URLs): `last_backup`, `last_verify`, `last_prune`, `last_scheduled_run`. Never uses `AuditEvent` (no project id). |
| `manage.py backup_prune [--dry-run|--status-only] [--now ISO] [--run-id ID]` | Safety-gated retention: refuses deletion unless the last scheduled run created a new bundle AND `backup_verify` of that bundle succeeded in the same run (run-id/bundle timestamp keyed; stale/replayed/consumed/mismatched/future-timestamp status beyond 60 s skew refuses). Deletes only manifest-listed files of eligible verified sets under the backup root; never newest verified, pre-migration (`pre_migration: true`), invalid/missing-manifest, `BACKUP_EXTRA_PATH`, symlink, traversal or outside-root paths (reported instead). `--now` is accepted only with `--dry-run`/`--status-only` for deterministic reporting; real pruning uses the recorded completion time. `--dry-run`/`--status-only` reports without deleting; `BACKUP_RETENTION_ENABLED=false` disables deletion. |
| `manage.py restore_bundle <bundle> [--timestamp TS] --confirm [--restore-secret] [--force-secret] [--force --confirm-force] [--keep-maintenance]` | Verifies the bundle, enables maintenance mode, and validates every refusal precondition before mutating the database: non-empty database/media require `--force --confirm-force`; `MEDIA_ROOT` must be configured and not a symlink; `--restore-secret` requires a bundle secret entry (regular non-symlink 0600 file), a non-symlink target directory and no existing target key unless `--force-secret`. Then restores database/media, writes the secret key only with `--restore-secret` (0600 inside a 0700 directory), runs `verify_restore` and a pending-migration check, and clears maintenance mode on success only. |
| `manage.py maintenance_mode --enable|--disable|--status` | Creates/removes the 0600 `/data/maintenance` flag (symlinks count as enabled and are never followed). While present the API returns the standard 503 `maintenance_mode` envelope (request id + `Retry-After`) except `/api/v1/health/live|ready`; the S01 public set is unchanged. |

### Secret-key inclusion (ADR 0030 reversal point)

- When the generated `<DATA_DIR>/secrets/secret_key` exists (or
  `BACKUP_SECRET_KEY_FILE` points at an explicit key file), the key is copied
  to `secret-key-<TS>` mode 0600 and listed explicitly in the manifest with
  kind `secret_key`, checksum and `mode: "0600"`; `secret_key_included: true`
  and `secret_key_mode: "0600"` are recorded. The value is never printed,
  logged or stored in status.
- If the key is supplied only via `DJANGO_SECRET_KEY`/`DJANGO_SECRET_KEY_FILE`
  from an external store, or inclusion is disabled, the manifest records
  `secret_key_included: false` and no secret entry; back the key up separately.
- Restore writes the key only with explicit `--restore-secret`; an existing
  key is never overwritten without explicit `--force-secret`. Source and
  restored key files are 0600 in 0700 directories.
- Bundles are more sensitive than before: `/data/backups` is 0700, files 0600,
  and any offsite copy must be encrypted by the operator.

### Automatic retention safety controls (ADR 0030 reversal point)

- Only the in-container scheduled maintenance path automatically deletes old
  bundles; taking a backup is never a side effect of deletion and host
  `scripts/backup.sh` never prunes.
- The scheduled run (`apps.core.tasks.scheduled_backup`, locked with a
  PostgreSQL advisory lock) runs `backup_bundle`, verifies the new bundle in
  the same run recording `run_id`/`backup_timestamp`/`backup_ok`/`verify_ok`/
  `new_bundle_created`, and calls `backup_prune --run-id` only when both
  succeeded. Any backup failure, verify failure or no-new-bundle result
  refuses pruning and is recorded as failure/skipped. Stale status (older than
  `BACKUP_RUN_MAX_AGE_SECONDS`), a mismatched run id or a replayed/consumed
  run refuses and never deletes.
- Daily/weekly/monthly buckets (`BACKUP_KEEP_DAILY=7`, `BACKUP_KEEP_WEEKLY=4`,
  `BACKUP_KEEP_MONTHLY=3`) keep representatives plus the newest verified
  bundle; pre-migration bundles are pinned forever; invalid or
  missing-manifest/stray bundles are reported not deleted.
- Default schedule: `BACKUP_SCHEDULE=0 3 * * *` (empty disables). Weekly
  `backup-verify-weekly`, daily `clearsessions`/`verify_media`/`media_audit`
  and ImportJob retention, hourly `storage_check`, 30-minute
  `finalize_pending_assets` tasks are scheduled via Procrastinate periodic
  registrations on the `default` queue (Phase 5 GO, ADR 0046; no Celery beat).
- `BACKUP_MIN_FREE_GB` (default 5) guards the backup destination; it is
  distinct from `MEDIA_MIN_FREE_MB` (default 1024) used by `storage_check`
  for the media filesystem.

### Pre-migration backup and maintenance/restore bypass

- `BOOTSTRAP_PREMIGRATE_BACKUP` now defaults to **true**: bootstrap detects
  pending migrations, and when the database already has schema it takes and
  verifies a pinned (`pre_migration: true`) bundle before migrating (refusing
  to migrate on failure). Fresh databases skip the pre-migration bundle. These
  bundles are never auto-pruned.
- `entrypoint.sh` skips the S23 startup production check AND the entire
  `RUN_BOOTSTRAP` preflight/bootstrap sequence only for an explicit operator
  `manage.py` verb (`restore_bundle`, `maintenance_mode`, `backup_bundle`,
  `backup_verify`, `backup_status`, `backup_prune`), so a fresh/partial stack can
  be restored without first generating keys/markers or migrating; normal
  listener/worker startup still runs bootstrap (backend/app only) and all
  production checks.
- The CI `backup-restore` job runs `make ci-backup-restore-container`
  (`scripts/in_container_backup_restore_test.sh`) against a fresh scratch
  database/media/secret path and drops the scratch database on every exit.

### Host-mode compatibility (unchanged, documented exclusion)

`scripts/backup.sh` remains non-destructive (no delete/prune) and **never
includes the secret key** (manifest `secret_key_included: false`). Its flat
layout is readable by `backup_verify`/`restore_bundle`, and `restore_bundle`
restores host bundles without a secret key. Use the host scripts when no
container runtime is available; use the in-container commands for scheduled,
verified, retention-managed backups.

### Phase 8 retention decision (ADR 0051)

Phase 8 retains the host-mode compatibility scripts (`scripts/backup.sh`,
`scripts/restore.sh`, `scripts/restore_test.sh`, `scripts/_backup_common.sh`)
rather than deleting them. They remain non-destructive, never auto-prune and
never include the secret key; automatic retention deletion remains limited to
the approved in-container verified-bundle path (ADR 0041 decision 2, S45). No
required script, S24 test or register row was removed in cleanup. Never delete
or rewrite backups outside that approved path, and keep `/data/backups` 0700,
bundle files 0600 and offsite copies encrypted.
