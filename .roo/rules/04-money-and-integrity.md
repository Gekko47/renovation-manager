# Money, history and integrity (always on, §4)
Money: Decimal only never float; unit prices DecimalField(12,4), amounts (14,2),
quantities (12,3)>0; API decimals as strings, frontend display-only via
lib/money.ts, totals from backend. quantize_money 2dp ROUND_HALF_UP; convert()
tax bases; round once at line level after multiply+convert; rate = line
tax_rate or project default. Display/budget in project price_basis labelled
inc/ex tax; foreign-currency prices shown, excluded from totals, counted
foreign_currency_prices; no FX v1. currency/price_basis read-only once any
price/allocation/order exists.
History append-only: archive never hard-delete (archived_at/by, hidden default,
restorable); exceptions only asset soft-delete, asset-link removal, draft PO line
removal (audited). Users deactivated/anonymised never deleted. Never edit audit
rows (PG trigger S18), OfferPrice, status events, issued ScheduleRevision snapshots
(trigger+snapshot_sha256) — corrections are new rows/revisions. Audit metadata
ids/enums/amounts only, never notes/tokens/secrets/files; security events to
accounts.SecurityEvent not audit log.
Transactions: multi-record writes in one transaction.atomic() service; invariant
ops (approve, place, issue, receive) select_for_update + partial uniques, two-thread
test where required (S16). Idempotency-Key required PO create/place + revision
issue: same key+body replay, different body 409 idempotency_conflict, missing 400
(S17). Ordinary edits last-write-wins. UTC timestamps, DateField calendar dates,
project tz display. Enums TextChoices in owning app mirrored by OpenAPI.
