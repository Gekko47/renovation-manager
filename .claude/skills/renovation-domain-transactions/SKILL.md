---
name: renovation-domain-transactions
description: Implement Renovation Manager money/tax, decisions, purchasing and budget rules (§4.3-4.4) — Decimal-only core/money.py, approval concurrency with row locks, PO/delivery status propagation, server-side budget calculation, idempotency keys, product snapshots. Use for Phases 6, 8, 9, 10 and any money/status change.
---

# Domain transactions: money, decisions, purchasing, budgets

Plan: §4.3 state machines, §4.4 business rules, §4.5 audit events. Condensed rules:
[references/business-rules.md](references/business-rules.md). Source of truth is the plan.

## Money (`core/money.py`, Phase 0 ✓ — extend, never bypass)

- `Decimal` only; unit prices `(12,4)`, amounts `(14,2)`, quantities `(12,3)` > 0; API decimals
  are strings. `quantize_money` (2dp, `ROUND_HALF_UP`), `convert()` between tax bases,
  line total = round **once** after multiply+convert; rate = line `tax_rate` ?? project default.
- Display/budget in project `price_basis`, always labelled inc./ex. tax. Foreign-currency
  prices: stored/shown, excluded from totals, counted in `foreign_currency_prices`. No FX in v1.
- Option unit price = current price (latest `(captured_on, created_at)`) of `preferred_offer`
  if in project currency, else "unpriced". First offer auto-becomes preferred.

## Decisions (Phase 8) — the concurrency-critical slice

- `propose/approve/decline/revoke` in `decisions/services.py`, one transaction each.
  `approve`: lock requirement row (`select_for_update`); exclusive requirement supersedes the
  current approved decision (blocked 409 `decision_in_use` if a non-cancelled order line
  references it — stubbed in Phase 8, real in Phase 9); set option `approved`, requirement
  `approved`; audit. Partial uniques enforce one approved per exclusive requirement and one
  proposed/approved per (requirement, option). Prove with a two-thread test (S16).
- Option `approved` is set/cleared **only** by the decision service. Rejecting an option with a
  proposed decision auto-declines it. Every status change writes its status-event row.

## Purchasing (Phase 9)

- Create only from `approved` decisions; per-decision quantity cap across non-cancelled lines;
  defaults from the chosen offer's current price (overridable); `product_snapshot` (schema v1)
  frozen at creation — later product edits never change an order line.
- `place` (≥1 line, `Idempotency-Key` required) → requirements `ordered`; `cancel` returns them
  to `approved`/`ready_to_purchase` when no other active lines. Lines editable only in `draft`
  (removal audited — the one hard-delete exception besides assets).
- `receive`: over-receipt → 409 `over_received`; recompute order (`partially_delivered`/`delivered`
  are derived, never manual) and requirement statuses from received totals vs approved quantity.
- Register requirement/supplier archive guards here (Phase 3 registry, real guards now).

## Budgets (Phase 10) — server-side only (`budgets/selectors.py`)

- Each requirement quantity counted exactly once: ordered portion (lines on ordered+ orders) →
  approved remainder × unit price → estimated only if no approved decision and no ordered lines.
  Unpriced increments `unpriced_requirements` and adds 0. Summary fields per §4.4 table
  (`planned/estimated/approved/committed/actual/forecast/remaining/…`); `unallocated` (delivery
  charges + actual-vs-computed diffs) only in project scope. Category/room allocations are
  independent views of the same spend — never add them together. "No room" bucket required.
- Test as a scenario table (estimate-only, approved-only, partial/full order, actual override,
  delivery charge, mixed tax bases, foreign currency, cancelled/archived, multi-selection)
  plus one query-count test. Never compute totals in the frontend.

## Cross-cutting

- Idempotency (`core/idempotency.py`, Phase 9): required on PO create/place and revision issue;
  same key+body replays, different body → 409 `idempotency_conflict`, missing → 400 (S17).
  Keys purged after 48h by the periodic `purge_idempotency_keys` task.
- All multi-record changes in `transaction.atomic()` services with audit events (§4.5);
  ordinary edits last-write-wins, invariant operations lock rows.
