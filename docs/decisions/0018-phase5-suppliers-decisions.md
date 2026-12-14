# ADR 0018 — Phase 5 suppliers ambiguity decisions

Status: Accepted (2026-12-14). Simplest secure option per plan §0.4. Resolves
the terse Phase 5 spec (plan §15, lines 903–909) against the built Phase 3
requirements and Phase 4 media patterns.

## ADR-1 (A1) Nested endpoints, no PUT/DELETE

Suppliers are addressed nested under the project, branches nested under the
supplier:

- `GET|POST /api/v1/projects/{pid}/suppliers/`
- `GET|PATCH /api/v1/projects/{pid}/suppliers/{id}/`
- `POST /api/v1/projects/{pid}/suppliers/{id}/archive|restore/`
- `GET|POST /api/v1/projects/{pid}/suppliers/{supplier_id}/branches/`
- `GET|PATCH /api/v1/projects/{pid}/suppliers/{supplier_id}/branches/{id}/`
- `POST …/branches/{id}/archive|restore/`

No PUT (PATCH only, mirroring requirements); no DELETE (archive/restore are
POST verb sub-resources). The branch's supplier is taken from the URL, never
from the request body; the serializer exposes `supplier` read-only.

## ADR-2 (A2) Capabilities: capability-first 403 for external members

`list`/`retrieve` require `internal.view`; `create`/`partial_update`/
`archive`/`restore` require `catalog.write`, for both suppliers and branches.
`capability_map` is declared on every viewset. `ProjectScopedViewSet` checks
the capability before visibility, so external members (builder/viewer) get
**403** on every supplier/branch route — never 404 and never supplier data
(supplier data reaches external members only nested in a visible preferred
offer, a later phase). Anonymous → 401; no active membership / wrong project
→ 404, per §5.3.

## ADR-3 (A3) Archive semantics and the archive-guard registry

Archiving a supplier does **not** cascade-archive its branches. Branch
`visible_to()` excludes branches of archived suppliers, so archiving a
supplier hides its (still-active) branches; restoring the supplier
re-exposes them. Branch archive/restore is independent. `suppliers/workflow.py`
mirrors `requirements/workflow.py`: an archive-guard registry
(`register_archive_guard` / `archive_guard_veto`) with no guards registered
in Phase 5 (stub returns `None`); a veto raises 409 `Conflict`. Phase 9
(purchasing, layer 8) registers the open-orders veto later — suppliers never
imports purchasing upward.

## ADR-4 (A4) Layering: strict sub-layer between requirements and media

The built `.importlinter` contract is a linear chain, so `suppliers` is
inserted as a strict sub-layer between `requirements` and `media`:
`dashboard > requirements > suppliers > media > projects > audit > accounts
> core`. Suppliers may import media (downward, for `register_target`) and
projects/audit/accounts/core; it must not import requirements, dashboard or
any higher layer.

## ADR-5 (A5) Validation and model shape

No DB unique constraint on names (duplicate supplier names are allowed).
`name` is required, ≤200 chars. `supplier_type` is a `TextChoices`
(`retailer|manufacturer|trade_supplier|showroom|other`, default `other`).
`website` is blank or an http(s) URL ≤500 chars, validated server-side
(non-http(s) schemes such as `javascript:`/`ftp:` are rejected; the value is
stored, never fetched). `email` is blank-or-valid (`EmailField`); `phone` is
blank, ≤40 chars; `address`/`internal_notes` are blank text.
`SupplierBranch.supplier` is `on_delete=PROTECT`. Models per DATA_MODEL:
`Supplier(project, name, supplier_type, website, phone, email,
internal_notes, archived_at/by)` and `SupplierBranch(project, supplier, name,
address, phone, email, internal_notes, archived_at/by)`, both
`ProjectOwnedModel` + `ArchivableModel` with ordering by `name`.

## ADR-6 (A6) Audit events

`supplier.created|updated|archived|restored` and
`supplier_branch.created|updated|archived|restored` in
`backend/apps/audit/events.py`, recorded via `audit.record()` in the same
`transaction.atomic()` service write. Metadata carries ids only — never
notes, names or contact details.

## ADR-7 (A7) Media target registration

`suppliers.AppConfig.ready()` registers `AssetTargetType.SUPPLIER`
(`"supplier"`) via `media.targets.register_target()` with a visibility hook:
internal member AND not archived. External members always fail the hook
(fail closed, mirroring ADR 0017 M4), so supplier-linked assets are never
visible to external members through this target.

## ADR-8 (A8) Search, filter and ordering

Supplier list: `search_fields=[name]` only (never `internal_notes`),
filters `supplier_type` + `archived`, ordering `name`. Branch list:
`search_fields=[name]`, filter `archived`, ordering `name`.

## Addendum — expert-review fix pass (2026-12-14, SHIP-AFTER-FIXES)

- **L1 (409 over HTTP):** the `archive`/`restore` querysets now include rows
  in both archived states (like `retrieve`), so a double-archive or
  restore-of-active reaches the service and returns **409 `Conflict`** over
  HTTP instead of a misleading 404 from `get_object()`. The preferred fix
  was taken (no requirements-pattern breakage: list/detail filtering is
  unchanged, and the permission matrix — which uses correct-state
  archive/restore — passes unchanged). Branch restore under an archived
  supplier still 404s at `_supplier()` (ADR-3), before the service.
- **L2 (row locks):** `update`/`archive`/`restore` services for both
  suppliers and branches re-fetch the target with `select_for_update()`
  inside the existing `transaction.atomic()` before mutating.
- **L3 (service validation):** services now validate with the serializer's
  limits (name required ≤200, phone ≤40 **rejected, not truncated**, website
  http(s) ≤500, email valid ≤254, `supplier_type` enum) and raise
  `ValidationError`. The silent `[:40]` phone truncation is removed. HTTP
  behaviour is unchanged because the serializer still rejects first.
- **L5 (query-count bound):** the list query-count test now uses a 25-row
  fixture; observed **9 queries**, bound tightened to ≤10.
- **L11 (frontend import cycle, accepted):** `features/media` ↔
  `features/suppliers` import each other through their public `index.ts`
  surfaces (files-library supplier picker ↔ supplier-detail media gallery),
  mirroring the pre-existing media↔requirements cycle. Accepted without
  refactor: no initialisation-order failure observed (unit + e2e green) and
  restructuring is higher-risk than the cycle. Recorded in
  `docs/ARCHITECTURE.md`.
