# Deployment guide

This guide describes a production deployment of Renovation Manager using the repository's
hardened Compose files. It contains placeholders only — never put real hostnames, secrets,
personal data or real addresses in this document or in a commit. Provisioning the host,
cloud resources, DNS, TLS certificates, reverse proxy and secrets is an **operator-only**
responsibility; the repository does not automate cloud provisioning or deploy anything from
CI.

For the human-only checklist see [`HANDOVER.md`](HANDOVER.md); for backup/restore see
[`BACKUP_AND_RECOVERY.md`](BACKUP_AND_RECOVERY.md); for day-to-day tasks see
[`OPERATIONS.md`](OPERATIONS.md).

## 1. Architecture and exposure

`compose.yaml` is production-shaped and self-contained:

| Service | Profile | Role | Network / storage |
|---|---|---|---|
| `app` | default | Fail-together non-root runner (`backend/runner.py`): Django 5.2 + gunicorn on :8000 serving the REST API and the exported Next.js static frontend on one origin (`/app/frontend-dist`), plus the Procrastinate `default` worker (concurrency 2, 55 s internal stop grace under Compose's 60 s) + heartbeat; the only published port | `private` (only service eligible for the operator proxy network via the Traefik example); local-disk bind mount at `/data` (media at `/data/media`) |
| `db` | default | PostgreSQL 18.7 (`postgres:18.7-alpine`); also holds the Procrastinate queue and `renovation_cache` table | `private`; local-disk bind mount at `/var/lib/postgresql` |
| `importer` | `imports` | Optional Procrastinate worker for URL import queue `imports`; separate `IMPORTER_SECRET_KEY[_FILE]` | `private` + non-internal `egress`; **no `/data` or media mount** |

Redis, Celery beat, the separate Node `frontend` service/image and the separate `worker`
service are removed (Phase 5/6/7 GO, ADR 0046/0048/0049/0050; GO/GO topology row). There is
no broker, scheduler or Node runtime service. Periodic schedules run through Procrastinate's
periodic deferrer inside the `app` runner's `default`-queue worker. If either the web or
worker child exits, the runner terminates the sibling, waits the grace period, escalates to
SIGKILL and exits non-zero so Compose restarts the container.

Security boundary facts:

- **Exactly one web/app port is approved in `compose.yaml`:
  `${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000` on `app`; `db` and
  `importer` are always unpublished.** The dev/test/e2e overrides add loopback-only
  ports for local use; they are not production files. See
  [`NETWORKING.md`](NETWORKING.md).
- The `private` network is `internal: true`. Only `app` may join an operator reverse
  proxy network, via the example override.
- `importer` is the only service that may join the non-internal `egress` network; it
  is profile-gated (`imports`), has no `/data` or media mount and is off unless the optional URL
  import feature is explicitly enabled and started by the operator.
- Application services (`app`, `importer`) run as non-root uid/gid
  `10001:10001`, read-only root filesystems with tmpfs `/tmp` and `/dev/shm` (gunicorn
  worker tmpdir), `cap_drop: ["ALL"]`, `no-new-privileges:true`, `init: true`,
  pids/memory/CPU limits (`app` 1g, `importer` 512m), `restart: unless-stopped`,
  healthchecks and `depends_on` healthy conditions. `app` has no root supervisor.
- One root multi-stage `Dockerfile` builds the frontend in a digest-pinned
  `node:26.15.1-trixie-slim` stage and copies only the static `.dist` into the
  digest-pinned `python:3.14.11-slim-trixie` runtime; the runtime fails the build if
  `node`/`npm` is present. Debian security upgrades are applied at build time. See
  ADR 0036, ADR 0048/0049 and [`SECURITY.md`](SECURITY.md).

## 2. Host preparation and prerequisites

Operator responsibilities before starting the stack:

1. Provision a Linux host or VM with Docker Engine and the Compose v2 plugin, git and a
   shell. A dedicated VM is recommended if strong isolation from the home LAN is needed.
2. Choose the public hostname (placeholder below: `app.example.com`) and create DNS and
   TLS certificates through your reverse proxy/ACME provider. Do not put the real hostname
   in repository files.
3. Check out the release commit/tag (`v1.0.0-rc2` once pushed by the operator) into a
   deployment directory.
4. Make sure the host firewall and Docker forwarding cannot expose database,
   app, importer or scanner ports. See the network isolation checklist in §9.
5. Backup/restore host prerequisites depend on the chosen mode:
   - `DB_MODE=local` runs database tools and `manage.py` on the host; install PostgreSQL 18
     client tools (`pg_dump`, `pg_restore`, `psql`) matching `postgres:18.7-alpine`, provide
     host Python 3 with the backend Django environment (`backend/.venv` from `make setup`,
     or `PYTHON_BIN` pointing at a Django-capable Python), and export
     `APP_ENV`/`DJANGO_SETTINGS_MODULE` plus the other `manage.py` settings. `make backup`
     and `make restore-test` require `backend/.venv`. The CI-only helper
     `make install-pg-client-18` is not required on a production host.
   - `DB_MODE=compose` runs `pg_dump`/`psql`/`pg_restore` in `COMPOSE_DB_SERVICE` and
     `manage.py` through `COMPOSE_BACKEND_SERVICE` via `docker compose run --rm --no-deps
     -T` using that service's environment, temporarily bind-mounting host summary/media
     paths. It needs Docker/Compose and host Python 3 (stdlib only, for manifest/checksum
     helpers), but **no host PostgreSQL client and no host backend virtualenv**.
     `COMPOSE_BACKEND_SERVICE` defaults to `app` (legacy `backend` maps to `app`) and is
     validated; `MANAGE_CMD` (when set) takes precedence and runs on the host. See
     [`BACKUP_AND_RECOVERY.md`](BACKUP_AND_RECOVERY.md) §3.

## 3. Configuration and secrets

Copy the production example to a local, untracked `.env` and replace every placeholder:

```sh
cp deploy/examples/env.production.example .env
chmod 600 .env
```

`deploy/examples/env.production.example` contains placeholders only. Required values and
their contracts:

| Variable | Required value / contract |
|---|---|
| `APP_ENV` | `production` — selects production behaviour and enables the fail-closed startup gate. `config/settings/production.py` also forces `APP_ENV="production"` (and non-console email when SMTP is unset), and `backend/entrypoint.sh` runs the gate when `APP_ENV=production` **or** `DJANGO_SETTINGS_MODULE=config.settings.production`, so production settings cannot start unchecked. |
| `DJANGO_SETTINGS_MODULE` | `config.settings.production` |
| `DJANGO_SECRET_KEY` | ≥ 50 random characters, not a known placeholder or marker (`placeholder`, `change-me`, `replace-with`, `not-for-production`, etc.); generate with a local cryptographic tool (for example `openssl rand -base64 48` or a password manager), never reuse dev values, never commit or print it |
| `DJANGO_ALLOWED_HOSTS` | Comma-separated explicit public hostname plus internal `app` and `localhost` (placeholder example: `app.example.com,app,localhost`); empty or any `*` fails startup |
| `PUBLIC_APP_URL` | `https://` public origin of the single app/static-frontend server (placeholder example: `https://app.example.com`); `http://` fails startup |
| `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_DB` | Database credentials and database name; generate a distinct strong `POSTGRES_PASSWORD` (placeholder `replace-me` is not acceptable). Compose builds `DATABASE_URL` internally from these values |
| `SCAN_BACKEND` | `none` (explicit production default; image validation + sandboxed re-encode still enforced) or `clamav` with an explicit non-default `CLAMAV_HOST`; `eicar_stub`/empty/unknown rejected at startup. No bundled ClamAV service is shipped |
| `CLAMAV_HOST` / `CLAMAV_PORT` | Required explicit non-default clamd host/port only when `SCAN_BACKEND=clamav` (optional external daemon) |
| `ALLOWED_UPLOAD_TYPES` | `image/jpeg,image/png,image/webp` (narrow-only) |
| `UPLOAD_DECODE_MEMORY_MB` / `UPLOAD_DECODE_CPU_SECONDS` / `UPLOAD_DECODE_WALL_TIMEOUT_SECONDS` / `UPLOAD_DECODE_CONCURRENCY` | `768` / `20` / `30` / `2` |
| `ENABLE_HSTS` | Keep `false` until HTTPS is verified end-to-end, then set `true` and restart |
| `FEATURE_OCR_IMPORT` | `false` by default; reads text from photos on this server, see `OPERATIONS.md` §12 |
| `OCR_TIMEOUT_SECONDS` | `180`; the longest that reading one photo may take. Raise it if photos fail on a slow processor |
| `FEATURE_URL_IMPORT` | `false` by default; leave off unless you complete the §8/§10 enablement review |
| `URL_IMPORT_MAX_BYTES`, `URL_IMPORT_TIMEOUT_SECONDS` | Explicit limits when URL import is enabled (defaults `2097152`, `10`) |

Additional values you may set:

- `CSRF_TRUSTED_ORIGINS`: derived from `PUBLIC_APP_URL` by default; override only when a
  different HTTPS origin must be trusted.
- `APP_BIND` / `APP_PORT`: host address and port for the single approved web/app
  publication (defaults `127.0.0.1` / `8080`, added in Phase 3A). A non-loopback
  `APP_BIND` fails production check `core.E013` unless `ALLOW_DIRECT_EXPOSURE=true`
  is set explicitly.
- `ALLOW_DIRECT_EXPOSURE`: default `false`. When `true`, direct non-loopback bind is
  allowed and trust-nothing mode is forced (`TRUSTED_PROXY_CIDRS` ignored).
- `TRUSTED_PROXY_CIDRS`: comma-separated IPv4/IPv6 CIDRs of immediate proxy peers
  whose forwarded headers are trusted; empty default = trust none. Never use
  `0.0.0.0/0` or `::/0` (ignored with warning `core.W001`). See
  [`NETWORKING.md`](NETWORKING.md) for CIDR discovery and proxy patterns.
- `MEDIA_MIN_FREE_MB`: minimum free media space checked by `storage_check`/startup context
  (default `1024` MiB).
- Email: `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`,
  `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`. If SMTP is not configured, email is disabled and
  password resets use the operator fallback (`manage.py set_password`).
- Reverse proxy example variables: `PROXY_NETWORK`, `PROXY_ROUTER_NAME`, `PROXY_HOST`,
  `PROXY_ENTRYPOINT`, `PROXY_CERT_RESOLVER`.
- Media bind-mount example variable: `MEDIA_HOST_PATH`.
- `GUNICORN_WORKERS` / `GUNICORN_THREADS` (honoured by `backend/gunicorn.conf.py`
  and forwarded into the `app` container by `compose.yaml`; defaults `2` workers
  × `4` threads, validated 1–64; keep within the container CPU/memory limits).
  Gunicorn uses `gthread`, timeout 120 s, graceful 30 s, keepalive 5 s, request
  line/field limits and `worker_tmp_dir=/dev/shm`. The same container also runs the
  single Procrastinate `default` worker child, so `app` is limited to `1g` memory.
- `DB_STATEMENT_TIMEOUT_MS`: app worker/importer PostgreSQL statement timeout
  (Compose default `60000`). `EMAIL_TIMEOUT` defaults to 20 s.
  `WORKER_HEARTBEAT_INTERVAL_SECONDS`/`WORKER_HEARTBEAT_MAX_AGE_SECONDS` default
  30/900 and govern the durable `core.WorkerHeartbeat` rows used by Compose
  healthchecks (`manage.py worker_heartbeat --queue ... --max-age 900`).
- `UPLOAD_DECODE_CONCURRENCY` (default `2`) caps sandboxed decode concurrency in the
  combined app container so photo batches cannot starve web/worker requests.
- `IMPORTER_SECRET_KEY` / `IMPORTER_SECRET_KEY_FILE`: separate importer key (env wins;
  `_FILE` must be a 0600 file; missing/unreadable/insecure fails closed). Required with a
  strong non-placeholder value when the `imports` profile runs; `core.E002` rejects a
  missing/weak importer key for the importer role and the main `DJANGO_SECRET_KEY` is
  never reused. Profile-off rendering does not require it.
- `APP_SERVICE_ROLE` is set explicitly per Compose service (`app`, `importer`; settings
  default `backend` for direct runs). Only `importer` (no media volume) is exempt from the
  S23 media marker/writability checks; every other production check is enforced for all
  roles, and an unset/unknown/case-variant role fails closed on the media checks. Do not
  override it to bypass checks.
- `FRONTEND_DIST_DIR`: exported static frontend directory (default
  `/app/frontend-dist` in the image; `backend/config/settings/base.py` falls back to
  `frontend/.dist` for local runs).

Secret handling:

- Keep `.env` out of git (it is ignored) and out of image layers. Prefer your secret
  manager or environment injection over a plain file when available.
- Use distinct secrets for the application key and PostgreSQL; do not reuse credentials
  from development or CI.
- Never place secrets in `NEXT_PUBLIC_*` variables, Compose build args, logs or host-mode
  backup bundles. The only approved exception is the generated in-container secret-key
  entry (`BACKUP_INCLUDE_SECRET_KEY=true`, mode 0600 manifest entry; ADR 0041 decision 2 /
  ADR 0045); operator-supplied env/secret-store keys are never copied into bundles. Rotate
  secrets per [`OPERATIONS.md`](OPERATIONS.md) if exposure is suspected.

## 4. Bootstrap ordering and the production startup gate (S23)

Production processes (`app`, `importer`) run through
`backend/entrypoint.sh`. `app` runs the fail-together runner, so bootstrap and the
production check execute once before both Gunicorn and the Procrastinate `default`
worker children start. When `APP_ENV=production` **or**
`DJANGO_SETTINGS_MODULE=config.settings.production`, normal startup
runs bootstrap (`app` only) and then:

```sh
python manage.py check --tag production --fail-level ERROR
```

and refuses to `exec` the service if any production check fails. Checks include debug off,
strong/non-placeholder secret, explicit non-wildcard hosts, HTTPS public URL, valid
database URL, HTTPS CSRF trusted origins, secure session/CSRF cookies, the media
marker present **and writable** under `MEDIA_ROOT`, an explicit accepted scanner mode (`none`, or `clamav` with a non-default explicit `CLAMAV_HOST`), and the
capability-map system check. The media marker/writability checks are role-aware: Compose
sets `APP_SERVICE_ROLE` per service and only `importer` (which has no
media volume by design) is exempt from `E010`/`E012`; all other production checks still
run for every role, and unset/empty/unknown/case-variant roles fail closed. No secret
values are printed. Explicit operator `manage.py` backup/restore/maintenance verbs
(`restore_bundle`, `maintenance_mode`, `backup_bundle`, `backup_verify`, `backup_status`,
`backup_prune`) instead skip the entire `RUN_BOOTSTRAP` preflight/bootstrap sequence and
the S23 startup check so restore works on a fresh/partial stack; their commands enforce
their own checks.

Because the media marker must exist for the media-using service (`app`)
before the gate passes, the initial bootstrap commands must be run with an entrypoint
override until the marker exists (or let first-boot `RUN_BOOTSTRAP=true` create it):

```sh
# 1. Start dependencies needed for bootstrap (no bundled ClamAV service).
#    PostgreSQL also hosts the Procrastinate queue and DatabaseCache table.
docker compose up -d db

# 2. Optional explicit bootstrap with the entrypoint override.
docker compose run --rm --no-deps --entrypoint /bin/sh app \
  -c "python manage.py init_media_marker"
docker compose run --rm --no-deps --entrypoint /bin/sh app \
  -c "python manage.py migrate --noinput"

# 3. Create the first operator user (interactive password prompt; no registration UI).
#    On an empty database bootstrap normally generates one-time admin credentials at
#    /data/secrets/bootstrap/admin-credentials.txt (read once, forced change on sign-in).
docker compose run --rm -it --no-deps --entrypoint /bin/sh app \
  -c "python manage.py create_user admin@example.invalid 'Operator Name'"

# 4. Start the full production stack (SCAN_BACKEND=none by default; external clamd optional).
docker compose up -d --build
```

Notes:

- If you use `deploy/examples/compose.media-bind.example.yaml`, create
  `${MEDIA_HOST_PATH}` first and make it writable by container uid/gid `10001:10001`
  (`create_host_path: false` fails closed if the host directory is absent).
- `init_media_marker` creates `.renovation-media-ok` inside the media root. If you recreate
  the media bind-mount directory or restore an empty media directory, create the marker again with the
  entrypoint override (or ensure your restored media archive includes it) before starting
  the production processes.
- `create_user` is the only way to create the first account; there is no open registration.
  The command prompts for the password without echo and runs Django password validators.
  `--password-env` exists for CI/e2e only — never store a production password in a shell
  history or env var on a shared host.
- `seed_demo` is development/test only and refuses production. Never run it on a production
  deployment.
- No bundled `clamav` service/profile/volume is shipped (ADR 0042). Production defaults to explicit `SCAN_BACKEND=none`; operators who need malware scanning configure an external daemon via `SCAN_BACKEND=clamav` and an explicit non-default `CLAMAV_HOST`. `importer` is in the `imports` profile and is
  optional and off by default.

### Verify health after bootstrap

The base Compose file publishes exactly one port: the approved loopback-default
`app` port `${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`; `db` and
`importer` publish none. Check container health and use `exec` for internal
probes; public checks go through your reverse proxy (or the approved published
edge) at the real hostname:

```sh
docker compose ps
docker compose exec -T app python -c \
  "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/api/v1/health/live').read().decode())"
docker compose exec -T app python -c \
  "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/api/v1/health/ready').read().decode())"
docker compose exec -T app python -c \
  "import urllib.request; print(urllib.request.urlopen('http://localhost:8000/healthz').read().decode())"
curl -fsS https://app.example.com/healthz
curl -fsS https://app.example.com/api/v1/health/ready
```

`GET /api/v1/health/live` reports process liveness and `GET /healthz` is the same
Django JSON liveness alias; `GET /api/v1/health/ready` returns
`200 {"status":"ok"}` or `503 {"status":"unavailable"}` based on the database,
pending migrations and (in production) the media marker (no Redis; Phase 5 GO).
The `app` healthcheck combines the canonical `/api/v1/health/ready` probe with
`manage.py worker_heartbeat --queue default --max-age 900`; the optional `importer`
healthcheck checks `--queue imports`. Readiness is an availability probe only; it
does not replace startup validation or expose configuration details.

### Production startup checks summary (S23)

The production-tagged checks (`backend/config/checks.py`, ADR 0029) fail closed for:

- `core.E001` — `DEBUG` on;
- `core.E002` — `DJANGO_SECRET_KEY` (or, for `APP_SERVICE_ROLE=importer`, the separate `IMPORTER_SECRET_KEY`) missing, shorter than 50 characters or placeholder;
- `core.E003` — `DJANGO_ALLOWED_HOSTS` empty or containing `*`;
- `core.E004` — `PUBLIC_APP_URL` not `https://`;
- `core.E005` — missing/invalid `DATABASE_URL` (PostgreSQL only; `core.E006`/Redis
  retired on Phase 5 GO);
- `core.E007`–`core.E009` — non-HTTPS/wildcard CSRF trusted origins, insecure session or
  CSRF cookie;
- `core.E010` / `core.E012` — missing media marker, or media marker/root not writable
  (enforced for all roles except the explicitly exempt `importer`);
- `core.E011` — `SCAN_BACKEND` is not `none` or `clamav`, or `clamav` lacks an explicit non-default `CLAMAV_HOST`;
- `core.E013` — `APP_BIND` is non-loopback while `ALLOW_DIRECT_EXPOSURE` is not explicitly `true` (ADR 0043);
- the capability-map system check from `backend/apps/projects/checks.py`.

`make check-production` runs the production-tagged check and
`manage.py check --deploy --fail-level ERROR` against a synthetic CI-only environment
using placeholder hostnames and a temporary media marker; it is included in `make ci` and
CI. It does not contain or print production secrets.

## 5. Reverse proxy and example overrides

Only `app` should be reachable by the reverse proxy. Use the operator examples as
starting points; never apply them from CI:

- **Traefik example** (`deploy/examples/compose.traefik.example.yaml`, and the
  `compose.traefik.yaml` overlay used by `prod-boot`): clears the base published port with
  `!reset []`, joins only the `app` service to the external network named by
  `${PROXY_NETWORK}`, pins `TRUSTED_PROXY_CIDRS` from `TRAEFIK_TRUSTED_PROXY_CIDRS`
  (for example the proxy subnet `172.29.0.0/24`), and adds Traefik v3 labels derived from
  `${PROXY_ROUTER_NAME}`, `${PROXY_HOST}`, `${PROXY_ENTRYPOINT}`,
  `${PROXY_CERT_RESOLVER}` and server port 8000. The proxy network must already exist and
  be managed by the operator. Set placeholder values in `.env`, for example
  `PROXY_NETWORK=proxy`, `PROXY_ROUTER_NAME=renovation-manager`,
  `PROXY_HOST=app.example.com`, `PROXY_ENTRYPOINT=websecure`,
  `PROXY_CERT_RESOLVER=letsencrypt`.
- Configure the proxy's body limit (at least `UPLOAD_MAX_BYTES`, default 26 MiB) and
  read/write/idle timeouts above gunicorn's 120 s timeout so streaming uploads are not
  buffered/truncated before Django's 413 response and slow requests are bounded end to end.
- **Media bind-mount example** (`deploy/examples/compose.media-bind.example.yaml`):
  overrides the combined `app` service's base `/data` storage with a
  host bind mount of `${MEDIA_HOST_PATH}` at `/data` using `bind: { create_host_path: false }`.
  Create the host directory yourself and set ownership for uid/gid `10001:10001` (and
  group-readable/writable as appropriate for your backup tooling). The example intentionally
  does not add a `/data` or media mount to `importer`.

Example invocation with the Traefik override (operator applies only after configuring the
proxy network and `.env`):

```sh
docker compose -f compose.yaml -f deploy/examples/compose.traefik.example.yaml up -d --build
```

Keep proxy TLS termination and HSTS decisions in the operator's proxy/Django settings:
`ENABLE_HSTS` stays `false` until HTTPS and redirects are verified, then set `true` and
restart the app stack.

## 6. Compose hardening (S22) and official-image notes

The base file is tested by `backend/tests/infra/test_compose_render.py` (S22) for both YAML
and `docker compose config --format json` rendered invariants. Key postures:

- Exactly one `ports:` entry on `app` (`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`);
  no ports on `db`/`importer`; no `privileged`, no `network_mode: host`,
  no Docker socket mounts; base `private` network is internal; overrides only add loopback
  ports for dev/test/e2e.
- Application services (`app`, `importer`):
  `user: "10001:10001"`, `read_only: true`, tmpfs `/tmp` and `/dev/shm` (gunicorn
  `worker_tmp_dir`), `cap_drop: ["ALL"]`,
  `security_opt: ["no-new-privileges:true"]`, `init: true`, `pids_limit: 256`,
  `mem_limit`/`cpus`, `restart: unless-stopped`, healthchecks and healthy `depends_on`.
  Both use `stop_grace_period: 60s`; `app` runs `backend/runner.py` (no root supervisor)
  and fails together if either child exits.
- `db`: official `postgres:18.7-alpine`, runs as its image `postgres` account `70:70`
  (supported non-root entrypoint path), read-only rootfs with tmpfs `/tmp` and
  `/var/run/postgresql`, `cap_drop: ALL`, no extra capabilities. PostgreSQL stores the
  Procrastinate queue tables and `renovation_cache` table; Redis/beat are removed
  (Phase 5 GO, ADR 0046).
- **No bundled ClamAV:** the bundled `clamav` service/profile/volume is not shipped (ADR 0042). `SCAN_BACKEND=none` is explicit and secure because mandatory image-only detection, pixel/size limits and sandboxed decode/re-encode still run; an external daemon is optional and fails closed when unreachable. CI keeps a separate optional `clamav-integration` job.

App/importer healthchecks:

- `app`: canonical `GET /api/v1/health/ready` AND
  `python manage.py worker_heartbeat --queue default --max-age 900` (fresh durable
  heartbeat derived from the Procrastinate worker loop/job liveness; a hung loop stops
  refreshing and the check exits non-zero).
- `importer`: `python manage.py worker_heartbeat --queue imports --max-age 900`.
- The app worker consumes only `default`; the importer consumes only `imports` and does
  not run the periodic deferrer. The app worker runs the Procrastinate periodic schedules.

## 7. Upgrades and rollback

Before changing anything:

1. Take a clean backup and verify the bundle manifest according to
   [`BACKUP_AND_RECOVERY.md`](BACKUP_AND_RECOVERY.md). Back up database, media bytes,
   `.env`/secrets (separately protected) and Compose/override files.
2. Read [`CHANGELOG.md`](../CHANGELOG.md), release notes and any new migration/ADR notes.
3. Deploy the new release commit on the host and rebuild images:

   ```sh
   git fetch --tags
   git checkout v1.0.0-rc2   # operator pushes/verifies the release tag first
   docker compose build --pull
   ```

4. Because the media marker already exists on a healthy deployment, apply migrations with
   the normal service entrypoint (or the override if the media directory/bind mount was
   replaced):

   ```sh
   docker compose run --rm --no-deps app \
     python manage.py migrate --noinput
   ```

5. Start/recreate services and verify container health, `/api/v1/health/ready` and a
   functional sign-in/page check through the proxy:

   ```sh
   docker compose up -d
   docker compose ps
   ```

6. Review allowlist expiry dates (currently 2027-01-15 for residual Debian 12 advisories;
   see [`security-allowlist.md`](security-allowlist.md)) and rebuild images when base
   packages or pinned tools are updated. Run `make security-tools`/`CI=1 make security` in a
   review environment when the allowlist or dependencies change.

Rollback:

- Redeploy the previous release commit/images and recreate services.
- Use the `compose.yaml` of that release too. Images before `v1.0.0-rc5` do not contain the
  healthcheck script that newer files call, so Docker would report them as unhealthy (ADR 0072).
- Database migrations are forward-only unless a migration explicitly supports reverse;
  if the new release applied an incompatible migration, stop application services, restore
  the pre-upgrade backup into a **named, empty** recovery database using
  `scripts/restore.sh` (never drop the production database via a script), verify with
  `manage.py verify_restore`, then point the stack at the verified database.
- Never delete the release local-disk bind-mount directories (`./postgres`, `./data`)
  or backup directories as a rollback step. Keep backups/offsite copies per operator
  retention. (Dev/test stacks use the separate named `dev-*`/`test-*` volumes. Phase 5
  GO removed Redis and its volume; PostgreSQL holds the queue/cache.)

## 8. Network isolation checklist (operator action)

The repository publishes exactly one host port (the approved web/app entry point,
loopback default) and uses an internal private network, but the operator must still
verify the runtime environment before exposing the service:

- [ ] Confirm `docker compose -f compose.yaml config` shows only the approved loopback-default
      port on `app`, no ports on `db`/`importer`, and
      `private.internal: true`; confirm only `app` is attached to the operator
      proxy network.
- [ ] Configure the host firewall and Docker forwarding rules so containers cannot reach
      the home LAN, NAS administration interfaces or other private services. Consider a
      dedicated VM or VLAN if strong isolation is required.
- [ ] Confirm the host exposes only the reverse proxy ports (typically 443/80); no
      database, app, importer or scanner ports are reachable from untrusted
      networks.
- [ ] Keep `importer` stopped/disabled (`FEATURE_URL_IMPORT=false`, no `imports`
      profile) unless URL import is explicitly approved. If enabled, apply the
      `DOCKER-USER` rules from [`NETWORKING.md`](NETWORKING.md) for the pinned egress
      subnet (`${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}`) blocking RFC1918/link-local/
      metadata/CGNAT destinations, test DNS forwarding from the egress network, run
      `scripts/check-egress-isolation.sh --confirm`, start only the `importer` service
      with its own profile/queue, and note that its SSRF client rejects
      private/loopback/link-local/metadata/reserved destinations; it has no media
      volume and no ports. NAS/OS hosts may restrict `iptables`; the app-level SSRF
      checks remain primary.
- [ ] Verify outbound network policy for application containers: no telemetry or third-
      party calls occur, and URL import (when enabled) is the sole explicit exception.
- [ ] Test that a compromised container cannot reach LAN/NAS administration endpoints and
      that only `app` is reachable through the proxy; record the result in operator
      notes.
- [ ] Confirm `.env` and secret storage are readable only by the operator/deployment user
      and not baked into images or backups committed to git.

## 9. Known deployment limitations and release-candidate notes

- ClamAV is optional and not bundled (ADR 0041 decision 1 / ADR 0042). Production defaults to explicit `SCAN_BACKEND=none`; mandatory image validation and sandboxed re-encode still apply. Operators who need malware scanning point `SCAN_BACKEND=clamav` at an external daemon with an explicit non-default `CLAMAV_HOST`; an unreachable/failing scanner fails closed and never falls back to `none`. The optional `clamav-integration` CI job (which pins `clamav/clamav:1.4.7` and sets `REQUIRE_CLAMAV=1`) proves the external daemon backend; production verification remains an operator step. See [`BLOCKERS.md`](BLOCKERS.md).
- Trusted-proxy/exposure model (Phase 2/6, ADR 0043/0048): `TRUSTED_PROXY_CIDRS` defaults empty (trust nothing), untrusted forwarded headers are stripped, and non-loopback `APP_BIND` requires `ALLOW_DIRECT_EXPOSURE=true` (`core.E013`), which forces trust-nothing mode. Django is now the single origin (no Node hop): behind Traefik pin `TRAEFIK_TRUSTED_PROXY_CIDRS` to the exact proxy subnet; the direct edge remains trust-nothing. See [`NETWORKING.md`](NETWORKING.md).
- **Historical Phase 15 observations (not current):** the Phase 15 local `make ci`
  evidence (backend 1880 passed / 8 skipped, 94.34 % overall / 99 % required paths;
  frontend 187 passed / 76.9 % lines; register 26/26; `make e2e` 20 passed; fresh-clone
  verification from `ae7e862`) and GitHub CI runs #21/#23/#25 (run #25 observed SUCCESS
  on head `2d88a58`, ADR 0039) describe the pre-consolidation tree. Current local
  observations for the consolidation Phases 0–8 are recorded in
  [`PROGRESS.md`](PROGRESS.md); do not quote Phase 15 counts as current.
- **Release/tag policy resolved (ADR 0041 decision 7):** legacy tags `phase-15`
  (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) are never moved, deleted, re-created or
  rewritten. The next published revision is `v1.0.0-rc2`; the Phase 8 tree is the
  release-candidate state and the tag is created only after review/observed gates. Real
  `DB_MODE=compose` backup/restore integration and optional external ClamAV verification
  remain operator actions/unobserved.
- Residual Debian 13 base-image advisories with no fixed trixie package (16 entries,
  including the krb5 packages pulled by `postgresql-client-18` and the glibc advisory
  reclassified between Trivy DB updates, ADR 0054) are narrowly allowlisted until
  2027-01-15. Review [`security-allowlist.md`](security-allowlist.md) before deployment
  and rebuild images after Debian publishes fixes.
- No cloud provisioning, DNS management, certificate issuance, secret generation, backup
  storage, offsite replication or monitoring service is automated by this repository.
  Follow [`HANDOVER.md`](HANDOVER.md) and [`OPERATIONS.md`](OPERATIONS.md).

## Consolidation Phase 3 release layout (`v1.0.0-rc2`)

- `compose.yaml` is image-only (build contexts live in `compose.build.yaml`);
  exactly one published port exists on `app` at
  `${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000` (Phase 6 GO, ADR 0048/0049).
  Requires Compose >= 2.24 for `!reset`/`!override` in `compose.traefik.yaml` and
  the dev/e2e overrides.
- Storage is two Docker volumes, `app-data` (`/data`) and `db-data`, and needs no
  host preparation (ADR 0064). `docker compose down -v` deletes both, backups
  included. Set `DATA_LOCATION`/`DB_DATA_LOCATION` to use local-disk folders (no
  SMB/NFS), and prepare them first as shown in the README. Compose creates a
  missing folder as root, and the stack then fails to start until you `chown` it.
- Copy `.env.example` to `.env` and set `PUBLIC_APP_URL` and `POSTGRES_PASSWORD`;
  allowed hosts and trusted origins follow the URL. Dev uses `.env.dev.example`
  via `make setup`.
- First boot order: preflight resolves/generates `/data/secrets/secret_key`
  (0600) and creates `/data` layout + media marker -> `manage.py bootstrap`
  (advisory lock, migrations, bootstrap admin with one-time credentials at
  `/data/secrets/bootstrap/admin-credentials.txt`, 0700/0600) -> production
  check -> exec. `RUN_BOOTSTRAP=true` only applies to `app`.
- Service roles: `app` runs the combined web + Procrastinate `default` worker runner
  (Phase 7, ADR 0050); `importer` (profile `imports`, no `/data` mount) requires its own
  `IMPORTER_SECRET_KEY[_FILE]`. Phase 5 GO (ADR 0046) removed Redis and Celery beat;
  `importer` has a durable heartbeat healthcheck.
- Base images are digest-pinned Debian 13 (`trixie`) tags with OCI labels;
  third-party images (`postgres`, `mailpit`) are digest-pinned. Release
  images are built/scanned/allowlisted before push, pushed with provenance and
  SBOM attestations, signed keyless by digest and uploaded with `compose.yaml`,
  `.env.example` and `README.md`.
- `make prod-boot` (and the CI `prod-boot` job) verifies the release stack end
  to end; incremental local/LAN plain HTTP requires `ALLOW_INSECURE_HTTP=true`
  (explicit warning) and scheme-qualified `TRUSTED_ORIGINS`.


## Consolidation Phase 4A/4B: backup schedule, retention, upgrade safety and maintenance (ADR 0045)

- **Backup schedule and retention:** `BACKUP_SCHEDULE` (default `0 3 * * *`, empty
  disables) runs `scheduled_backup` in the `app` worker child: backup -> same-run
  `backup_verify` -> gated `backup_prune --run-id` only if both succeeded.
  `BACKUP_RETENTION_ENABLED=true` (set false to disable deletion only),
  `BACKUP_KEEP_DAILY=7`/`WEEKLY=4`/`MONTHLY=3`, `BACKUP_MIN_FREE_GB=5`,
  `BACKUP_INCLUDE_MEDIA=true`, `BACKUP_INCLUDE_SECRET_KEY=true`, optional
  `BACKUP_EXTRA_PATH` (copy-only, never pruned). `/data/backups` is 0700 and files 0600;
  encrypt offsite copies.
- **Secret key:** with neither `DJANGO_SECRET_KEY` nor `DJANGO_SECRET_KEY_FILE` set, the
  generated `/data/secrets/secret_key` is included in bundles as `secret-key-<TS>` mode
  0600 with a manifest checksum and restored only with `restore_bundle --restore-secret`
  (existing key overwrite requires `--force-secret`). Env/secret-store keys are not in
  bundles (`secret_key_included: false`) and must be backed up separately. Host
  `scripts/backup.sh` stays non-destructive and excludes the secret key.
- **Pre-migration backup:** `BOOTSTRAP_PREMIGRATE_BACKUP` defaults to **true**; when
  pending migrations would run against an existing schema, bootstrap creates and verifies
  a pinned `pre_migration: true` bundle first and refuses to migrate if backup/verification
  fails. Fresh databases skip it. These bundles are never auto-pruned.
- **Upgrade checklist (forward-only / expand-contract):** review `CHANGELOG.md`, verify a
  current backup, stop/drain old task workers (for a pre-Phase-5 upgrade also stop
  `beat`/Redis; Phase 5 upgrade drain in `docs/OPERATIONS.md`), enable maintenance mode if a restore may be
  needed, run the new release bootstrap (automatic pre-migration bundle + migrations),
  verify `manage.py check --tag production --fail-level ERROR` and
  `/api/v1/health/ready`, then confirm the audit append-only triggers and row counts.
  Migrations are forward-only; rollback is restore-from-bundle
  (`restore_bundle ... --confirm`, maintenance mode enforced), not down-migrations.
- **Database flags and major upgrades:** `compose.yaml` pins PostgreSQL 18.7 by digest and
  runs `postgres -c max_connections=100 -c shared_buffers=128MB` aligned with
  `mem_limit: 512m`. For a PostgreSQL major upgrade, use `pg_dump`/`pg_restore` with
  matching client tools (`make install-pg-client-18` on hosts, bundled
  `postgresql-client-18` in the image) into a fresh data directory after a verified
  bundle; never re-use the old data directory across majors.
  Moving from PostgreSQL 17 (up to `v1.0.0-rc5`) to 18: run `backup_bundle` on the old
  version and keep the `/data` volume. Start the new version with an empty database
  directory mounted at `/var/lib/postgresql` (not `.../data`), then run
  `restore_bundle <bundle> --confirm --force --confirm-force`. The force flags are needed
  because the app has already created its tables on first start.
- **Maintenance mode / restore:** `manage.py maintenance_mode --enable|--disable|--status`
  toggles the 0600 `/data/maintenance` flag; API routes return the standard 503
  `maintenance_mode` envelope except health endpoints. `restore_bundle` verifies the
  bundle, enables maintenance mode, and validates every refusal precondition before
  mutating the database: non-empty database/media require `--force --confirm-force`,
  `MEDIA_ROOT` must be configured and not a symlink, and `--restore-secret` requires a
  0600 non-symlink bundle secret, a non-symlink target directory and no existing target key
  unless `--force-secret`. It clears maintenance mode on success only; refusals happen
  before `pg_restore` and leave targets unchanged.
- **Scheduled housekeeping:** weekly `backup_verify`; daily `clearsessions`,
  `verify_media`, `media_audit`, ImportJob soft-retention; hourly `storage_check`;
  30-minute `finalize_pending_assets`. `export_audit --before DATE` is a read-only CSV
  report with `csv_safe`.

## Consolidation Phase 6: single-origin app image and release workflow (ADR 0048/0049)

- **Image and service:** one root multi-stage `Dockerfile` builds the frontend static
  export in a digest-pinned Node stage and copies only the `.dist` output into the
  digest-pinned Python runtime (`/app/frontend-dist`); `backend/Dockerfile` and
  `frontend/Dockerfile` are removed. The `app` service owns the single published port
  (`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`) and serves the API and SPA on one
  origin; `app` and `importer` use the same image. Release/security tooling uses
  `APP_IMAGE` and the `app` service; `COMPOSE_BACKEND_SERVICE` defaults to `app` with a
  legacy `backend` alias.
- **Proxy/edge:** `compose.traefik.yaml` clears the base port (`!reset []`), routes to
  `app:8000` and pins `TRUSTED_PROXY_CIDRS` from `TRAEFIK_TRUSTED_PROXY_CIDRS`; the direct
  edge default is trust-nothing. Configure proxy body limits (`>= UPLOAD_MAX_BYTES`) and
  read/write/idle timeouts above gunicorn's 120 s timeout.
- **Dev/test/e2e:** build `frontend/.dist` with `make frontend-build` (or `make up`, which
  runs it first); `compose.dev.yaml` and `compose.e2e.yaml` publish
  `127.0.0.1:3000:8000` and serve the SPA from Django. There is no Node dev server or
  `BACKEND_INTERNAL_URL`; `scripts/e2e.sh` asserts the running app container has no `node`
  binary.
- **Release upgrade:** rebuild the single `app` image, run the normal bootstrap/migration
  path, verify `/api/v1/health/ready`, `/healthz` and a sign-in/static-page check through
  the proxy, and review `docs/security-allowlist.md` (16 entries, expiry 2027-01-15).

## Consolidation Phase 7: combined app runner and importer isolation (ADR 0050)

- **GO/GO topology row:** the Phase 5 GO × Phase 6 GO row is active: `app` (Django web +
  Procrastinate `default` worker + static frontend in one container) + `db` + optional
  profile-gated `importer`; single app image. The separate `worker` service is removed.
- **Runner:** `backend/runner.py` is the image default `CMD`; it starts Gunicorn
  (`backend/gunicorn.conf.py`, `config.wsgi:application`) and
  `python manage.py worker --queue default --concurrency 2 --name worker` as children.
  It runs as uid/gid `10001:10001` with Docker `init: true` and
  `stop_grace_period: 60s` (runner internal grace 55 s); SIGTERM/SIGINT are forwarded and
  waited, a clean shutdown exits 0 only when both children stop within grace (SIGKILL
  escalation exits 1), and any child exit terminates the sibling (SIGKILL after grace)
  and exits non-zero so Compose restarts the container. There is no root supervisor. App
  `mem_limit` is `1g` (inherits the measured
  worker RSS plus Gunicorn/upload headroom); `UPLOAD_DECODE_CONCURRENCY=2` caps sandboxed
  decode concurrency.
- **Bootstrap ordering:** the existing entrypoint preflight + `manage.py bootstrap` +
  production check run once, before `exec runner.py`; both children start only after
  migrations/bootstrap and the media marker are ready.
- **Health:** canonical paths remain `/api/v1/health/live`, `/api/v1/health/ready` and the
  `/healthz` liveness alias (no `/health/ready`). The app healthcheck runs
  `/api/v1/health/ready` (DB + pending migrations + production media marker) **and**
  `manage.py worker_heartbeat --queue default --max-age 900`; the importer healthcheck
  checks `--queue imports`. Readiness itself intentionally excludes worker liveness
  (ADR 0047).
- **Importer isolation:** same image, profile `imports` (off by default), `init: true`,
  `stop_grace_period: 60s`, no `/data` or media mount, no published ports, `private` +
  non-internal `egress`, and only queue `imports`. It requires a separate
  `IMPORTER_SECRET_KEY`/`IMPORTER_SECRET_KEY_FILE` (env wins; `_FILE` 0600 validated;
  missing/weak fails `core.E002` for the importer role); the main app key is never reused
  and Compose uses optional interpolation so profile-off rendering needs no importer key.
- **Compatibility:** `COMPOSE_BACKEND_SERVICE` defaults to `app` and maps legacy
  `backend` to `app` for backup/restore/prod-boot/release tooling; no worker service
  references remain in active Compose/scripts/tests. `make prod-boot` now also runs
  runtime `docker inspect` hardening assertions and kills the default worker child to
  verify fail-together container restart/readiness.
- **Resource measurement:** the committed measurement path is the Phase 5 spike worker RSS
  (~64 MiB) plus the app load/upload smoke run recorded in `docs/PROGRESS.md`; re-measure
  with `docker stats` under a 50-photo batch when changing upload limits, decode
  concurrency or image contents. Local sandbox limitations are recorded in
  `docs/BLOCKERS.md`.

## Consolidation Phase 8: egress isolation, consolidated verification and release candidate `v1.0.0-rc2` (ADR 0051)

- **Egress isolation (S41):** the pinned `egress` network
  (`${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}`, non-internal, no ports) is joined only by
  the profile-gated `importer`; `private` remains `internal: true` for `db`, `app` and
  `importer`. Document the host `DOCKER-USER` drop rules (`10.0.0.0/8`, `172.16.0.0/12`,
  `192.168.0.0/16`, `100.64.0.0/10`, `169.254.0.0/16`/`169.254.169.254`, `fc00::/7`,
  `fe80::/10`), test DNS forwarding after applying them, and run the operator-only
  `scripts/check-egress-isolation.sh --confirm` (explicit confirmation; throwaway
  network/container; no privileged/host networking/host mounts/Docker socket; dry-run
  prints `NOT VERIFIED`). NAS/OS platforms may restrict `iptables`; keep the app-level
  SSRF checks (S25) primary and `FEATURE_URL_IMPORT=false` unless explicitly enabled.
- **Consolidated security verification:** `make security-verify` /
  `make check-egress-isolation` / `make test-phase8` are available locally; CI adds the
  `security-verify` job (downloads the `security` job's `security-reports` artifact,
  builds the app image, and runs the verification script with required runtime/report
  checks and `SECURITY_VERIFY_RELEASE_VERIFY=0`, so it does not run release-mode
  verification on tag pushes where release digests are absent and verification fails
  closed). Cosign verification of release images is run by `.github/workflows/release.yml`
  via `make release-verify` (which produces and checks `release-artifacts/release/digests.env`).
- **Cleanup/retained tools:** host-mode `scripts/backup.sh`, `scripts/restore.sh`,
  `scripts/restore_test.sh` and `scripts/_backup_common.sh` are retained (non-destructive,
  never auto-prune, exclude the secret key); in-container backup/verify/retention remains
  the default path. No required script, S24 test or register row was removed.
- **Release candidate:** the tag `v1.0.0-rc2` is not created by the agent; recommended
  policy is a new tag on the verified commit after review and observed gates, never
  moving/deleting/re-creating legacy `phase-15`/`v1.0.0-rc1`. The release workflow excludes
  both legacy tags by name and uploads `compose.yaml`, `.env.example` and `README.md`
  after scan/sign/verify.
