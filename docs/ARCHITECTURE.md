# Architecture

> Current status: v1.0.0-rc2 release-candidate work plus Consolidation Phases 2–8 (ADRs 0043–0051, 2026-12-18; Phase 5 GO replaced Celery/Redis/beat with Procrastinate + atomic DatabaseCache; Phase 6 GO moved the exported Next.js static frontend into the single Django `app` origin and removed the Node proxy/runtime; Phase 7 GO/GO merges the `default` worker into the non-root fail-together `app` runner and isolates the optional `importer` with a separate secret; Phase 8 adds network-level egress isolation for the optional `importer`, consolidated security verification and the `v1.0.0-rc2` release candidate). The runtime and layering rules from plan §§3.1–3.3 are implemented; the diagram and layer list below reflect Phases 0–14 plus the Phase 15 hardening state, trusted-proxy model, Phase 5 PostgreSQL-only runtime, Phase 6 single-origin static export, Phase 7 combined runtime and Phase 8 egress isolation. Full plan: [`CONSOLIDATION_IMPLEMENTATION_PLAN.md`](CONSOLIDATION_IMPLEMENTATION_PLAN.md). Deployment architecture and hardening are documented in [`DEPLOYMENT.md`](DEPLOYMENT.md); network trust/exposure in [`NETWORKING.md`](NETWORKING.md); extension patterns are in [`EXTENDING.md`](EXTENDING.md).

## 3.1 Runtime components

```text
Browser ──HTTPS──> [operator's reverse proxy or direct edge]
                          │
                          ▼
                    app (Django + gunicorn :8000)
                    ├─ REST API /api/v1/*
                    ├─ exported Next.js static SPA (HTML/RSC/static via WhiteNoise)
                    ├─ Procrastinate queue schema + DatabaseCache (renovation_cache)
                    ├─ runner child: Procrastinate `default` worker (concurrency 2)
                    └─ runner fail-together: if web or worker exits, sibling stops and container restarts
                          │
                          ├──> db (PostgreSQL)
                          │
                    importer (Procrastinate worker, queue `imports`; optional profile `imports`; separate secret)
                                    ──> non-internal `egress` network
                    app's default worker ──> external clamd (optional; no bundled service)

Private media bind mount (`./data` at `/data`): mounted into app only; app/importer run as non-root 10001:10001 with read-only rootfs.
```

Only `app` owns the single published port (`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`) and may join an external proxy network (Traefik overlay). `db` stays on the private (internal) Compose network. `app` runs `backend/runner.py` as a non-root fail-together supervisor for Gunicorn web + the Procrastinate `default` worker (`init: true`, `stop_grace_period: 60s`); it has no root supervisor. `importer` (Compose profile `imports`, queue `imports`, optional URL import per ADR 0027) is the sole other service, joins the non-internal `egress` network, has no `/data` or media mount or published ports, requires its own `IMPORTER_SECRET_KEY[_FILE]`, and consumes only `imports` tasks (its role clears the periodic deferrer). Redis, Celery beat, the Node `frontend` and the separate `worker` services are removed on Phase 5/6/7 GO (ADR 0046/0048/0049/0050). Periodic schedules are registered with Procrastinate and run through the app runner's worker child.

## 3.2 Single-origin request flow

The browser talks only to the app origin. Django serves both the exported Next.js static build and the `/api/v1/…` API on that single origin (`apps/core/spa.py`, `apps/core/middleware.py`, `config/urls.py`); there is no Next.js proxy, route handler or `headers()` in production or dev.

- **Static build pipeline (`frontend/`):** `next build` exports static HTML with `output: "export"` and `trailingSlash: true`; server `layout.tsx` files provide `generateStaticParams` placeholders `_` for every dynamic segment. `scripts/generate-routes.mjs` emits `routes.json` from the shared `frontend/src/lib/route-table.json` and validates exported templates; `scripts/inject-nonce-placeholder.mjs` tags every `<script>` and `<link rel="preload" as="script">` with `__CSP_NONCE__` and fails if a script cannot be tagged; `scripts/prepare-dist.mjs` separates `static/`, `templates/`, `rsc/` and `routes.json` into `frontend/.dist/` and fails if an HTML template lacks the placeholder.
- **Serving rules:** `apps/core/spa.py` serves only known `routes.json` shapes, maps Next RSC payload requests (including real filenames containing `$d$id`/`$d$reqId`) through the route table to the placeholder directory, returns 404 for unknown paths, and never falls back to the SPA shell for `/api/`, `/healthz`, `/api/v1/health/*` or `/media/`. Non-GET/HEAD requests get a 405 envelope. WhiteNoise serves `/_next/static/*` with immutable caching; HTML is `Cache-Control: no-store`.
- **CSP and headers:** every HTML response substitutes a fresh per-response nonce into the placeholder and sends `script-src 'self' 'nonce-…' 'strict-dynamic'` (no `unsafe-inline` in script-src), `Permissions-Policy: camera=(self)`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin` and HSTS when enabled. An exported script or script-preload link without the placeholder fails the build/tests (S37).
- **Request hardening (S20/S38):** `PathSafetyMiddleware` rejects encoded traversal, backslash and double-slash paths (404); `RequestBodyLimitMiddleware` rejects Content-Length above `MAX_REQUEST_BODY_BYTES` with a 413 `payload_too_large` envelope before parsing; `DATA_UPLOAD_MAX_MEMORY_SIZE` matches the cap and `RequestDataTooBig` maps to the same envelope. Gunicorn (`backend/gunicorn.conf.py`) runs `gthread`, 2 workers × 4 threads, 120 s timeout, 30 s graceful timeout, 5 s keepalive, request line/field/size limits and `worker_tmp_dir=/dev/shm`; `GUNICORN_WORKERS`/`GUNICORN_THREADS` are validated overrides. The app runner and importer retain the PostgreSQL `DB_STATEMENT_TIMEOUT_MS`; URL-import fetch deadlines stay in `safe_http.py`. Reverse-proxy body/timeout limits must be configured above these app values.
- **Health:** `/api/v1/health/live` and `/healthz` report liveness (same JSON payload); `/api/v1/health/ready` checks DB, pending migrations and the production media marker; `/health/ready` is deliberately absent. The app Compose healthcheck combines readiness with `worker_heartbeat --queue default --max-age 900`; the importer checks `--queue imports`.
- **Trust:** `apps.core.trusted_proxy.TrustedProxyMiddleware` is first in `MIDDLEWARE`: it trusts forwarded headers only from peers in `TRUSTED_PROXY_CIDRS` (default empty = trust none), resolves `request.client_ip`, and deletes unused forwarded headers. `ALLOW_DIRECT_EXPOSURE=true` forces trust-nothing mode; `core.E013` rejects non-loopback `APP_BIND` without it. `CSRF_TRUSTED_ORIGINS` includes the `PUBLIC_APP_URL` origin; `SECURE_PROXY_SSL_HEADER` applies only behind a pinned trusted proxy; `ALLOWED_HOSTS` contains the public host and `app`.
- **Throttles:** DRF default/scoped throttles (`apps/core/throttling.py`) and account IP throttles use `request.client_ip`; `NUM_PROXIES`/`TRUSTED_PROXY_COUNT` are gone. See [`NETWORKING.md`](NETWORKING.md).
- **Dev/e2e:** `make up` builds `frontend/.dist` first and Django serves it on `http://localhost:3000`; Playwright e2e runs single-origin against the same served build on `http://localhost:3000`.

## 3.3 Backend layering rules

Django apps live in `backend/apps/`. They are strictly layered. A higher layer may import a lower layer; **never the reverse**, and apps on the same layer do not import each other. This is enforced in CI by an `import-linter` `layers` contract.

| Layer | Apps | Contains |
|---|---|---|
| 11 | `dashboard` | Read-only aggregation for the project dashboard |
| 10 | `exports` | Schedule revisions and exports (Phase 11, ADR 0024; Phase 1A ADR 0042: immutable `ScheduleRevision` snapshots; worker renders CSV from the snapshot only into system-generated `schedule_export` assets; legacy PDF assets remain read-only attachments; live CSV reports reuse budgets/products selectors) |
| 9 | `budgets` | Budget allocations and server-side budget summary (Phase 10, ADR 0023: `BudgetAllocation` with partial uniques per scope; `selectors.budget_summary` bulk-fetches requirements/decisions/orders/prices and computes in Python `Decimal` via `core/money.py` — never SQL money aggregation; dashboard lazy-imports it for the `budget.view` headline block) |
| 8 | `purchasing` | Purchase orders, lines, deliveries (Phase 9, ADR 0022: guards registered from `PurchasingConfig.ready()` — real `decision_in_use`, requirement/supplier archive guards, requirement manual-transition guard, media `purchase_order` target with fail-closed external hook) |
| 7 | `decisions`, `comments`, `sorting`, `visits` | Approvals, comments, sorting many photos into alternatives (ADR 0070), supplier visits (visits implemented Phase 7, ADR 0020) |
| 6 | `products` | Product options, offers, prices, option status |
| 5 | `requirements`, `suppliers`, `imports`, `ocr` | Categories, rooms, requirements; suppliers and branches; URL import (Phase 14); text suggestions from photos, which reads store names (ADR 0068, ADR 0069) |
| 4 | `media` | Assets, links, upload pipeline |
| 3 | `projects` | Projects, memberships, invitations, capabilities, visibility rules |
| 2 | `audit` | Append-only business audit log |
| 1 | `accounts` | Users, authentication, MFA, security events |
| 0 | `core` | Base models, money, units, idempotency, pagination, error format, logging, health |

Inside each app use these modules (create only those needed):

- `models.py` — data and database constraints only.
- `services.py` — **all writes and business rules**, one function per operation, each wrapped in `transaction.atomic()` and calling `audit.record(...)` where section 4.5 requires. Views never contain business logic.
- `selectors.py` — read queries, including `visible_to(member)` querysets.
- `serializers.py`, `views.py`, `urls.py`, `permissions.py` (capability declarations), `tasks.py` (Procrastinate via `core.tasking`), `workflow.py` (state tables), `tests/`.

Rules:

- Views call services and selectors. Services call other services in lower layers only.
- Cross-app references to lower-layer models use normal foreign keys. Never create a foreign key from a lower layer to a higher one.
- `media.AssetLink` uses a constrained `target_type` + `target_id` pair precisely so `media` can stay below the apps it serves (section 4.4).
- No signals for business logic. Side effects are explicit service calls.

## Implemented layers (historical Phases 2–14 notes; current runtime rules in §§3.1–3.2)

> Historical phase notes below describe the original product Phases 2–14. References to `src/proxy.ts`, proxy S20 tests or Next.js headers/CSP in the Phase 4/13 notes are pre-consolidation history: consolidation Phase 6 (ADR 0048/0049) removed the Next.js proxy and routes; Django now serves the SPA and sets CSP/security headers.

- Layer 2 `audit` and layer 3 `projects` are implemented and registered in `backend/.importlinter` (`projects (3) > audit (2) > accounts (1) > core (0)`). Later phases added layers 4–11 and strict sub-layers as recorded below; the current contract state is 2 kept, 0 broken (`phase14-layers`, `phase14-imports-independence`).
- Phase 7 adds layer 7 `visits` at its nominal layer (SupplierVisit/VisitAction, no workflow; ADR 0020). Single contract now `dashboard (11) > visits (7) > products (6) > requirements (5) > suppliers (5 sub-layer) > media (4) > projects (3) > audit (2) > accounts (1) > core (0)`, 1 contract kept. `visits` registers the `supplier_visit` media target from `AppConfig.ready()` (internal + non-archived only; external fail-closed). Frontend: `features/visits/` behind thin routes `/projects/[id]/visits` and `/projects/[id]/visits/[vid]`, plus log-a-visit shortcuts on supplier and option detail pages; UI gated on `internal.view`/`catalog.write`.
- Phase 6 adds layer 6 `products` at its nominal layer (ProductOption/OptionStatusEvent/Offer/OfferPrice, `workflow.py` option-status table, comparison selector; ADR 0019). Single contract now `dashboard (11) > products (6) > requirements (5) > suppliers (5 sub-layer) > media (4) > projects (3) > audit (2) > accounts (1) > core (0)`, 1 contract kept. `products` registers `product_option`/`offer` media targets from `AppConfig.ready()` (external-visible only for the preferred offer of an approved, non-draft, non-archived option whose requirement is external-visible). Frontend: `features/products/` behind thin routes `/projects/[id]/options/[optId]` and `/projects/[id]/requirements/[reqId]/compare`, plus the options section on requirement detail; UI gated on `my_membership.capabilities` (`catalog.write` writes, `prices.view` price history).
- **`option_counts` lazy-lookup mechanism (ADR B3):** the requirement representation carries per-status option counts, but `requirements` (layer 5) must never import `products` (layer 6). The requirements selectors therefore resolve the model lazily via the app registry — `apps.get_model("products", "ProductOption")` inside a guarded `try/except LookupError` — and annotate one grouped query over the requirement queryset (no N+1; external members get approved-only counts, drafts/archived excluded). The same guarded-lookup pattern is used by the project currency-lock probe (`apps.get_model("products", "OfferPrice")`). Rule: a lower layer may *probe* a higher layer's model through the registry when the higher app is installed, but must never import it; absence degrades to zero counts / unlocked currency, never an error.
- Phase 5 adds `suppliers` as a strict sub-layer between `requirements` and `media` (Supplier/SupplierBranch, archive-guard registry stub, `supplier` media target registered from `suppliers.ready()` with an internal-and-not-archived visibility hook; ADR 0018). Single contract now `dashboard (11) > requirements (5) > suppliers (5 sub-layer) > media (4) > projects (3) > audit (2) > accounts (1) > core (0)`. Frontend: `features/suppliers/` (generated types, TanStack Query, zod) behind thin routes `/projects/[id]/suppliers` and `/projects/[id]/suppliers/[sid]`; the project-shell Suppliers link and all supplier UI are gated on `internal.view` (writes on `catalog.write`), and supplier detail reuses the media `PhotoGallery`/`AssetUploader` with `target_type=supplier`.
- Frontend feature import cycle (accepted, ADR 0018 addendum): `features/media` (`files-library.tsx`) imports `useSuppliers` from `features/suppliers`, while `features/suppliers` imports `AssetUploader`/`PhotoGallery`/`useAssetsForTarget` from `features/media` — a media↔suppliers cycle mirroring the pre-existing media↔requirements cycle. Accepted deliberately: both directions go through the features' public `index.ts` surfaces, no module-initialisation order dependency has been observed (unit + e2e green), and a restructure (e.g. moving the files-library supplier picker into the suppliers feature) is higher-risk than the cycle. Revisit only if a cycle-related failure appears.
- Historical Phase 4 note: adds layer 4 `media` (MediaAsset/AssetLink, `targets.py` registry resolved lazily via `apps.get_model` with owning-app visibility hooks registered from `AppConfig.ready()` — `requirements` registers `room`/`requirement` in Phase 4; `PrivateFileSystemStorage` via the Django storage API only; image-only magic-byte detection, quarantine, explicit `SCAN_BACKEND` (`none`/optional external `clamav`/dev-test `eicar_stub` fail-closed), sandboxed decode/re-encode/thumbnails stripping EXIF/GPS, authorised content serving with safe headers/CORP, purge/stale periodic tasks). Single contract now `dashboard (11) > requirements (5) > media (4) > projects (3) > audit (2) > accounts (1) > core (0)`.
- Phase 3 adds layer 5 `requirements` (Category/Room/Requirement/RequirementStatusEvent, `workflow.py` transition table + archive-guard registry, Appendix B seeding hook + backfill migration) and layer 11 `dashboard` (read-only, no models; imports requirements/projects/audit selectors only). Single contract now `dashboard (11) > requirements (5) > projects (3) > audit (2) > accounts (1) > core (0)`.
- Request flow for project-owned resources: URL `/api/v1/projects/{pid}/…` → `ProjectScopedViewSet` (`projects/scoping.py`) resolves the project and the caller's active `Membership` from the DB on every request → the viewset's declared `capability_map` (action → capability in `projects/capabilities.py`; a missing entry is a system-check error via `projects/checks.py`) gates the action → querysets come from `selectors.visible_to(member)` → views call services only; services perform writes in `transaction.atomic()` and call `audit.record()` in the same transaction.
- Error policy (§5.3): anonymous → 401; no active membership / wrong project / hidden-from-role → 404; visible but lacking the capability → 403. Malformed UUIDs return the 404 `not_found` envelope, never 500.
- External visibility (§5.2) is status/role-based via `projects/visibility.py` (`INTERNAL_ONLY_FIELDS`, `PRICE_FIELDS`) and the redacting serializer mixin; the guard test introspects every serializer.
- Hooks: `projects/hooks.py` is the registry for cross-app side effects that must not create upward imports (higher layers register; `projects` never imports them).

- Phase 8 adds layer 7 sub-layers `decisions > comments > visits` (ADR 0021 B1): `Decision` (5-state workflow in `decisions/workflow.py`, partial uniques, lock order requirement → decision → option) and `Comment` (exactly-one-target CHECK). Single contract now `dashboard (11) > decisions (7) > comments (7 sub-layer) > visits (7) > products (6) > requirements (5) > suppliers (5 sub-layer) > media (4) > projects (3) > audit (2) > accounts (1) > core (0)`, 1 contract kept. System-only status transitions live in the owning apps (`set_option_status_system`, `set_requirement_status_system`, ADR 0021 B2); cross-app hooks/guards are registries in the owning app's `workflow.py` (option reject/archive hooks, requirement archive/update guards, `decision_in_use` seam defaulting False until Phase 9), registered from `DecisionsConfig.ready()`. The unified requirement timeline (`GET …/requirements/{id}/history/`) is owned by `decisions` (decisions URLs precede requirements in `config/urls.py`). Frontend: `features/decisions/` + `features/comments/` (Decision section + comment threads on requirement detail, option comment thread on option detail; external members fire no decisions query).
- Phase 12 adds no app or layer (ADR 0025): external access is an extension of layer 3 `projects` (expiry-noting daily task in `projects/tasks.py`, `Membership.expired_noted_at` dedupe marker, last-owner invariant in `services.py` with project-row locking for concurrent owner changes), the unified S05 sweep in `backend/tests/security/test_s05_full_sweep.py`, and builder-portal navigation/labelling in `features/projects/`. `MembershipSerializer` redacts member identity for external actors and fails closed without a matching member context; `issued_by_name` on shared revisions is shareable document attribution.
- Historical Phase 13 note: adds no app, layer or migration (ADR 0026): layer 6 `products` gains `complete_option()` (atomic row lock; requirement-only payload; clears `is_draft`; keeps `candidate`) plus the `complete` POST action and `Post /options/{id}/complete/` URL, and `CompleteOptionSerializer`; layer 4 `media` gains `MediaAssetFilterSet` with a declared `unassigned` method filter that composes the existing `visible_to` queryset (including external visibility, `schedule_export` and deleted exclusions) without importing any higher layer. Frontend adds the thin `/projects/[id]/capture` route composing `CaptureFlow` and `BarcodeField` in `features/products/components/` (native `BarcodeDetector` progressive fallback to lazily-imported `barcode-detector`, camera on tap only, upload retry reusing `uploadAssetXhr`, draft list with Resume), Capture nav gated on `catalog.write`, and the "Unassigned only" toggle in the Files library. `Permissions-Policy: camera=(self)` is now set by Django on SPA responses (consolidation Phase 6 removed `frontend/src/proxy.ts`).
- Phase 14 adds layer 5 sub-layer `imports` (ADR 0027, off by default): standalone `ImportJob` (project FK, no FK to `ProductOption`; `imports` never imports `products`), `safe_http.py` SSRF-safe stdlib client (validation and connect inside the socket-creation hook, pinned validated IP, TLS against the original IDNA hostname, one monotonic 10 s deadline across DNS/connect/non-blocking TLS handshake/send/headers/body), suggestions-only `extraction.py`, fail-closed views (`FEATURE_URL_IMPORT` default false; `catalog.write`; imports throttle 20/hour on POST only), and `importer` (Compose profile `imports`, Procrastinate queue `imports`, private + non-internal `egress` networks, no media volume/ports; default `worker` consumes only `default`). `.importlinter` holds 2 contracts: `phase14-layers` (`imports` sub-layer between `suppliers` and `media`) and `phase14-imports-independence` (`requirements`/`suppliers` same layer must not import `imports`). Frontend: `features/imports/` panel in `OptionForm` with per-field "Use this" (no auto-save/overwrite) and polling that stops on terminal/error.

## Consolidation Phase 3 architecture notes

- Compose is split into an image-only release `compose.yaml`, a build overlay
  `compose.build.yaml`, a Traefik overlay `compose.traefik.yaml` (`!reset []`
  port, external proxy network) and dev/test/e2e overlays. The service list is
  `db`, `backend`, `worker`, `importer` (renamed from `worker-imports`, profile
  `imports`, no `/data` mount), `frontend`; Redis and `beat` are removed in
  Phase 5 GO (ADR 0046). Only `frontend` publishes a port (loopback default).
- Backend startup `backend/entrypoint.sh` -> `apps/core/bootstrap_preflight.py`
  (stdlib-only key/dirs/marker pre-step) -> `manage.py bootstrap` -> production
  checks -> service command; `RUN_BOOTSTRAP=true` is honoured only for
  `backend`/`app`.
- Accounts adds `User.must_change_password` (`accounts/0003`) and the
  `bootstrap_admin_created` security event choice (`accounts/0004`), read-only
  in `MeSerializer`; `PasswordChangeRequiredMiddleware` gates every non-allowed
  API route with 403 `password_change_required`. Frontend adds
  `/change-password` and AuthGuard redirect; the shell is never rendered while
  the flag is set.
- `config/env.py` provides fail-closed `env_secret`/file resolution (`*_FILE`
  0600) for `DJANGO_SECRET_KEY`, `IMPORTER_SECRET_KEY` and bootstrap password
  files; `config/checks.py` adds `importer`/`app` role handling,
  `ALLOW_INSECURE_HTTP`, `TRUSTED_ORIGINS` and E004/E007/E008/E009/E013.
- Release pipeline `.github/workflows/release.yml` + Make wrappers +
  `scripts/release.sh`/`release.py`: pinned actions/tool images, Trivy+allowlist
  before push, buildx provenance/SBOM, keyless cosign by digest, release assets
  (compose/env/README) and legacy tag exclusion (`phase-15`, `v1.0.0-rc1`).


## Consolidation Phase 4 architecture notes (ADR 0045)

- Layer 0 `apps/core` gains `backup.py` (flat-layout bundle, manifest/checksum/
  `pg_restore --list`/sampled-media verification, durable `.backup-status.json` 0600 atomic
  status, restore with maintenance/force/secret opt-in), `backup_retention.py` (same-run
  scheduled backup/verify/prune orchestration, PostgreSQL advisory lock, retention bucket
  selection and path/symlink/extra-path/newest/pre-migration/invalid protections) and
  `maintenance.py` (0600 flag helpers). Commands: `backup_bundle`, `backup_verify`,
  `backup_status`, `backup_prune`, `restore_bundle`, `maintenance_mode`.
  `MaintenanceModeMiddleware` returns the standard 503 envelope except health paths.
- `apps/imports` adds `ImportJob.redacted_at` (`0002`) and
  `services.apply_import_job_retention` (D-32 soft-retention: in-place URL/result
  redaction, rows/audit links preserved, no hard delete; `visible_to` excludes redacted
  rows). Its task is explicitly routed to the `default` queue so it runs when
  the `imports` profile is off.
- `apps/audit` adds read-only `export_audit --before DATE` (CSV with `csv_safe`);
  `apps/media` adds idempotent `finalize_pending_assets` (command/task, bootstrap call)
  and report-only `verify_media`/`media_audit`/`storage_check` periodic tasks.
  `apps/accounts` bootstrap takes a verified pinned pre-migration bundle before pending
  migrations when schema exists (default true). Runtime image installs
  `postgresql-client-17`; release Compose adds backup env defaults and conservative
  `max_connections=100`/`shared_buffers=128MB` flags for the 512m db container.
- Register S43/S44/S45 added in lockstep; `scripts/in_container_backup_restore_test.sh`
  backs the CI in-container restore verification.

## Consolidation Phase 5 architecture notes (ADR 0046)

- **Queue:** Procrastinate 3.12 (`procrastinate.contrib.django`) on PostgreSQL; its
  migrations run through ordinary `manage.py migrate`/test-DB setup. Task modules
  are autodiscovered `tasks.py` files; all entry points are wrapped by layer-0
  `apps/core/tasking.py` (`task` decorator, id-compatible `.delay()`, eager inline
  execution with `TASK_ALWAYS_EAGER`, `enqueue_after_commit`, role-aware
  `configure_procrastinate_app`). Named queues are `default` (worker) and
  `imports` (importer); only `process_import_job` uses `imports`. Periodic schedules
  use Procrastinate `@app.periodic` registrations and `procrastinate_periodic_defers`.
- **Plain-token email design:** reset/invitation rows store a random non-secret
  `token_nonce` plus the existing SHA-256 `token_hash`; the plain link token is
  derived from `HMAC-SHA256(SECRET_KEY, "<purpose>:<row id>:<nonce>")` in memory
  (`apps/core/tokens.py`). Queue payloads carry only the row id; workers re-derive
  and verify the hash. No plaintext token is stored in the queue or at rest.
- **Cache/throttles:** `apps/core/cache.py::AtomicDatabaseCache` extends Django
  `DatabaseCache` with PostgreSQL row-locked atomic `add`/`incr` and `ttl()`;
  `apps/core/cache_router.py` routes the cache table through a `cache` DB alias
  (own connection, test mirror) so throttle writes survive rolled-back business
  transactions. `apps/core/throttling.py` provides atomic fixed-window trusted-IP
  throttles preserving DRF scopes/rates (S42), and account security counters use
  atomic reserve/consume that fail closed when the cache backend errors. The table
  is created by migration `core/0003_cache_table.py`; `createcachetable` remains
  idempotent, and explicit `MAX_ENTRIES`/`CULL_FREQUENCY` culling in
  `AtomicDatabaseCache.add`/`incr` bounds row volume (ADR 0047).
- **Health/heartbeat:** `manage.py worker --queue default|imports` runs the worker
  with `core.WorkerHeartbeat(queue PK)` refreshed only while the actual worker
  loop/job liveness timestamp is fresh (ADR 0047; a hung loop stops refreshing).
  Compose healthchecks call `manage.py worker_heartbeat --queue ... --max-age 900`.
  `/api/v1/health/ready` checks DB, pending migrations and the production media
  marker; `/api/v1/health/live` stays process liveness. Worker-only PostgreSQL
  `statement_timeout` is set by `DB_STATEMENT_TIMEOUT_MS`; retries/backoff,
  `retry-stalled-jobs` recovery, `delete_jobs: successful` and the periodic
  `purge_old_jobs` failed-job retention task bound queue growth.
- **Removed:** `redis`/`beat` services, `celery`/`redis` dependencies,
  `config/celery.py`, `CELERY_*`/`REDIS_URL`/`REDIS_HEALTH_REQUIRED`, `core.E006`
  and Redis readiness/CI service entries. No new published port or network.

## Consolidation Phase 6 architecture notes (ADR 0048/0049)

- **Frontend static export:** `frontend/next.config.ts` uses static export;
  `frontend/src/lib/route-table.json` and `route-params.ts` replace Next params
  (`useRouteParams`), the 9 dynamic-segment `layout.tsx` files return `_`
  placeholders, and the build scripts generate `routes.json`, inject
  `__CSP_NONCE__` into `<script>` and script-preload `<link>` tags, and
  separate `static/`, `templates/`, `rsc/` and `routes.json` into
  gitignored `frontend/.dist/`. The Next proxy, route handlers and `headers()`
  are removed.
- **Django serving:** `backend/apps/core/spa.py` validates/serves only manifest
  route shapes with fresh per-response nonce substitution, security headers,
  no-store HTML, RSC payload mapping (including `$d$id` filenames) and strict
  `/api`/`/healthz`/`/media`/`/_next/static` boundaries; `WhiteNoise 6.12.0`
  serves immutable static assets. `/healthz` is a Django liveness alias for
  `/api/v1/health/live`; `/health/ready` does not exist.
- **Hardening:** `PathSafetyMiddleware` + `RequestBodyLimitMiddleware` (413
  before parse, aligned `DATA_UPLOAD_MAX_MEMORY_SIZE`/`RequestDataTooBig`
  mapping) and `backend/gunicorn.conf.py` (`gthread`, 2×4, timeouts, request
  limits, `/dev/shm` tmpdir, validated worker/thread env overrides). S20 is
  retargeted from the removed Node proxy; S37/S38 named tests cover nonce and
  request limits; `.roo/rules/05-frontend-api-testing.md` amended atomically.
- **Single image and service rename:** root `Dockerfile` builds the static
  frontend in a Node stage and copies only `.dist` into the Python runtime
  (`/app/frontend-dist`), which fails the build if `node`/`npm` is present.
  `backend/Dockerfile` and `frontend/Dockerfile` are removed. Compose services
  are `db`, `app`, `worker`, `importer`; the single published port is on `app`
  (`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`). Traefik clears the base
  port via `!reset []`, routes to 8000 and pins `TRUSTED_PROXY_CIDRS`. Dev and
  e2e build `frontend/.dist` and publish `127.0.0.1:3000:8000`.
- **Tooling:** release/security/prod-boot/backup scripts operate on the single
  `APP_IMAGE`/`app` service (legacy `backend` backup alias maps to `app`).
  Generated `.dist`/`out` directories are excluded from lint/security scans.

## Consolidation Phase 7 architecture notes (ADR 0050)

- **Topology:** GO/GO row selected (`db`, combined `app`, optional profile-gated
  `importer`; one app image). `worker` is no longer a Compose service.
- **Runner (S39):** root `Dockerfile` copies `backend/runner.py` and its default `CMD` is
  `python runner.py`. The runner is a non-root (uid/gid `10001:10001`) parent that starts
  Gunicorn (`--config /app/gunicorn.conf.py config.wsgi:application`) and
  `python manage.py worker --queue default --concurrency 2 --name worker`. Compose adds
  Docker `init: true` and `stop_grace_period: 60s`; the runner waits up to 55 s internally
  before SIGKILL. SIGTERM/SIGINT are forwarded and waited; a requested shutdown exits 0
  only if both children stop within grace (1 on escalation), and any unexpected child
  exit terminates the sibling, escalates to SIGKILL after grace and exits non-zero so
  Compose restarts the app container. The entrypoint runs
  preflight/bootstrap/migrations/production checks once before both children start.
- **Importer (S40):** reuses the same image, runs only `worker --queue imports` (profile
  `imports`, off by default), has no `/data` volume or ports, joins `private` + non-internal
  `egress`, and derives its `SECRET_KEY` solely from `IMPORTER_SECRET_KEY[_FILE]` for the
  importer role. `core.E002` rejects a missing/weak importer key; the main key is never
  reused. Profile-off Compose rendering uses optional interpolation and needs no key.
- **Resources:** `app` uses `mem_limit: 1g` (`db`/`importer` 512m), `cpus: 1.0`, and
  `UPLOAD_DECODE_CONCURRENCY=2` cap; app healthcheck combines canonical readiness with the
  default-queue durable heartbeat. Compatibility alias `COMPOSE_BACKEND_SERVICE=backend`
  maps to `app` in backup/restore/prod-boot tooling.
- **Register/tests:** S39/S40 rows were added to the canonical register and
  `docs/SECURITY.md` mirror (at Phase 7 `EXPECTED_IDS` was S01–S40 + S42–S45 with S41
  reserved; Phase 8 adds S41 and completes S01–S45); `test_s39_*` unit, integration (real
  signals), Compose/Dockerfile static assertions and `test_s40_*`
  profile-off/secret/isolation tests cover the phase; `scripts/prod_boot.sh` adds runtime
  `docker inspect` hardening (non-root/read-only/cap-drop/init/single loopback port) and
  kills the default worker child to verify fail-together restart.

## Consolidation Phase 8 architecture notes (ADR 0051)

- **Network egress path:** `db`, `app` and `importer` share the Docker-`internal`
  `private` network (`${PRIVATE_NETWORK_SUBNET:-172.30.0.0/24}`). Only the optional,
  profile-gated `importer` joins the pinned non-internal `egress` network
  (`${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}`, no published ports); `app` and `db` never
  join it. Host `DOCKER-USER` rules (documented in `docs/NETWORKING.md`) block egress-subnet
  traffic to RFC1918/CGNAT/link-local/metadata/IPv6 ULA/link-local destinations and are
  verified by the operator-run `scripts/check-egress-isolation.sh`; app-level SSRF
  validation (`apps/imports/safe_http.py`, S25) remains the primary control.
- **Consolidated verification:** `scripts/security_verify.sh` (`make security-verify`; CI
  `security-verify` job with `SECURITY_VERIFY_RELEASE_VERIFY=0`) exercises the cross-cutting
  security suites, register coverage (final S01–S45), Compose/runtime posture and conditional
  report/signature checks (release-mode verification is owned by `.github/workflows/release.yml`);
  it reports skipped/unobserved prerequisites honestly instead of claiming success.
- **Release candidate:** `v1.0.0-rc2` (ADR 0041 decision 7) is the release-candidate tree;
  legacy `phase-15` (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) remain untouched and are
  excluded by name in the release workflow. The tag itself is an operator/orchestrator step
  after review and observed gates.
