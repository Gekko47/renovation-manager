# ADR 0016 — Phase 3 ambiguity decisions

Status: Accepted (2026-12-14). Simplest secure option per plan §0.4.

## Context
Phase 3 (requirements layer 5 + dashboard layer 11) leaves several points
underspecified. Expert plan-review resolutions are adopted verbatim below.

## Decisions

- **ADR-1 Backfill:** a data migration seeds the 16 Appendix B categories for
  every pre-Phase-3 project (idempotent, in Appendix B order), in addition to
  the project-created hook for new projects.
- **ADR-2 Capability map:** categories/rooms list+retrieve `project.view`,
  create/PATCH/archive/restore `catalog.write`; requirements list+retrieve
  `project.view`, create/PATCH/archive/restore/transition `catalog.write`,
  history `internal.view`; dashboard `project.view`. Note: capability is
  checked before object visibility in `ProjectScopedViewSet`, so a write
  attempt by a member lacking the capability on an object invisible to their
  role returns 403 (not 404); reads of invisible objects return 404. This is
  documented in the permission matrix.
- **ADR-3 Status events:** `RequirementStatusEvent` carries a direct `project`
  FK (in addition to the requirement FK) and `actor` with `PROTECT`; append-only,
  no archive fields.
- **ADR-4 Estimated cost:** `estimated_unit_cost` is always stripped for
  external members on requirements, regardless of `prices.view`.
- **ADR-5 Search:** requirement search matches `name` + `description` only,
  never `internal_notes`.
- **ADR-6 Dashboard audit:** recent audit events (limit 5) are included only
  when the member has `audit.view` (owner-only in practice); external members
  omit the section entirely.
- **ADR-7 Detail+history only:** requirement detail page shows detail and
  history; no fake tabs for later-phase features.
- **ADR-8 Allowed transitions:** the requirement serializer exposes a read-only
  `allowed_transitions` list computed from `workflow.py` (empty when archived;
  for `on_hold`/`cancelled` it is `[status_before_pause]` when set).
- **ADR-9 Archive semantics:** category/room archive is unrestricted in
  Phase 3; archived categories/rooms are excluded from FK choices for new
  links but existing links keep rendering; requirement archive runs the
  registered archive-guard registry (empty in Phase 3, veto → 409).
- **ADR-10 Field rules:** `quantity` required `Decimal(12,3) > 0`;
  `estimated_unit_cost` nullable `Decimal(12,4) >= 0` (decimal string in API);
  `sort_order` default 0, ordering `sort_order, name` for categories/rooms and
  `-created_at` default for requirements; transition `reason` optional ≤500
  chars, stored on the status event only (never in audit metadata);
  `allow_multiple_selections` freely PATCHable in Phase 3 (no decisions yet);
  duplicate category name (case-insensitive, non-archived) → 400 service
  pre-check, DB race → 409. Unit enum: `each, metre, square_metre,
  cubic_metre, litre, kilogram, hour, day, set, box, pack, other` (plan names
  the field but not values; simplest secure closed set).

## Consequences
Workflow table encodes every row of plan §4.3 including the ordered →
on_hold/cancelled active-order-line condition (no purchasing app in Phase 3,
so the check is vacuous until Phase 8/9 registers it via the guard/table).

## Addendum — independent Phase 3 review fixes (2026-12-14, F1–F8)

- **F1 Archived retrieve:** `retrieve`/`history` actions no longer exclude
  archived rows in `_archived_filter()`; `selectors.visible_to()` alone
  governs visibility (archived categories/rooms/requirements excluded for
  external members → 404; internal members with `project.view` may retrieve
  an archived item and restore it with `catalog.write`). Lists still exclude
  archived by default. Permission-matrix expectations unchanged (matrix
  detail routes use non-archived objects).
- **F7 Purchasing guard removed:** the speculative
  `apps.get_model("purchasing", ...)` lookup in `transition_requirement`
  (which also wrongly treated `draft` orders as active for the
  ordered → on_hold/cancelled condition) is removed. Phase 3 transitions
  are governed purely by `workflow.MANUAL_TRANSITIONS`; Phase 8 registers
  the active-order-line guard (see `docs/IDEAS.md`). This supersedes the
  "check is vacuous" wording above.
- **F4 Backfill reverse:** `0002_backfill_default_categories.reverse_backfill`
  is now an intentional no-op (see migration comment): the previous
  name-based delete across all projects could delete user-created
  categories sharing a default name.
- **F5/F6:** restore services honour the archived-project guard; category
  update/restore map `IntegrityError` from the functional `Lower(name)`
  unique to 409 `Conflict`, like create.
