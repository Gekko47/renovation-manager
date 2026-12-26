# Business rules condensed (§4.3–§4.5)

## State machines (one table in `workflow.py` each; test every ordered pair)

- **Requirement:** pre-decision group (`to_research…awaiting_decision`) freely inter-transition +
  `on_hold`/`cancelled` (storing `status_before_pause`); `approved → ready_to_purchase|on_hold|cancelled`;
  `ordered → on_hold|cancelled` only with no active lines; `partially_delivered` system-only;
  `delivered ↔ installed`. System-only targets (`approved`, `ordered`, `partially_delivered`,
  `delivered`) rejected from manual `transition/` with 409 `invalid_transition`.
- **Option:** `candidate ↔ shortlisted`, `candidate|shortlisted → rejected` (reason optional),
  `rejected → candidate` (restore). `approved` only via decisions service.
- **Decision:** `proposed → approved|declined`; `approved → superseded|revoked`. Nothing else.
- **Purchase order:** `draft → ordered|cancelled`; `ordered → cancelled` only before any receipt;
  `partially_delivered`/`delivered` derived by the delivery service.

## Approval (§4.4)

`propose` needs `decisions.propose`; option must belong to the requirement, be non-draft,
not rejected/archived; quantity defaults to requirement quantity; pre-decision requirement →
`awaiting_decision`. `approve` needs `decisions.approve` (owner or editor+`can_approve`):
lock requirement, supersede current exclusive approval unless `decision_in_use`, set
option/requirement approved, audit. `revoke`: option → `shortlisted`, requirement →
`awaiting_decision`, blocked by `decision_in_use`. `decline`: option unchanged.

## Budget summary fields (§4.4)

`planned` (allocation) · `estimated` · `approved` · `committed` (ordered+ order totals incl.
delivery charge) · `actual` (Σ `actual_total`) · `forecast` = estimated + approved + Σ(actual ??
computed) over ordered+ orders · `remaining` = planned − forecast ·
`remaining_after_contingency` (project scope) · `unallocated` (project scope only, in forecast).
All in project currency/basis; foreign-currency prices excluded + counted.

## Audited events (§4.5)

`audit.record(project_id, actor, event_type, target_type, target_id, metadata)` inside the
change's transaction. Types: `project.*`, `membership.*`, `requirement.status_changed`,
`option.status_changed`, `decision.*`, `budget.allocation_changed`, `order.*`,
`delivery.received`, `revision.issued`, `asset.*`, `export.generated`, `import.requested`.
Metadata: ids, old/new enums, amounts — never notes/tokens/file contents.
