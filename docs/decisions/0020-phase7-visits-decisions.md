# ADR 0020 — Phase 7 visits decisions (adopted expert-review decisions)

Status: adopted 2026-12-14 (expert review resolutions 1–9, implemented literally).
Scope: Phase 7 (`visits`, layer 7). No commit/tag in the implementing subtask —
the orchestrator runs expert review, then a final gate+commit subtask.

## 1. Capabilities

Reads (list/retrieve, visits and actions) = `internal.view`; writes (create,
PATCH, archive/restore, action create/PATCH, complete) = `catalog.write`.
External builder/viewer members therefore get **403 capability-first** on every
visit route (suppliers precedent, `backend/apps/suppliers/views.py`):
`ProjectScopedViewSet.initial()` checks the capability before queryset
visibility. Visits are invisible to externals (plan §5.2). Every viewset
declares `capability_map` (missing entry = system-check error).

## 2. Field name

The internal notes field is `internal_notes` (plan §4.1), **not** `notes`.
It is already classified in `backend/apps/projects/visibility.py`
`INTERNAL_ONLY_FIELDS = {"internal_notes"}`, so the S05 visibility guard
passes with no change to that file. `VisitAction.description` is a shareable
field name per the guard's `SHAREABLE_NOTES_FIELDS` (it contains no `notes`
substring and is not a price field).

## 3. Archiving

`SupplierVisit` is a `ProjectOwnedModel` + `ArchivableModel` with
`archive`/`restore` POST verbs; double-archive and restore-of-active are 409
(suppliers precedent: archive/restore querysets include both states so the
service `Conflict` fires over HTTP instead of a misleading 404).
`VisitAction` is **not** archivable — its lifecycle is completion only.

## 4. M2M links to Requirement and ProductOption

Chosen branch: **service-validated `requirement_ids`/`option_ids` sets inside
`transaction.atomic()`** (the permitted alternative to explicit through
models). Rationale: an explicit through model carrying a direct `project` FK
cannot be populated by the auto-M2M `set()` manager (it would create through
rows without a project), so it would need hand-rolled through-row creation in
every write path; the service-validated auto-M2M gives the same S03 guarantee
with the smallest coherent change, following the suppliers/products pattern
(serializer scoping alone is never trusted — services re-verify).

Rules enforced in the service on create and update:

- every linked requirement/option must belong to the same project and must
  not be archived (400 otherwise; cross-project rejected by test, S03);
- a linked branch must belong to the visit's supplier (400 on mismatch);
- archived supplier/branch/requirement/option are excluded from new links
  (the `ProjectScopedPrimaryKeyRelatedField` queryset already excludes
  archived targets; the service re-verifies);
- option↔requirement consistency is **not** enforced (an option need not
  belong to a linked requirement).

## 5. VisitAction completion

`POST …/visits/{id}/actions/{action_id}/complete/` sets `completed_at` +
`completed_by` (the actor) atomically under a `select_for_update` row lock on
the action. Double-complete = 409. There is no reopen in v1. Actions are
immutable once their visit is archived (create/update/complete all 409), and
a completed action cannot be edited (409). `due_on` is required.
`visited_by` is taken from the actor at visit create and is read-only.
A future `visited_on` date is allowed (no past-only constraint in the plan).

## 6. Audit events

Added to `backend/apps/audit/events.py`: `visit.created`, `visit.updated`,
`visit.archived`, `visit.restored`, `visit_action.created`,
`visit_action.updated`, `visit_action.completed`. Metadata is ids/enums only
(empty dict, target id on the event row) — never notes or descriptions —
written via `audit.record()` in the same transaction as the write (§4.5).

## 7. No status workflow

Visits have **no** status field and no state machine. No `workflow.py` is
created for visits; completion is a timestamp pair, not a status.

## 8. E2E

`frontend/tests/e2e/a-visits.spec.ts` follows the a-suppliers/a-products
precedent (filename sorts before `auth.spec.ts`).

## 9. Shortcuts

Query-param prefill: `/visits?supplier=…` and `/visits?option=…` are read by
the visits page (supplier/option preselected in the create form and applied
as list filters). "Log a visit" links appear on the supplier detail page and
the option detail page, gated by `internal.view` + `catalog.write` in the UI
(backend remains the authority).

## Layering / media

`visits` sits at layer 7: `dashboard (11) > visits (7) > products (6) >
requirements (5) > suppliers (5 sub-layer) > media (4) > projects (3) >
audit (2) > accounts (1) > core (0)` in `backend/.importlinter`. The
`supplier_visit` asset target is registered from `visits.AppConfig.ready()`
via `media.targets.register_target()` with a fail-closed hook (internal
member AND visit not archived; external always False — suppliers precedent).
`media` never imports `visits`.

## Endpoints

Under `/api/v1/projects/{pid}/visits/`: list/create/retrieve/PATCH,
`archive`/`restore` verbs, nested `actions/` list/create/retrieve/PATCH and
`actions/{id}/complete/`. No PUT, no DELETE. Filters: `supplier`, date range
(`visited_from`/`visited_to`), `requirement`, `option`, `archived`.
Pagination is the project default (limit/offset, 50/200).
