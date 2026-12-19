# ADR 0055 — UX revision: app shell, store-first/room-first flows, design system and decision-log reconciliation

Status: Accepted (2026-12-19).

## Context

The UX and visual revision plan (`docs/plans/renovation-manager-ux-revision-plan.md`)
and the decision log (`docs/plans/renovation-manager-decision-log.md`) were
written against an ADR 0040/pre-consolidation snapshot. The repository has since
completed Consolidation Phases 0–8 (static-export single origin, Procrastinate
queue, combined `app` runner, image-only media, final security register S01–S45,
ADRs through 0054).

On 2026-12-19 the owner answered the open implementation-plan questions and
instructed that all UX changes follow
`docs/plans/renovation-manager-ux-implementation-plan.md` (the implementation
plan). The consolidation plan and ADR 0041 remain authoritative for architecture,
security and process where they conflict with the legacy plan or the library of
decision-log requests.

## Decision

Adopt the implementation plan as the UX scope and execution plan, with these
recorded decisions:

- **Phases/order:** U0–U10 plus committed phase **U5B** (durable queued uploads,
  E7; ADR 0058). Work proceeds phase by phase with PostgreSQL `make ci`,
  schema/migration/layer/register/e2e/security gates, observed/unobserved
  honesty, and `docs/PROGRESS.md`/`CHANGELOG.md` updates.
- **Shell and URLs:** one persistent app shell with route groups
  `(auth)`/`(app)`, shared header/side drawer/sidebar/bottom tabs, breadcrumbs
  built from route metadata plus cached query data, and a single
  `<main id="main-content">` preserving the skip link. All existing URLs and the
  current **30 route shapes** in `frontend/src/lib/route-table.json` are
  preserved; no server-side redirect is added and `/` is a client-side
  auth-aware redirect. This supersedes the “Project tools” disclosure and
  project-list-first parts of ADR 0040; ADR 0040’s rooms-first intent is
  retained for desktop.
- **Two entry flows:** phone (<768 px) defaults to Stores/visits for members
  with `internal.view` (otherwise Rooms); desktop defaults to Rooms; external
  members land on Approved selections. Entry is capability- and role-aware and
  remembered per device without overriding deep links.
- **External navigation:** preserve ADR 0025’s capability-driven external
  navigation (Overview, Rooms, Approved selections, Files, Schedules, optional
  Budget/Orders) under the new shell. The UX revision plan’s reduced ext-only
  statement is not adopted. This was an unaddressed question, resolved as the
  plan’s secure default per owner decision 1 (`default accepted`).
- **Invitations:** keep the current accept → login-with-`next` step (no session
  is started by the public accept POST) and update AuthLayout/copy. This is the
  secure default accepted under owner decision 1.
- **Projects and progress:** add read-only caller role (`my_role`) to project
  list responses for role badges; show progress on the Continue card for the
  last-opened project and keep row progress out of scope (bounded follow-up if
  needed). New project creation remains gated by `User.can_create_projects` and
  the UI hides it when false (`default accepted` for A2).
- **Locale defaults:** use browser `Intl` locale/timezone defaults with a small
  static locale→currency mapping and server-settings fallback. No external IP
  geolocation or third-party lookup is added (owner decision 6; B11 resolved).
- **Schedule sharing (A3):** keep the current editor capability for schedule
  sharing (`schedules.issue` / `shared_with_external`). Do **not** restrict
  sharing to owner-only (owner decision 5; Q-12 resolved); document the rule in
  `docs/UX_GUIDE.md` and do not change the capability matrix/S04/S05 tests.
- **Design defaults:** owner decision 1 accepts the plan defaults — palette
  plaster/blueprint/tape, Archivo variable, `lucide-react`, tokens/contrast
  tests, design gallery checkpoint, default landing, bottom tabs, three-step
  first-run wizard, auto-open lone project, room-type swatches, web manifest and
  print stylesheet, plus the plan’s G/H defaults. The U1 gallery remains a review
  checkpoint; owner-requested changes are applied before U2. H/ops items remain
  operator/separate workstreams.
- **OCR:** approved per owner decision 2 and ADR 0056 (feature-off default,
  owner/operator enablement after evaluation, sandboxed local Tesseract default,
  existing `app` worker/`default` queue, retention redaction, S46–S49 register
  lockstep).
- **HEIC:** approved policy per owner decision 3 and ADR 0057 — keep
  JPEG/PNG/WebP; HEIC requires a separate ADR/S28 change; document the iPhone
  JPEG conversion flow.
- **Durable queued uploads (E7):** required per owner decision 4 and ADR 0058,
  committed as phase U5B (bounded device IndexedDB queue, no service worker/full
  offline, idempotent capture writes, explicit retry/discard/status, privacy
  rules).
- **Auth policy:** C1/C2/C4 and offline-only breach-check approach approved per
  owner decision 8 and ADR 0059; implemented in pre-launch workstream W1 with
  concrete scope/acceptance, not silently inside UX phase code.
- **Tag/release gate:** per owner decision 7 and ADR 0060, commit each UX phase
  but create **no git tags at intermediate UX phases (U0–U9)**. Execute one
  post-UX tag/release step only after U10 gates/owner review are recorded; exact
  version/tag and public visibility/registry/multi-arch/licence decisions remain
  owner/release decisions at that time. Never move/delete legacy `phase-15` or
  `v1.0.0-rc1`; no history rewrite.
- **Decision-log reconciliation:** ADR 0041 wins on F1/F8; E7 is committed in
  U5B; C1/C2/C4 are approved for W1; C7 is ADR 0057; A3 keeps current editor
  sharing; B11 uses browser `Intl`; F9 uses pinned dependencies; G/H defaults are
  accepted as above. Items outside the UX plan (D6/D7/E5/E6, B7/B8/B9, F4,
  X1–X8, operations) remain separate/future workstreams and are not silently
  folded into UI work. Q-01–Q-19 are resolved by §2 of the implementation plan;
  only B9 licensing and post-UX release/visibility/version details remain
  explicit owner/release decisions (Q-18).

## Consequences

- `docs/plans/renovation-manager-ux-implementation-plan.md` is updated with the
  owner answers, accepted defaults, U5B, resolved open questions and updated
  traceability.
- `docs/UX_GUIDE.md` and `docs/ux/BASELINE.md` record the U0 markdown artifacts
  (terms/tokens/components/preferences/policies and selector/route inventory).
- No application code, tests, migrations, schema or configuration were changed
  by this decision. U0-T1 (`visual-baseline.spec.ts`/reference images) and
  U0-T2 (`docs/ux/METRICS.md` measurement) remain for implementation, followed
  by U1 onward.
- Supporting ADRs: 0056 (OCR), 0057 (HEIC), 0058 (durable queued uploads),
  0059 (auth policy/offline breach check), 0060 (post-UX tag/release gate).
- Remaining explicitly out-of-scope owner decisions are repository licensing
  (B9) and the post-UX exact version/tag/public visibility/registry/multi-arch
  choices at the ADR 0060 release step; they are not defaulted. No verification
  commands were run by this documentation task.
