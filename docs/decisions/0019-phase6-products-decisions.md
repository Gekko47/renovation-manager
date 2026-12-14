# ADR 0019 — Phase 6 products decisions (adopted expert-review decisions)

Status: adopted 2026-12-14 (expert code review verdict APPROVE-WITH-ADR-FIXES).
Scope: Phase 6 backend vertical slice only (`products`, layer 6). No frontend,
no commit/tag in the implementing subtask.

## B1 Capabilities

Options/offers/comparison list+retrieve = `project.view` with
`selectors.visible_to` filtering (external → approved only, hidden → 404);
all writes/status/preferred/archive/restore = `catalog.write`; price-history
list = `prices.view`; price create = `catalog.write`. Every viewset declares
`capability_map` (missing entry = system-check error, existing harness).

Note on ordering: `ProjectScopedViewSet.initial()` checks capability before
queryset visibility, so an external member lacking `prices.view` gets 403 on
the price list (visible-but-lacking-capability), while an external member
with `prices.view` on a non-approved option gets 404 via `visible_to`.
Comparison is `project.view`; the price block inside it is omitted entirely
for externals without `prices.view` (B5).

## B2 Nesting

- Options CRUD + `status`/`archive`/`restore`/`preferred-offer` actions under
  `/projects/{pid}/options/`.
- Offers nested under `options/{option_id}/offers/` (list/create/retrieve/
  patch/archive/restore).
- Prices nested under `offers/{id}/prices/` (list/create only, append-only,
  no update/delete).
- No PUT, no DELETE anywhere in Phase 6.

## B3 option_counts on requirement representation

Computed in requirements selectors via a guarded lazy app-registry model
lookup (`apps.get_model("products", "ProductOption")` inside a try/except
`LookupError`), never an import of `products` from `requirements` (layering:
requirements is layer 5, products layer 6). One annotated query over the
requirement queryset (no N+1). External members get approved-only counts;
drafts and archived options excluded. Shape: `option_counts` =
`{"candidate": n, "shortlisted": n, "rejected": n, "approved": n}` (all four
keys always present). For external members non-approved counts are 0 (only
approved is counted/visible).

## B4 Preferred offer

- First offer auto-preferred inside the offer-create transaction under the
  option row lock (`select_for_update` on the option).
- Archiving the preferred offer is rejected 409.
- Supplier/branch archive does not cascade to offers, but an archived
  supplier/branch is excluded from new-offer FK choices
  (`ProjectScopedPrimaryKeyRelatedField` already excludes archived targets;
  services re-verify).
- `set_preferred_offer` verifies same project, same option, non-archived
  offer (and non-archived option).

## B5 Comparison

`GET /projects/{pid}/requirements/{id}/comparison/` (404 for external when
the requirement is not `EXTERNAL_VISIBLE` — enforced by requirements
`visible_to`).

Per option:

- raw current price: `amount` (4dp string), `currency`, `tax_basis`,
  effective `tax_rate`, `captured_on`, `valid_until`, `source`;
- converted unit price: tax-basis conversion only via `core.money.convert`
  (never currency conversion), quantized 4dp;
- `line_total` via `core.money.line_total` using the requirement quantity
  (2dp, round once);
- `unpriced=true` when no preferred offer OR no current price OR current
  price currency != project currency. Foreign-currency amounts are shown
  labelled, excluded from totals (converted/line_total are null when
  unpriced for currency reasons; the raw block still shows the amount).

External: approved only, preferred offer only, price block omitted entirely
without `prices.view`. Ordering: approved, shortlisted, candidate, then
created; rejected excluded unless `?include_rejected=true`; drafts always
excluded. Response also carries requirement id/name/quantity/unit,
project currency + price_basis, and `foreign_currency_prices` count.

## B6 Workflow

`workflow.py` single table. Manual allowed exactly:
candidate→shortlisted, shortlisted→candidate, candidate→rejected,
shortlisted→rejected, rejected→candidate. Approved is system-only (Phase 8
decisions): every manual transition to/from approved = 409
`invalid_transition`; self-transitions rejected; archived option transitions
rejected (internal 409, external 404 via `visible_to`). Auto-decline of
proposed decisions is a documented stub until Phase 8 — no speculative
cross-app code.

## B7 Drafts

Create requires a requirement unless `is_draft=true` explicit; DB CHECK
`requirement_id IS NOT NULL OR is_draft`. Drafts invisible to externals,
excluded from comparison/`option_counts`, cannot change status until
completed (the Phase 13 completion endpoint is NOT built now).

## B8 Audit

New events in `backend/apps/audit/events.py`: `option.created`,
`option.updated`, `option.archived`, `option.restored`,
`option.status_changed`, `offer.created`, `offer.updated`, `offer.archived`,
`offer.restored`, `offer_price.created`, and preferred-offer change events
(`option.preferred_offer_changed`, also emitted on first-offer
auto-preferred). Metadata ids/enums/amounts only; rejection/transition
reason ONLY on the `OptionStatusEvent` row, never audit metadata.

## M3 OfferPrice validation

`amount` Decimal(12,4) ≥ 0; `tax_rate` Decimal(5,2) nullable 0–100
(null = project default); `currency` 3-letter ISO upper-cased;
`valid_until` ≥ `captured_on`; `source_reference` capped at 200 chars.
An expired-by-`valid_until` price is STILL current (current = latest
`captured_on`, then `created_at`) — plan followed literally.

## M4 Specifications

JSON list ≤ 50 entries, strict `{name, value, unit?}` keys, name/value
required non-blank trimmed strings ≤ 200, unit optional ≤ 200, reject
non-list/non-dict/extra keys with 400.

## M5 Dimensions

Decimal(12,3) ≥ 0 nullable; `dimension_unit` enum mm/cm/m/in default mm;
no implicit conversion anywhere.

## M6 Requirement status

No automatic requirement-status change in Phase 6; options may be added to
non-archived requirements in any status.

## M7 Media hooks

Register `product_option` and `offer` targets from products
`AppConfig.ready()` (suppliers precedent): `product_option` external-visible
only when approved, non-draft, non-archived and its requirement
external-visible; `offer` visible only when it is the preferred offer of
such an option. Link/unlink requires `catalog.write` per ADR 0017 (existing
media capability handling unchanged).

## M9 GTIN/barcode

Digit strings of length 8/12/13/14 must pass the GTIN check digit; otherwise
printable ≤ 64 accepted; blank allowed; trimmed. (Lengths other than
8/12/13/14 that are all digits fall under "otherwise printable ≤64" only if
they are not claimed GTIN lengths — implemented literally: all-digit strings
of length 8/12/13/14 are check-digit validated; any other printable string
≤64 is accepted.)

## M10 product_url

http(s) only, ≤ 500, stored never fetched.

## m2 Option list

Search name/manufacturer/model_number/sku/barcode only (never
`internal_notes`); default ordering `-created_at`; filters requirement,
status, `include_rejected` (default false), archived.

## m3 Double-archive / restore-of-active

= 409 (both archived states included in archive/restore querysets, suppliers
views precedent).

## m5 Idempotency / concurrency

No Idempotency-Key in Phase 6. Row locks on status/preferred/first-offer;
ordinary edits last-write-wins.

## m7 Currency lock

First `OfferPrice` creation makes project `currency`/`price_basis` PATCH
409 via the existing `projects.services.project_currency_locked` probe
(guarded `apps.get_model("products", "OfferPrice")`); verified by test once
the app exists.
