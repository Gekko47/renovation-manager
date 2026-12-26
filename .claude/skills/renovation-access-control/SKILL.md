---
name: renovation-access-control
description: Enforce Renovation Manager access control — capabilities (§5.1), external-member visibility/redaction (§5.2), 401/403/404 policy, project-scoped fields, permission-matrix and S02-S05/S09/S10/S18 tests. Use for every endpoint, membership/invitation change, and Phases 2, 3, 5-12 reviews.
---

# Access control and external visibility

Plan: §5 (roles/capabilities, external visibility, enforcement), §11.2 register.
Full capability table and visibility rules: [references/capabilities-and-visibility.md](references/capabilities-and-visibility.md).

## Rules that apply to every endpoint

- Default deny (`IsAuthenticated`). Public set is exactly §5.3 (auth csrf/login/mfa/reset,
  invitation token endpoints from Phase 2, health live/ready) — a registry test asserts it.
- Project-scoped URLs only: `/api/v1/projects/{pid}/…` via `ProjectScopedViewSet`;
  querysets from `selectors.visible_to(member)`; membership resolved per request, never cached.
- Declare `capability_map` on every viewset/action; missing entry fails a system check.
  Capabilities live **only** in `projects/capabilities.py` — edit that one file to change a role.
- Error policy: anonymous → 401 · no active membership / wrong project / hidden from role → **404** ·
  visible but lacking capability → **403**. Revoked/expired membership denies the next request (S10).
- Serializers: explicit fields, never `__all__`; every project-owned FK is a
  `ProjectScopedPrimaryKeyRelatedField` (a scan test fails on plain related fields);
  `project`, `created_by`, service-controlled status/flags/roles are read-only.
  Services also verify same-project parents (S03) — serializer scoping alone is not enough.

## External members (builder/viewer)

- Redaction sets in `projects/visibility.py`: `INTERNAL_ONLY_FIELDS` (`internal_notes`) and
  explicit `PRICE_FIELDS`. The guard test introspects **every** serializer — a new field with
  `price|cost|amount|total|budget` in its name, or a `*notes*` field that is not shareable
  (`description`, `installation_notes`, `technical_notes`), fails until classified. Classify
  new fields in the same change; never bypass the guard.
- Visibility is status-based (`workflow.EXTERNAL_VISIBLE` in the owning app), so lower layers
  never import higher ones. External members never see: unapproved/rejected/draft options,
  visits, decisions list, audit, internal comments, supplier endpoints (403; supplier data only
  nested in a visible preferred offer), internal assets (shared only), prices/budget/orders
  without the per-member flags (`can_view_prices`, `can_view_budget`, `can_view_orders`).

## Tests (extend every phase)

- Permission matrix (`backend/tests/security/test_permission_matrix.py`): every project route ×
  owner/editor/builder/viewer/anonymous/non-member/revoked/expired. Undeclared route = failure.
  Phase 12 requires 100% route coverage.
- S02 cross-user isolation, S03 cross-project FKs, S05 redaction sweep (parametrised over
  roles × flag combinations in Phase 12), S09 invitation tokens (single-use, hashed, expiring),
  S10 revoke/expiry immediacy, S18 audit append-only. Name tests `test_sNN_…`.
- Invariants: at least one active owner per project; `can_approve` only for editors (owners
  always); archived projects read-only (writes → 409 `conflict`).
