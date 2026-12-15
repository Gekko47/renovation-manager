# 0026 — Phase 13 mobile capture, draft completion and unassigned media decisions

Status: accepted (2026-12-15). Expert plan review (APPROVE-WITH-FIXES) BLOCKER-1/2,
MAJOR-1/3/4; this ADR pins resolutions (simplest secure option, plan §0.4) before
coding. No new app or layer, no `.importlinter` change and no migration:
`ProductOption.is_draft` and `chk_option_requirement_or_draft` already exist from
Phase 6. `media` (layer 4) gains a filter that queries its own models only and
never imports `products` (layer 6). Scope is §15 Phase 13 / §10.3 only.

## Context

Phase 6 created drafts (`POST …/options/` with `is_draft=true`, nullable
requirement, CHECK constraint) and deliberately blocked completion through PATCH
(ADR 0019 B7 / review MAJOR 4). Phase 13 completes the loop: a dedicated
completion endpoint, an unassigned-media filter for the files library, and the
`/projects/{pid}/capture` mobile flow (§10.3) with barcode scanning and upload
retry. The plan is ambiguous on completion semantics, capture ordering,
redaction/capability ordering, unassigned definition and the scanner fallback;
decisions below are binding.

## Decisions

- **BLOCKER-1 Draft completion semantics.** New service
  `complete_option(actor, project, target, data, request_id="")` in
  `products/services.py`, wrapped in `transaction.atomic()` with a
  `select_for_update()` row lock on the option (`_lock_option`). The endpoint is
  `POST /api/v1/projects/{pid}/options/{id}/complete/` with a requirement-only
  body validated by a new `CompleteOptionSerializer` whose `requirement` field is
  `ProjectScopedPrimaryKeyRelatedField(queryset=Requirement.objects.all())`
  (required, not nullable; project-scoped and archived-filtered). The service
  re-verifies the target belongs to the project, re-runs `_verify_requirement()`
  (same project, non-archived) and validates the stored name is non-blank
  (`validate_name`); payload has no name/barcode/notes/status fields. On success
  it sets `requirement`, clears `is_draft` and **does not touch `status`** (stays
  `candidate`, so the normal manual transition table applies afterwards). An
  archived target or a non-draft target (including a double complete) is **409**
  (`Conflict` / `invalid_transition`-style conflict envelope via `Conflict`);
  missing, cross-project or archived requirement and a blank stored name are
  **400** (`ValidationError`). The existing PATCH guard in `update_option()` is
  kept unchanged in behaviour (still 400 for `is_draft=false`, setting a
  requirement on a draft, or marking a non-draft as draft) — only its wording now
  points at the complete endpoint. Name remains required at draft creation.
  Audit event constant `OPTION_COMPLETED = "option.completed"` sits beside
  `OPTION_CREATED` in `backend/apps/audit/events.py`; metadata is `{}` (ids only
  via target_type/target_id, never barcode or notes). `_BOTH_STATES_ACTIONS` in
  `products/views.py` includes `complete` so an archived draft reaches the
  service and returns 409 rather than an archived-filtered 404.

- **BLOCKER-2 Fixed capture sequence.** The capture flow runs in this order:
  (1) create the draft (`label` → `name`, required; optional barcode and notes,
  where **notes map to `description`** — the shareable option notes field;
  `internal_notes` stays an internal edit-only field per §5.2); (2) upload the
  photo unassigned or linked to the new draft through the existing
  `upload_asset` `link_type`/`link_id` fields (`link_type=product_option`,
  `link_id=<draft id>`; a failure leaves the draft saved and retryable);
  (3) optionally record supplier and price through the existing nested
  endpoints (`POST …/options/{option_id}/offers/`, then
  `POST …/offers/{offer_id}/prices/`) only after the draft exists — supplier
  and price are both optional, decimal strings, defaults from the project
  (`currency`, `price_basis`), `captured_on` = today (UTC date), `source =
  manual`; (4) optional immediate completion when a requirement was chosen
  (`POST …/options/{id}/complete/`). The room picker only filters the
  requirement list client-side and is **never stored** on the option
  (`ProductOption` has no room field; the requirement owns the room).
  Supplier/price is in scope for Phase 13 and implemented with the existing
  endpoints/schemas — not deferred.

- **MAJOR-1 Canonical draft filter.** The existing `is_draft` filter on
  `ProductOptionFilterSet` is the canonical draft list filter (`?is_draft=true`).
  No `drafts=true` alias is added; frontend draft list uses `is_draft: true`.

- **MAJOR-2 Capabilities and visibility ordering.** Completion is a write and
  uses `catalog.write` (`capability_map["complete"] = "catalog.write"`). Option
  list/retrieve stay `project.view` with `visible_to` filtering: an external
  member's `?is_draft=true` list is empty (visibility excludes drafts) and an
  external retrieve/complete of a draft is hidden — retrieve is 404; complete is
  capability-first 403 for builder/viewer (capability is checked in
  `ProjectScopedViewSet.initial` before the queryset/object lookup). The
  permission matrix pins all roles including this ordering. Capture nav and route
  are gated on `catalog.write` (upload controls additionally on `media.upload`);
  builder/viewer never see Capture and the capture component fires no
  capture-specific queries for them. No new capability is introduced.

- **MAJOR-3 Unassigned media filter.** A new declared `MediaAssetFilterSet`
  replaces `filterset_fields` on `MediaAssetViewSet` (keeping `kind`, `status`,
  `visibility`) and declares a method filter `unassigned` (boolean, documented in
  OpenAPI). `unassigned=true` returns assets with **zero `AssetLink` rows within
  the caller's `visible_to` queryset**: the base queryset remains
  `selectors.visible_to(member, MediaAsset)` (so it composes with
  `_external_asset_visible`, the `schedule_export` exclusion and the deleted
  exclusion) and the filter excludes assets that appear in
  `selectors.visible_to(member, AssetLink).values("asset_id")`. `unassigned=false`
  is a no-op. Media stays layer 4 and imports no higher layer (it only queries
  its own `AssetLink`/`MediaAsset` selectors). Frontend `AssetListParams` gains
  `unassigned?: boolean` and the files library gets an "Unassigned only"
  checkbox toggle.

- **MAJOR-4 Barcode scanner.** Feature-detect the native `BarcodeDetector` first;
  only when it is absent load the `barcode-detector` npm package (v3.2.6, MIT,
  ~296 KB unpacked — lazy dynamic-import chunk, so the base bundle is not
  increased; added as a runtime dependency with commit reason) as a fallback.
  Scanner formats are restricted to EAN-8, EAN-13, UPC-A, UPC-E and Code-128
  (`ean_8`, `ean_13`, `upc_a`, `upc_e`, `code_128`) — sufficient for products and
  no QR/PDF payloads. The camera is requested only when the user taps Scan
  (`getUserMedia` on tap), all video tracks are stopped when scanning stops or
  the component unmounts, and manual barcode entry is always available and
  validated by the existing `isValidBarcode()` (GTIN check digit for
  8/12/13/14-digit codes). Permission denial or scanner unavailability shows a
  clear message and leaves manual entry usable. `frontend/src/proxy.ts` adds the
  `Permissions-Policy: camera=(self)` response header (with a unit test).

- **MAJOR-5 Upload retry and failure handling.** The capture form keeps the
  selected `File` and all form values on failure; an explicit "Retry" button
  re-runs the upload reusing `uploadAssetXhr` with the same file and the saved
  draft id; submits are disabled while a request is pending. An ambiguous failure
  (e.g. a network error where the draft creation outcome is unknown) does not
  auto-retry; the message directs the user to the draft list / Files library
  (unassigned) before trying again. No IndexedDB offline queue and no invented
  `Idempotency-Key` for options (idempotency remains limited to the plan's PO and
  revision endpoints).

- **MAJOR-6 Tests and MINORs.** Backend tests cover completion success/validation/
  archived/non-draft/double-complete, capability and visibility ordering,
  external draft list empty + retrieve 404, GTIN regression, audit ids-only,
  complete→propose regression, unassigned internal/external behaviour, query-count
  bounds and the extended S04 matrix + S05 sweep. Frontend tests cover the mocked
  scanner, capture draft/complete/retry flows, capability gating and the
  unassigned toggle; Playwright journey 7 runs at 390 px with axe desktop+390px
  and a 360 px no-horizontal-overflow check. Stale PROGRESS "Next" pointer is
  fixed to Phase 13; no dashboard/budget/export draft counts are added; frontend
  work extends `features/products/` with a thin route
  `app/projects/[id]/capture/page.tsx`.
