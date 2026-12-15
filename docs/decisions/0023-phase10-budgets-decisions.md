# 0023 — Phase 10 budgets decisions

Status: accepted (2026-12-15). Expert plan review APPROVE-WITH-FIXES; this ADR
pins resolutions B1–B8 (simplest secure option, plan §0.4) before coding.

## Context

Phase 10 adds the `budgets` app (layer 9) computing the §4.4 budget summary
server-side in Python `Decimal` (never SQL money aggregation, never float,
never frontend totals), plus `BudgetAllocation` rows at project/category/room
scope. Ambiguities in the plan table are resolved below.

## Decisions

- **B1 Universe.** Only non-archived, non-cancelled requirements count.
  Archived/cancelled requirements' order lines are excluded from *all*
  line-attributed figures including committed (a delivered-then-archived
  requirement on its own order contributes nothing).
  *Mixed-order clarification (review fix, 2026-12-15):* when one committed
  order contains both universe and non-universe lines, line figures stay
  universe-filtered, but order-level `delivery_charge`/`actual_total` are
  attributed in full to the project (via `committed`/`actual`/`unallocated`)
  because they are order-level amounts that cannot be split by line without
  inventing an allocation. The archived line's computed value is excluded;
  its share of the order-level actual/delivery may therefore be included.
  This preserves Σ(category forecasts) + unallocated = project forecast,
  pinned by `test_scenario_mixed_archived_active_order_pinned_attribution`.
- **B2 Approved remainder.** Per approved decision:
  `max(0, decision.quantity − ordered_qty) × option unit price`, summed.
  `ordered_qty` counts lines on `ordered|partially_delivered|delivered`
  orders only — draft lines are excluded (unlike purchasing
  `approved_items`, which counts draft for remaining-to-order). Quantity
  subtraction applies regardless of line currency.
- **B3 Foreign vs unpriced.** A foreign-currency preferred price increments
  `foreign_currency_prices` (per excluded foreign instance: per approved
  portion and per committed foreign line) and is excluded from totals — it
  is *not* unpriced (`option_unit_price` conflates the two, so its flag is
  not reused blindly). No preferred offer / no current price increments
  `unpriced_requirements` once per distinct requirement.
- **B4 Estimated portion.** `estimated_unit_cost` has no currency/basis, so
  it is treated as project currency + project basis:
  `quantize(quantity × cost)` with no `convert()`. Estimated applies only
  when the requirement has no approved decision and no ordered (committed)
  lines; an unpriced approved portion adds 0 and never falls back to the
  estimate. Null estimate adds 0 and increments `unpriced_requirements`.
- **B5 Attribution.** Category/room rows use line-attributed *computed*
  totals only (excluding delivery charges and actual-vs-computed
  differences). `actual` is project-only (null in category/room rows, never
  pro-rated). `unallocated` is project-only =
  Σ delivery charges of committed universe orders +
  Σ (`actual_total − computed_total`) for orders with an actual total.
  Hence Σ(category forecasts) + unallocated = project forecast.
  `committed` is always the computed total (lines + delivery), never the
  effective/actual total. For mixed orders (see B1 clarification) the
  computed total uses universe lines only, while delivery/actual are the
  full order-level amounts, so the identity still holds.
- **B6 Allocation constraints.** Three partial unique constraints (one per
  scope; a plain unique would fail on PostgreSQL NULLs), DB CHECKs plus
  service validation: amounts ≥ 0, contingency project-scope only,
  scope/category/room immutable after creation, no archive/delete.
- **B7 Gating.** `budget.view` alone gates the summary, including external
  members with `can_view_budget` regardless of `prices.view`. Allocation
  `notes` are internal-only and stripped for external members.
  `visible_to` is the plain project queryset.
- **B8 Audit.** `budget.allocation_changed` audit metadata carries only
  ids, scope and old/new amounts — never notes.

## Consequences

- No `Idempotency-Key` on allocations (only PO create/place and revision
  issue require it); no S16/S17 for budgets.
- Creating the first allocation auto-activates the existing project
  currency/basis lock (`projects/services.project_currency_locked` already
  probes `budgets.BudgetAllocation`).
- No budget export/history/FX in Phase 10 (Phase 11 / ideas only).
