# Renovation Manager

A self-hosted web app for running a home renovation project end to end: rooms and
requirements, suppliers, product options and prices, decisions, purchase orders and deliveries,
budgets, private photos/documents, and immutable schedule exports — with controlled access for
external builders and viewers.

## Why

Home renovations spread decisions, quotes, supplier visits, receipts and photos across email
threads, spreadsheets and messaging apps. Renovation Manager keeps all of it in one
project-scoped place where every price and decision is traceable, money is handled with exact
decimal arithmetic, and people outside the household see only what the owner explicitly shares.

**Badges:** Python 3.13 · Django 5.2 · Next.js 16 · PostgreSQL 17 · Docker Compose
(static technology badges; the project embeds no telemetry, coverage or hosted-service badges)

## Table of Contents

- [Features](#features)
- [Non-Goals](#non-goals)
- [Quick Start](#quick-start)
- [Sample Docker Compose Stack](#sample-docker-compose-stack)
- [Usage Examples](#usage-examples)
- [Architecture](#architecture)
- [Configuration](#configuration)
- [Documentation](#documentation)
- [Development and Contributing](#development-and-contributing)
- [Security](#security)
- [Licensing](#licensing)

## Features

### Projects, rooms and requirements
- Projects with rooms, categories and requirements; archive and restore instead of deletion.
- Requirement lifecycle history, filters/search/ordering, pagination and a read-only project
  dashboard.

### Roles and access control
- Four project roles: `owner`, `editor`, `builder`, `viewer`. `builder` and `viewer` are
  external members; `owner` and `editor` are internal.
- Invitations use expiring, single-use, hashed tokens. Revoking a membership or letting it
  expire denies the very next request.
- Every endpoint is authenticated, project-scoped and capability-checked. Error policy:
  anonymous gets `401`; no active membership, wrong project or hidden object gets `404`;
  visible object without the required capability gets `403`.
- External members never receive internal-only fields such as `internal_notes`, and price
  fields are hidden unless their role includes `prices.view`.
- Append-only business audit log and separate security event log; both keep ids/enums/amounts,
  never note text, tokens or passwords.

### Accounts and sessions
- No open registration: the operator creates accounts with `manage.py create_user`.
- Argon2id password hashing, cache-backed throttling, optional TOTP MFA with recovery codes,
  session idle/absolute expiry, "sign out everywhere" revocation, and password reset either
  through SMTP or the operator `manage.py set_password` fallback.

### Suppliers, branches and visits
- Supplier directory with branches and visit records linked to requirements and options,
  follow-up actions and internal notes.

### Products, offers and prices
- Product options with variants, specifications, dimensions and GTIN/barcode checks.
- Multiple offers per option with append-only dated price history, preferred offer,
  side-by-side comparison, shortlist/reject/restore and draft mobile capture (camera and
  barcode entry).

### Decisions and comments
- Propose, approve, decline, revoke and supersede decisions with row-locked concurrency so
  only one active approval wins per requirement.
- Unified requirement timeline plus internal-only and shared comment threads.

### Purchasing and deliveries
- Purchase orders built from approved decisions, with frozen product snapshots and required
  `Idempotency-Key` on create and place.
- Deliveries and one-shot receipts; over-receipt is rejected and order/requirement states are
  recomputed.

### Budgets
- Server-side budget summary separating planned, estimated, approved, committed and actual
  figures, with allocations at project, category and room scope plus contingency.
- `Decimal` arithmetic only; API money values are decimal strings; totals are computed by the
  backend, never the browser. Foreign-currency prices are shown but excluded from totals and
  counted separately (no FX conversion).

### Media pipeline
- Private image-only uploads (JPEG, PNG, WebP; PDF/SVG/HEIC/HTML/archives rejected) with
  magic-byte type detection (not extension trust), declared/detected MIME checks, animated and
  JPEG-trailing-data rejection, quarantine, optional external ClamAV or explicit recorded
  `SCAN_BACKEND=none` (EICAR stub in development/tests), and sandboxed decode/re-encode that
  strips EXIF/GPS, enforces memory/CPU/wall/pixel limits, creates thumbnails, serves with safe
  headers and purges bytes on schedule. Receipts, quotations, technical sheets and business
  cards can no longer be attached as PDFs; legacy PDFs remain read-only attachments.

### Schedule revisions and exports
- Immutable, numbered schedule revisions with a `snapshot_sha256` checksum protected by a
  database trigger; corrections are new revisions.
- CSV downloads generated from the snapshot only (formula-safe); live budget, requirements
  and comparison CSV reports are also available. Existing legacy PDF revision assets remain
  downloadable as attachments through the narrow read-only route; new revisions generate CSV only.
- External members see only revisions explicitly shared with them (and priced revisions only
  with `prices.view`).

### Optional product URL import (off by default)
- `FEATURE_URL_IMPORT=false` by default. When enabled, a suggestion-only import that never
  overwrites saved fields automatically and runs in a separate `importer` queue/profile.
- Uses an SSRF-safe HTTP client that rejects loopback, private, link-local, metadata and
  reserved destinations, revalidates redirects and enforces explicit size and time limits.

### Operations
- Health endpoints (`/healthz`, `/api/v1/health/live`, `/api/v1/health/ready`), structured JSON
  logs with secret redaction, backup/restore scripts with checksum manifests and row-count
  verification, media/storage checks and hardened production Compose files.

## Non-Goals

- **No FX conversion.** Foreign-currency prices are displayed and excluded from totals; there
  is no exchange-rate service.
- **Not a multi-tenant SaaS.** A deployment is a single self-hosted instance managed by its
  operator; there is no hosted signup or shared cloud service.
- **No open registration or social login.** Accounts are operator-created; access to projects
  is by invitation.
- **No telemetry or third-party calls.** The app sends no analytics or monitoring data to any
  third party. The optional URL import is the sole, off-by-default, operator-enabled exception.
- **No automated infrastructure.** Cloud provisioning, DNS, TLS/ACME, secret generation,
  offsite backup replication, monitoring and a reverse proxy are operator responsibilities.
- **No hard deletes of business records.** Records are archived/restored; audit rows, price
  history and issued revision snapshots are immutable.
- **No supplier integrations, payment processing or invoicing.** Purchase orders and deliveries
  are tracked inside the app; ordering and payment happen outside it.
- **No native mobile app.** The UI is a responsive web app, including the mobile capture flow.

## Quick Start

### Prerequisites

- Docker Engine with the Compose v2 plugin
- Python 3.13 with [`uv`](https://docs.astral.sh/uv/getting-started/installation/)
- Node.js 24 with `npm`
- GNU `make` and a Bash-capable shell

Run `make doctor` (or `make preflight`) to confirm the toolchain.

### Run the development stack

```sh
make setup     # check tools, copy .env.dev.example to .env if absent, frozen uv sync, npm ci
make up        # builds frontend/.dist, then Compose dev stack: http://localhost:3000/
```

The development override (`compose.yaml` + `compose.build.yaml` + `compose.dev.yaml`)
publishes loopback-only ports: `app` (Django serving the exported static frontend and API
on one origin) `3000`, PostgreSQL `5433`, Mailpit SMTP `1025` and UI `8025`. `make up`
runs `make frontend-build` first and mounts `frontend/.dist` read-only at
`/app/frontend-dist`; there is no Node dev server or proxy. It runs the combined `app`
service (fail-together runner: Gunicorn web + Procrastinate `default` worker), PostgreSQL
database (Procrastinate queue + `renovation_cache` table) and the optional `importer`,
plus Mailpit, with source bind mounts and the `eicar_stub` scanner. Redis, Celery beat and
the separate Node `frontend`/`worker` services/images are removed (Phase 5/6/7 GO,
ADR 0046/0048/0049/0050).

The dev `app` startup (development settings, role `app`/`backend`, `RUN_BOOTSTRAP=true`)
runs the shared preflight (creating the `/data` layout and media marker) and
`manage.py migrate --noinput` before the combined runner starts Gunicorn and the
Procrastinate `default` worker, so a fresh dev database needs no manual migrate. A
preflight or migration failure exits non-zero before the runner/Gunicorn/worker start.
Explicit `manage.py`/operator commands, the `importer` role and test/e2e settings are not
auto-migrated. Wait for `make logs` to show startup/migration progress and check readiness
(`/api/v1/health/ready`); the public health probes `/healthz` and `/api/v1/health/live`
remain 200 liveness checks, while `/api/v1/health/ready` returns
`503 {"status":"unavailable"}` until the database and migrations are ready (ADR 0053).

In a second terminal, load the fictional demo data (refuses production; uses `example.invalid`
addresses and obviously fictional records):

```sh
docker compose -f compose.yaml -f compose.build.yaml -f compose.dev.yaml exec app python manage.py seed_demo
```

`make logs` follows the dev-stack logs; `make down` stops it.

### Run the tests

Local backend tests require PostgreSQL (the consolidated target is PostgreSQL-only; ADR 0041 decision 4 supersedes the ADR 0005 SQLite fallback). Start the pinned local test database (container `renovation-test-db`, image `postgres:17.4-alpine`, loopback port `55432`, database `renovation_test`) with:

```sh
make test-db-up              # starts/reuses pinned postgres:17.4-alpine on 127.0.0.1:55432
```

The documented test URL is `postgres://postgres:postgres@127.0.0.1:55432/renovation_test` (override with `TEST_DB_PORT`/`TEST_DB_NAME`/`TEST_DB_USER`/`TEST_DB_PASSWORD`/`TEST_DATABASE_URL` or export your own `DATABASE_URL`). `make test-backend`, `make test-infra`, `make test-s24`, `make test-integration`, `make test-queue`, `make test-phase5`, `make test-phase6`, `make test-phase7`, `make test-phase8`, `make security-verify` and `make ci` default to that URL. `backend/config/settings/test.py` fails closed with the exact `make test-db-up` command/message when no PostgreSQL `DATABASE_URL` is configured; SQLite is not supported.

```sh
make down                     # free localhost:3000 before the e2e stack
make e2e-deps                 # install Playwright Chromium (non-root)
make e2e                      # isolated Compose test/e2e stack + Playwright + axe sweep
make ci                       # full local gate (see below)
```

Useful targets:

```sh
make test-db-up               # start local PostgreSQL for backend tests (PostgreSQL-only)
make frontend-build           # export frontend/.dist (Next static export + routes + nonce placeholders)
make lint                     # ruff check/format-check + eslint
make typecheck                # mypy strict + tsc --noEmit
make layers                   # import-linter layering contracts
make test-backend             # pytest + backend coverage gates
make test-frontend            # Vitest + coverage gate
make test-integration         # PostgreSQL lock/trigger + optional real-ClamAV integration (skips if absent; CI has a separate clamav-integration job)
make test-queue               # Procrastinate queue/isolation/retry/heartbeat + S42 DatabaseCache/throttle concurrency tests
make test-phase5              # targeted Phase 5 suites (queue, S42, S23/S26/S27/S45, tokens, health, Compose)
make test-phase6              # Phase 6 SPA/CSP/S20/S37/S38 and single-origin app tests
make test-phase7              # Phase 7 runner S39/S40/S23/S24/S34/S38/Compose/register tests
make test-phase8              # Phase 8 S41 egress isolation/register/Compose/Phase 7 tests
make schema                   # regenerate backend/openapi.yaml + frontend API types
make schema-check             # fail if generated API artifacts drift
make migrations-check         # makemigrations --check --dry-run
make check-register           # verify final S01–S45 security register ids have named tests
make check-production         # production-tagged checks + check --deploy
make compose-check            # validate the Compose configuration
make security-tools           # one-time pinned scanner provisioning (SHA-256 verified)
make security                 # scanners, SBOMs and allowlist gate
make security-verify          # consolidated security suites/register/posture (Phase 8)
make check-egress-isolation ARGS='--dry-run'  # operator egress script dry-run (S41)
make backup                   # timestamped DB dump, manifest and row counts
make restore-test             # scratch-database restore verification
```

`make ci` runs lint, typecheck, layers, backend and frontend tests with coverage gates, schema-check, compose-check, check-register, check-production, migrations-check and security. For the consolidated target it is PostgreSQL-backed: start the local test database with `make test-db-up` first; the test settings fail closed (with the exact command/URL) if no PostgreSQL connection is configured.

## Sample Docker Compose Stack

The repository ships a production-shaped [`compose.yaml`](compose.yaml). Below is a
condensed equivalent for reference, with fictional placeholders. Exactly **one** host port
is published (the web/app entry point on `app`, loopback default); the database and
optional importer stay unpublished on the internal network. Phase 5 GO (ADR 0046) uses
PostgreSQL for the Procrastinate queue and `DatabaseCache`; Phase 6 GO (ADR 0048/0049)
removed the Node `frontend` service/image and the proxy; Phase 7 GO/GO (ADR 0050) combines
the Gunicorn web and Procrastinate `default` worker in one non-root fail-together `app`
runner (`init: true`, `stop_grace_period: 60s`), with the optional importer as the only
separate worker service.

> Never commit real secrets, hostnames or personal data. Values in `${...}` come from an
> untracked `.env` (mode `600`); production startup refuses placeholder secrets.

```yaml
# compose.yaml (condensed sample — see the repository file for the full hardening)
x-app-hardening: &app-hardening
  read_only: true
  cap_drop: ["ALL"]
  security_opt: ["no-new-privileges:true"]
  init: true
  tmpfs: ["/tmp", "/dev/shm"]
  pids_limit: 256
  mem_limit: 512m
  cpus: "1.0"
  restart: unless-stopped

x-app-env: &app-env
  APP_ENV: production
  DJANGO_SETTINGS_MODULE: config.settings.production
  DJANGO_SECRET_KEY: ${DJANGO_SECRET_KEY:-}
  DJANGO_SECRET_KEY_FILE: ${DJANGO_SECRET_KEY_FILE:-}
  DJANGO_ALLOWED_HOSTS: ${DJANGO_ALLOWED_HOSTS:-app.example.com,app,localhost}
  PUBLIC_APP_URL: ${PUBLIC_APP_URL:-https://app.example.com}
  DATABASE_URL: postgres://${POSTGRES_USER:-app}:${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD in .env}@db:5432/${POSTGRES_DB:-app}
  MEDIA_ROOT: /data/media
  DATA_DIR: /data
  FRONTEND_DIST_DIR: /app/frontend-dist
  TRUSTED_PROXY_CIDRS: ${APP_TRUSTED_PROXY_CIDRS:-}
  SCAN_BACKEND: ${SCAN_BACKEND:-none}
  CLAMAV_HOST: ${CLAMAV_HOST:-}
  CLAMAV_PORT: ${CLAMAV_PORT:-3310}
  FEATURE_URL_IMPORT: ${FEATURE_URL_IMPORT:-false}
  URL_IMPORT_MAX_BYTES: ${URL_IMPORT_MAX_BYTES:-2097152}
  URL_IMPORT_TIMEOUT_SECONDS: ${URL_IMPORT_TIMEOUT_SECONDS:-10}

services:
  db:
    image: postgres:17.4-alpine
    user: "70:70"
    read_only: true
    tmpfs: ["/tmp", "/var/run/postgresql"]
    cap_drop: ["ALL"]
    security_opt: ["no-new-privileges:true"]
    restart: unless-stopped
    environment:
      POSTGRES_USER: ${POSTGRES_USER:-app}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?set POSTGRES_PASSWORD in .env}
      POSTGRES_DB: ${POSTGRES_DB:-app}
    volumes:
      - type: bind
        source: ${DB_DATA_LOCATION:-./postgres}
        target: /var/lib/postgresql/data
        bind: { create_host_path: false }
    networks: [private]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U $${POSTGRES_USER:-app} -d $${POSTGRES_DB:-app}"]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 15s

  app:
    <<: *app-hardening
    image: ${APP_IMAGE:-ghcr.io/renovation-manager/renovation-app}:${APP_VERSION:-v1.0.0-rc2}
    user: "10001:10001"
    mem_limit: 1g
    stop_grace_period: 60s
    ports: ["${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000"]
    environment:
      <<: *app-env
      APP_SERVICE_ROLE: app
      RUN_BOOTSTRAP: "true"
      DB_STATEMENT_TIMEOUT_MS: ${DB_STATEMENT_TIMEOUT_MS:-60000}
      UPLOAD_DECODE_CONCURRENCY: ${UPLOAD_DECODE_CONCURRENCY:-2}
    volumes:
      - type: bind
        source: ${DATA_LOCATION:-./data}
        target: /data
        bind: { create_host_path: false }
    networks: [private]
    depends_on:
      db: { condition: service_healthy }
    healthcheck:
      test: ["CMD-SHELL", "python -c \"import urllib.request; urllib.request.urlopen('http://localhost:8000/api/v1/health/ready')\" && python manage.py worker_heartbeat --queue default --max-age 900"]
      interval: 15s
      timeout: 5s
      retries: 5
      start_period: 20s
    # image CMD: python runner.py -> Gunicorn web + Procrastinate default worker

  importer:
    <<: *app-hardening
    image: ${APP_IMAGE:-ghcr.io/renovation-manager/renovation-app}:${APP_VERSION:-v1.0.0-rc2}
    user: "10001:10001"
    command: ["python", "manage.py", "worker", "--queue", "imports", "--concurrency", "1", "--name", "importer"]
    stop_grace_period: 60s
    environment:
      <<: *app-env
      APP_SERVICE_ROLE: importer
      # S40: importer never receives the main app key; it uses only its own.
      DJANGO_SECRET_KEY: ""
      DJANGO_SECRET_KEY_FILE: ""
      IMPORTER_SECRET_KEY: ${IMPORTER_SECRET_KEY:-}
      IMPORTER_SECRET_KEY_FILE: ${IMPORTER_SECRET_KEY_FILE:-}
      DB_STATEMENT_TIMEOUT_MS: ${DB_STATEMENT_TIMEOUT_MS:-60000}
    profiles: ["imports"]
    networks: [private, egress]
    depends_on:
      db: { condition: service_healthy }
      app: { condition: service_healthy }
    healthcheck:
      test: ["CMD", "python", "manage.py", "worker_heartbeat", "--queue", "imports", "--max-age", "900"]
      interval: 30s
      timeout: 10s
      retries: 3
      start_period: 20s

networks:
  private:
    internal: true
    ipam:
      config:
        - subnet: ${PRIVATE_NETWORK_SUBNET:-172.30.0.0/24}
  egress:             # non-internal; only the optional importer uses it
    ipam:
      config:
        - subnet: ${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}
```

### Sample stack

| Service | Profile | Role | Network / storage |
|---|---|---|---|
| `app` | default | Fail-together non-root runner: Django 5.2 + gunicorn on port 8000 serving the REST API at `/api/v1/` and the exported Next.js static frontend on one origin, plus the Procrastinate `default` worker (concurrency 2) + durable heartbeat; the only published port (loopback default) | `private` (only service eligible for the operator proxy network via the Traefik example); local-disk bind mount at `/data` |
| `db` | default | PostgreSQL 17.4 (`postgres:17.4-alpine`); stores business data, Procrastinate queue tables and `renovation_cache` | `private`; local-disk bind mount at `/var/lib/postgresql/data` |
| `importer` | `imports` | Optional Procrastinate worker for the URL import queue, off by default; separate `IMPORTER_SECRET_KEY`; no `/data` or media mount | `private` + non-internal `egress` (pinned subnet; host `DOCKER-USER` isolation) |

Redis, Celery beat and the separate Node `frontend`/`worker` services are not part of the stack (Phase 5/6/7 GO, ADR 0046/0048/0049/0050). The app healthcheck verifies both canonical readiness and the `default` queue worker heartbeat.

### Adapting the sample

- **Secrets:** copy [`deploy/examples/env.production.example`](deploy/examples/env.production.example)
  to a mode-600 `.env` and replace every placeholder. `DJANGO_SECRET_KEY` must be at least 50
  random characters; `POSTGRES_PASSWORD` must be a distinct strong value; known placeholder
  strings are rejected at startup. `DJANGO_ALLOWED_HOSTS` must list explicit hosts (no `*`) and
  `PUBLIC_APP_URL` must use `https://`.
- **Local storage (local disk only, no SMB/NFS):** run the documented one-time prep
  `mkdir -p "${DATA_LOCATION:-./data}" "${DB_DATA_LOCATION:-./postgres}"`,
  `sudo chown -R 10001:10001 "${DATA_LOCATION:-./data}"` and
  `sudo chown -R 70:70 "${DB_DATA_LOCATION:-./postgres}"`; the bind mounts use
  `create_host_path: false` and fail closed if the directories are missing. `/data/`
  and `/postgres/` are gitignored. To place media on a separate host directory, use
  [`deploy/examples/compose.media-bind.example.yaml`](deploy/examples/compose.media-bind.example.yaml)
  (set `MEDIA_HOST_PATH`, create the directory and chown it to `10001:10001`).
- **Reverse proxy and TLS:** use [`deploy/examples/compose.traefik.example.yaml`](deploy/examples/compose.traefik.example.yaml)
  as a starting point. It clears the base published port (`!reset []`), joins only `app`
  to the external network named by `PROXY_NETWORK`, routes to port 8000 and pins
  `TRUSTED_PROXY_CIDRS` from `TRAEFIK_TRUSTED_PROXY_CIDRS`; router labels come from
  `PROXY_ROUTER_NAME`, `PROXY_HOST`, `PROXY_ENTRYPOINT` and `PROXY_CERT_RESOLVER`.
  Configure the proxy body limit (`>= UPLOAD_MAX_BYTES`) and timeouts above gunicorn's
  120 s. Keep `ENABLE_HSTS=false` until HTTPS is verified, then set it to `true` and
  restart.
- **First start bootstrap:** after the one-time directory prep, copy the minimal
  template (`cp .env.example .env && chmod 600 .env`, edit placeholders) and run
  `docker compose up -d`. The `app` preflight generates `/data/secrets/secret_key`
  (0600) when no key is supplied, creates the `/data` layout and media marker,
  applies migrations (with a verified pre-migration backup when the DB already
  has schema), creates one unique bootstrap admin when zero users exist, writes
  one-time credentials to `/data/secrets/bootstrap/admin-credentials.txt`
  (0700/0600, never logged), runs the production checks and starts both runner
  children. Read the credentials once with
  `docker compose exec app cat /data/secrets/bootstrap/admin-credentials.txt`
  and complete the forced first-login password change (which consumes the file).
  The manual `manage.py init_media_marker`/`migrate`/`create_user` entrypoint
  override remains a documented fallback. Never use `seed_demo` in production.

- **Optional URL import (egress isolation):** leave `FEATURE_URL_IMPORT=false` and the
  `imports` profile stopped unless you have reviewed egress isolation. Apply the host
  `DOCKER-USER` rules in [`docs/NETWORKING.md`](docs/NETWORKING.md), test DNS forwarding
  from the egress network, and run `scripts/check-egress-isolation.sh --confirm`
  (operator-run; `--dry-run` prints the plan). Then set `FEATURE_URL_IMPORT=true`, start
  `docker compose --profile imports up -d importer`, and keep explicit
  `URL_IMPORT_MAX_BYTES` / `URL_IMPORT_TIMEOUT_SECONDS` values. App-level SSRF checks
  remain primary; NAS/OS hosts may restrict `iptables`.

For the full deployment guide, operator handover checklist and hardening notes, see
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md), [`docs/HANDOVER.md`](docs/HANDOVER.md) and the
[`deploy/examples/`](deploy/examples/) directory.

## Usage Examples

All UI pages and API calls share the single app origin (Django serves the exported static
SPA and `/api/v1/*`; there is no Node proxy). The API base path is `/api/v1/` (JSON,
UUID ids, decimal money as strings, no `PUT`; state changes are `POST` verb actions). The
complete contract is [`backend/openapi.yaml`](backend/openapi.yaml) and
[`docs/API.md`](docs/API.md). State-changing API calls need the CSRF cookie/token from
`GET /api/v1/auth/csrf/` and the `X-CSRFToken` header.

### 1. Create a project and invite a builder

1. Sign in at `/login` (accounts are created by the operator; there is no signup page).
2. On `/projects`, create a project, then open `/projects/{id}/members`.
3. Create an invitation for the builder's email. The invitee opens `/invite/{token}`, sets a
   password and accepts. Invitation tokens are single-use, expire and are stored hashed.
4. The builder is an external member: they see only shared content on the builder portal, not
   `internal_notes` or hidden price fields. Revoking the membership or letting it expire denies
   their next request (`404`).

API equivalents: `POST /api/v1/projects/`,
`POST /api/v1/projects/{pid}/invitations/`, then the public `GET /api/v1/invitations/{token}/`
and `POST /api/v1/invitations/{token}/accept/`. Members and invitations are managed at
`/api/v1/projects/{pid}/members/` and `/api/v1/projects/{pid}/invitations/`.

### 2. Capture a supplier, compare options and approve a decision

1. Open `/projects/{id}/suppliers` to add suppliers and branches, and log visits under
   `/projects/{id}/visits`.
2. On `/projects/{id}/requirements/{reqId}`, add product options with offers and dated prices
   (or capture one on a phone at `/projects/{id}/capture`).
3. Open `/projects/{id}/requirements/{reqId}/compare` for the side-by-side comparison
   (`GET /api/v1/projects/{pid}/requirements/{id}/comparison/`). Prices are shown in the
   project currency with tax basis label; foreign-currency prices are listed but excluded from
   totals.
4. Propose and approve a decision on the requirement. Approval is transactional with row
   locks, so only one active approval wins per requirement; the project budget updates from
   server-side calculations.

### 3. Place a purchase order, receive a delivery and issue a schedule revision

1. Create a purchase order from approved decisions at `/projects/{id}/orders`
   (`POST /api/v1/projects/{pid}/purchase-orders/`) with a required `Idempotency-Key` header.
   Repeating the same key and body replays the response; a different body returns `409
   idempotency_conflict`.
2. Add lines while the order is a draft, then `POST …/purchase-orders/{id}/place/` with an
   `Idempotency-Key`. Schedule deliveries (`POST …/deliveries/`) and receive them with
   `POST …/deliveries/{id}/receive/`; over-receipt returns `409 over_received`.
3. Issue a schedule revision with `POST /api/v1/projects/{pid}/schedule-revisions/` and an
   `Idempotency-Key`. The revision freezes a snapshot and checksum; download it from
   `/projects/{id}/schedules/{revId}` and download the CSV from `GET …/schedule-revisions/{id}/csv/`.
   CSV is rendered from the snapshot only and cells are formula-safe; legacy PDF assets remain
   readable as attachments through the read-only legacy route only.

### 4. Optional: fetch product suggestions from a URL (when enabled)

With `FEATURE_URL_IMPORT=true` and `importer` running, `POST
/api/v1/projects/{pid}/imports/` with `{"url": "https://shop.example.com/item/123"}` returns
`202` with a pending job. Poll `GET /api/v1/projects/{pid}/imports/{id}/`: the result contains
untrusted suggestion strings (name, brand, SKU, GTIN, display-only price) that the user may
copy into the option form field by field. Nothing is saved automatically.

## Architecture

```mermaid
flowchart LR
  B["Browser"] -->|HTTPS| RP["Operator reverse proxy / TLS or direct loopback edge"]
  RP --> APP["app: fail-together runner (non-root)<br/>Django + gunicorn on :8000 + Procrastinate default worker<br/>API /api/v1/* + static SPA via WhiteNoise"]
  APP --> DB[("db: PostgreSQL 17<br/>business data + Procrastinate queue + DatabaseCache")]
  APP --> M["media storage: local-disk bind mount /data/media"]
  APP -. optional SCAN_BACKEND=clamav .-> EXT["external ClamAV daemon (optional; not bundled)"]
  WI["importer: Procrastinate queue imports (profile imports)<br/>egress network; separate secret; no media"] --> DB
```

- **Frontend:** Next.js 16 (App Router) statically exported (`output: "export"`,
  `trailingSlash: true`), TypeScript strict, Tailwind CSS v4 and a minimal shadcn/ui setup,
  TanStack Query for server data, react-hook-form + zod for forms. Features live in
  `frontend/src/features/`; generated API types are in `frontend/src/lib/api/schema.d.ts`.
  The build emits `frontend/.dist/` (static assets, nonce-placeholder HTML templates, RSC
  payloads and `routes.json`), which the single app image copies to `/app/frontend-dist`.
- **Single-origin serving:** there is no Next.js proxy, route handler or Node runtime.
  `apps/core/spa.py` serves known route shapes from `routes.json`, maps RSC payloads, returns
  404 for unknown paths, never falls back to the SPA for `/api`, `/healthz` or `/media`, and
  substitutes a fresh per-response CSP nonce into the placeholder on every HTML response.
  WhiteNoise serves `/_next/static/*` immutable. Django validates authentication, CSRF,
  permissions and input at the edge; forwarded headers are trusted only from
  `TRUSTED_PROXY_CIDRS` (empty by default = trust none).
- **Backend:** Django 5.2 + Django REST Framework, apps in `backend/apps/` layered 0–11 and
  enforced by import-linter (`make layers`): `core` (0), `accounts` (1), `audit` (2),
  `projects` (3), `media` (4), `requirements`/`suppliers`/`imports` (5), `products` (6),
  `decisions`/`comments`/`visits` (7), `purchasing` (8), `budgets` (9), `exports` (10),
  `dashboard` (11). Inside each app: `models.py` holds data and constraints, `services.py`
  holds all writes in `transaction.atomic()` with audit calls in the same transaction,
  `selectors.py` holds reads (including `visible_to(member)`), and views only call services
  and selectors.
- **Async:** Procrastinate 3.12 workers on PostgreSQL handle media scanning/purge, CSV
  generation (legacy PDF read-only), email/invitations, cleanup, backups and optional URL
  import; periodic schedules are Procrastinate `@app.periodic` registrations (Redis/Celery/
  beat removed, Phase 5 GO ADR 0046). Tasks take ids (email/invitation tokens are re-derived
  in the worker, never queued in plaintext), reload and re-check state, and are safe to
  re-run. Cache/throttles use `AtomicDatabaseCache` on PostgreSQL (S42).
- **Data integrity:** PostgreSQL triggers make the audit log append-only and freeze issued
  schedule revision snapshots; partial unique indexes and row locks protect approvals, order
  placement and receipts; `Idempotency-Key` protects order creation/placement and revision
  issuing.

More detail, including request-flow and extension patterns, is in
[`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) and [`docs/DATA_MODEL.md`](docs/DATA_MODEL.md).

## Configuration

All configuration is environment variables. Development placeholders are in
[`.env.dev.example`](.env.dev.example) (`make setup` copies it to `.env`);
[`.env.example`](.env.example) is the minimal release template (placeholders only, copied by hand
for releases and `make prod-boot`); production placeholders are in
[`deploy/examples/env.production.example`](deploy/examples/env.production.example). Never commit
`.env`, real secrets, real hostnames or real personal data.

| Variable | Example (fictional) | Purpose |
|---|---|---|
| `APP_ENV` | `production` | Selects environment behaviour; production enables the fail-closed startup gate |
| `DJANGO_SETTINGS_MODULE` | `config.settings.production` | Django settings module |
| `DJANGO_SECRET_KEY` | `<50+ random characters>` | Required production secret; placeholders rejected at startup |
| `DJANGO_ALLOWED_HOSTS` | `app.example.com,app,localhost` | Explicit allowed hosts; empty or `*` fails startup |
| `PUBLIC_APP_URL` | `https://app.example.com` | Public app/static-frontend origin; must be `https://` in production |
| `POSTGRES_USER` / `POSTGRES_PASSWORD` / `POSTGRES_DB` | `app` / `<strong password>` / `app` | Database credentials for the `db` service; Compose builds `DATABASE_URL`. PostgreSQL also holds the Procrastinate queue and `renovation_cache` table (no Redis) |
| `DATABASE_URL` | `postgres://app:change-me@db:5432/app` | Full database URL for non-Compose/local runs (PostgreSQL only) |
| `IMPORTER_SECRET_KEY` / `IMPORTER_SECRET_KEY_FILE` | empty by default | Separate importer secret (env or 0600 `_FILE`); required with a strong non-placeholder value when the optional `imports` profile runs; never reused as the main key (S40) |
| `DB_STATEMENT_TIMEOUT_MS` / `EMAIL_TIMEOUT` | `60000` / `20` | App worker/importer PostgreSQL statement timeout (ms; 0 disables) and email send timeout (seconds) |
| `WORKER_HEARTBEAT_INTERVAL_SECONDS` / `WORKER_HEARTBEAT_MAX_AGE_SECONDS` | `30` / `900` | Durable worker heartbeat update interval and healthcheck freshness limit (Phase 5) |
| `MEDIA_ROOT` | `/data/media` | Private media directory (mounted volume) |
| `MEDIA_MIN_FREE_MB` | `1024` | Minimum free media space checked at startup and by `storage_check` |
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
| `SECURITY_EVENT_RETENTION_DAYS` | `180` | Security event retention |
| `LOG_LEVEL` | `INFO` | Structured JSON log level |
| `ENABLE_HSTS` | `false` | Set `true` only after HTTPS and redirects are verified |
| `GUNICORN_WORKERS` / `GUNICORN_THREADS` | `2` / `4` | Gunicorn `gthread` worker/thread counts (validated 1–64); keep within container limits |
| `FRONTEND_DIST_DIR` | `/app/frontend-dist` | Exported static frontend directory served by Django (local default `frontend/.dist`) |
| `FEATURE_URL_IMPORT` | `false` | Optional URL import, off by default |
| `URL_IMPORT_MAX_BYTES` / `URL_IMPORT_TIMEOUT_SECONDS` | `2097152` / `10` | Explicit fetch limits when URL import is enabled |
| `CSRF_TRUSTED_ORIGINS` | `https://app.example.com` | Derived from `PUBLIC_APP_URL` by default; override only for another trusted HTTPS origin |
| `TRUSTED_ORIGINS` | empty | Explicit scheme-qualified origins for insecure local/LAN mode; no wildcard |
| `ALLOW_INSECURE_HTTP` | `false` | Explicit, noisy opt-in for plain HTTP local/LAN/SSH-tunnel mode |
| `APP_BIND` / `APP_PORT` | `127.0.0.1` / `8080` | Single approved web/app port (loopback default; added in Phase 3A) |
| `ALLOW_DIRECT_EXPOSURE` | `false` | Explicit opt-in for non-loopback `APP_BIND` (`core.E013`); forces trust-nothing mode |
| `DATA_LOCATION` / `DB_DATA_LOCATION` | `./data` / `./postgres` | Local-disk bind mount sources; `create_host_path: false`; run the documented one-time `mkdir`/`chown` prep (`10001:10001` / `70:70`); gitignored; no SMB/NFS |
| `PRIVATE_NETWORK_SUBNET` / `EGRESS_NETWORK_SUBNET` | `172.30.0.0/24` / `172.31.0.0/24` | Pinned Compose subnets (`private` internal; `egress` non-internal for the optional isolated `importer`); never wildcard |
| `TRUSTED_PROXY_CIDRS` | empty | Immediate proxy peer CIDRs trusted for forwarded headers; empty = trust none; never wildcard |
| `APP_SERVICE_ROLE` | set per service | Set by Compose for each service (`app`, `importer`); do not override |
| `APP_TRUSTED_PROXY_CIDRS` / `TRAEFIK_TRUSTED_PROXY_CIDRS` | empty / `172.29.0.0/24` (placeholder) | Direct-edge trust-nothing default vs pinned Traefik proxy hop CIDR; never wildcard |
| `BACKUP_DIR` | `./backups` (host scripts) | Output directory for backup bundles. Host scripts default to `./backups`; in-container/backup settings default to `<DATA_DIR>/backups` (`/data/backups` in Compose). |

Production processes run `manage.py check --tag production` before starting and refuse to run
with debug on, a weak or placeholder secret, wildcard/empty allowed hosts, a non-HTTPS public
URL, insecure cookies, a missing/unwritable media marker, a stub/empty/unknown `SCAN_BACKEND`, or `SCAN_BACKEND=clamav` without an explicit non-default `CLAMAV_HOST`, or a non-loopback `APP_BIND` without `ALLOW_DIRECT_EXPOSURE=true` (`core.E013`). Default production `SCAN_BACKEND=none` logs one startup line and still enforces image-only validation and sandboxed decode.

## Documentation

- [Deployment guide](docs/DEPLOYMENT.md) — Compose architecture, bootstrap, proxy/TLS examples, upgrades and rollback
- [Networking and trust model](docs/NETWORKING.md) — trusted-proxy CIDRs, loopback default, proxy patterns and exposure warnings
- [Operations runbook](docs/OPERATIONS.md) — health checks, logs, workers, media/storage checks, account runbooks, incidents
- [Backup and recovery](docs/BACKUP_AND_RECOVERY.md) — bundle layout, checksums, restore procedures and verification
- [Operator handover](docs/HANDOVER.md) — human-only steps the repository does not automate
- [Architecture](docs/ARCHITECTURE.md) and [data model](docs/DATA_MODEL.md)
- [API conventions](docs/API.md) and the generated [OpenAPI schema](backend/openapi.yaml)
- [Security](docs/SECURITY.md) and the [scan allowlist](docs/security-allowlist.md)
- [Testing](docs/TESTING.md)
- [Extending the codebase](docs/EXTENDING.md)
- [Architecture decision records](docs/decisions/)
- [Changelog](CHANGELOG.md)

## Development and Contributing

- Install the toolchain and run `make setup` once. `make doctor` checks the resolved `uv`,
  `node` and `npm`.
- Keep changes focused and use Conventional Commit messages. Include tests with every change:
  service success/validation/permission cases (plus concurrency where relevant), each role and
  anonymous/non-member access, and table-driven workflow transitions.
- Run `make ci` before finishing a task. For user-visible changes also run `make e2e`.
- When the API changes, run `make schema` and commit both `backend/openapi.yaml` and
  `frontend/src/lib/api/schema.d.ts`. Never hand-write API types or endpoint lists.
- Respect the layering: run `make layers`. A higher backend layer may import a lower one,
  never the reverse, and same-layer apps do not import each other. Writes belong in
  `services.py` inside `transaction.atomic()`; views only call services and selectors.
- Never disable CSRF, authentication, throttling or permission checks; never weaken a test or
  lower a coverage gate to pass.
- Use fictional data only (`example.invalid` addresses, placeholder hostnames). Never commit
  secrets, real personal data, real hostnames or `.env` files. `seed_demo` refuses production.
- Do not add telemetry or call third-party services. The optional URL import is the only
  exception and stays off by default.

See [`docs/TESTING.md`](docs/TESTING.md) for the test pyramid, coverage gates, query-count
rules, accessibility sweep and fresh-clone verification instructions.

## Security

- **Access model:** every endpoint is authenticated, project-scoped and capability-checked.
  Anonymous requests get `401`; missing membership, wrong project or hidden objects get `404`;
  visible objects without the required capability get `403`. External members (builder/viewer)
  are redacted: internal-only fields and restricted price fields are stripped server-side, and
  a guard test introspects every serializer to keep it that way.
- **Uploads and media:** signature checks, size/pixel limits, fail-closed scanning, EXIF/GPS
  stripping, quarantine, random storage keys and authorised serving only. Assets are served
  only after reaching a ready state.
- **Integrity:** append-only audit log and immutable issued revision snapshots are enforced by
  database triggers; money uses `Decimal` everywhere; CSV exports neutralise spreadsheet
  formulas; idempotency keys and row locks protect critical actions.
- **Secrets:** configuration is environment-only, logs redact sensitive keys, and production
  startup fails closed on weak or placeholder secrets. Never commit secrets or real hostnames;
  grant the deployment user read access only to the `.env`/secret store.
- **Reporting a vulnerability:** this is a self-hosted project with no public bug-bounty
  programme or hosted service. Report suspected vulnerabilities privately to the maintainer or
  operator through your agreed private channel. Include the affected commit/release, impact,
  reproduction steps and placeholder configuration — never live secrets, cookies, tokens or
  personal data — and do not test deployments you are not authorised to test.

See [`docs/SECURITY.md`](docs/SECURITY.md) for the threat table, security test register,
scanner setup and allowlist process.

## Licensing

No `LICENSE` file is included in this repository, so no open-source license is granted by
default. Contact the maintainer before redistributing or reusing the code.

## Consolidation Phase 3 — release deployment, bootstrap admin and secrets

The consolidated release is `v1.0.0-rc2`. `compose.yaml` is the image-only release
file (build contexts are in `compose.build.yaml`), with exactly one published
web port on `app` at `${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`. `db` and
`importer` publish nothing. Phase 5 GO (ADR 0046) removed Redis and Celery beat
(the queue/cache are PostgreSQL-only); Phase 6 GO (ADR 0048/0049) removed the
Node `frontend` service/image and proxy so `app` serves the exported SPA and API
on one origin from the single Node-free runtime image. Phase 7 GO/GO (ADR 0050)
merged the `default` Procrastinate worker into the `app` fail-together runner
(Gunicorn web + worker children, `init: true`, 60 s stop grace with a 55 s
runner internal grace); the optional `importer` remains the only separate worker
service and uses its own `IMPORTER_SECRET_KEY[_FILE]` (never the main key; `app`
never receives the importer key).

### One-time host directory prep (local disk only — no SMB/NFS)

Compose uses bind mounts with `create_host_path: false`; create the directories
and set the documented ownership before the first start:

```bash
mkdir -p "${DATA_LOCATION:-./data}" "${DB_DATA_LOCATION:-./postgres}"
sudo chown -R 10001:10001 "${DATA_LOCATION:-./data}"
sudo chown -R 70:70 "${DB_DATA_LOCATION:-./postgres}"
```

`/data/` and `/postgres/` are gitignored. Bootstrap prints this exact command
and never auto-chowns. Dev/test/e2e overrides use named volumes and need no
host ownership.

### Release quick start

```bash
cp .env.example .env        # minimal release template (placeholders only)
# edit PUBLIC_APP_URL, DJANGO_ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS,
# POSTGRES_PASSWORD and the TRUSTED_PROXY_CIDRS values for your host
docker compose up -d
curl -fsS "http://127.0.0.1:8080/api/v1/health/ready"
```

Local development uses `.env.dev.example` (`make setup` copies it to `.env`) and
the build overlay: `docker compose -f compose.yaml -f compose.build.yaml -f compose.dev.yaml up --build`.

### Bootstrap admin (unique per deployment — no literal secrets)

On the first production start with zero users, `app` `RUN_BOOTSTRAP=true`
generates the Django secret key (if no `DJANGO_SECRET_KEY`/`DJANGO_SECRET_KEY_FILE`
is supplied), creates `/data` layout + media marker, applies migrations and
creates one unique admin:

- `BOOTSTRAP_ADMIN_EMAIL` (optional; default unique `owner-<random>@bootstrap.invalid`)
- `BOOTSTRAP_ADMIN_DISPLAY_NAME` (optional; default `Owner`)
- `BOOTSTRAP_ADMIN_PASSWORD_FILE` (optional operator-provided 0600 secret file)
- `BOOTSTRAP_ADMIN_CREDENTIALS_FILE` (default `/data/secrets/bootstrap/admin-credentials.txt`)

Without an operator password file, the one-time credentials are written
atomically to that local-only file (directory 0700, file 0600, never logged,
never overwritten, gitignored). Read them once while the file exists:

```bash
docker compose exec app cat /data/secrets/bootstrap/admin-credentials.txt
```

The first sign-in is forced to `/change-password`; every other API route returns
403 `password_change_required` until the password change succeeds, which clears
the flag and removes the credentials file. Literal default passwords are never
stored in this README or the repository (that would violate the no-secrets rule);
credentials are always generated per deployment or supplied by the operator.

### Secret key resolution and backup semantics

`DJANGO_SECRET_KEY` wins; otherwise `DJANGO_SECRET_KEY_FILE` (0600, validated,
missing/empty/unreadable/insecure fails closed); otherwise the app preflight
generates `/data/secrets/secret_key` (dir 0700, file 0600) before production
checks run. Losing the key breaks HMAC email correlation/throttle keys, CSRF and
signing; Phase 4 in-container backup bundles include the generated
`/data/secrets/secret_key` as a mode-0600 manifest entry when
`BACKUP_INCLUDE_SECRET_KEY=true` (the only approved secret in backups, ADR 0041
decision 2 / ADR 0045), while an operator-supplied environment/secret-store key
must be backed up separately. Host `scripts/backup.sh` stays non-destructive and
excludes the key. `IMPORTER_SECRET_KEY` (or
`IMPORTER_SECRET_KEY_FILE`) is a separate key required when the profile-gated
`importer` service runs; production check `core.E002` rejects a missing, short
or placeholder importer key and the main `DJANGO_SECRET_KEY` is never used as a
fallback.

`RUN_BOOTSTRAP=true` applies only to `app` (once before the combined runner
starts both children); `importer` never bootstraps, waits on app health, and
still runs its production checks.
Rotating `DJANGO_SECRET_KEY` invalidates existing sessions and pending
password-reset/invitation links (derived from `SECRET_KEY` + row nonce); re-issue
them after rotation.

## Consolidation Phase 8 — egress isolation, security verification and release candidate `v1.0.0-rc2`

- **Final security register:** the canonical `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`
  §11.2 and `docs/SECURITY.md` mirror are the full **S01–S45** set; `make check-register`
  enforces that every id has a named test (S37/S38/S42 are present because the Phase 5/6
  spikes recorded GO; Phase 8 added S41). See [`docs/SECURITY.md`](docs/SECURITY.md).
- **Egress isolation (optional URL import):** the `egress` network has a pinned subnet
  (`${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}`), is non-external and publishes no ports; only
  the profile-gated `importer` joins it. Apply the host `DOCKER-USER` drop rules in
  [`docs/NETWORKING.md`](docs/NETWORKING.md) for RFC1918/CGNAT/link-local/metadata/IPv6
  ULA/link-local destinations, test DNS forwarding, then run the operator-only
  `scripts/check-egress-isolation.sh --confirm` (`--dry-run` prints the plan and
  `NOT VERIFIED`). NAS/OS hosts may restrict `iptables`; the app-level SSRF checks remain
  primary and `FEATURE_URL_IMPORT=false` stays the default.
- **Consolidated security verification:** `make security-verify` runs the cross-cutting
  security suites, register, Compose posture and conditional runtime/SBOM/signature checks;
  CI runs it in the `security-verify` job (downloading the `security` job reports artifact
  and building the app image). `make test-phase8` runs the Phase 8 targeted suites.
  Unobserved host/CI items are listed in [`docs/BLOCKERS.md`](docs/BLOCKERS.md) and
  [`docs/HANDOVER.md`](docs/HANDOVER.md); never claim an unobserved result.
- **Release candidate `v1.0.0-rc2`:** this tree is the release-candidate state. The tag is
  not created by the agent: after review and observed gates the operator/orchestrator
  creates a new tag `v1.0.0-rc2` on the verified commit and pushes it. Legacy tags
  `phase-15` (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) remain untouched and are excluded by
  name in `.github/workflows/release.yml`; `make release-validate`/`make release-dry-run`
  are available before tagging and the release workflow scans, signs by digest and verifies
  before upload.
