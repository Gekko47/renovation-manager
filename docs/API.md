# API conventions

> Current status: v1.0.0-rc2 release-candidate work / Consolidation Phases 0–8 (ADRs 0041–0051, 2026-12-18). These conventions follow plan §6; the endpoint sections below document behaviour pinned by each phase, and the generated [`backend/openapi.yaml`](../backend/openapi.yaml) (mirrored in `frontend/src/lib/api/schema.d.ts`) is the API contract. Regenerate with `make schema` and check drift with `make schema-check`.

- Base path `/api/v1/`. JSON only (plus multipart for uploads). UUID ids. Decimals are strings. Timestamps ISO 8601 UTC. Dates `YYYY-MM-DD`.
- **Resource shape:** `/projects/{pid}/<resource>/` (list, create), `/projects/{pid}/<resource>/{id}/` (retrieve, partial update with `PATCH`). **No `PUT`.** State changes are `POST …/{id}/<verb>/` actions (`transition`, `archive`, `restore`, `approve`, `place`, `receive`, …). `DELETE` exists only for assets and asset links.
- **Pagination:** `limit` (default 50, max 200) and `offset`; response `{count, next, previous, results}`.
- **Filtering and sorting:** `django-filter` query parameters, `search` (case-insensitive `icontains` across declared text fields), and `ordering`.
- **Errors:** every error uses one envelope, produced by a custom DRF exception handler in `core`:
  ```json
  {"error": {"code": "validation_error", "message": "Human readable summary",
             "details": {"field": ["message"]}, "request_id": "…"}}
  ```
  Codes in use: `unauthenticated`, `permission_denied`, `not_found`, `method_not_allowed`, `validation_error`, `invalid_transition`, `conflict`, `decision_in_use`, `over_received`, `throttled`, `payload_too_large`, `unsupported_media_type`, `idempotency_conflict`, `server_error`. Status codes: 400, 401, 403, 404, 405, 409, 413, 415, 429, 500. Non-GET/HEAD requests to SPA routes return the standard `405` `method_not_allowed` envelope with `Allow: GET, HEAD`. Never include stack traces or internal details.
- **Idempotency:** `Idempotency-Key` header is **required** on `POST` to create a purchase order, place an order, and issue a schedule revision. Same key and same body → the stored response is replayed. Same key and different body → 409 `idempotency_conflict`. Missing key → 400. The header is **optional** on `POST` to create a product option, asset, offer or price and to complete an option: with a key the same replay rules apply, without one the write is ordinary. Files are compared by content. Keys are kept for 8 days (ADR 0066).
- **Throttle scopes** (DRF scoped throttles, values configurable): anonymous 60/min per IP; authenticated 600/min per user; uploads 300/hour per user; adding photos to sort 300/hour per user; exports 30/hour per user; URL import 20/hour per user; reading text from photos 60/hour per user.
- **Request body cap (Phase 6, S20/S38):** Content-Length above `MAX_REQUEST_BODY_BYTES` (`UPLOAD_MAX_BYTES` + 1 MiB; default 27,262,976) returns `413` with code `payload_too_large` before parsing. Bodies without a Content-Length header (for example chunked transfer) cannot be rejected by that pre-parse check; Django's matching `DATA_UPLOAD_MAX_MEMORY_SIZE` read cap (`RequestDataTooBig` mapped to the same `413` envelope) and the operator reverse-proxy body limit bound them. The lack of pre-parse rejection for chunked bodies is a documented residual risk; configure the proxy limit `>= UPLOAD_MAX_BYTES`.
- **Response headers** from Django: `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`, `Cache-Control: no-store` on JSON API responses. HTML SPA responses also carry the fresh per-response CSP nonce and `Permissions-Policy: camera=(self)`.
- **OpenAPI:** `drf-spectacular`; the schema endpoint is enabled only in development and test. `make schema` writes `backend/openapi.yaml` and regenerates `frontend/src/lib/api/schema.d.ts`; CI fails if either differs from the committed copy.
- **Concurrency:** ordinary edits are last-write-wins. Operations with invariants (approval, order placement, revision issue, receiving deliveries) are transactional with row locks.

---


## Phase 7: supplier visits (ADR 0020)

All under `/api/v1/projects/{pid}/visits/`; reads `internal.view`, writes `catalog.write` (external members 403 capability-first). No PUT, no DELETE. Pagination default (limit/offset 50/200).

- `GET/POST /visits/` — list (filters: `supplier`, `requirement`, `option`, `visited_from`, `visited_to`, `archived`; default excludes archived) / create (`supplier`, optional `branch`, `visited_on`, `internal_notes`, `requirements[]`, `options[]`; `visited_by` from actor).
- `GET/PATCH /visits/{id}/` — retrieve (archived reachable internally) / partial update (archived -> 404 over HTTP via the list-path queryset; service raises 409).
- `POST /visits/{id}/archive/` and `POST /visits/{id}/restore/` — double-archive / restore-of-active are 409.
- `GET /projects/{pid}/supplier-overviews/` — stores with `visit_count`, `last_visited_on` and `product_count`; `internal.view`, no writes.
- `GET /projects/{pid}/suppliers/{supplier_id}/products/` — products seen or priced at a store, with their item and room; `internal.view`, no writes. Prices need `prices.view`.
- `GET/POST /visits/{visit_id}/actions/` — list / create (`description`, `due_on` required; 409 when the visit is archived).
- `GET/PATCH /visits/{visit_id}/actions/{id}/` — retrieve / partial update (409 when completed or visit archived).
- `POST /visits/{visit_id}/actions/{id}/complete/` — sets `completed_at`/`completed_by` under a row lock; double-complete 409; no reopen.

Error policy: anonymous 401; no active membership / wrong project / foreign visit 404; visible but lacking capability 403. Cross-project or archived supplier/branch/requirement/option links and branch↔supplier mismatches are 400.

## Phase 13: mobile capture and barcode (ADR 0026)

No new model, app or layer; capture reuses existing endpoints. New/changed read contract:

- `POST /projects/{pid}/options/{id}/complete/` — body `{requirement}` only (required, `ProjectScopedPrimaryKeyRelatedField`), capability `catalog.write`. Success 200 returns the option with `requirement` set, `is_draft=false` and `status` unchanged (`candidate`; manual transitions then work). Archived draft or non-draft target (including double complete) → 409; missing, cross-project or archived requirement, or blank stored name → 400. External builder/viewer gets capability-first 403; non-member/revoked/expired 404; anonymous 401. Audit `option.completed` carries ids only.
- `PATCH /projects/{pid}/options/{id}/` still cannot complete a draft or mark a non-draft as draft (400; wording points at the complete endpoint).
- `GET /projects/{pid}/options/?is_draft=true` is the canonical draft list filter (no `drafts` alias). External draft list is empty (200) and draft detail is 404.
- `GET /projects/{pid}/assets/?unassigned=true` — declared boolean method filter on `MediaAssetFilterSet`; keeps assets with zero `AssetLink` rows among the caller's visible assets, composing external visibility, `schedule_export` exclusion and deleted exclusion. `unassigned=false` is a no-op. OpenAPI documents the parameter.
- Capture sequence (frontend or API): (1) `POST options/` with `is_draft=true` (`label`→`name`, optional `barcode`/`description`), (2) upload photo via `POST assets/` with existing `link_type=product_option`/`link_id` (unassigned when omitted), (3) optional supplier/price via existing nested offer/price endpoints (project currency/price-basis defaults, `captured_on` today, decimal strings), (4) optional `POST options/{id}/complete/`. Send an `Idempotency-Key` per step to retry safely after a lost answer (optional, ADR 0066).

## Consolidation Phase 1: image-only media, sandbox and scan mode (ADR 0042)

All under `/api/v1/projects/{pid}/`; uploads require `media.upload` and project membership.

- `POST assets/` accepts image-only multipart uploads (JPEG, PNG, WebP) verified by magic bytes; PDF/SVG/HEIC/HTML/archives return 415 `unsupported_media_type`. A declared MIME type that mismatches detection returns 400; missing/empty/`application/octet-stream` declared types rely on magic-byte detection; `image/jpg`/`image/x-png` normalise. Animated/multi-frame images, JPEG trailing data after EOI, malformed/truncated files and pixel-bomb images return 400.
- `MediaAsset` responses add read-only `scan_backend` (`none | clamav | eicar_stub`, blank for legacy assets). `status` remains `pending_scan → ready` after mandatory validation/sandbox decode (and optional scan); rejected reasons remain `malware | scan_unavailable | invalid_image | stale_pending`.
- `GET assets/{id}/content/?variant=original|display|thumb&download=1` serves the stored content type with `X-Content-Type-Options: nosniff`, `Content-Security-Policy: sandbox; default-src 'none'`, `Cross-Origin-Resource-Policy: same-origin`, server-generated `Content-Disposition` (inline images unless `download=1`, attachment for CSV/legacy PDF), `Cache-Control: private, no-cache`, ETag and safe 304 headers. `text/html` and `image/svg+xml` are never served (404).
- `GET schedule-revisions/{id}/pdf/` is a narrow read-only legacy attachment route (Phase 1A); new revisions generate CSV only. `manage.py report_legacy_pdfs` lists legacy PDF references without deleting rows/bytes.

## Phase 6: products, offers and prices (ADR 0019)

All under `/api/v1/projects/{pid}/`. Reads (`project.view`) are filtered by `visible_to`; writes require `catalog.write`; price-history list requires `prices.view`; price create requires `catalog.write`. No `PUT`/`DELETE`. Decimals are strings; `preferred_offer` is nullable (`string | null`).

- `GET|POST options/` — filters `requirement`, `status`, `is_draft`, `archived`, `include_rejected` (boolean, default false; internal members only — rejected options are excluded by default), `search` (name/manufacturer/model_number/sku/barcode, never `internal_notes`), ordering `-created_at`/`name`. Create requires `requirement` unless `is_draft=true`.
- `GET|PATCH options/{id}/` — PATCH cannot complete a draft (`is_draft=false` or setting a new requirement on a draft → 400) nor set `is_draft=true` on a non-draft, until Phase 13.
- `POST options/{id}/status/` — body `{to, reason?}`; manual transitions only (`candidate↔shortlisted`, `candidate|shortlisted→rejected`, `rejected→candidate`); anything else (incl. any `approved` transition) → 409 `invalid_transition`. The reason is stored only on the status event.
- `POST options/{id}/preferred-offer/` — body `{offer}`; offer must belong to the same option/project and be non-archived.
- `POST options/{id}/archive/`, `POST options/{id}/restore/` — double-archive / restore-of-active → 409.
- `GET|POST options/{option_id}/offers/` — filters `supplier`, `branch`, `availability`, `archived`. The first offer becomes preferred automatically. A hidden option (external + non-approved) → 404, indistinguishable from a nonexistent UUID.
- `GET|PATCH options/{option_id}/offers/{id}/`, `POST …/offers/{id}/archive/` (archiving the preferred offer → 409), `POST …/offers/{id}/restore/`.
- `GET|POST options/{option_id}/offers/{offer_id}/prices/` — append-only (no PATCH/DELETE); list ordering `-captured_on, -created_at`; `amount` Decimal(12,4) ≥0, `tax_rate` Decimal(5,2) nullable 0–100 (null = project default), `currency` 3-letter, `valid_until ≥ captured_on`. A hidden offer → 404.
- `GET requirements/{id}/comparison/?include_rejected=false` — side-by-side comparison. Response: `{requirement_id, requirement_name, quantity, unit, project_currency, price_basis, foreign_currency_prices, options[]}` where each option is `{id, name, manufacturer, model_number, sku, barcode, status, product_url, specifications, width, height, depth, dimension_unit, preferred_offer_id, supplier{id,name,website,phone,email}|null, branch{id,name,address}|null, price{amount,currency,tax_basis,tax_rate,captured_on,valid_until,source}|null, converted_unit_price|null, line_total|null, unpriced}`. Ordering: approved, shortlisted, candidate, then created; rejected excluded unless `include_rejected=true` (internal only); drafts always excluded. `unpriced=true` when there is no preferred offer, no current price, or the current price is in a foreign currency (raw price still shown, converted/line totals null, counted in `foreign_currency_prices`). Without `prices.view` (external): approved options only, `price`/`converted_unit_price`/`line_total` are null, `unpriced` is neutral `false` for every option and `foreign_currency_prices` is 0.

Frontend consumes these via generated types only (`features/products/api.ts`); the browser talks only to the single app origin (Django serves the static SPA and `/api/v1/…`).

## Phase 5: suppliers and branches (ADR 0018)

All under `/api/v1/projects/{pid}/`. Reads require `internal.view`; writes require `catalog.write`; external members get 403 on every supplier/branch route. No `PUT`/`DELETE`.

- `GET|POST suppliers/` — list filters `supplier_type` (`retailer|manufacturer|trade_supplier|showroom|other`) + `archived`, `search` by name only, ordering `name`; create validates `name` ≤200, `website` blank-or-http(s) ≤500, `email` blank-or-valid, `phone` ≤40.
- `GET|PATCH suppliers/{id}/`, `POST suppliers/{id}/archive/`, `POST suppliers/{id}/restore/`.
- `GET|POST suppliers/{supplier_id}/branches/` — branch `supplier` comes from the URL (read-only in the body); list filters `archived`, searches by name, ordering `name`.
- `GET|PATCH suppliers/{supplier_id}/branches/{id}/`, `POST …/branches/{id}/archive/`, `POST …/branches/{id}/restore/`.

Frontend consumes these via generated types only (`features/suppliers/api.ts`); the browser talks only to the single app origin (Django serves the static SPA and `/api/v1/…`).

## Phase 1: accounts and authentication (ADR 0007)

All under `/api/v1/`. Public: `GET auth/csrf/` (204, sets the CSRF cookie),
`POST auth/login/`, `POST auth/mfa/verify/`,
`POST auth/password/reset/request/` (always 204),
`POST auth/password/reset/confirm/`. Authenticated: `POST auth/logout/`,
`GET auth/me/`, `POST auth/password/change/`,
`POST auth/sessions/revoke-all/`, `POST auth/mfa/totp/setup/`,
`POST auth/mfa/totp/confirm/`, `POST auth/mfa/totp/disable/`,
`POST auth/mfa/totp/recovery-codes/regenerate/`. Login returns either the me
payload (see `Me` in `backend/openapi.yaml`)
or `{"mfa_required": true}`. Errors use the envelope above; throttled
responses are 429 `throttled` with `Retry-After`.

## Phase 9: purchasing and deliveries (ADR 0022)

All routes are project-scoped; reads require `orders.view`, writes `orders.write`. No PUT. `Idempotency-Key` is required on order create and place (missing/oversized → 400, changed body → 409 `idempotency_conflict`, replay returns the stored 2xx response verbatim).

| Method | Path | Notes |
|---|---|---|
| GET/POST | `/projects/{pid}/purchase-orders/` | List/create (create from approved decisions; lines carry decision/offer/quantity and optional price overrides) |
| GET/PATCH | `/projects/{pid}/purchase-orders/{id}/` | Detail (lines, deliveries, `subtotal`/`computed_total`/`effective_total`/`foreign_currency_prices`); PATCH `delivery_charge`/`expected_on`/`internal_notes`, and `actual_total` only once placed |
| POST | `/projects/{pid}/purchase-orders/{id}/lines/` | Add line (draft only) |
| PATCH/DELETE | `/projects/{pid}/purchase-orders/{id}/lines/{line_id}/` | Update/remove line (draft only; the sole DELETE in purchasing) |
| POST | `/projects/{pid}/purchase-orders/{id}/place/` | Draft → ordered (≥1 line; requirements move to `ordered`) |
| POST | `/projects/{pid}/purchase-orders/{id}/cancel/` | Draft/ordered → cancelled (no received deliveries; requirements return per ADR 0022 A2) |
| GET | `/projects/{pid}/purchase-orders/approved-items/` | Approved decisions with remaining quantity + price defaults (`orders.view`) |
| GET/POST | `/projects/{pid}/deliveries/` | List/schedule deliveries on placed orders |
| POST | `/projects/{pid}/deliveries/{id}/receive/` | One-shot receipt; over-receipt → 409 `over_received`; order + requirement status recomputed |
| POST | `/projects/{pid}/deliveries/{id}/cancel/` | Cancel a scheduled delivery (received deliveries cannot be cancelled) |

Dashboard `GET /projects/{pid}/dashboard/` gains `upcoming_deliveries` (scheduled, `expected_on` ≥ today) only for members with `orders.view`. External members with `orders.view` but without `prices.view` see orders with all price fields stripped.

Read-only names for display: orders carry `supplier_name`, deliveries `order_reference`, and approved items `unit`, `supplier` and `supplier_name`. `supplier_name` is left out for external members. A line that was missing from a received delivery counts as 0, so it can be scheduled again.

## Phase 10: budgets (ADR 0023)

All routes are project-scoped; reads require `budget.view`, writes `budget.manage`. No PUT, no DELETE, no `Idempotency-Key` (allocations are ordinary last-write-wins edits). Money is decimal strings; all totals are computed server-side.

| Method | Path | Notes |
|---|---|---|
| GET | `/projects/{pid}/budget/` | Summary: `currency`, `price_basis`, `unpriced_requirements`, `foreign_currency_prices`, project row + `categories[]`/`rooms[]` breakdowns (incl. "No room" with `room_id: null`) |
| GET/POST | `/projects/{pid}/budget/allocations/` | List/create allocations (`scope` project/category/room; contingency project-only) |
| PATCH | `/projects/{pid}/budget/allocations/{id}/` | Update `amount`/`contingency_amount`/`notes` only; sending a differing `scope`/`category`/`room` → 400 (same value is a no-op) |

Dashboard `GET /projects/{pid}/dashboard/` carries no budget block (review fix MAJOR-3 option b: no double compute); the frontend dashboard budget block fetches `GET /projects/{pid}/budget/` directly, gated by `budget.view`. External members with `budget.view` see the summary regardless of `prices.view`; allocation `notes` are stripped for external members.

## Phase 11: schedule revisions and exports (ADR 0024)

All routes are project-scoped. Reads/downloads require `schedules.view`, issuing requires `schedules.issue` (with a required `Idempotency-Key` header), reports require `reports.export`. No PUT/PATCH/DELETE on revisions. Issue, downloads and reports are throttled (`exports` scope, 30/hour/user). Downloads and reports are audited as `export.generated`; issuing is audited as `revision.issued` (ids/enums/counts only).

| Method | Path | Notes |
|---|---|---|
| GET/POST | `/projects/{pid}/schedule-revisions/` | List (newest first) / issue (`title`, optional `notes`, `scope_filter` with `room_ids`/`category_ids`, `include_prices`, `shared_with_external`); unknown/cross-project/archived filter ids -> 400 |
| GET | `/projects/{pid}/schedule-revisions/{id}/` | Revision metadata (snapshot never serialised; `notes` stripped for external members) |
| GET | `/projects/{pid}/schedule-revisions/{id}/pdf/` | Read-only legacy PDF attachment download (Phase 1A ADR 0042; only when a legacy `pdf_asset` exists, 404 when absent/missing bytes, 409 while not ready; no new PDFs are generated) |
| GET | `/projects/{pid}/schedule-revisions/{id}/csv/` | CSV download (UTF-8 BOM, formula-safe; the only generated revision file) |
| GET | `/projects/{pid}/reports/budget-summary.csv` | Live budget summary flattened (internal only) |
| GET | `/projects/{pid}/reports/requirements.csv` | Live requirements inventory (internal only) |
| GET | `/projects/{pid}/reports/comparison.csv?requirement={id}` | Live option comparison for one requirement (internal only) |

External members see only `shared_with_external` revisions, and priced revisions only with `prices.view` (hidden -> 404). Download filenames are ASCII slugs (<project-slug-schedule-revN.csv< or legacy `.pdf`); downloads carry server-generated `Content-Disposition` (attachment), `X-Content-Type-Options: nosniff`, CSP sandbox, `Cross-Origin-Resource-Policy: same-origin` and `Cache-Control: private, no-cache`, with safe 304 responses. Revision serializers expose `csv_asset` only; legacy `pdf_asset` is not serialized.

## Phase 8: decisions and comments (ADR 0021)

All under `/api/v1/projects/{pid}/`. No PUT, no DELETE. Decimals are strings.

- `GET/POST /requirements/{requirement_id}/decisions/` — list (`internal.view`) / propose (`decisions.propose`; body `option`, optional `quantity` decimal string >0 defaulting to the requirement quantity, optional `note`; 409 for archived/blocked-status requirements and duplicate active decisions).
- `POST /decisions/{id}/approve/` (`decisions.approve`), `POST /decisions/{id}/decline/` (`decisions.propose`, optional `reason` ≤500), `POST /decisions/{id}/revoke/` (`decisions.approve`, optional `reason` ≤500). Invalid state transitions → 409 `invalid_transition`; `decision_in_use` → 409 (Phase 9 seam, default off).
- `GET/POST /comments/` — list (`project.view`; filters `?requirement=` or `?option=`, both → 400; external members see shared comments on visible targets only, hidden target → 404) / create (`comments.write_shared` capability gate, then per-visibility check: `internal` requires `internal.view`, `shared` requires `comments.write_shared`; exactly one of `requirement`/`option`, both/neither → 400; `body` ≤4000). No PATCH/DELETE.
- `GET /requirements/{id}/history/` — unified timeline (`internal.view` only; external → 403): merged `created_at`-ordered items with `kind` discriminator (`requirement_status`, `option_status`, `decision`, `comment`), including option-comments of the requirement's options.

## Phase 12: external access (ADR 0025)

No new endpoints and no response-shape changes. Behaviour pinned in Phase 12:
`GET /projects/{pid}/members/` and member detail redact
`user`/`user_email`/`display_name` for external members (builder/viewer); the
serializer fails closed without a matching member context. `issued_by_name` on
shared schedule revisions remains visible to external members as shareable
document attribution (ADR 0025 addendum). Expired memberships are denied on the
next request (404, indistinguishable from no membership per §5.3) and noted
once by the daily `note_expired_memberships` task (`membership.expired_noted`
audit, system actor); setting a finite `expires_at` on, demoting, or revoking
an owner requires another non-expiring owner (409 otherwise).

## Phase 14: product URL import (optional, off by default; ADR 0027)

Controlled by `FEATURE_URL_IMPORT` (default `false`). Both routes live under
`/api/v1/projects/{pid}/imports/` and require `catalog.write` (owner/editor);
no new capability. Policy when the flag is off: anonymous 401; non-member /
revoked / expired 404; builder/viewer 403 (capability check first); owner/editor
404 (feature check after capability, fail-closed, nothing created). The feature
check runs before the archived-project 409 and before throttle evaluation, so
while disabled repeated POSTs always return 404 (never 429) and an archived
project returns 404 (when enabled an archived project POST remains 409).
`imports` throttle scope (20/hour per user) applies to `POST` only; `GET`
detail is not throttled; no list endpoint, no PUT/PATCH/DELETE.

Operator enablement (see [`HANDOVER.md`](HANDOVER.md) §8 and [`OPERATIONS.md`](OPERATIONS.md) §11): set `FEATURE_URL_IMPORT=true`
(optionally `URL_IMPORT_MAX_BYTES` default `2097152` and
`URL_IMPORT_TIMEOUT_SECONDS` default `10`) in `.env`, review egress isolation,
then start the profile-gated worker:
`docker compose --profile imports up -d importer`. Dev:
`docker compose -f compose.yaml -f compose.dev.yaml --profile imports up importer`
(source-mount override, no media volume). Keep the flag `false` by default.

| Method | Path | Notes |
|---|---|---|
| POST | `/projects/{pid}/imports/` | Body `{"url": "<http(s)>"}`. 202 with the pending job. URL validated/normalised synchronously; hostile URL 400 `validation_error`. Job + `import.requested` audit (ids only; never the URL/query) created in one transaction; `process_import_job` enqueued on queue `imports` after commit. |
| GET | `/projects/{pid}/imports/{id}/` | 200 job detail (same project; unknown/cross-project 404). `result` is redacted for external members or missing member context. |

Job shape: `{id, project, requested_by, url, status, result, error_code,
completed_at, created_at, updated_at}`. `status`: `pending | running |
succeeded | failed`. On success `result` is
`{schema_version: 1, title, og: {title, description, image_url},
product: {name, brand, sku, gtin, price, price_currency}}` — every value is a
string (empty string when absent), tag-stripped and length-capped to the
ProductOption limits (name/manufacturer/sku 200, gtin/barcode 64, description
500; price/price_currency 64 display-only). `price` and
`price_currency` are untrusted suggestion strings, never numeric money and
never auto-applied; per-field "use this" goes through the existing product
PATCH. `error_code` is one of: `invalid_url`, `blocked_address`, `dns_failure`,
`connect_failure`, `tls_failure`, `timeout`, `too_large`,
`unsupported_content_type`, `unsupported_encoding`, `http_status`,
`too_many_redirects`, `redirect_downgrade`, `invalid_response`,
`feature_disabled`, `forbidden`.

The worker (`importer`, Compose profile `imports`, egress + private networks, no
`/data` or media mount, Procrastinate queue `imports`) consumes only queue `imports`;
`process_import_job` retries up to 2 times for transient network failures
(`dns_failure`/`connect_failure`/`timeout`) and treats validation/SSRF errors as
terminal. Fetch limits are `URL_IMPORT_TIMEOUT_SECONDS` (10 s total monotonic
deadline) and `URL_IMPORT_MAX_BYTES` (2 MiB), with worker-only PostgreSQL
`statement_timeout`. If the flag is disabled before or during processing, or
membership/capability/project state changes, the job fails with
`feature_disabled`/`forbidden` and stores no result.

UI contract note: `features` in `/api/v1/auth/me/` does not include `FEATURE_URL_IMPORT`. The frontend gates
the "Import from URL" panel on `catalog.write` (owner/editor only; hidden for
builder/viewer, no import requests fired) and maps a 404 from `POST /imports/`
(or a poll `GET`) to "URL import is not enabled for this server." Successful
results are rendered as untrusted text suggestions; each per-field "Use this"
only pre-fills that one field in the local option form, the suggested price is
display-only text with no action, and nothing is saved until the user submits
the existing option create/PATCH.

## Consolidation Phase 3 API additions

- `MeSerializer` (login, MFA verify and `GET /api/v1/auth/me/`) now includes the
  read-only boolean `must_change_password`.
- While `must_change_password` is true, every API route returns 403 with error
  code `password_change_required` except `GET /api/v1/auth/me/`,
  `POST /api/v1/auth/password/change/`, `POST /api/v1/auth/logout/`,
  `POST /api/v1/auth/sessions/revoke-all/` and the public auth/health/invitation
  endpoints. The response body contains only the standard error envelope.
- A successful `POST /api/v1/auth/password/change/` clears the flag, increments
  the session epoch (other sessions become 401), records `password_changed` and
  consumes the generated bootstrap credentials file. No new project endpoints
  were added.
- Canonical health paths remain `GET /api/v1/health/live` and
  `GET /api/v1/health/ready` (Django serves them on the single origin). Phase 6
  GO (ADR 0048/0049) adds `GET /healthz` as a liveness JSON alias identical to
  `/api/v1/health/live` and deliberately does not add `/health/ready`. Phase 5
  GO (ADR 0046): readiness checks DB, pending migrations and the production media
  marker (no Redis); `/api/v1/health/live` remains process liveness. Phase 7 GO
  (ADR 0050): the combined `app` healthcheck checks readiness **and** the durable
  `worker_heartbeat --queue default --max-age 900`, and `importer` checks queue
  `imports`; no project/API resource shape changed in Phase 6/7.
- Media `RejectReason` adds `processing_failed` (`media/0003`), returned when
  `process_asset` exhausts its 3 scanner-unavailable retries; OpenAPI and
  frontend types/`rejectText` include it. Existing `scan_unavailable` remains for
  legacy rows.
- Consolidation Phase 8 (ADR 0051) adds/changes no API routes, fields, error
  codes or response shapes. Canonical health paths remain `GET /api/v1/health/live`,
  `GET /api/v1/health/ready` and the `GET /healthz` liveness alias (no
  `/health/ready`); egress isolation is operator/network-level (`docs/NETWORKING.md`).

## Accounts and data safety (ADR 0067)

- **Edit conflicts:** reading or changing one item (`requirements/{id}/`) or alternative
  (`options/{id}/`) returns an `ETag`, the record's `updated_at` in quotes. Send it back as
  `If-Match` on `PATCH`; 412 `edit_conflict` means it changed since. Without the header, or with
  `*`, the last write wins.
- **Export:** `GET|POST projects/{project_id}/exports/` and `GET …/exports/{id}/download/` need
  `project.manage` and also work on archived projects. `POST` answers 202 with status `generating`
  and 409 while another one is being made. Then `ready`, `failed` (with `error_code`) or `expired`.
- **403 `mfa_setup_required`:** on a project whose owner requires two-factor authentication
  (`require_mfa` on the member), or everywhere when `me.mfa_setup_required` is true.
- `me.low_storage` is `{"free_bytes": n}` when space runs low, for people who can create projects;
  otherwise null.
- **Archived projects** answer 404 to builders and viewers.
- **429** on sign-in also covers the per-address lock; `Retry-After` says how long.

## Reading text from photos (optional, off by default; ADR 0068, ADR 0069)

- `me.features.ocr_import` says whether it is on. When it is off, both routes answer 404 to people
  who may otherwise use them.
- `POST projects/{project_id}/ocr-jobs/` with `{"asset": "<id>", "target": "product" | "store"}`
  needs `catalog.write`. The photo must belong to the project and be `ready`, otherwise 400. It
  answers 202 with the job.
- `GET projects/{project_id}/ocr-jobs/{id}/` returns `status` (`pending`, `running`, `succeeded`,
  `failed`), `error_code` and `suggestions`. Each has a `kind`, `values` by form field,
  `source_text` and `confidence` (0 to 100). `name` and `price` can occur up to three times, best first. All of it is untrusted plain text.
- `error_code`: `timeout`, `failed`, `photo_removed`, `forbidden` or
  `feature_disabled`.
- A result answers 404 once its photo is deleted, and after 7 days. Nothing else in the project is
  changed by reading.

### Sorting many photos (ADR 0070)

The same switch applies. All routes need `catalog.write` and are closed to builders and viewers.

- `POST projects/{project_id}/sort-photos/` with `{"asset": "<id>"}` adds an uploaded photo. Optional:
  `supplier`, `requirement` (what the user is looking for), `taken_at` and `Idempotency-Key`. A photo
  that was already added, or a 101st waiting photo, answers 409.
- `GET projects/{project_id}/sort-photos/` returns `waiting` (photos still to be read) and `groups`, one per
  product. A group has its `photos`, `values` by form field, other `names` and `prices` that were read, the
  `kind`, and `places` with the likeliest first. `question` is empty when everything fits, otherwise
  `several_products`, `same_product`, `place` or `name`. All text is untrusted plain text.
- `POST .../sort-photos/place/` with `{"placements": [...]}` saves up to 50 products, all or none. Each has
  `photos` (`photo` and `index` from the list) and either an existing `option`, or a `name` with an
  optional `requirement`. A price needs `amount` and `supplier`. It answers 409 when someone else
  already sorted one of the photos.
- `POST .../sort-photos/dismiss/` with `{"photos": ["<id>"]}` takes photos off the list. They stay under Files.
