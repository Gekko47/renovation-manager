# Ideas

Post-v1 ideas live in plan section 17. Nothing here is implemented in Phase 0.

- **More from photos:** suggestions from photos are built (ADR 0068). Not built: matching a photo to
  an existing alternative, filling in specifications, and languages other than English.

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
- **DB-level append-only triggers for `OfferPrice`/`OptionStatusEvent`
  (Phase 6 review minor, not fixed in code):** both are append-only by
  service discipline only (no update/delete endpoints); add PostgreSQL
  triggers like the audit log's if defence-in-depth is wanted.
- **`current_prices_for_offers` streaming (Phase 6 review minor):** the
  selector streams all price rows for the given offers to pick the latest
  per offer; bound/stream it (e.g. window function) before Phase 10/11
  budget/export volumes make it matter.
- **Per-offer price-history fetching (Phase 6 review minor, acceptable v1):**
  the option-detail UI fetches price history per offer (N requests); batch
  or embed when offer counts grow.
- **Standalone options index route (Phase 6 review minor):** options are
  reached via requirement detail / direct URL only; add a project-level
  options index if cross-requirement browsing is wanted.
- **`PhotoGallery` link-target controls for `product_option`/`offer`
  (Phase 6 review minor):** the files-library link controls do not yet offer
  product-option/offer targets (option detail embeds its own galleries);
  unify when the media UI is next touched.
- **Supplier-select `internal.view` future-proofing (Phase 6 review minor):**
  the offer form's supplier select assumes `catalog.write` implies
  `internal.view` (true for every current role); gate the query explicitly
  if a future role breaks that assumption.
- **Operator egress appliance/proxy path for NAS hosts (Phase 8, S41):** hosts
  whose OS restricts or resets `iptables`/`DOCKER-USER` rules (for example some
  NAS platforms) cannot enforce the documented host-level egress isolation. A
  future optional egress-proxy/gateway topology or pre-flight OS compatibility
  check could give those operators a portable network-layer control; until then
  the app-level SSRF client stays primary and the limitation is documented in
  `docs/NETWORKING.md`/`docs/BLOCKERS.md`.
- **Automatic release-tag/evidence verification (Phase 8 note):** `make
  release-verify` runs in the release workflow on tag pushes; a future
  post-release verification artifact could capture cosign/Trivy/SBOM evidence
  for an operator dashboard, but no telemetry or third-party service should be
  added to the app.

- **Opt-in SMTP through an operator relay (ADR 0063):** a `compose.smtp.yaml`
  overlay for automatic invitation and password-reset email. Not built.

- **A trained model that recognises products (ADR 0070):** a second opinion for photos without a label, behind
  `rank_places`. SigLIP 2 base named the right kind in its first three for 30 of 39 photos. Try it against
  photos the household already confirmed before adding it. Not built.

- **TypeScript 7 (ADR 0074):** upgrade from 5.9 once `typescript-eslint` supports 7. ESLint is
  already on 10; the plugin is the blocker. Check its supported TypeScript range.
