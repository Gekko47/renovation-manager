# Configuration

Every setting is an environment variable. The [README](../README.md#configuration) covers the
common ones. The repository's `compose.yaml` reads the settings in
[`.env.example`](../.env.example) from `.env`. Settings that are not in that file, such as
`DEFAULT_CURRENCY`, go under `services: app: environment:` in a `compose.override.yaml`.

Development values are in [`.env.dev.example`](../.env.dev.example), which `make setup` copies
to `.env`. Never commit `.env`, real secrets, real hostnames or real personal data.

| Variable | Example (fictional) | Purpose |
|---|---|---|
| `APP_ENV` | `production` | Selects environment behaviour; production enables the fail-closed startup gate |
| `DJANGO_SETTINGS_MODULE` | `config.settings.production` | Django settings module |
| `DJANGO_SECRET_KEY` | `<50+ random characters>` | Signing key. Created on first start when empty; see [Signing key](#signing-key). Placeholders are rejected at startup |
| `DJANGO_ALLOWED_HOSTS` | empty | Follows `PUBLIC_APP_URL` (plus `app` and `localhost`) when empty; if set, list explicit hosts. `*` fails startup |
| `PUBLIC_APP_URL` | `https://app.example.com` | The address people open. Must be `https://` unless `ALLOW_INSECURE_HTTP=true` |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `app` / `<strong password>` / `app` | Database credentials for the `db` service; Compose builds `DATABASE_URL`. PostgreSQL also holds the Procrastinate queue and `renovation_cache` table (no Redis) |
| `DATABASE_URL` | `postgres://app:change-me@db:5432/app` | Full database URL for non-Compose/local runs (PostgreSQL only) |
| `IMPORTER_SECRET_KEY` / `IMPORTER_SECRET_KEY_FILE` | empty by default | Separate importer secret (env or 0600 `_FILE`); required with a strong non-placeholder value when the optional `imports` profile runs; never reused as the main key (S40) |
| `DB_STATEMENT_TIMEOUT_MS` / `EMAIL_TIMEOUT` | `60000` / `20` | App worker/importer PostgreSQL statement timeout (ms; 0 disables) and email send timeout (seconds) |
| `WORKER_HEARTBEAT_INTERVAL_SECONDS` / `WORKER_HEARTBEAT_MAX_AGE_SECONDS` | `30` / `900` | Durable worker heartbeat update interval and healthcheck freshness limit (Phase 5) |
| `MEDIA_ROOT` | `/data/media` | Private media directory (mounted volume) |
| `MEDIA_MIN_FREE_MB` | `1024` | Minimum free media space checked at startup and by `storage_check` |
| `MEDIA_LOW_SPACE_MB` | `5120` | Below this, people who can create projects see a storage warning |
| `UPLOAD_MAX_BYTES` / `UPLOAD_MAX_PIXELS` | `26214400` / `50000000` | Per-file size and image pixel limits |
| `ALLOWED_UPLOAD_TYPES` | `image/jpeg,image/png,image/webp` | Narrow-only image type allowlist (magic-byte verified) |
| `UPLOAD_DECODE_MEMORY_MB` / `UPLOAD_DECODE_CPU_SECONDS` / `UPLOAD_DECODE_WALL_TIMEOUT_SECONDS` / `UPLOAD_DECODE_CONCURRENCY` | `768` / `20` / `30` / `2` | Sandboxed decode/re-encode resource limits and concurrency cap |
| `PROJECT_UPLOAD_QUOTA_BYTES` | `5368709120` | Per-project upload quota |
| `ASSET_PURGE_DELAY_DAYS` | `30` | Retention delay before deleted asset bytes are purged |
| `SCAN_BACKEND` | `none` | Explicit production default is `none` (mandatory validation/sandbox decode still run); optional external `clamav`; `eicar_stub` is development/test/e2e only |
| `CLAMAV_HOST` / `CLAMAV_PORT` | `<external clamd host>` / `3310` | Required explicit non-default host when `SCAN_BACKEND=clamav`; no bundled ClamAV service is shipped |
| `EMAIL_HOST` / `EMAIL_PORT` / `EMAIL_HOST_USER` / `EMAIL_HOST_PASSWORD` / `EMAIL_USE_TLS` / `DEFAULT_FROM_EMAIL` | `smtp.example.com` / `587` / `mailer@example.com` / `<password>` / `true` / `noreply@example.com` | Optional SMTP for password-reset email; disabled when unset |
| `DEFAULT_CURRENCY` / `DEFAULT_TIME_ZONE` / `DEFAULT_LOCALE` | `GBP` / `Europe/London` / `en-GB` | Project defaults |
| `SESSION_IDLE_SECONDS` / `SESSION_ABSOLUTE_SECONDS` | `43200` / `2592000` | Session idle and absolute expiry |
| `SESSION_EXTERNAL_ABSOLUTE_SECONDS` | `1209600` | Absolute session expiry (14 days) for people who are only builders or viewers |
| `REQUIRE_ADMIN_MFA` | `false` | Accounts that can create projects must set up two-factor authentication before they can use the app |
| `SECURITY_EVENT_RETENTION_DAYS` | `180` | Security event retention |
| `LOG_LEVEL` | `INFO` | Structured JSON log level |
| `ENABLE_HSTS` | `false` | Set `true` only after HTTPS and redirects are verified |
| `GUNICORN_WORKERS` / `GUNICORN_THREADS` | `2` / `4` | Gunicorn `gthread` worker/thread counts (validated 1–64); keep within container limits |
| `FRONTEND_DIST_DIR` | `/app/frontend-dist` | Exported static frontend directory served by Django (local default `frontend/.dist`) |
| `FEATURE_OCR_IMPORT` | `false` | Read product details and business cards from photos, on this server only. Needs about 400 MB of memory while reading |
| `OCR_TIMEOUT_SECONDS` | `180` | the longest that reading one photo may take. Raise it if photos fail on a slow processor |
| `FEATURE_URL_IMPORT` | `false` | Optional URL import, off by default |
| `URL_IMPORT_MAX_BYTES` / `URL_IMPORT_TIMEOUT_SECONDS` | `2097152` / `10` | Explicit fetch limits when URL import is enabled |
| `CSRF_TRUSTED_ORIGINS` | `https://app.example.com` | Derived from `PUBLIC_APP_URL` by default; override only for another trusted HTTPS origin |
| `TRUSTED_ORIGINS` | empty | Explicit scheme-qualified origins for insecure local/LAN mode; no wildcard |
| `ALLOW_INSECURE_HTTP` | `false` | Explicit, noisy opt-in for plain HTTP local/LAN/SSH-tunnel mode |
| `APP_BIND` / `APP_PORT` | `127.0.0.1` / `8080` | Single approved web/app port (loopback default; added in Phase 3A) |
| `ALLOW_DIRECT_EXPOSURE` | `false` | Explicit opt-in for non-loopback `APP_BIND` (`core.E013`); forces trust-nothing mode |
| `DATA_LOCATION` / `DB_DATA_LOCATION` | empty | Docker volumes `app-data` / `db-data` when empty; otherwise folders on a local disk (no SMB/NFS), prepared as in [the README](../README.md#use-folders-instead-of-volumes) |
| `PRIVATE_NETWORK_SUBNET` / `EGRESS_NETWORK_SUBNET` | `172.30.0.0/24` / `172.31.0.0/24` | Pinned Compose subnets (`private` internal; `egress` non-internal for the optional isolated `importer`); never wildcard |
| `TRUSTED_PROXY_CIDRS` | empty | Immediate proxy peer CIDRs trusted for forwarded headers; empty = trust none; never wildcard |
| `APP_SERVICE_ROLE` | set per service | Set by Compose for each service (`app`, `importer`); do not override |
| `APP_TRUSTED_PROXY_CIDRS` / `TRAEFIK_TRUSTED_PROXY_CIDRS` | empty / `172.29.0.0/24` (placeholder) | Direct-edge trust-nothing default vs pinned Traefik proxy hop CIDR; never wildcard |
| `BACKUP_DIR` | `./backups` (host scripts) | Output directory for backup bundles. Host scripts default to `./backups`; in-container/backup settings default to `<DATA_DIR>/backups` (`/data/backups` in Compose). |

Production processes run `manage.py check --tag production` before starting and refuse to run
with debug on, a weak or placeholder secret, wildcard/empty allowed hosts, a non-HTTPS public
URL, insecure cookies, a missing/unwritable media marker, a stub/empty/unknown `SCAN_BACKEND`, or `SCAN_BACKEND=clamav` without an explicit non-default `CLAMAV_HOST`, or a non-loopback `APP_BIND` without `ALLOW_DIRECT_EXPOSURE=true` (`core.E013`). Default production `SCAN_BACKEND=none` logs one startup line and still enforces image-only validation and sandboxed decode.

## First account

On the first start with no users, the app creates one administrator and writes a
one-time password to `/data/secrets/bootstrap/admin-credentials.txt`. The file is
readable only by the app, never logged, and removed once you choose your own
password. Until then every other page is blocked. To choose the details yourself,
set `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_DISPLAY_NAME` or
`BOOTSTRAP_ADMIN_PASSWORD_FILE` before the first start.

## Signing key

The app uses `DJANGO_SECRET_KEY` if set, then `DJANGO_SECRET_KEY_FILE` (mode `0600`).
With neither, it creates `/data/secrets/secret_key` on the first start. Nightly
backups include the created key, so keep them private. A key you supply yourself is
not included and must be backed up separately. Changing the key signs everyone out
and cancels open invitation and password-reset links.

The optional importer has its own `IMPORTER_SECRET_KEY` and never uses this one.
