# Operator handover

This document lists the **human-only steps** that the repository and its agents do not
perform. It is written for the operator taking ownership of a Renovation Manager deployment.
Use placeholders only (`app.example.com`, `example.invalid`, `<backup-dir>`, etc.) and never
copy real secrets, hostnames or personal data into this file, commits or tickets.

Nothing in the repository provisions cloud resources, DNS, TLS certificates, secret stores,
backup storage, offsite replication, monitoring services or a reverse proxy, and CI never
deploys anything. The agent ships configuration, scripts, tests and documentation; the
operator executes and records the steps below.

Related documents: [`DEPLOYMENT.md`](DEPLOYMENT.md), [`BACKUP_AND_RECOVERY.md`](BACKUP_AND_RECOVERY.md),
[`OPERATIONS.md`](OPERATIONS.md), [`SECURITY.md`](SECURITY.md), [`TESTING.md`](TESTING.md),
[`PROGRESS.md`](PROGRESS.md) and [`BLOCKERS.md`](BLOCKERS.md).

## 1. Release commit, tags and GitHub CI observation (operator only)

The Phase 15 implementation and documentation work are committed and pushed on `main`:
`7aa0a67` (implementation, final-review fixes and docs), `ae7e862` (`make e2e-deps` local
elevation fix, ADR 0038), `deda1b1` (docs evidence), `531ecc9` (README rewrite), `9e52df7`
(CI run #21 fix: Compose rendered-bind assertion + axe-sweep alert locator) and `2d88a58`
(CI run #23 test-only anonymous-throttle fix) — ADR 0039. Lightweight tags `phase-15`
(`deda1b1`, the run #21 head) and `v1.0.0-rc1` (`12e0902`; observed refs) are on `origin`
and were not moved. GitHub CI
run #21 (`49938703249`, head `deda1b1`) was observed **failure** (6/9 jobs green, 3
test-only failures); run #23 (`49945832124`, head `9e52df7`) observed 8/9 jobs success
with `e2e` failing on the test-stack cumulative anonymous `60/min` throttle; **run #25
(`50029838239`, head `2d88a58`, completed `2026-12-17T10:22:26Z`) was observed SUCCESS
with all 9 jobs success**, and scheduled run #24 (`50020232244`, head `9e52df7`) also
succeeded all 9 jobs.

Operator checklist:

- [ ] Review the release diff, `docs/PROGRESS.md` final report, `docs/SECURITY.md`,
  `docs/TESTING.md`, this handover and `CHANGELOG.md`; confirm the §16 definition-of-done
  status honestly.
- [x] Release-tag action resolved by ADR 0041 decision 7: observed legacy tags
  `phase-15` → `deda1b1` and `v1.0.0-rc1` → `12e0902` remain untouched (never move,
  delete or re-create them); the next published revision is `v1.0.0-rc2` (Phase 8).
- [x] CI workflow run observed for the final fix commit `2d88a58`: run **#25**
  (`50029838239`) completed `2026-12-17T10:22:26Z` with **all 9 jobs success** (recorded in
  `docs/PROGRESS.md`/ADR 0039); scheduled run #24 (`50020232244`, head `9e52df7`) also
  succeeded all 9 jobs. Never claim green from an unobserved run.
- [x] Run #21/#23 failures were diagnosed from real job logs and fixed without weakening
  tests/gates (ADR 0039); run #25 confirmed green on `main`.

## 2. Host, cloud, DNS, TLS and proxy (operator only)

- [ ] Choose and provision the host/VM (or cloud instance) that will run Docker Engine and
  Compose v2. A dedicated VM/VLAN is recommended if strong isolation from the home LAN is
  required. The repository includes no cloud provisioning templates and CI deploys nothing.
- [ ] Choose the public hostname (placeholder `app.example.com`), create the DNS record and
  point it at your reverse proxy/host.
- [ ] Provision TLS certificates/ACME through your reverse proxy (for example the Traefik v3
  example in `deploy/examples/compose.traefik.example.yaml`). The example clears the base
  published port (`!reset []`), joins only `app` to the operator-managed external proxy
  network named by `${PROXY_NETWORK}`, routes to `app:8000`, pins
  `TRUSTED_PROXY_CIDRS` from `TRAEFIK_TRUSTED_PROXY_CIDRS` and builds router labels from
  `${PROXY_ROUTER_NAME}`, `${PROXY_HOST}`, `${PROXY_ENTRYPOINT}` and
  `${PROXY_CERT_RESOLVER}`. Configure the proxy body limit
  (`maxRequestBodyBytes >= UPLOAD_MAX_BYTES`) and read/write/idle timeouts above
  gunicorn's 120 s timeout. It is an example, never applied by the agent.
- [ ] Set the real host/proxy values in the host's untracked `.env` (never in git):
  `PROXY_HOST`, `PROXY_NETWORK`, `PROXY_ROUTER_NAME`, `PROXY_ENTRYPOINT`,
  `PROXY_CERT_RESOLVER`, `DJANGO_ALLOWED_HOSTS=<public-host>,app,localhost`,
  `PUBLIC_APP_URL=https://<public-host>`, `TRAEFIK_TRUSTED_PROXY_CIDRS=<proxy-subnet>`.
- [ ] If using a host media directory, create it and set ownership for container uid/gid
  `10001:10001`, set `MEDIA_HOST_PATH` and apply
  `deploy/examples/compose.media-bind.example.yaml` alongside the base file. The example
  has `create_host_path: false` and fails closed if the directory is absent.
- [ ] Confirm host firewall/Docker forwarding exposes only the reverse proxy TLS port(s)
  and never database, app, importer or scanner ports. Complete the network
  isolation checklist in [`DEPLOYMENT.md`](DEPLOYMENT.md) §8, including a test that
  containers cannot reach LAN/NAS administration interfaces and that only `app` is
  attached to the proxy network.
- [ ] Keep `ENABLE_HSTS=false` until HTTPS and redirects are verified; then set it `true`
  and restart the stack.

## 3. Secrets and environment configuration (operator only)

- [ ] Generate a strong random `DJANGO_SECRET_KEY` (≥ 50 characters; no placeholder words
  such as `placeholder`, `change-me`, `replace-with` or `not-for-production`). Generate a
  distinct strong PostgreSQL password. Store secrets in your secret manager or a
  mode-600 `.env` outside git; never commit, print or paste them.
- [ ] Copy `deploy/examples/env.production.example` to the deployment `.env` and fill
  placeholders: `APP_ENV=production`, `DJANGO_SETTINGS_MODULE=config.settings.production`,
  `DJANGO_SECRET_KEY`, `DJANGO_ALLOWED_HOSTS`, `PUBLIC_APP_URL`, `POSTGRES_USER`,
  `POSTGRES_PASSWORD`, `POSTGRES_DB`, `SCAN_BACKEND=none` (or `clamav` with an explicit non-default `CLAMAV_HOST`), `FEATURE_URL_IMPORT=false`,
  `APP_BIND=127.0.0.1`, `APP_PORT=8080`, `ALLOW_DIRECT_EXPOSURE=false`,
  `APP_TRUSTED_PROXY_CIDRS=` (empty trust-none; pin the proxy hop only per
  [`NETWORKING.md`](NETWORKING.md)), optional limits and email settings. Do not use the
  example placeholder secret — it is rejected by startup checks.
- [ ] Configure optional SMTP (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`,
  `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`) if password-reset email is
  desired; otherwise document the operator `manage.py set_password` fallback.
- [ ] Keep secrets/deployment values out of browser-visible configuration; the browser
  talks only to the single app origin, which serves the exported static SPA and `/api/v1/`.
- [ ] Back up `.env`/secret-store entries separately from database/media backups under
  restricted access and key custody.

## 4. Initial bootstrap and first production start (operator only)

Run from the deployment directory with `.env` and the chosen Compose files present. Because
the production entrypoint gate requires the media marker, initial bootstrap commands use an
entrypoint override until the marker exists (see [`DEPLOYMENT.md`](DEPLOYMENT.md) §4):

- [ ] Start bootstrap dependencies (no bundled scanner or Redis service):
  `docker compose up -d db`.
- [ ] Create the media marker with the override:
  `docker compose run --rm --no-deps --entrypoint /bin/sh app -c "python manage.py init_media_marker"`.
- [ ] Apply migrations with the override:
  `docker compose run --rm --no-deps --entrypoint /bin/sh app -c "python manage.py migrate --noinput"`.
- [ ] Create the first operator account (interactive no-echo prompt; no open registration):
  `docker compose run --rm -it --no-deps --entrypoint /bin/sh app -c "python manage.py create_user admin@example.invalid 'Operator Name'"`.
  (On an empty database first boot normally generates one-time credentials at
  `/data/secrets/bootstrap/admin-credentials.txt` instead; read once and change on
  first sign-in.)
- [ ] Start the production stack:
  `docker compose up -d --build` (default `SCAN_BACKEND=none`; add `--profile imports` only after reviewing optional URL import enablement in §8).
- [ ] Confirm `docker compose config` shows exactly one `ports:` entry, on `app`, and
  that it matches the approved port `${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`
  (the loopback default, or an explicit `APP_BIND` only with
  `ALLOW_DIRECT_EXPOSURE=true`; see `DEPLOYMENT.md`); `db` and `importer`
  publish no ports. Confirm all healthchecks become healthy (`docker compose ps`) and
  `/api/v1/health/live`, `/api/v1/health/ready`, `/healthz` respond via internal
  exec/proxy checks.
- [ ] **Never run `seed_demo` in production.** It is development/test only and refuses
  production; create real accounts with `create_user` and invite members from the app.
- [ ] If the media bind-mount directory/marker is ever replaced, recreate `.renovation-media-ok` with the
  bootstrap override before starting production services.

## 5. Optional ClamAV and integration verification (operator only)

Production defaults to explicit `SCAN_BACKEND=none` (ADR 0042): mandatory image-only detection, pixel/size limits and sandboxed decode/re-encode still run, and the production startup check logs one INFO line (`SCAN_BACKEND=none`; `backend/config/checks.py`). No bundled `clamav` service/profile/volume is shipped. Operators who need malware scanning may configure an external daemon:

- [ ] Optionally deploy an external ClamAV/clamd reachable from the app/importer private network.
- [ ] Set `SCAN_BACKEND=clamav` and an explicit non-default `CLAMAV_HOST` (and `CLAMAV_PORT` if not 3310). Startup `core.E011` rejects `clamav` with an empty/default host; `eicar_stub`/unknown values are rejected in production.
- [ ] Upload/scan a clean test image and a test EICAR file; confirm the clean file reaches `ready` and the EICAR file is rejected with its bytes removed. Fail-closed scanning retries an unreachable scanner with backoff and rejects the asset as `scan_unavailable` once retries are exhausted (it is never served unscanned or silently downgraded to `none`); the hourly stale-pending task rejects assets stuck over 24 hours as `stale_pending`.
- [ ] Observe the optional GitHub CI `clamav-integration` job (pinned `clamav/clamav:1.4.7`, `REQUIRE_CLAMAV=1`); it is not required for default production. Production deployment scanner verification remains an operator step; do not claim verification you did not perform.

## 6. Backups, offsite copies and restore drills (operator only)

Host prerequisites for the backup/restore scripts:

- **`DB_MODE=local`** runs database tools and `manage.py` on the host. It needs host
  Python 3 with the backend Django environment (`backend/.venv` created by `make setup`,
  or `PYTHON_BIN` pointing to a Django-capable Python), PostgreSQL 17 client tools
  (`pg_dump`/`pg_restore`/`psql`) matching `postgres:17.4-alpine`, and
  `APP_ENV`/`DJANGO_SETTINGS_MODULE` plus the other `manage.py` settings/connection
  variables. `make backup` and `make restore-test` explicitly require `backend/.venv`.
- **`DB_MODE=compose`** runs `pg_dump`/`psql`/`pg_restore` in `COMPOSE_DB_SERVICE` and
  `manage.py` through `COMPOSE_BACKEND_SERVICE` via
  `docker compose run --rm --no-deps -T` using that service's environment, temporarily
  bind-mounting host summary/manifest/media paths. Host Docker/Compose and Python 3
  (stdlib, for manifest/checksum helpers) are required, but no host backend virtualenv or
  PostgreSQL client is needed. `COMPOSE_BACKEND_SERVICE` defaults to `app` (legacy
  `backend` maps to `app`) and is validated; `MANAGE_CMD` overrides both modes and runs on
  the host.

- [ ] Decide retention/RPO/RTO and confirm the in-container defaults
  (`BACKUP_SCHEDULE=0 3 * * *`, `BACKUP_RETENTION_ENABLED=true`, `BACKUP_KEEP_DAILY=7`,
  `BACKUP_KEEP_WEEKLY=4`, `BACKUP_KEEP_MONTHLY=3`, `BACKUP_MIN_FREE_GB=5`) or set
  `BACKUP_RETENTION_ENABLED=false` to disable automatic deletion.
- [ ] Verify the generated `/data/secrets/secret_key` is included in in-container bundles
  as a 0600 manifest entry (or set `BACKUP_INCLUDE_SECRET_KEY=false`); if the key is
  supplied only via env/secret store, back it up separately — the manifest records
  `secret_key_included: false`.
- [ ] Confirm `/data/backups` is 0700, bundle files 0600, and any offsite copy is encrypted
  by your tool; bundles may contain the secret key and private data.
- [ ] Optionally keep `scripts/backup.sh`/`make backup` (host mode is non-destructive,
  never prunes and never includes the secret key) or use the in-container commands:
  `manage.py backup_bundle`, `backup_verify`, `backup_status`, `backup_prune --dry-run`
  and `backup_prune --run-id <same-run>`; automatic prune refuses without a same-run
  created + verified new bundle.
- [ ] Run `scripts/restore_test.sh`/`make restore-test` against the latest bundle, and
  rehearse a full restore into a **fresh empty stack** via
  `manage.py restore_bundle <bundle> --confirm [--restore-secret]` (or `scripts/restore.sh`
  into a named empty database), requiring `verify_restore` and migration checks to pass.
- [ ] Review `BOOTSTRAP_PREMIGRATE_BACKUP=true` (default): pending migrations on an
  existing schema take and verify a pinned pre-migration bundle before migrating (fresh
  databases and existing test/admin flows skip when no schema exists); backups/verification
  failures refuse migration.
- [ ] Review `IMPORT_JOB_RETENTION_DAYS=90` (soft-retention redaction of terminal ImportJob
  payloads; rows/audit links are never hard-deleted) and `export_audit --before DATE`
  read-only CSV reports.
- [ ] Keep `.env`/secrets and encryption keys separately controlled; restrict access to
  backups because they contain private data; test allowlist/scan review before expiry
  (residual Debian 13 allowlist rows expire 2027-01-15).

## 7. Logging and monitoring hooks (operator only)

- [ ] Forward container stdout JSON logs (structured with `request_id`; secret fields
  redacted) to your log collector with access controls/retention; wire alerts for
  `/api/v1/health/ready` 503 (database/migrations/media marker), `/healthz` failure,
  unhealthy containers, app/importer heartbeat failures
  (`manage.py worker_heartbeat --queue default|imports --max-age 900`), optional
  external-scanner failures, `storage_check` failure/free-space thresholds,
  `verify_media`/`media_audit` anomalies, backup/offsite failures, 429 spikes, repeated
  login failures/security events, and TLS/ACME renewal failures.
- [ ] Confirm no telemetry is enabled and no third-party service is called by the app;
  optional URL import (if enabled) is the sole off-by-default exception and must be reviewed
  for egress isolation.
- [ ] Document your monitoring/alert routing and incident contacts in operator notes (not in
  this repository).

## 8. Optional product URL import (operator decision)

The feature is **off by default** (`FEATURE_URL_IMPORT=false`). Enable only after reviewing
network isolation and accepting the SSRF-safe client limits (ADR 0027):

- [ ] Review the egress network and worker isolation: `importer` is profile `imports`,
  Procrastinate queue `imports`, joins `private` + non-internal `egress`, has no media
  volume and no ports; provide its separate `IMPORTER_SECRET_KEY`/0600 `_FILE` and the
  app worker child consumes only the `default` queue.
- [ ] Apply the host `DOCKER-USER` rules in [`NETWORKING.md`](NETWORKING.md) blocking
  private (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`), CGNAT (`100.64.0.0/10`),
  link-local/metadata (`169.254.0.0/16`, `169.254.169.254`) and IPv6 equivalents
  (`fc00::/7`, `fe80::/10`) from the egress subnet; then test DNS forwarding from the
  egress network and run `scripts/check-egress-isolation.sh --confirm` (operator-run;
  `--dry-run` prints the plan). NAS/OS hosts may restrict `iptables`; the app-level
  SSRF checks remain primary.
- [ ] Set `FEATURE_URL_IMPORT=true` and explicit `URL_IMPORT_MAX_BYTES` (default
  `2097152`) and `URL_IMPORT_TIMEOUT_SECONDS` (default `10`) if desired; review whether the
  egress network could reach private/LAN addresses (the client itself rejects loopback,
  private, link-local, metadata, reserved and special-purpose destinations and revalidates
  redirects).
- [ ] Start `importer` under the `imports` profile
  (`docker compose --profile imports up -d importer`) and verify jobs complete as suggestions only: no saved option/offer/price
  fields change without explicit user action (S26), and audit `import.requested` contains no
  URL/query. To disable, set the flag `false`, stop/remove `importer` and restart
  `app`; API returns 404 and workers fail closed.

## 9. Public exposure and security review (operator only)

- [ ] Commission an independent penetration test before public exposure and address any
  findings, or explicitly accept/document residual risk per your policy.
- [ ] Verify only the reverse proxy is publicly reachable; confirm base Compose has only
  the approved loopback-default web/app port, no `privileged`, no host network and no
  Docker socket; confirm private network remains internal and `importer` egress is
  isolated/off unless enabled.
- [ ] Review [`SECURITY.md`](SECURITY.md), [`security-allowlist.md`](security-allowlist.md)
  and ADR 0036 for residual Debian 12 allowlisted advisories (expiry 2027-01-15) and scanner
  scope limits; rebuild images after Debian/base updates and re-run scanners; re-review
  allowlist before expiry.
- [ ] Review account lifecycle: no open registration, strong password policy, optional TOTP
  MFA, session timeouts, external member capability flags and invitation expiry, and
  operator commands for password reset/session revocation/anonymisation. Keep the
  `create_user`-created owner account secure.
- [ ] Review data-protection defaults: private home address/photos/documents/notes, collect
  only what is needed, no public sharing, archive is read-only and reversible, users are
  deactivated/anonymised rather than deleted, audit events retained for project life,
  security events purged per `SECURITY_EVENT_RETENTION_DAYS`, backups follow your retention.

## 10. Upgrades, rollback and periodic verification (operator only)

- [ ] Before every upgrade: verify a current backup bundle, read `CHANGELOG.md` and any new
  migration/ADR notes, keep the previous release checkout/images, and confirm rollback steps
  in [`DEPLOYMENT.md`](DEPLOYMENT.md) §7.
- [ ] Rebuild images with `docker compose build --pull`; apply migrations
  (`docker compose run --rm --no-deps app python manage.py migrate --noinput`
  when the marker/env are healthy, or with the entrypoint override if needed); recreate
  services; verify healthchecks and a sign-in/page smoke test.
- [ ] Never delete the release local-disk bind-mount directories (`./postgres`, `./data`)
  or backup directories as a rollback step. (Dev/test stacks use the separate named
  `dev-*`/`test-*` volumes. Phase 5 GO removed Redis and its `redisdata` volume;
  PostgreSQL holds the queue/cache.)
- [ ] Periodically run `storage_check`, `media_audit`, `verify_media`, backup restore tests,
  dependency/security scanners (`make security-tools` + `CI=1 make security` in a review
  environment) and review allowlist expiry dates. Keep `SECURITY.md`/`PROGRESS.md`
  evidence current.
- [ ] Re-run the local acceptance gates and, after pushing, observe GitHub CI for every
  release commit; record run ID/head/conclusion.

## 10a. Phase 5 GO operator notes (Procrastinate + DatabaseCache, ADR 0046)

- [ ] Verify the stack has no Redis/beat container and only the approved web/app port is
  published. The combined app and importer healthchecks must report fresh heartbeats:
  `docker compose exec -T app python manage.py worker_heartbeat --queue default --max-age 900`
  and `--queue imports` when the imports profile is enabled.
- [ ] After upgrading a pre-Phase-5 deployment, run `manage.py migrate` (applies the
  Procrastinate schema migrations plus `core/0002` worker heartbeat and `core/0003`
  `renovation_cache`); `renovation_cache` is created automatically and
  `manage.py createcachetable` is an idempotent repair command. Pending password-reset and
  invitation rows created before Phase 5 lack a `token_nonce` and fail closed — re-issue
  them. Rotating `DJANGO_SECRET_KEY` invalidates pending email-link tokens.
- [ ] App-worker/importer `DB_STATEMENT_TIMEOUT_MS` (Compose default `60000`) and
  `EMAIL_TIMEOUT` (default `20`) bound task work; failed/aborted/cancelled jobs remain
  in `procrastinate_jobs` for inspection for `TASK_FAILED_JOB_RETENTION_HOURS`
  (default 168 h) and are then removed by the periodic `purge_old_jobs` task
  (ADR 0047); `retry-stalled-jobs` recovers stalled work.
- [ ] Backups/restores cover the queue and cache tables together with the database; no
  separate Redis persistence/backup step is required.

## 10b. Phase 7 GO/GO operator notes (combined app runner + importer secret, ADR 0050)

- [ ] Confirm the running stack has services `db`, `app` and optional `importer` only
  (no `worker`, `frontend`, `redis` or `beat`) and only `app` publishes the loopback-default
  port `${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`.
- [ ] The `app` container runs as non-root `10001:10001`, read-only rootfs, `cap_drop: ALL`,
  `init: true`, `stop_grace_period: 60s`, and `backend/runner.py` starts Gunicorn + the
  Procrastinate `default` worker as children. Check container health
  (`docker compose ps`) and `docker compose exec -T app python manage.py worker_heartbeat
  --queue default --max-age 900`; app health requires both readiness and the fresh heartbeat.
  If either child exits, the container restarts (fail-together); do not replace the runner
  with a root supervisor.
- [ ] Before starting the optional `imports` profile, provision a strong separate
  `IMPORTER_SECRET_KEY` or 0600 `IMPORTER_SECRET_KEY_FILE`. Missing/weak values fail
  production startup `core.E002`; the main `DJANGO_SECRET_KEY` is not reused. Rotate the
  importer key separately and restart only `importer`; profile-off rendering/startup needs
  no importer key.
- [ ] After upgrades or memory-limit changes, run a photo/upload load check while sampling
  `docker stats --no-stream app db`; app is capped at `1g` / `1.0` CPU with
  `UPLOAD_DECODE_CONCURRENCY=2`. Record the observed measurement and any limit adjustment in
  `docs/PROGRESS.md`.
- [ ] Verify `make prod-boot` (on a host with the documented chown privileges) now includes
  runtime `docker inspect` hardening assertions and kills the default worker child to confirm
  fail-together container restart/readiness. `COMPOSE_BACKEND_SERVICE` defaults to `app` and
  legacy `backend` maps to `app` for backup/restore scripts.

## 11. Acceptance and validation commands

Run these in a review/development environment on the release commit and record exact
results (do not claim commands you did not run; see [`TESTING.md`](TESTING.md) for details):

```sh
make doctor
make ci                    # lint, types, layers, backend/frontend coverage, schema-check,
                           # compose-check, check-register, check-production,
                           # migrations-check, security
make e2e                   # Compose test stack + Playwright + axe sweep (needs Docker)
make security-tools
CI=1 make security         # requires built images for trivy image scans/SBOMs
make test-s24              # S24 suite; live PostgreSQL restore test needs PG env
make check-register        # final S01–S45 named-test mapping
make check-production      # production-tagged checks + check --deploy
make migrations-check
make schema-check
make security-verify       # consolidated security verification (Phase 8, ADR 0051)
make test-phase8           # Phase 8 targeted suites (S41/register/Compose)
```

Fresh-clone validation uses the committed `scripts/fresh_clone_test.sh` (ADRs 0034, 0038).
**Observed result (2026-12-16): PASS, exit 0** from commit
`ae7e86205c1eedfb7872e002f21b223e4a3a81877145f14d01285da2b74cc5fb`:

```sh
./scripts/fresh_clone_test.sh --source "$PWD" --ref HEAD \
  --workdir /home/gekko/fresh-clone-phase15-20261216 --keep-workdir
```

Phases 1–7 all passed: clean clone (no `.env`/`.tools`/caches), `make setup`, detached dev
stack healthy at `http://localhost:3000/healthz`, `migrate` + `seed_demo` (fictional demo
data), dev teardown, `make e2e-deps` (Chromium install; OS-dependency elevation unavailable
non-interactively, warning printed per ADR 0038), and full `make e2e` in a second isolated
project with **20 Playwright tests passed (2.2m)**; teardown removed containers, network and
volumes; post-run `docker compose ls -a`/`docker ps -a` were empty and port 3000 was free.
Evidence retained: `/home/gekko/fresh-clone-phase15-20261216/fresh_clone_test.log` (1094
lines) and `/home/gekko/fresh-clone-phase15-20261216-console.log`. The first attempt from
`7aa0a67` failed only in `make e2e-deps` (`spawn su ENOENT`, non-interactive sudo) and was
fixed in `ae7e862` (ADR 0038); the rerun passed. Full details are in
[`TESTING.md`](TESTING.md) and [`PROGRESS.md`](PROGRESS.md).

The procedure remains available for an operator re-run on the deployment/review host:

```sh
scripts/fresh_clone_test.sh [--source PATH_OR_URL] [--ref REF] [--workdir DIR] [--keep-workdir]
scripts/fresh_clone_test.sh --help
```

Host prerequisites: `git`, `make`, `curl`, Docker Engine with Compose v2, `uv`, Node.js 24
with `npm` (or the documented host-provisioned `.tools/` toolchain, never copied into the
clone), local PostgreSQL via `make test-db-up` for backend tests (consolidated PostgreSQL-only
target, ADR 0041 decision 4; pinned `postgres:17.4-alpine` container on `127.0.0.1:55432`,
database `renovation_test`), and port 3000 free. The script clones committed HEAD (or `--ref`) into an empty
temporary directory with no `.tools`/`.env`/caches, runs `make setup`, builds the static
frontend (`make frontend-build`) and starts the detached dev stack (`compose.yaml` +
`compose.build.yaml` + `compose.dev.yaml`) with an isolated project name, applies
migrations and `seed_demo` through the `app` service, tears the dev stack down, runs
`make e2e-deps` (non-root Chromium plus OS dependencies when elevation is available, ADR
0038) and then `make e2e` in a second isolated stack, always tearing down and never masking
teardown or browser-install failures. Record the exact commit, commands, outputs and date
in `docs/PROGRESS.md`.

## 12. Known limitations/blockers at handover

- **GitHub CI green observed on main; published tags predate the fixes:** run #21
  (`49938703249`, head `deda1b1`) failed on 3 test-only issues; run #23 (`49945832124`,
  head `9e52df7`) failed only `e2e` on the cumulative anonymous throttle; **run #25
  (`50029838239`, head `2d88a58`) succeeded with all 9 jobs green** and scheduled run #24
  (`50020232244`, head `9e52df7`) also succeeded all 9 jobs (ADR 0039). Observed legacy-tag
  refs are `phase-15` → `deda1b1` and `v1.0.0-rc1` → `12e0902`; both remain untouched. ADR 0041
  decision 7 resolves the legacy-tag policy: never move/delete/re-create or rewrite them, the
  next published revision is `v1.0.0-rc2` (Phase 8), and the release workflow excludes both
  legacy tags by name (`docs/PROGRESS.md`, `docs/BLOCKERS.md`).
- **Fresh-clone verification observed locally (not yet on the operator host):**
  `scripts/fresh_clone_test.sh` passed from commit `ae7e862` on 2026-12-16 (exit 0; 20
  Playwright tests in 2.2m; cleanup verified; log retained at
  `/home/gekko/fresh-clone-phase15-20261216/fresh_clone_test.log`). The operator may re-run
  the same command on the deployment/review host; no GitHub CI evidence exists for it.
- **Optional ClamAV (ADR 0042):** no bundled ClamAV service is shipped; production defaults to explicit `SCAN_BACKEND=none` with mandatory validation/sandbox decode. The optional external-daemon backend fails closed and is proven by the separate `clamav-integration` CI job; production scanner verification remains an operator step. Local/e2e default stacks explicitly use `eicar_stub`.
- **Local `make ci` counts (historical observations vs current):** the current Phase 8
  local observations are in [`PROGRESS.md`](PROGRESS.md) (`make ci`: backend 2147 passed /
  2 skipped, 90.74% overall / 98% required paths; frontend 25 files / 185 passed, 76.88%
  lines; register 45/45 ids, 426 occurrences; security PASS 15/15 allowlist). Earlier
  phase observations (Phase 1 `1915 passed / 2 skipped`, register `30/30`; Phase 15
  `1880 passed / 8 skipped`, frontend `187 passed`, and GitHub CI run #25
  `50029838239`/head `2d88a58` green) are historical for those phase trees and do not
  describe the consolidation release candidate. Do not quote old counts as current.
- **Full gate items unobserved locally at Phase 8:** live `make prod-boot` runtime
  assertions (host chown privilege: `prod-boot: ERROR: cannot chown .../data to
  10001:10001`), `make release-scan` (exit 2 in the sandbox; release.sh scan exits 1
  before scan evidence because local Trivy cannot use the Docker socket/engine path),
  `make ci-backup-restore-container` (host lacks PostgreSQL 17 client tools), real
  `DB_MODE=compose` backup/restore integration, production ClamAV verification, host
  firewall/egress probe (`scripts/check-egress-isolation.sh --confirm`), and GitHub
  CI/release (no commit/tag/push). `make release-validate` and `make release-dry-run`
  passed locally for `v1.0.0-rc2`; legacy `phase-15` (`deda1b1`) and `v1.0.0-rc1`
  (`12e0902`) remain untouched.
- **Residual Debian 13 base-image advisories:** 15 distinct high/critical advisories with no
  fixed trixie package (including the krb5 packages pulled by `postgresql-client-17`) are
  narrowly allowlisted per CVE through 2027-01-15 (plus one path-scoped synthetic gitleaks
  test-fixture entry through 2027-06-16). Rebuild images after Debian publishes fixes and
  review/remove rows before expiry; never widen/blanket the allowlist.
- **PostgreSQL-only target:** the consolidated target is PostgreSQL-only (ADR 0041 decision 4);
  local backend verification requires PostgreSQL started with `make test-db-up` (pinned
  `postgres:17.4-alpine` container `renovation-test-db` on `127.0.0.1:55432`, documented URL
  `postgres://postgres:postgres@127.0.0.1:55432/renovation_test`). `backend/config/settings/test.py`
  fails closed with that exact `make test-db-up` command/URL message when no PostgreSQL
  connection is configured (SQLite rejected). The ADR 0005 SQLite fallback is superseded for
  consolidation; historical observations above used it.
- **No FX conversion / optional URL import:** foreign-currency prices are displayed,
  excluded from totals and counted; URL import is off by default and requires the enablement
  review above.
- **Local toolchain parity note:** CI pins Node `24.24.0` and uv `0.13.15` (matching the
  frontend build stage `node:24.24.0-trixie-slim`); historical local Phase 15 observations
  used the local Node 24.11.0/npm 11.6.1 toolchain recorded in `docs/SECURITY.md`/`docs/TESTING.md`.
  Keep CI parity when reproducing release evidence.
- **`make seed-demo` note:** the Make target runs the host `backend/.venv` Django command and
  does not source `.env` or route through Compose; against a Compose dev stack use
  `docker compose ... exec app python manage.py seed_demo` (as shown in README/DEPLOYMENT)
  or export the dev-stack environment first.

## Consolidation Phase 3 operator steps (release `v1.0.0-rc2`)

- Run the documented one-time `mkdir -p` + `chown 10001:10001 "${DATA_LOCATION:-./data}"`
  and `chown 70:70 "${DB_DATA_LOCATION:-./postgres}"` before the first start;
  Compose uses `create_host_path: false` and fails clearly if skipped.
- First boot generates `/data/secrets/secret_key` (0600) and one-time bootstrap
  admin credentials at `/data/secrets/bootstrap/admin-credentials.txt`
  (0700/0600). Read them once with `docker compose exec app cat
  /data/secrets/bootstrap/admin-credentials.txt`, sign in and complete the forced
  password change; the file is then removed. Never commit the file or paste
  credentials into tickets. If you supply `DJANGO_SECRET_KEY` from an external
  secret store instead of the generated file it must be backed up separately (Phase 4
  in-container bundles include only the generated `/data/secrets/secret_key`).
- Set `TRUSTED_PROXY_CIDRS` per hop: `APP_TRUSTED_PROXY_CIDRS` is empty for the
  direct trust-nothing edge; for the Traefik overlay set `TRAEFIK_TRUSTED_PROXY_CIDRS`
  to your proxy network CIDR (never `0.0.0.0/0` or `::/0`). The default single
  published port is loopback-only; a non-loopback `APP_BIND` requires explicit
  `ALLOW_DIRECT_EXPOSURE=true` (core.E013).
- Local/LAN/SSH-tunnel plain HTTP requires explicit `ALLOW_INSECURE_HTTP=true`
  and a noisy startup warning; set `TRUSTED_ORIGINS` with schemes and never
  wildcard hosts. Publish release tags only through `.github/workflows/release.yml`
  (it excludes legacy `phase-15` and `v1.0.0-rc1`); run the `prod-boot` job and
  the operator host checks before announcing a release.

## Consolidation Phase 6 operator steps (single-origin app, `v1.0.0-rc2`)

- Compose services are now `db`, `app` and optional `importer`; the
  Node `frontend` service/image, separate `worker` service and proxy are gone. Use `docker compose exec app
  ...` for `manage.py` commands and read generated bootstrap credentials with
  `docker compose exec app cat /data/secrets/bootstrap/admin-credentials.txt`.
  Host backup scripts default `COMPOSE_BACKEND_SERVICE=app` (legacy `backend`
  is accepted as an alias).
- The single published port is `${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`.
  Behind Traefik, apply `compose.traefik.yaml` (clears the base port, pins
  `TRAEFIK_TRUSTED_PROXY_CIDRS` to your proxy subnet, routes to port 8000) and
  configure the proxy body limit (`maxRequestBodyBytes >= UPLOAD_MAX_BYTES`,
  default 26 MiB) and read/write/idle timeouts above gunicorn's 120 s timeout.
  The direct edge keeps trust-nothing (`APP_TRUSTED_PROXY_CIDRS=` empty).
- Health checks: `GET /api/v1/health/ready` (DB/migrations/media marker) and
  `GET /api/v1/health/live` / `GET /healthz` (liveness alias). HTML responses
  carry a fresh CSP nonce and `Cache-Control: no-store`; `/_next/static/*` is
  immutable-cached. Verify a deep link refresh on a dynamic route (for example
  a project detail or compare page) and an unknown route returning 404 after
  upgrades.
- Rebuild the single root `Dockerfile` image on upgrade; the runtime must have
  no `node` binary. Review the 16-entry allowlist and expiry dates before
  release; never widen or blanket the allowlist. Run `make prod-boot` (needs
  privilege to chown temp dirs) and the GitHub CI/release jobs before
  announcing a release.

## Consolidation Phase 7 operator steps (combined app runner/importer secret, ADR 0050)

- `compose.yaml` now runs services `db`, `app` (combined web + Procrastinate `default`
  worker via `backend/runner.py`) and optional profile-gated `importer`; the separate
  `worker` service is gone. Only `app` publishes the single approved port
  (`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`).
- The app container is non-root `10001:10001`, read-only rootfs, `cap_drop: ALL`,
  `no-new-privileges`, `init: true`, `stop_grace_period: 60s` (runner internal grace
  55 s), `mem_limit: 1g`, with `UPLOAD_DECODE_CONCURRENCY=2`. If the Gunicorn web or
  default worker child exits, the
  runner stops the sibling and the container exits non-zero for automatic restart. Check
  `docker compose ps` and
  `docker compose exec -T app python manage.py worker_heartbeat --queue default --max-age 900`.
- Before starting the `imports` profile, provision a **separate** strong
  `IMPORTER_SECRET_KEY` or a 0600 `IMPORTER_SECRET_KEY_FILE`. Missing/short/placeholder
  keys fail production startup (`core.E002`); the main `DJANGO_SECRET_KEY` is not reused.
  Profile-off rendering/startup does not require the key. Rotate it separately and restart
  only `importer`.
- Backup/restore/prod-boot/release tooling defaults `COMPOSE_BACKEND_SERVICE=app`; legacy
  `backend` maps to `app`. `make prod-boot` now also verifies runtime `docker inspect`
  hardening (non-root/read-only/cap-drop/init/single loopback port) and kills the worker
  child to confirm fail-together restart/readiness (requires host chown privileges).
- After an upgrade or resource-limit change, run a photo-batch/browsing load check and
  sample `docker stats --no-stream app db`; record the observation and any limit/decode
  concurrency adjustment in `docs/PROGRESS.md`. Do not expose `db` or `importer` ports.

## 13. Consolidation Phase 8 operator steps (release candidate `v1.0.0-rc2`, S41)

This repository tree is the Phase 8 release-candidate state for `v1.0.0-rc2`. The
following remain operator-only; nothing here was claimed as observed by the agent.

- **Release-candidate tag policy (operator/orchestrator after review):** confirm the
  review and the recorded gates in `docs/PROGRESS.md`/`docs/BLOCKERS.md` are observed
  green, then create a new tag `v1.0.0-rc2` on the verified commit and push it. Never
  move, delete, re-create or rewrite legacy tags `phase-15` (`deda1b1`) or `v1.0.0-rc1`
  (`12e0902`). The release workflow excludes both legacy tags by name. `make release-validate`
  and `make release-dry-run` can be run locally before tagging; only a tag push exercises
  image push/sign/verify (`make release-verify`) in CI. No `v1.0.0-rc2` tag is created by
  the agent in this task.
- **Egress isolation (S41, optional URL import):** on the target Docker host, apply the
  `DOCKER-USER` rules from [`NETWORKING.md`](NETWORKING.md) for the pinned egress subnet
  (`${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}`): block RFC1918 (`10.0.0.0/8`,
  `172.16.0.0/12`, `192.168.0.0/16`), CGNAT (`100.64.0.0/10`), link-local/metadata
  (`169.254.0.0/16`, `169.254.169.254`) and IPv6 ULA/link-local (`fc00::/7`, `fe80::/10`),
  persist them, and re-apply after Docker/OS upgrades. Test DNS forwarding from the
  egress/importer network after applying rules (a host resolver on a private/LAN address
  may need an explicit allow). Run:
  `scripts/check-egress-isolation.sh --dry-run` then
  `scripts/check-egress-isolation.sh --confirm [--network <compose-project>_egress]`.
  The script is operator-run, requires explicit `--confirm`, uses only a throwaway
  network/container with no privileged/host networking/host mounts/Docker socket, and
  fails closed on any reachable target or untestable probe. NAS platforms may restrict
  `iptables`; app-level SSRF checks (`safe_http.py`, S25) remain primary. Never enable
  URL import before this review.
- **Real-data decision:** before storing real project/personal data, decide data
  classification, retention/RPO/RTO, deletion/anonymisation expectations, backup
  encryption/offsite custody and access controls; record the decision in operator notes
  (not this repository).
- **Optional production scanner:** default `SCAN_BACKEND=none` is supported and secure;
  if malware scanning is required, deploy an external clamd reachable from the private
  network, set `SCAN_BACKEND=clamav` with an explicit non-default `CLAMAV_HOST`, and
  verify clean/EICAR/outage behaviour. Do not claim verification not performed.
- **Backup/restore/retention drills:** verify the in-container schedule and
  `backup_bundle` → `backup_verify` pipeline, run a fresh-scratch `restore_bundle --confirm`
  (including `--restore-secret` semantics), check `backup_prune --dry-run`/retention
  status, confirm `/data/backups` 0700/files 0600 and offsite encryption, and confirm the
  host-mode `scripts/backup.sh` stays non-destructive and excludes the secret key.
  Pre-migration backups (`BOOTSTRAP_PREMIGRATE_BACKUP=true`) must be verified before
  upgrades.
- **Secret handling:** prefer the generated `/data/secrets/secret_key` (0600, included in
  in-container bundles when present) or an operator secret store/file; back up
  externally supplied keys separately. Read generated bootstrap credentials once from
  `/data/secrets/bootstrap/admin-credentials.txt` (0700/0600), complete the forced
  password change, and confirm the file is consumed. Rotate `DJANGO_SECRET_KEY`,
  `IMPORTER_SECRET_KEY`, PostgreSQL/SMTP credentials and TLS keys per
  [`OPERATIONS.md`](OPERATIONS.md); never commit or log secret values.
- **Consolidated security verification and host checks:** run `make security-verify` on a
  host with the built image (or in CI) and optionally `make prod-boot` with chown
  privileges; in the release workflow confirm `make release-verify` (cosign by digest,
  SBOM/provenance attestations). From another host, confirm the loopback-default published
  port refuses remote access when loopback-bound and that spoofed `X-Forwarded-*` headers
  cannot change HTTPS detection or throttle buckets. Verify `docker inspect` shows only
  the single expected published port on `app`, non-root/read-only/cap-drop/no-new-
  privileges/init, no host networking/privileged/Docker socket, and no `node` in the
  runtime image.
- **Observed vs unobserved:** the agent's local observed results are in
  `docs/PROGRESS.md`; `docs/BLOCKERS.md` lists unobserved local items (live host egress
  probe, `make prod-boot` runtime assertions, `make release-scan`,
  `make ci-backup-restore-container`, GitHub CI/release). Never claim an unobserved host
  or CI result.
