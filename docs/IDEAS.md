# Ideas

Post-v1 ideas live in plan section 17. Nothing here is implemented in Phase 0.

- **Phase 8 purchasing guard (from Phase 3 review F7 / ADR 0016 addendum):**
  register the plan §4.3 "no active order lines" condition for
  `ordered → on_hold/cancelled` (active = order `ordered` or
  `partially_delivered`; `draft` counts only for archive/cancel guards)
  when the purchasing app exists, via the workflow guard registry — do not
  reintroduce a speculative `apps.get_model` string lookup in requirements.
- **Requirement history pagination (Phase 3 review note):** the history
  endpoint currently returns an unbounded list; paginate it (limit/offset
  envelope like other lists) when a later phase touches the endpoint.
