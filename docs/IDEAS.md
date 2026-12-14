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
- **Media target filter / pagination UI (Phase 4 review, accepted v1 limit):**
  `useAssetsForTarget` in `frontend/src/features/media/hooks.ts` fetches
  `limit=200` assets and filters client-side by link, so a room/requirement
  whose assets fall beyond the first 200 (newest-first) will appear empty in
  the gallery. Proper fix: a server-side target filter (e.g.
  `?target_type=&target_id=`) and/or paginated gallery UI. Accepted v1 limit
  until then; see `docs/PROGRESS.md` Phase 4 verification.
- **Duplicate-link race hardening (Phase 4 review L6):** concurrent duplicate
  `AssetLink` creation can surface a 500 (integrity error) instead of 409.
  Map the race to 409 `Conflict` in a future hardening pass.
