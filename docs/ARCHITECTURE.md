# Architecture

> Current status: v1.0.0-rc1 / Phase 15 (2026-12-16) plus Consolidation Phases 2–5 (ADRs 0043–0046, 2026-12-18; Phase 5 GO replaced Celery/Redis/beat with Procrastinate + atomic DatabaseCache). The runtime and layering rules from plan §§3.1–3.3 are implemented; the diagram and layer list below reflect Phases 0–14 plus the Phase 15 hardening state, trusted-proxy model and Phase 5 PostgreSQL-only runtime. Full plan: [`CONSOLIDATION_IMPLEMENTATION_PLAN.md`](CONSOLIDATION_IMPLEMENTATION_PLAN.md). Deployment architecture and hardening are documented in [`DEPLOYMENT.md`](DEPLOYMENT.md); network trust/exposure in [`NETWORKING.md`](NETWORKING.md); extension patterns are in [`EXTENDING.md`](EXTENDING.md).

## 3.1 Runtime components

```text
Browser ──HTTPS──> [operator's reverse proxy — outside this repository]
                          │
                          ▼
                    frontend (Next.js :3000)
                          │  same-origin /api/v1/* proxied to a fixed internal URL
                          ▼
                    backend (Django + gunicorn :8000) ──> db (PostgreSQL)
                          │                          ├─ Procrastinate queue schema
                          │                          └─ DatabaseCache (renovation_cache)
                          │
                    worker (Procrastinate worker, queue `default`) ──> external clamd (optional; no bundled service)
                    importer (Procrastinate worker, queue `imports`; optional profile `imports`)
                                    ──> non-internal `egress` network

Private media volume: mounted into backend and worker only.
```

Only `frontend` may ever join an external proxy network. `backend`, `worker`, `db` stay on the private (internal) Compose network. `importer` (Compose profile `imports`, queue `imports`, optional URL import per ADR 0027) is the sole service that also joins the non-internal `egress` network; it is off unless the profile is started, has no media volume and no published ports, and the default `worker` consumes only the `default` queue so it never consumes `imports` tasks. Redis and Celery beat are removed on Phase 5 GO (ADR 0046); periodic schedules are registered with Procrastinate and run through the worker.

## 3.2 Frontend-to-backend request flow

The browser only talks to the frontend origin. The frontend forwards API calls using a Next.js Route Handler at `frontend/src/app/api/[...path]/route.ts` (not `rewrites`, because the backend URL must be read at runtime, not baked in at build time).

The handler must:

- Forward **only** paths that start with `/api/v1/`. Reject anything else (404), including paths containing `..`, encoded dots or encoded slashes.
- Send requests to `BACKEND_INTERNAL_URL` (environment variable, validated at startup). Never build the destination from request data.
- Support `GET`, `POST`, `PATCH`, `DELETE`. Stream request and response bodies (`duplex: "half"`), set `redirect: "manual"`.
- **Allowlist request headers:** `accept`, `accept-language`, `content-type`, `content-length`, `cookie`, `x-csrftoken`, `idempotency-key`, `if-none-match`. Drop everything else, including `host`, `x-forwarded-*` and hop-by-hop headers.
- Add `X-Request-ID` (generated), `X-Forwarded-Proto` and `X-Forwarded-Host` derived from `PUBLIC_APP_URL` (never from incoming headers). **Never forward inbound `X-Forwarded-For`** (ADR 0043 NO-GO: the Next.js 16 route handler cannot obtain the real TCP peer).
- **Allowlist response headers:** `content-type`, `content-length`, `content-disposition`, `cache-control`, `etag`, `set-cookie`, `retry-after`, `x-request-id`. Drop the rest.
- Reject request bodies larger than `UPLOAD_MAX_BYTES` + 1 MiB with 413 before forwarding. Use a 30 s timeout, or 120 s for upload and export paths.
- Expose its own health route at `/healthz` (outside `/api`).

The backend validates authentication, CSRF, permissions and input independently of the proxy. Django settings that make this work behind the proxy (all in section 12.3):

- `CSRF_TRUSTED_ORIGINS` includes the origin of `PUBLIC_APP_URL`.
- `SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")` in production only, safe because untrusted forwarded headers are stripped first.
- `ALLOWED_HOSTS` contains the public host and the internal backend service name.
- `apps.core.trusted_proxy.TrustedProxyMiddleware` is first in `MIDDLEWARE`: it trusts forwarded headers only from peers in `TRUSTED_PROXY_CIDRS` (default empty = trust none), resolves `request.client_ip`, and deletes unused forwarded headers. `ALLOW_DIRECT_EXPOSURE=true` forces trust-nothing mode; `core.E013` rejects non-loopback `APP_BIND` without it.
- DRF default and scoped throttles (`apps/core/throttling.py`) and account IP throttles use `request.client_ip`; `NUM_PROXIES`/`TRUSTED_PROXY_COUNT` are gone. See [`NETWORKING.md`](NETWORKING.md).

## 3.3 Backend layering rules

Django apps live in `backend/apps/`. They are strictly layered. A higher layer may import a lower layer; **never the reverse**, and apps on the same layer do not import each other. This is enforced in CI by an `import-linter` `layers` contract.

| Layer | Apps | Contains |
|---|---|---|
| 11 | `dashboard` | Read-only aggregation for the project dashboard |
| 10 | `exports` | Schedule revisions and exports (Phase 11, ADR 0024; Phase 1A ADR 0042: immutable `ScheduleRevision` snapshots; worker renders CSV from the snapshot only into system-generated `schedule_export` assets; legacy PDF assets remain read-only attachments; live CSV reports reuse budgets/products selectors) |
| 9 | `budgets` | Budget allocations and server-side budget summary (Phase 10, ADR 0023: `BudgetAllocation` with partial uniques per scope; `selectors.budget_summary` bulk-fetches requirements/decisions/orders/prices and computes in Python `Decimal` via `core/money.py` — never SQL money aggregation; dashboard lazy-imports it for the `budget.view` headline block) |
| 8 | `purchasing` | Purchase orders, lines, deliveries (Phase 9, ADR 0022: guards registered from `PurchasingConfig.ready()` — real `decision_in_use`, requirement/supplier archive guards, requirement manual-transition guard, media `purchase_order` target with fail-closed external hook) |
| 7 | `decisions`, `comments`, `visits` | Approvals, comments, supplier visits (visits implemented Phase 7, ADR 0020) |
| 6 | `products` | Product options, offers, prices, option status |
| 5 | `requirements`, `suppliers`, `imports` | Categories, rooms, requirements; suppliers and branches; URL import (Phase 14) |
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

## Implemented layers (Phases 2–14; current Phase 15 release candidate)

- Layer 2 `audit` and layer 3 `projects` are implemented and registered in `backend/.importlinter` (`projects (3) > audit (2) > accounts (1) > core (0)`). Later phases added layers 4–11 and strict sub-layers as recorded below; the current contract state is 2 kept, 0 broken (`phase14-layers`, `phase14-imports-independence`).
- Phase 7 adds layer 7 `visits` at its nominal layer (SupplierVisit/VisitAction, no workflow; ADR 0020). Single contract now `dashboard (11) > visits (7) > products (6) > requirements (5) > suppliers (5 sub-layer) > media (4) > projects (3) > audit (2) > accounts (1) > core (0)`, 1 contract kept. `visits` registers the `supplier_visit` media target from `AppConfig.ready()` (internal + non-archived only; external fail-closed). Frontend: `features/visits/` behind thin routes `/projects/[id]/visits` and `/projects/[id]/visits/[vid]`, plus log-a-visit shortcuts on supplier and option detail pages; UI gated on `internal.view`/`catalog.write`.
- Phase 6 adds layer 6 `products` at its nominal layer (ProductOption/OptionStatusEvent/Offer/OfferPrice, `workflow.py` option-status table, comparison selector; ADR 0019). Single contract now `dashboard (11) > products (6) > requirements (5) > suppliers (5 sub-layer) > media (4) > projects (3) > audit (2) > accounts (1) > core (0)`, 1 contract kept. `products` registers `product_option`/`offer` media targets from `AppConfig.ready()` (external-visible only for the preferred offer of an approved, non-draft, non-archived option whose requirement is external-visible). Frontend: `features/products/` behind thin routes `/projects/[id]/options/[optId]` and `/projects/[id]/requirements/[reqId]/compare`, plus the options section on requirement detail; UI gated on `my_membership.capabilities` (`catalog.write` writes, `prices.view` price history).
- **`option_counts` lazy-lookup mechanism (ADR B3):** the requirement representation carries per-status option counts, but `requirements` (layer 5) must never import `products` (layer 6). The requirements selectors therefore resolve the model lazily via the app registry — `apps.get_model("products", "ProductOption")` inside a guarded `try/except LookupError` — and annotate one grouped query over the requirement queryset (no N+1; external members get approved-only counts, drafts/archived excluded). The same guarded-lookup pattern is used by the project currency-lock probe (`apps.get_model("products", "OfferPrice")`). Rule: a lower layer may *probe* a higher layer's model through the registry when the higher app is installed, but must never import it; absence degrades to zero counts / unlocked currency, never an error.
- Phase 5 adds `suppliers` as a strict sub-layer between `requirements` and `media` (Supplier/SupplierBranch, archive-guard registry stub, `supplier` media target registered from `suppliers.ready()` with an internal-and-not-archived visibility hook; ADR 0018). Single contract now `dashboard (11) > requirements (5) > suppliers (5 sub-layer) > media (4) > projects (3) > audit (2) > accounts (1) > core (0)`. Frontend: `features/suppliers/` (generated types, TanStack Query, zod) behind thin routes `/projects/[id]/suppliers` and `/projects/[id]/suppliers/[sid]`; the project-shell Suppliers link and all supplier UI are gated on `internal.view` (writes on `catalog.write`), and supplier detail reuses the media `PhotoGallery`/`AssetUploader` with `target_type=supplier`.
- Frontend feature import cycle (accepted, ADR 0018 addendum): `features/media` (`files-library.tsx`) imports `useSuppliers` from `features/suppliers`, while `features/suppliers` imports `AssetUploader`/`PhotoGallery`/`useAssetsForTarget` from `features/media` — a media↔suppliers cycle mirroring the pre-existing media↔requirements cycle. Accepted deliberately: both directions go through the features' public `index.ts` surfaces, no module-initialisation order dependency has been observed (unit + e2e green), and a restructure (e.g. moving the files-library supplier picker into the suppliers feature) is higher-risk than the cycle. Revisit only if a cycle-related failure appears.
- Phase 4 adds layer 4 `media` (MediaAsset/AssetLink, `targets.py` registry resolved lazily via `apps.get_model` with owning-app visibility hooks registered from `AppConfig.ready()` — `requirements` registers `room`/`requirement` in Phase 4; `PrivateFileSystemStorage` via the Django storage API only; image-only magic-byte detection, quarantine, explicit `SCAN_BACKEND` (`none`/optional external `clamav`/dev-test `eicar_stub` fail-closed), sandboxed decode/re-encode/thumbnails stripping EXIF/GPS, authorised content serving with safe headers/CORP, purge/stale periodic tasks). Single contract now `dashboard (11) > requirements (5) > media (4) > projects (3) > audit (2) > accounts (1) > core (0)`.
- Phase 3 adds layer 5 `requirements` (Category/Room/Requirement/RequirementStatusEvent, `workflow.py` transition table + archive-guard registry, Appendix B seeding hook + backfill migration) and layer 11 `dashboard` (read-only, no models; imports requirements/projects/audit selectors only). Single contract now `dashboard (11) > requirements (5) > projects (3) > audit (2) > accounts (1) > core (0)`.
- Request flow for project-owned resources: URL `/api/v1/projects/{pid}/…` → `ProjectScopedViewSet` (`projects/scoping.py`) resolves the project and the caller's active `Membership` from the DB on every request → the viewset's declared `capability_map` (action → capability in `projects/capabilities.py`; a missing entry is a system-check error via `projects/checks.py`) gates the action → querysets come from `selectors.visible_to(member)` → views call services only; services perform writes in `transaction.atomic()` and call `audit.record()` in the same transaction.
- Error policy (§5.3): anonymous → 401; no active membership / wrong project / hidden-from-role → 404; visible but lacking the capability → 403. Malformed UUIDs return the 404 `not_found` envelope, never 500.
- External visibility (§5.2) is status/role-based via `projects/visibility.py` (`INTERNAL_ONLY_FIELDS`, `PRICE_FIELDS`) and the redacting serializer mixin; the guard test introspects every serializer.
- Hooks: `projects/hooks.py` is the registry for cross-app side effects that must not create upward imports (higher layers register; `projects` never imports them).

- Phase 8 adds layer 7 sub-layers `decisions > comments > visits` (ADR 0021 B1): `Decision` (5-state workflow in `decisions/workflow.py`, partial uniques, lock order requirement → decision → option) and `Comment` (exactly-one-target CHECK). Single contract now `dashboard (11) > decisions (7) > comments (7 sub-layer) > visits (7) > products (6) > requirements (5) > suppliers (5 sub-layer) > media (4) > projects (3) > audit (2) > accounts (1) > core (0)`, 1 contract kept. System-only status transitions live in the owning apps (`set_option_status_system`, `set_requirement_status_system`, ADR 0021 B2); cross-app hooks/guards are registries in the owning app's `workflow.py` (option reject/archive hooks, requirement archive/update guards, `decision_in_use` seam defaulting False until Phase 9), registered from `DecisionsConfig.ready()`. The unified requirement timeline (`GET …/requirements/{id}/history/`) is owned by `decisions` (decisions URLs precede requirements in `config/urls.py`). Frontend: `features/decisions/` + `features/comments/` (Decision section + comment threads on requirement detail, option comment thread on option detail; external members fire no decisions query).
- Phase 12 adds no app or layer (ADR 0025): external access is an extension of layer 3 `projects` (expiry-noting daily task in `projects/tasks.py`, `Membership.expired_noted_at` dedupe marker, last-owner invariant in `services.py` with project-row locking for concurrent owner changes), the unified S05 sweep in `backend/tests/security/test_s05_full_sweep.py`, and builder-portal navigation/labelling in `features/projects/`. `MembershipSerializer` redacts member identity for external actors and fails closed without a matching member context; `issued_by_name` on shared revisions is shareable document attribution.
- Phase 13 adds no app, layer or migration (ADR 0026): layer 6 `products` gains `complete_option()` (atomic row lock; requirement-only payload; clears `is_draft`; keeps `candidate`) plus the `complete` POST action and `Post /options/{id}/complete/` URL, and `CompleteOptionSerializer`; layer 4 `media` gains `MediaAssetFilterSet` with a declared `unassigned` method filter that composes the existing `visible_to` queryset (including external visibility, `schedule_export` and deleted exclusions) without importing any higher layer. Frontend adds the thin `/projects/[id]/capture` route composing `CaptureFlow` and `BarcodeField` in `features/products/components/` (native `BarcodeDetector` progressive fallback to lazily-imported `barcode-detector`, camera on tap only, upload retry reusing `uploadAssetXhr`, draft list with Resume), Capture nav gated on `catalog.write`, `Permissions-Policy: camera=(self)` in `src/proxy.ts`, and the "Unassigned only" toggle in the Files library.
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
