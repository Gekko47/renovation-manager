# Data model

> Current status: v1.0.0-rc2 release-candidate tree / Consolidation Phases 0–8 (ADRs 0041–0051, 2026-12-18; Phase 15 hardening retained historically). The field-level models below are implemented through Phase 14 (verified against migrations where noted in each app section; see [`ARCHITECTURE.md`](ARCHITECTURE.md) for layer rules and [`API.md`](API.md) for serialization conventions). Phase 0 ships only UUID/timestamp bases in core (ADR 0002); Phase 1 adds accounts (ADR 0007); Phase 2 adds audit and projects (ADR 0015); later sections record Phases 3–14. **Phase 15 (historical, 2026-12-16) adds no new domain models, app or layer**: it adds the `accounts` migration `0002_alter_securityevent_event_type.py` (adds `user_anonymised` to `SecurityEvent.event_type`) and implements in-place user anonymisation (`anonymise_account()` sets `anonymised_at`, `is_active=False`, unique non-identifying email/display-name placeholders, an unusable password, increments `session_epoch`, invalidates unused reset tokens and removes MFA devices; `projects/services.py` revokes memberships except an active sole-owner membership and revokes pending invitations; `user_anonymised` security events and `user.anonymised` project audit events are recorded; the user row is never deleted). See [`OPERATIONS.md`](OPERATIONS.md) for the operator runbook.

## 4.1 Conventions

- **Primary keys** are UUIDv4 (`UUIDModel`). All models have `created_at` and `updated_at` (`TimestampedModel`).
- **Project ownership.** Every project-owned model has a direct `project` foreign key (`ProjectOwnedModel`), even when reachable through a parent. A service function or `clean()` must verify that every referenced parent has the same `project_id`; a test per model proves cross-project references are rejected.
- **Archive, do not delete.** Business records use `archived_at` / `archived_by` (`ArchivableModel`). There are **no hard-delete endpoints** except soft-delete of assets, removal of asset links, and removal of lines from **draft** purchase orders (audited). Archived records are hidden by default and can be restored. Guards: a requirement with an active order line cannot be archived; a supplier with an open order cannot be archived.
- **Users are never hard-deleted.** Deactivation sets `is_active=False`; anonymisation (operator command `manage.py anonymise_user`) replaces email and name with placeholders and sets `anonymised_at`. Historical records keep pointing at the user row.
- **Money.** `Decimal` only. Unit prices: `DecimalField(max_digits=12, decimal_places=4)`. Amounts and totals: `DecimalField(max_digits=14, decimal_places=2)`. Currency is an ISO 4217 code. The API sends decimals as strings. Never use `float`.
- **Quantities:** `DecimalField(max_digits=12, decimal_places=3)`, must be `> 0`.
- **Units of measure (`unit`):** `each, m, m2, m3, kg, l, box, pack, set, roll, sheet`.
- **Dimension units:** `mm, cm, m, in`. Always stored beside the numbers. No implicit conversion.
- **Enumerations** are Django `TextChoices` defined in the owning app and mirrored by the OpenAPI schema (never hard-code strings elsewhere).
- **Internal-only text** fields are always named `internal_notes`. Shareable notes are `description`, `installation_notes`, `technical_notes`.
- **Time:** timestamps are UTC; calendar dates (`visited_on`, `expected_on`, `captured_on`) are `DateField`; display uses the project's time zone.

## 4.2 Entities by app

Constraints are written as they must exist in the database.

### accounts (layer 1)

- **User:** `email` (stored lower-case, unique), `display_name`, `is_active`, `is_superuser`, `can_create_projects` (default false; true for users made with `create_user`), `session_epoch` (int, default 0), `anonymised_at`. Custom user model from the first migration. No `is_staff` use (no admin site). TOTP devices come from `django-otp`.
- **SecurityEvent:** `user` (nullable), `event_type` (`login_success`, `login_failure`, `logout`, `mfa_enabled`, `mfa_disabled`, `password_changed`, `password_reset`, `sessions_revoked`, `user_anonymised` — the last added by Phase 15 migration `accounts/0002`), `email_hash` (HMAC-SHA256 of the lower-cased email using a key derived from `SECRET_KEY`; never the email itself), `request_id`. Purged after `SECURITY_EVENT_RETENTION_DAYS` (default 180) by a scheduled task.
- **PasswordResetToken:** `user` (FK), `token_hash` (SHA-256 of the derived plain token, unique), `token_nonce` (non-secret random nonce, blank for legacy rows; Phase 5 ADR 0046/0047), `expires_at` (1 hour), `used_at` (nullable; single-use + supersede). The plain token is derived from `HMAC-SHA256(SECRET_KEY, "password-reset:<id>:<nonce>")` and verified in constant time (blank legacy nonce, tampered nonce/hash and rotated `SECRET_KEY` fail closed at worker send and at consumption). Purged 7 days after expiry/use by the daily purge task.

### audit (layer 2) — implemented Phase 2

- **AuditEvent:** `project_id` (UUID, indexed, **no foreign key** by design — the audit app sits below `projects`), `actor` (FK to User, `PROTECT`, nullable for system events), `event_type` (max 64), `target_type` (max 64, blank default `""`), `target_id` (UUID, nullable), `metadata` (JSON, default `{}`; recursive guard rejects forbidden key parts and email/URL-shaped string values — ids/enums/amounts only, never secrets or free-text bodies), `request_id` (max 64, blank default), `created_at`/`updated_at` (from `TimestampedModel`). Indexes: `(project_id, created_at)`, `(project_id, event_type)`. **Append-only**, enforced by a vendor-branched trigger created in the `RunSQL` migration (PostgreSQL trigger + SQLite `RAISE(ABORT)`; reverse SQL drops it, ADR 0015 F5) that raises on `UPDATE` and `DELETE`. S18 proves both raise on both vendors.

### projects (layer 3) — implemented Phase 2

`ProjectOwnedModel` (direct `project` FK, `related_name="%(app_label)s_%(class)s_set"`) and `ArchivableModel` (`archived_at`/`archived_by`, `is_archived`) are defined in `projects/models.py` (ADR 0015 F6); `core` keeps only the UUID/timestamp bases.

- **Project:** `name` (max 150), `description`, `address` (text, may be blank), `currency` (max 3, default `DEFAULT_CURRENCY`), `price_basis` (`inclusive` | `exclusive`; default `inclusive`), `default_tax_rate` (`Decimal(5,2)`, default 20.00), `timezone` (max 64, default `TIME_ZONE`), `status` (`active` | `archived`; default `active`), `created_by` (FK to User, `PROTECT`). `currency` and `price_basis` become read-only once any price, allocation or order exists in the project (service checks those models via the app registry when installed, ADR 0015 F4; PATCH when locked → 409 `conflict`).
- **Membership** (`ProjectOwnedModel`): `project` (FK, `related_name="memberships"`), `user` (FK, `related_name="memberships"`), `role` (`owner` | `editor` | `builder` | `viewer`), `can_approve` (bool, default false; stored flag meaningful only for editors — owners derive `decisions.approve` from role, ADR 0015 F1), `can_view_prices`, `can_view_budget`, `can_view_orders` (bools, default false, apply to builder and viewer only), `expires_at` (nullable), `expired_noted_at` (nullable; Phase 12 dedupe marker set once by the daily `note_expired_memberships` task when `membership.expired_noted` is audited, cleared if expiry is extended back to active — ADR 0025), `revoked_at` (nullable), `revoked_by` (FK, `SET_NULL`, nullable), `created_by` (FK, `PROTECT`). Partial unique `(project, user)` where `revoked_at IS NULL` (`uniq_active_membership_per_project_user`); index `(project, user)`. A membership is **active** when `revoked_at IS NULL` and (`expires_at IS NULL` or `expires_at > now()`). Invariant: every project keeps at least one active owner — service-enforced on demote/revoke/expiry by requiring another non-expiring owner (ADR 0025; tested).
- **Invitation** (`ProjectOwnedModel`): `project` (FK, `related_name="invitations"`), `email`, `role`, the same flag fields as Membership (`can_approve`, `can_view_prices`, `can_view_budget`, `can_view_orders`), `membership_expires_at` (nullable), `token_hash` (max 64, unique, indexed; SHA-256 of the derived plain token), `token_nonce` (non-secret random nonce, blank for legacy rows; Phase 5 ADR 0046/0047), `expires_at` (default 7 days), `accepted_at` (nullable), `revoked_at` (nullable), `invited_by` (FK, `PROTECT`). The plain token is derived from `HMAC-SHA256(SECRET_KEY, "project-invitation:<id>:<nonce>")`, shown once and never stored; preview/accept verify it in constant time and fail closed for blank legacy nonces, tampered rows or rotated `SECRET_KEY`. Index `(project, email)`. Creating an invitation revokes prior pending invitations for the same project+email in the same transaction (ADR 0015 F3).

### media (layer 4)

- **MediaAsset:** `project`, `kind` (`photo`, `technical_sheet`, `quotation`, `receipt`, `business_card`, `schedule_export`, `other`), `label`, `caption`, `original_filename` (metadata only, never used in paths), `content_type` (from validated content, not from the client), `scan_backend` (`none | clamav | eicar_stub`, blank for legacy rows; read-only exposure, migration `media/0002`), `size_bytes`, `sha256`, `width`, `height`, `status` (`pending_scan`, `ready`, `rejected`, `deleted`), `reject_reason` (code), `storage_key`, `display_key`, `thumb_key`, `visibility` (`internal` | `shared`; default `internal`), `uploaded_by`, `deleted_at`, `purge_after`.
- **AssetLink:** `project`, `asset`, `target_type` (`room`, `requirement`, `product_option`, `offer`, `supplier`, `supplier_visit`, `purchase_order`), `target_id` (UUID), `sort_order`, `is_cover`. Unique `(asset, target_type, target_id)`; partial unique `(project, target_type, target_id)` where `is_cover`. `media/targets.py` holds the registry mapping each `target_type` to its model, resolved lazily with `apps.get_model` so `media` has no import dependency on higher layers. The link service verifies the target exists **in the same project** and the actor may edit it. Targets are archived, never deleted, so links cannot dangle.

Phase 1 implementation (ADR 0042): `MediaAsset` adds `scan_backend` (`none | clamav | eicar_stub`, blank for legacy rows; read-only in API) and remains image-only (JPEG/PNG/WebP magic-byte verified; PDF/SVG/HEIC/HTML/archives rejected). `reject_reason` codes: `malware | scan_unavailable | invalid_image | stale_pending | processing_failed` (`processing_failed` added in Phase 5, ADR 0046, when scanner retries are exhausted). `sha256`/`size_bytes` describe the sandbox re-encoded original (EXIF/GPS stripped); `storage_key` holds the quarantine key while `pending_scan`, then `assets/<aa>/<uuid>/original.<ext>`; `display_key`/`thumb_key` are JPEG variants (1600px/400px). Legacy historical PDF bytes may still exist on old records but no new PDF uploads are accepted. `original_filename`, storage keys and `sha256` are never exposed in the API. `AssetLink` adds indexes `(project, target_type, target_id)`. Soft-delete only: purge deletes bytes, never the row, and skips ScheduleRevision-referenced assets (including legacy `pdf_asset` references).


### requirements (layer 5) — implemented Phase 3 (ADR 0016)

- **Category:** `project`, `name`, `sort_order`, `archived_at`. Unique `(project, lower(name))` among non-archived. Seeded on project creation from Appendix B.
- **Room:** `project`, `name`, `room_type` (`bedroom, bathroom, kitchen, living_room, dining_room, hallway, utility, office, garage, loft, basement, external, whole_house, other`), `level` (≤ 40 chars), `description`, `internal_notes`, `sort_order`, `archived_at`.
- **Requirement:** `project`, `room` (nullable), `category` (required, `PROTECT`), `name`, `description`, `quantity`, `unit`, `priority` (`low, normal, high, critical`), `status` (4.3), `status_before_pause` (nullable), `estimated_unit_cost` (nullable, price field), `needed_by` (date, nullable), `allow_multiple_selections` (bool, default false; immutable once any decision exists), `installation_notes`, `technical_notes`, `internal_notes`, `archived_at`.
- **RequirementStatusEvent:** `project` (direct FK, ADR-3), `requirement`, `from_status`, `to_status`, `actor` (PROTECT), `reason` (≤500, event only), `created_at`. Written by the status service only; never edited. Verified field-for-field against `apps/requirements/migrations/0001_initial.py` + `0002_backfill_default_categories.py` (2026-12-14): Category/Room/Requirement also carry `archived_by` + timestamps from `ArchivableModel`/`ProjectOwnedModel`; `quantity` Decimal(12,3)>0, `estimated_unit_cost` Decimal(12,4)≥0 nullable, `unit` enum (`each, metre, square_metre, cubic_metre, litre, kilogram, hour, day, set, box, pack, other`, ADR-10).

### suppliers (layer 5 sub-layer between requirements and media) — implemented Phase 5 (ADR 0018)

- **Supplier:** `project`, `name` (≤200, required, no unique), `supplier_type` (`retailer, manufacturer, trade_supplier, showroom, other`; default `other`), `website` (blank or http(s) URL ≤500, server-validated, never fetched), `phone` (blank, ≤40), `email` (blank-or-valid), `internal_notes`, `archived_at`.
- **SupplierBranch:** `project`, `supplier` (`PROTECT`), `name` (≤200, required, no unique), `address`, `phone` (blank, ≤40), `email` (blank-or-valid), `internal_notes`, `archived_at`.
- Verified field-for-field against `apps/suppliers/migrations/0001_initial.py` (2026-12-14): both models also carry `archived_by` + `created_at`/`updated_at` from `ArchivableModel`/`ProjectOwnedModel`; ordering by `name`. Archiving a supplier does not cascade to branches; branch visibility excludes branches of archived suppliers (ADR 0018 ADR-3).

### products (layer 6) — implemented Phase 6 (ADR 0019)

Phase 13 (ADR 0026) adds no schema change: `is_draft` and `chk_option_requirement_or_draft` already carry drafts. `complete_option()` (requirement-only payload; row lock; clears `is_draft`; keeps `status = candidate`; archived/non-draft → 409; missing/cross-project/archived requirement or blank stored name → 400) is the only completion path; PATCH still rejects completion/drafting. The canonical draft filter is `?is_draft=true`. Capture notes map to `description`; `internal_notes` remains internal edit-only. The media `?unassigned=true` filter is read-side only: it excludes assets that have `AssetLink` rows among the caller's `visible_to` assets.

Verified field-for-field against `apps/products/migrations/0001_initial.py` and `apps/products/models.py` (2026-12-14). All four models carry `id` (UUID), `created_at`, `updated_at` (`TimestampedModel`); `ProductOption` and `Offer` also carry `archived_at`/`archived_by` (`ArchivableModel`); every model has a direct `project` FK (`ProjectOwnedModel`, `CASCADE`, `related_name="product_options"` / `"offers"` / `"offer_prices"` / `"option_status_events"`).

- **ProductOption** (`ProjectOwnedModel` + `ArchivableModel`, ordering `-created_at`): `project` (FK to Project, CASCADE), `requirement` (FK to `requirements.Requirement`, nullable/blank, `PROTECT`, `related_name="product_options"`), `is_draft` (bool, default false), `name` (CharField ≤200, required), `description` (TextField, blank default `""`), `manufacturer` / `model_number` / `sku` (CharField ≤200, blank default `""`), `barcode` (CharField ≤64, blank default `""`), `range_name` / `variant` / `style` / `colour` / `colour_code` / `finish` / `material` (CharField ≤200, blank default `""`), `width` / `height` / `depth` (Decimal(12,3), nullable/blank, `MinValueValidator(0)`), `dimension_unit` (CharField ≤8, choices `mm | cm | m | in`, default `mm`), `specifications` (JSONField, default `list`, blank; service-validated list ≤50 of strict `{name, value, unit?}` objects, strings ≤200), `warranty_info` / `certifications` (TextField, blank default `""`), `product_url` (CharField ≤500, blank default `""`; http(s) only, stored never fetched), `installation_notes` / `technical_notes` / `internal_notes` (TextField, blank default `""`), `status` (CharField ≤32, choices `candidate | shortlisted | rejected | approved`, default `candidate`), `rejection_reason` (CharField ≤500, blank default `""`), `preferred_offer` (FK to `products.Offer`, nullable/blank, `SET_NULL`, `related_name="+"`; same-option enforced by service), `archived_at` / `archived_by`. Constraint: CHECK `chk_option_requirement_or_draft` (`requirement_id IS NOT NULL OR is_draft`).
  - **Barcode rule:** trimmed; blank allowed; all-digit strings of length 8, 12, 13 or 14 must pass the GTIN check-digit test; any other printable string ≤64 accepted (Python `isprintable()` — spaces/control chars rejected). A barcode is an identifier, not proof of identity: the UI always lets the user edit it.
  - `product_url` must be `http` or `https`; it is stored and shown as a link with `rel="noopener noreferrer"` and never fetched in Phases 0–13.
  - Draft completion via PATCH is still rejected (400); completion uses `POST …/options/{id}/complete/` (Phase 13, ADR 0026; ADR B7, review MAJOR 4).
- **OptionStatusEvent** (`TimestampedModel` only — no archive fields; append-only by service discipline, no DB trigger in v1): `project` (FK, CASCADE), `option` (FK to ProductOption, CASCADE, `related_name="status_events"`), `from_status` / `to_status` (CharField ≤32, `OptionStatus` choices), `actor` (FK to User, `PROTECT`, `related_name="option_status_events"`), `reason` (CharField ≤500, blank default `""`; lives only here, never in audit metadata), ordering `created_at`.
- **Offer** (`ProjectOwnedModel` + `ArchivableModel`, ordering `created_at`): `project` (FK, CASCADE), `option` (FK to ProductOption, CASCADE, `related_name="offers"`), `supplier` (FK to `suppliers.Supplier`, `PROTECT`, `related_name="offers"`), `branch` (FK to `suppliers.SupplierBranch`, nullable/blank, `PROTECT`, `related_name="offers"`), `supplier_sku` (CharField ≤200, blank default `""`), `availability` (CharField ≤32, choices `unknown | in_stock | to_order | discontinued`, default `unknown`), `lead_time_days` (IntegerField, nullable/blank, `MinValueValidator(0)`), `internal_notes` (TextField, blank default `""`), `archived_at` / `archived_by`. The first offer of an option becomes `preferred_offer` automatically (service, under the option row lock); archiving the preferred offer is rejected 409.
- **OfferPrice** (`ProjectOwnedModel` only — no archive fields; append-only by service discipline, no DB trigger in v1; ordering `-captured_on, -created_at`): `project` (FK, CASCADE), `offer` (FK to Offer, CASCADE, `related_name="prices"`), `amount` (Decimal(12,4), `MinValueValidator(0)`), `currency` (CharField ≤3, 3-letter ISO upper-cased by service), `tax_basis` (CharField ≤16, choices `inclusive | exclusive`, default `inclusive`), `tax_rate` (Decimal(5,2), nullable/blank, validators 0–100; null means the project default), `captured_on` (DateField, required), `valid_until` (DateField, nullable/blank; ≥ `captured_on`), `source` (CharField ≤32, choices `manual | quote | website | in_store | other`, default `manual`), `source_reference` (CharField ≤200, blank default `""`), `created_by` (FK to User, `PROTECT`, `related_name="offer_prices"`). The **current price** of an offer is the row with the latest `(captured_on, created_at)` — an expired-by-`valid_until` price is still current (ADR M3).

### visits (layer 7) — implemented Phase 7 (ADR 0020)

Verified field-for-field against `apps/visits/migrations/0001_initial.py` and `apps/visits/models.py` (2026-12-14). Both models carry `id` (UUID), `created_at`, `updated_at` (`TimestampedModel`) and a direct `project` FK (`ProjectOwnedModel`, `CASCADE`); `SupplierVisit` also carries `archived_at`/`archived_by` (`ArchivableModel`).

- **SupplierVisit** (`ProjectOwnedModel` + `ArchivableModel`, ordering `-visited_on, -created_at`; indexes `(project, visited_on)`, `(project, supplier)`): `project` (FK to Project, CASCADE, `related_name="supplier_visits"`), `supplier` (FK to `suppliers.Supplier`, `PROTECT`, `related_name="visits"`), `branch` (FK to `suppliers.SupplierBranch`, nullable/blank, `PROTECT`, `related_name="visits"`; must belong to the visit's supplier — service-enforced), `visited_on` (DateField, required; future dates allowed), `visited_by` (FK to User, `PROTECT`, `related_name="supplier_visits"`; set from the actor at create, read-only), `internal_notes` (TextField, blank default `""`; internal-only per §5.2, classified in `projects/visibility.py`), `requirements` (M2M to `requirements.Requirement`, blank, `related_name="supplier_visits"`; same-project + non-archived enforced by the service, ADR 0020 §4), `options` (M2M to `products.ProductOption`, blank, `related_name="supplier_visits"`; same rules; option↔requirement consistency not enforced), `archived_at` / `archived_by`. No status field and no workflow (ADR 0020 §7).
- **VisitAction** (`ProjectOwnedModel` only — not archivable; ordering `due_on, created_at`; index `(project, visit)`): `project` (FK, CASCADE, `related_name="visit_actions"`), `visit` (FK to SupplierVisit, CASCADE, `related_name="actions"`), `description` (TextField, required non-blank ≤2000 by service/serializer), `due_on` (DateField, required), `completed_at` (DateTimeField, nullable/blank), `completed_by` (FK to User, nullable/blank, `PROTECT`, `related_name="completed_visit_actions"`; set by the complete verb under a row lock; double-complete 409, no reopen in v1).

### decisions (layer 7)

- **Decision:** `project`, `requirement`, `option`, `quantity`, `state` (`proposed | approved | declined | superseded | revoked`), `is_exclusive` (copy of `NOT requirement.allow_multiple_selections` at creation), `proposed_by`, `proposed_at`, `decided_by`, `decided_at`, `note`, `supersedes` (self FK, nullable). Constraints: unique `(requirement)` where `state='approved' AND is_exclusive`; unique `(requirement, option)` where `state IN ('proposed','approved')`.
- **Comment:** `project`, `requirement` (nullable), `option` (nullable) — exactly one set (CHECK) — `author`, `body` (≤ 4000 chars, plain text), `visibility` (`internal | shared`), `created_at`. Comments are not edited or deleted in v1.

### purchasing (layer 8)

- **PurchaseOrder:** `project`, `supplier`, `reference` (unique per project; auto-generated `PO-0001`… if blank), `status` (`draft, ordered, partially_delivered, delivered, cancelled`), `ordered_on`, `expected_on`, `delivery_charge` (amount, in the project's `price_basis`, default 0), `actual_total` (nullable; final invoiced total in the project's basis), `internal_notes`, `created_by`.
- **PurchaseOrderLine:** `project`, `order`, `decision` (`PROTECT`), `requirement` (`PROTECT`), `offer` (nullable), `description`, `quantity`, `unit`, `unit_price` (4 dp), `currency` (offer current price else project currency, ADR 0022 A4), `tax_basis`, `tax_rate` (effective rate frozen at creation: line override or project default), `product_snapshot` (JSON, `schema_version` 1: option name, manufacturer, model, sku, barcode, variant, colour, finish, dimensions, supplier name and branch), `position`.
- **Delivery:** `project`, `order`, `expected_on`, `received_on` (nullable), `status` (`scheduled | received | cancelled`), `notes`.
- **DeliveryLine:** `project` (direct FK, ADR 0022 A14), `delivery`, `order_line`, `quantity_expected` (> 0), `quantity_received` (nullable until received, > 0 when set). Unique `(delivery, order_line)`. Rule: for each order line, the sum of `quantity_received` over received deliveries must not exceed the line quantity (over-receipt → 409 `over_received`); scheduled expected + received quantities must not exceed the line quantity.

### budgets (layer 9)

- **BudgetAllocation** (`ProjectOwnedModel`, not archivable, no DELETE; ADR 0023): `project` (FK, CASCADE), `scope` (`project | category | room`), `category` (FK to `requirements.Category`, nullable, PROTECT), `room` (FK to `requirements.Room`, nullable, PROTECT), `amount` (`Decimal(14,2)`, ≥ 0), `contingency_amount` (`Decimal(14,2)`, default 0, ≥ 0; project scope only), `notes` (internal-only, stripped for external members), `updated_by` (FK to User, nullable, PROTECT), plus `id`/`created_at`/`updated_at` from the core bases. Constraints: three partial uniques — `(project)` where `scope='project'`, `(project, category)` where `scope='category'`, `(project, room)` where `scope='room'`; CHECKs — project scope ⇒ both FKs null, category scope ⇒ category set / room null / contingency = 0, room scope ⇒ room set / category null / contingency = 0, amounts ≥ 0. Scope/category/room are immutable after creation (PATCH accepts only `amount`/`contingency_amount`/`notes`).
- Category and room allocations are **independent views of the same spending**. Never add them together. The summary (`budgets/selectors.budget_summary`, server-side Python `Decimal` only) counts each requirement quantity once: ordered portion (committed order lines) → approved remainder per decision → estimated only with no approved decision and no ordered lines; `unallocated` (delivery charges + actual-vs-computed differences) and `actual` are project-scope only; requirements with no room appear under "No room" (`room_id: null`).

### exports (layer 10)

- **ScheduleRevision** (`ProjectOwnedModel`, not archivable, no PATCH/DELETE; ADR 0024): `project` (FK, CASCADE), `number` (sequential per project under the project row lock, unique together with project), `title`, `notes` (internal-only, stripped for external members), `scope_filter` (JSON: optional `room_ids`/`category_ids`, normalised sorted-unique; absent != empty), `include_prices`, `shared_with_external`, `status` (`generating | ready | failed`, worker-only transitions in `workflow.py`), `snapshot` (JSON `schema_version` 1: project block + revision block + rows sorted by room/category/requirement/decision id; price fields omitted entirely when `include_prices=false`), `snapshot_sha256` (canonical JSON over rows + project block only), `csv_asset` (FK to MediaAsset kind `schedule_export`, system-generated by the worker; the only generated revision file), `pdf_asset` (nullable legacy column retained for one release per ADR 0042 expand/contract, never written/serialized; later `RemoveField` with trigger regression test), `generation_error` (sanitised code only), `issued_by`, `issued_at`. A vendor-branched (PostgreSQL + SQLite) BEFORE UPDATE trigger forbids changing `snapshot`, `snapshot_sha256`, `number`, `include_prices`, `issued_at`, `shared_with_external`, `project`, `issued_by`; only `status`/`csv_asset`/`generation_error` (and legacy `pdf_asset` for cleanup compatibility) are mutable (worker).

### imports (layer 5 sub-layer between suppliers and media) — implemented Phase 14 (ADR 0027)

Verified field-for-field against `apps/imports/migrations/0001_initial.py` and `apps/imports/models.py` (2026-12-16). `ImportJob` carries `id` (UUID), `created_at`, `updated_at` (`TimestampedModel`) and a direct `project` FK (`ProjectOwnedModel`, `CASCADE`, `related_name="import_jobs"`).

- **ImportJob** (not archivable, no PATCH/DELETE; standalone — **no FK to `ProductOption`**, because `imports` layer 5 must not import `products` layer 6): `project` (FK to `projects.Project`, `CASCADE`), `requested_by` (FK to User, `PROTECT`, `related_name="import_jobs"`), `url` (CharField ≤2048, non-empty CHECK `chk_import_job_url_not_empty`; strict normalised http(s) only), `status` (`pending | running | succeeded | failed`, default `pending`; suggestions job, not a workflow table), `result` (JSON, default `{}`; success payload `schema_version: 1`, `title`, `og{title,description,image_url}`, `product{name,brand,sku,gtin,price,price_currency}` — tag-stripped/capped strings, prices are untrusted strings), `error_code` (CharField ≤32, blank default; closed taxonomy incl. `feature_disabled`/`forbidden`), `completed_at` (nullable), `redacted_at` (nullable DateTimeField, indexed; set by Phase 4B soft-retention redaction in place, excluding the row from `visible_to`; rows are never hard-deleted). Index `(project, status)`.
- Job creation writes the row and `import.requested` audit in one transaction, then enqueues `process_import_job` by id on Procrastinate queue `imports` (after commit; Phase 5 ADR 0046); the worker reloads and rechecks the feature flag, active membership + `catalog.write`, and unarchived project both before fetching and before storing. `ImportJob.redacted_at` (`imports/0002`) supports D-32 soft-retention in place. Extraction never creates or mutates options/offers/prices/decisions (S26).
- Result/price suggestions are internal-only: `result` is redacted for external members and missing member context; nested `price`/`price_currency` keys are classified in `projects/visibility.py::PRICE_FIELDS`.

### ocr (layer 5 sub-layer above suppliers, ADR 0068, ADR 0069)

- **OcrResult** (not archivable, no PATCH/DELETE): `project`, `asset`, `requested_by`, `target` (`product | store`), `status` (`pending | running | succeeded | failed`), `suggestions` (JSON list of `kind`, `values`, `source_text`, `confidence`), `error_code` (code only), `completed_at`, `redacted_at`. Rows stay; `suggestions` is cleared and `redacted_at` set when the photo is deleted or after 7 days. The full text of a photo is never stored.

### sorting (layer 7 sub-layer above visits, ADR 0070)

- **SortPhoto** (not archivable, no PATCH/DELETE): `project`, `asset` (one row per photo), `added_by`, `supplier` and `requirement` (both optional, chosen by the user or read from the label), `taken_at`, `status` (`waiting | read | failed | done`), `products` (JSON list of what the labels say), `matches` (earlier photos that show the same thing), `placed` (which products were saved), `redacted_at`. Rows stay; the text is cleared when the photo is sorted or deleted, and after 7 days. Groups and suggested places are worked out on request and never stored.

### core (layer 0)

- **IdempotencyKey:** `user`, `key` (≤ 100 chars), `method`, `path`, `request_hash`, `response_status`, `response_body` (JSON), `created_at`. Unique `(user, key, method, path)`. Purged after 8 days (ADR 0066).
- **WorkerHeartbeat** (Phase 5, ADR 0046/0047; migration `core/0002_workerheartbeat.py`): `queue` (CharField ≤64, primary key), `last_seen_at` (DateTimeField), `worker_name` (CharField ≤128, blank default). The durable per-queue liveness signal used by `manage.py worker_heartbeat --queue ... --max-age ...`; rows are refreshed only while the Procrastinate worker loop/middleware liveness timestamp is fresh, so a hung loop stops refreshing and the check turns stale/non-zero.

## 4.3 State machines

Each table lives in the owning app's `workflow.py` as a dictionary. A table-driven test enumerates **every** ordered pair of states and asserts allowed pairs succeed and all others raise `InvalidTransition` (HTTP 409, code `invalid_transition`).

### Requirement status

Statuses: `to_research, researching, options_available, shortlisted, awaiting_decision, approved, ready_to_purchase, ordered, partially_delivered, delivered, installed, on_hold, cancelled`.

| From | Manual transitions (via `POST …/transition/`) | System-only transitions |
|---|---|---|
| `to_research`, `researching`, `options_available`, `shortlisted`, `awaiting_decision` | any other status in this same group; `on_hold`; `cancelled` | → `approved` (approval service); `awaiting_decision` is also set when an option is proposed |
| `approved` | `ready_to_purchase`; `on_hold`; `cancelled` | → `awaiting_decision` (approval revoked); → `ordered` (order placed) |
| `ready_to_purchase` | `approved`; `on_hold`; `cancelled` | → `ordered` |
| `ordered` | `on_hold`, `cancelled` only if the requirement has no active order lines | → `partially_delivered`, `delivered` (delivery service) |
| `partially_delivered` | none | → `delivered`, `ordered` (if a receipt is corrected) |
| `delivered` | `installed` | → `partially_delivered` (if a receipt is corrected) |
| `installed` | `delivered` | none |
| `on_hold` | back to `status_before_pause` | none |
| `cancelled` | back to `status_before_pause` | none |

`on_hold` and `cancelled` store the previous status in `status_before_pause`. A manual transition into any system-only target is rejected. "Active order line" means a line whose order is `ordered` or `partially_delivered` (or `draft`, for archive and cancel guards).

### Option status

`candidate → shortlisted`, `shortlisted → candidate`, `candidate | shortlisted → rejected` (reason optional), `rejected → candidate` (restore). `approved` is set and cleared **only** by the decision service (`shortlisted → approved`, `approved → shortlisted`). An approved option cannot be rejected until its approval is revoked. Rejecting an option with a `proposed` decision automatically declines that decision. Every change writes an `OptionStatusEvent`.

### Decision state

`proposed → approved | declined`; `approved → superseded | revoked`. No other transitions.

### Purchase order status

`draft → ordered`; `draft → cancelled`; `ordered → cancelled` (only while no delivery has been received). `partially_delivered` and `delivered` are **derived** from received quantities and set by the delivery service. Order lines can be edited only while `draft`.

## 4.4 Business rules

### Approval (`decisions/services.py`)

- `propose(requirement, option, quantity, note)`: needs `decisions.propose`; the option must belong to the requirement, be non-draft, not rejected, not archived; `quantity` defaults to the requirement's quantity. Creates a `proposed` decision. If the requirement is in the pre-decision group, set it to `awaiting_decision`.
- `approve(decision)`: needs `decisions.approve` (owner, or editor with `can_approve`). In one transaction: lock the requirement row (`select_for_update`); if the requirement is exclusive and has a current `approved` decision, mark that one `superseded` (set `supersedes` on the new one) and set its option to `shortlisted`, **unless** a non-cancelled order line references the superseded decision (then fail with 409 `decision_in_use`); set this decision `approved`, its option `approved`, requirement status `approved` (if the requirement is in the pre-decision group or `ready_to_purchase`); write audit events.
- `revoke(decision, reason)`: `approved → revoked`; option back to `shortlisted`; requirement back to `awaiting_decision`; blocked with `decision_in_use` if a non-cancelled order line references it.
- `decline(decision, reason)`: `proposed → declined`; option stays as it was.
- Concurrent approvals must leave a valid state; the partial unique indexes plus the row lock guarantee it, and a test with two threads proves it.

### Money and tax

Implement in `core/money.py` with unit tests covering rounding edge cases:

- `quantize_money(x)` = `x.quantize(Decimal("0.01"), ROUND_HALF_UP)`.
- `convert(amount, from_basis, to_basis, rate)`: same basis → unchanged; `inclusive → exclusive` = `amount / (1 + rate/100)`; `exclusive → inclusive` = `amount * (1 + rate/100)`.
- A line total is computed as `quantize_money(convert(quantity × unit_amount, line_basis, target_basis, rate))`. Round **once**, at the line level, after multiplying and converting. `rate` is the line's `tax_rate`, or the project's `default_tax_rate` when null.
- Everything displayed or budgeted uses the project's `price_basis`; the UI always labels amounts "inc. tax" or "ex. tax".
- Only prices in the project currency are summed. A price in another currency is stored and shown but excluded from totals and counted in `foreign_currency_prices` on the budget summary. There is no currency conversion in v1.

### Unit price used for an option

The option's unit price is the **current price of its `preferred_offer`**, if that price's currency equals the project currency; otherwise the option is "unpriced". An option's first offer becomes the preferred offer automatically; the user can change it.

### Budget calculation (`budgets/selectors.py`, server-side only)

For each non-archived, non-cancelled requirement, count it in exactly one way per unit of quantity:

- **Ordered portion:** lines on orders whose status is `ordered`, `partially_delivered` or `delivered`.
- **Approved portion:** `max(0, approved_quantity − ordered_quantity) × unit price` (unpriced adds 0 and increments `unpriced_requirements`).
- **Estimated portion:** only when the requirement has no approved decision and no ordered lines: `estimated_unit_cost × quantity` (null adds 0 and increments `unpriced_requirements`).

Summary fields (all in the project's currency and basis):

| Field | Definition |
|---|---|
| `planned` | Allocation `amount` for the scope |
| `estimated` | Sum of estimated portions |
| `approved` | Sum of approved portions |
| `committed` | Sum of totals of orders in status `ordered`, `partially_delivered`, `delivered` (lines plus `delivery_charge`) |
| `actual` | Sum of `actual_total` where set |
| `forecast` | `estimated + approved + Σ over those orders (actual_total if set, else computed total)` |
| `remaining` | `planned − forecast` |
| `remaining_after_contingency` | `planned − contingency_amount − forecast` (project scope only) |
| `unallocated` | (project scope only) delivery charges plus `actual_total − computed total` differences; included in project `forecast`, excluded from category and room figures |

Category and room figures use order **lines** attributed to their requirement's category or room. Requirements with no room appear under "No room".

### Purchase orders (`purchasing/services.py`)

- Create from `approved` decisions. Each line's `quantity` must be `> 0`, and the sum of quantities on non-cancelled lines for a decision must not exceed the decision's quantity. Default `unit_price`, `tax_basis`, `tax_rate` come from the chosen offer's current price; the user may override. Take the `product_snapshot` at creation.
- `place(order)`: `draft → ordered`; sets `ordered_on`; moves each line's requirement to `ordered`; audited. Requires at least one line.
- `cancel(order)`: allowed as in 4.3; requirements return to `approved` (or `ready_to_purchase` if they were) when they have no other active lines.
- Delivery receipt: `receive(delivery, quantities)` records `quantity_received`, recomputes each line's received total, sets the order to `partially_delivered` or `delivered`, and sets each requirement to `partially_delivered` or `delivered` when the received total across its active lines reaches part or all of the approved quantity. Over-receipt is rejected (409 `over_received`).
- `PO create` and `place` require an `Idempotency-Key`.

### Schedule revisions (`exports/services.py`)

- `issue(project, title, notes, scope_filter, include_prices, shared_with_external)`: in one transaction, assign the next `number` (lock the project row), build the snapshot from current `approved` decisions of non-cancelled, non-archived requirements (filtered by room or category if given), compute `snapshot_sha256` over canonical JSON (sorted keys, no whitespace), save the revision with status `generating`, and enqueue `generate_revision_files(revision_id)`. Requires an `Idempotency-Key`.
- The worker renders CSV **from the snapshot only** (never live data), stores it as a `schedule_export` asset, sets `ready` or `failed`. Phase 1A removed PDF generation (legacy `pdf_asset` remains readable only when already present).
- Assets referenced by an issued snapshot are never purged. Corrections are made by issuing a new revision.

## 4.5 Audited events

`audit.record(project_id, actor, event_type, target_type, target_id, metadata)` is called inside the same transaction as the change. Event types (constants in `audit/events.py`): `user.anonymised` (Phase 15), `project.created|updated|archived|restored`, `membership.invited|accepted|role_changed|flags_changed|revoked|expired_noted`, `requirement.status_changed`, `option.status_changed`, `decision.proposed|approved|declined|revoked|superseded`, `budget.allocation_changed`, `order.created|placed|cancelled|line_changed`, `delivery.received`, `revision.issued`, `asset.uploaded|deleted|shared|unshared|purged`, `export.generated`, `import.requested` (Phase 14). Metadata holds ids, old and new enum values, and amounts; never free-text notes, tokens or file contents.

---

### decisions + comments (layer 7 sub-layers) — implemented Phase 8 (ADR 0021)

Verified field-for-field against `apps/decisions/migrations/0001_initial.py`, `apps/comments/migrations/0001_initial.py` and the models (2026-12-14). Both carry `id` (UUID), `created_at`, `updated_at` and a direct `project` FK (`ProjectOwnedModel`, CASCADE). Neither is archivable.

- **Decision** (ordering `-created_at`; indexes `(project, requirement)`, `(project, option)`, `(project, state)`): `project` (FK, CASCADE, `related_name="decisions"`), `requirement` (FK to Requirement, PROTECT, `related_name="decisions"`), `option` (FK to ProductOption, PROTECT, `related_name="decisions"`), `quantity` (Decimal(12,3), `MinValueValidator(0.001)` + CHECK `> 0`; defaults to the requirement quantity at propose), `state` (CharField ≤32, choices `proposed | approved | declined | superseded | revoked`, default `proposed`), `is_exclusive` (bool, snapshot of `NOT requirement.allow_multiple_selections` at creation), `proposed_by` (FK to User, PROTECT), `proposed_at` (auto_now_add), `decided_by` (FK, nullable/blank, PROTECT; updated on every terminal transition), `decided_at` (nullable/blank), `note` (TextField, blank default `""`; singular — no visibility classification needed), `reason` (CharField ≤500, nullable/blank; set on decline/revoke, row only — never audit metadata, ADR 0021 M3), `supersedes` (self FK, nullable/blank, PROTECT, `related_name="superseded_by"`). Constraints: partial unique `(requirement)` where `state='approved' AND is_exclusive`; partial unique `(requirement, option)` where `state IN ('proposed','approved')`; CHECK quantity > 0.
- **Comment** (ordering `created_at`; indexes `(project, requirement)`, `(project, option)`): `project` (FK, CASCADE, `related_name="comments"`), `requirement` (FK, nullable/blank, PROTECT), `option` (FK, nullable/blank, PROTECT) with CHECK exactly-one-target, `author` (FK to User, PROTECT), `body` (TextField, required non-blank ≤4000 by service/serializer, plain text), `visibility` (CharField ≤16, choices `internal | shared`, default `internal`). Comments are not edited or deleted in v1 (no PATCH/DELETE endpoints).

## Consolidation Phase 3 model changes

- `accounts.User.must_change_password` (`BooleanField(default=False)`, migration
  `accounts/0003_user_must_change_password.py`) — true only for the
  bootstrap-created admin until the first successful password change; exposed
  read-only in `MeSerializer`/OpenAPI.
- `accounts.SecurityEvent.event_type` choices extend with
  `bootstrap_admin_created` (migration
  `accounts/0004_alter_securityevent_event_type.py`). Security events remain
  per-user (`email_hash`, `request_id`) and are never project-scoped
  `AuditEvent` rows.

## Consolidation Phase 8 model changes

Phase 8 (ADR 0051) adds no models, fields, constraints or migrations;
`make migrations-check` reports no changes. Egress isolation is a Compose/
network/host-firewall posture (pinned `private`/`egress` subnets and the
operator script) rather than a data-model change.
