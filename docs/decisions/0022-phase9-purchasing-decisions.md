# ADR 0022 — Phase 9 purchasing decisions (A1–A15)

Status: accepted (2026-12-14). Source: expert plan review resolutions A1–A15, binding for Phase 9.

## Context

Phase 9 adds the `purchasing` app (layer 8), core idempotency, requirement
status propagation from orders/deliveries, and the frontend orders feature.
Phase 8 left seams: `decision_in_use` registry, requirement/supplier archive
guards, media `purchase_order` target type, currency lock auto-detection.

## Decisions

- **A1** Extend `SYSTEM_TRANSITIONS` in `requirements/workflow.py`:
  `approved`/`ready_to_purchase` → `ordered`; `ordered` →
  `partially_delivered`/`delivered`; `partially_delivered` →
  `delivered`/`ordered`; `delivered` → `partially_delivered`; `ordered` →
  `approved`/`ready_to_purchase` (cancel). Correction reverses are
  service-only; no correction endpoint in v1. Purchasing calls the existing
  system-transition service, never sets requirement status directly.
- **A2** Cancel return status is derived from the latest
  `RequirementStatusEvent` `from_status` into `ordered`; no new field.
- **A3** Receive threshold: approved qty = sum of approved-decision
  quantities for the requirement; received = sum of `quantity_received`
  over received deliveries on non-cancelled orders; 0 → `ordered`, part →
  `partially_delivered`, all → `delivered`.
- **A4** `PurchaseOrderLine.currency` (offer current price else project
  currency); freeze effective `tax_rate` (line override or project default
  at creation) and `tax_basis` on the line; totals exclude foreign lines
  and return the foreign count.
- **A5** Offer on a line must belong to the decision option, be
  non-archived, same project, supplier == order supplier, else 400. Offer
  without current price, or no offer, requires manual `unit_price`/`tax_basis`.
- **A6** `quantity_expected > 0`; sum expected over scheduled+received per
  order line ≤ line quantity; one `DeliveryLine` per order line per
  delivery; receive is one-shot (2nd → 409); partial received < expected
  allowed; received deliveries cannot be cancelled.
  Addendum (2026-12-15 review fix): `schedule_delivery()` counts
  `quantity_received` (not expected) for received deliveries, so a partial
  receipt frees the unreceived remainder for a later delivery; the
  receive-side cumulative cap + 409 `over_received` remains intact.
- **A7** Reference `PO-0001…` generated under the project-row lock in
  `create_order`; unique-per-project constraint as backstop.
- **A8** Idempotency: `request_hash` = SHA-256 of canonical JSON body; store
  only 2xx responses in the same transaction; replay verbatim (incl.
  place); concurrent duplicate → 409 `idempotency_conflict`;
  missing/oversized key → 400.
- **A9** `decision_in_use` = any line on a non-cancelled order (draft
  included); requirement archive blocked by draft/ordered/
  partially_delivered lines; supplier archive blocked by
  draft/ordered/partially_delivered orders.
- **A10** Audit events: `order.created`, `order.placed`, `order.cancelled`,
  `order.line_changed`, `order.updated`, `delivery.scheduled`,
  `delivery.received`, `delivery.cancelled`. Metadata ids/enums/amounts only.
- **A11** `GET purchase-orders/approved-items/` returns approved decisions
  with remaining qty + price defaults, `orders.view`-gated; create
  re-validates server-side.
- **A12** `actual_total` editable via PATCH only in
  ordered/partially_delivered/delivered, `orders.write`, audited
  `order.updated`; totals report computed and effective total distinctly.
- **A13** Dashboard upcoming deliveries minimal: scheduled,
  `expected_on ≥ today`, `orders.view`-gated, S05-tested.
- **A14** `DeliveryLine` gets a direct project FK.
- **A15** Requirement manual-transition guard registry in
  `requirements/workflow.py` (`ordered` → `on_hold`/`cancelled` only with
  no active lines); purchasing registers from `ready()`. Same pattern for
  the supplier guard.

## Consequences

Purchasing is layer 8 (between dashboard 11 and decisions 7 in the
import-linter contract, renamed `phase9-layers`). All writes go through
services in `transaction.atomic()` with audit in the same transaction.
Lock ordering: order row → requirement rows sorted by id → decision rows
sorted by id; never invert the decisions lock order
(requirement → decision → option).
