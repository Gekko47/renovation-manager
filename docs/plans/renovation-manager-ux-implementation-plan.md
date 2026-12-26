# Renovation Manager — UX Revision Implementation Plan

> **Reference only (2026-12-26).** The remaining work and its order are in [`completion-plan.md`](completion-plan.md) (ADR 0064). Phases U0–U2 are built. The detail for later phases still applies where the completion plan does not change it.

Status: owner decisions applied (2026-12-19) — no application code, tests,
configuration, migrations, OpenAPI schema, package files or existing repo docs
were modified by this planning task. Markdown plan/ADR/U0 guide artifacts were
created or updated as recorded in §2 and §10.
Prepared: 2026-12-19.
Reviewed baseline: repository working tree at the start of this planning task
(Consolidation Phases 0–8 complete in the tree; post-ADR 0054; UX revision plan
and decision log reviewed against the actual code). Owner answers received
2026-12-19 and applied in §2; supporting ADRs are `0055`–`0060`.

Sources and precedence:

1. `AGENTS.md` and `.roo/rules/*` (repo conventions; process precedence).
2. `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` and
   `docs/decisions/0041-consolidation-owner-decisions.md` (consolidation source
   of truth and ownership decisions; these win over the legacy
   `docs/IMPLEMENTATION_PLAN.md`, which carries a supersession marker).
3. `docs/PROGRESS.md`, `docs/ARCHITECTURE.md`, `docs/API.md`, `docs/TESTING.md`,
   `docs/SECURITY.md`, `docs/DATA_MODEL.md`, `docs/DEPLOYMENT.md`, Compose
   files, `Makefile`, and the implementation itself.
4. `docs/plans/renovation-manager-ux-revision-plan.md` (the requested UX design
   and phase scope).
5. `docs/plans/renovation-manager-decision-log.md` (owner decisions, owner
   "Your call" answers, defaults and future ideas).
6. Referenced ADRs, especially 0025 (external access), 0026 (capture),
   0040 (rooms-first; partially superseded by ADR 0055), 0041 (consolidation
   owner decisions), 0042 (image-only), 0043 (trusted proxy), 0044
   (release/bootstrap), 0045 (backup/retention), 0046 (Procrastinate), 0047
   (Phase 5 remediation), 0048/0049 (static export), 0050 (combined runtime),
   0051 (egress/RC2), 0053 (dev startup), 0054 (Trivy allowlist), and the
   owner-decision ADRs `0055` (UX revision), `0056` (OCR), `0057` (HEIC
   policy), `0058` (durable queued uploads), `0059` (auth policy/offline
   breach check) and `0060` (post-UX tag/release gate).

No verification command in this plan was executed by the planning task. Each
"verification" item is a command or target to run when the phase is implemented.
Owner decisions received 2026-12-19 are applied in §2: explicit owner answers
are marked "Owner decision", and remaining unspecified questions use the
plan's stated secure default and are marked "default accepted" (not silently
dropped). `docs/UX_GUIDE.md` and `docs/ux/BASELINE.md` record the accepted U0
markdown artifacts; U0 code/test/metric steps remain for implementation.

---

## 0. Purpose, scope and non-goals

### 0.1 Purpose

Implement the UX and visual revision described in
`docs/plans/renovation-manager-ux-revision-plan.md`, reconciled with the
decision log and with the repository's actual post-consolidation architecture
and security model. The work replaces the current page-by-page navigation and
basic visual system with one app shell, store-first and room-first entry paths
onto the same records, quick-add sheets, a consistent design system, and an
explicitly gated OCR suggestion workflow, while preserving every existing URL,
project scope, capability check, external-member redaction rule, money rule,
append-only history rule and security control.

### 0.2 Scope

- UX phases U0–U10 from the UX revision plan, including required additive
  backend read models, permission-catalogue updates, schema regeneration,
  security-register coordination and tests.
- Reconciliation of the UX plan and decision log with the current codebase,
  including the consolidation changes already landed (static export, single
  origin, Procrastinate queue, combined `app` runner, `importer`, image-only
  media, final security register S01–S45, and `v1.0.0-rc2`).
- Additive API and model work strictly needed by the UX flows (for example
  role on project list, unassigned requirements filter, where-to-buy read
  model, supplier overview, dashboard progress/due follow-ups, OCR and the
  queued-upload idempotency path).
- OCR suggestion workflow approved under ADR 0056 (feature off by default,
  owner/operator enablement, sandboxed processing, existing `default` worker,
  retention redaction, S46–S49 register lockstep) and durable queued uploads
  (E7) promoted into committed scope as phase U5B under ADR 0058.
- Owner-approved policy decisions for image formats/HEIC (ADR 0057), auth
  policy plus offline-only breach check in follow-up workstream W1 (ADR 0059),
  and the post-UX tag/release gate (ADR 0060; no intermediate UX tags).
- UX-adjacent owner decisions that can be implemented without changing the
  consolidation architecture: glossary, seeded lists, role-driven UI,
  preferences, invitation copy, print stylesheet, web app manifest. Current
  editor schedule-sharing capability is retained (A3, owner decision 5), and
  browser `Intl` locale/timezone defaults are used with no external IP lookup
  (owner decision 6).
- Documentation, ADR, test, OpenAPI and frontend-type updates required for
  every change.

### 0.3 Non-goals

- Do not change any existing route URL. The static-export route table currently
  has **30 route shapes** in `frontend/src/lib/route-table.json`, including
  `/change-password/` added by consolidation Phase 3B. The UX plan's "29
  routes" count is stale.
- Do not change the published-port, container, network or release topology
  unless a later phase explicitly records an ADR and updates S22/S39/S40 and
  Compose tests. The current topology is the single `app` image/runner, `db`
  and optional profile-gated `importer`.
- Do not reverse ADR 0041 decisions: PostgreSQL only, image-only uploads
  (JPEG/PNG/WebP), PDF generation removal, optional ClamAV with explicit
  `none`, single approved published app port, automatic backup retention only
  through the in-container verified path, legacy tags untouched, `v1.0.0-rc2`
  release-candidate naming.
- Do not add telemetry, third-party runtime calls, analytics, service workers,
  full offline mode, dark mode, user-chosen room colours, native apps, command
  palette, payment/accounting/marketplace features or a public marketing site.
  Durable queued uploads (E7) are committed scope under ADR 0058, but they are
  device-local pending uploads only: no service worker, background sync or
  full offline mode is added.
- Do not create git tags at intermediate UX phases (U0–U9); the post-UX
  tag/release step runs only after the approved UX scope is complete and its
  gates/owner review are recorded, per ADR 0060.
- Do not implement the future extensions in decision-log §4 (X1–X8) or the
  out-of-scope pre-launch/ops decisions in this UX implementation. Their
  disposition is recorded in §9 traceability.
- Do not add a project `LICENSE` file. A font licence file for the bundled
  typeface is a third-party font licence, not a repository project licence;
  the open question about a repository licence (decision-log B9) remains with
  the owner.
- This planning task does not implement, run `make ci`, run `make e2e`, start
  servers, install dependencies, commit or modify existing files.

### 0.4 Current baseline that the plan must respect

- **Static single-origin frontend:** `frontend/next.config.ts` uses
  `output: "export"` and `trailingSlash: true`. There is no Next proxy,
  route handler or `headers()` call. Django serves exported HTML/RSC/static
  assets (`backend/apps/core/spa.py`, `config/urls.py`,
  `apps/core/middleware.py`), substitutes a per-response CSP nonce from the
  `__CSP_NONCE__` placeholder (`frontend/scripts/inject-nonce-placeholder.mjs`,
  `prepare-dist.mjs`), and serves only known route shapes from
  `frontend/src/lib/route-table.json`. New routes must not be introduced
  casually; new `<script>` content must go through the existing build tagging
  (no inline scripts). `style-src 'self' 'unsafe-inline'` already permits
  Radix inline styles; `font-src 'self' data:` permits self-hosted fonts.
- **Static-export routing:** dynamic pages use
  `useRouteParams()` from `frontend/src/lib/route-params.ts` and server
  `layout.tsx` files with `generateStaticParams()` placeholders `_`. The
  existing `frontend/src/app/projects/[id]/layout.tsx` is a placeholder
  layout, not yet a provider. Any route-group move must preserve dynamic
  placeholder layouts and `route-table.json`.
- **Queue/cache/runtime:** Procrastinate 3.12 with `apps.core.tasking.task`,
  eager `TASK_ALWAYS_EAGER`, id-only enqueue-after-commit; queues `default`
  and `imports`; `AtomicDatabaseCache`; no Celery, Redis or beat. The `app`
  runner runs Gunicorn plus the `default` worker; `importer` consumes only
  `imports`. The default runtime service has no Node binary.
- **Media:** `apps/media/sandbox.py` + `sandbox_decode.py` already run a
  bounded child process with RLIMIT memory/CPU, wall timeout, pixel limits,
  EXIF/GPS stripping, single-frame restriction and display/thumb variants
  (`DISPLAY_MAX=1600`, `THUMB_MAX=400`). Images are re-encoded; quarantine
  bytes are deleted after processing. `purge_deleted_assets()` deletes bytes
  but retains rows, and revision-referenced assets are protected.
- **Security register:** canonical register is
  `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` §11.2, mirrored in
  `docs/SECURITY.md`, currently **S01–S45**. `scripts/check_register.py`
  enforces `EXPECTED_IDS` S01–S45 and `backend/tests/infra/test_check_register.py`
  currently asserts S46/S47 are unallocated/unexpected. Any new control ID
  requires named tests, both register rows, checker updates and self-test
  updates in the same commit.
- **Access control:** `ProjectScopedViewSet`, `capability_map` (system-checked
  by `apps/projects/checks.py`), `selectors.visible_to(member)`,
  `projects/visibility.py` (`INTERNAL_ONLY_FIELDS`, `PRICE_FIELDS`,
  `FLAG_FIELDS`, `SHAREABLE_NOTES_FIELDS`), permission-matrix route discovery
  in `backend/tests/security/test_permission_matrix.py` (undeclared route
  templates fail), full external sweep in
  `backend/tests/security/test_s05_full_sweep.py`, and serializer introspection
  in `backend/tests/security/test_visibility_guard.py`.
- **Test/tooling baseline:** frontend lines coverage gate 70% in
  `frontend/vitest.config.ts`; axe sweep in
  `frontend/tests/e2e/a-axe-sweep.spec.ts` uses explicit route lists at
  1280×900 and 360×740; e2e helper `frontend/tests/e2e/project-tools.ts`
  opens the current `Project tools` `<details>` disclosure; Playwright config
  is Chromium single-worker with `PLAYWRIGHT_BASE_URL` default
  `http://localhost:3000`. CI calls Make targets only; coverage gates must not
  be lowered.

---

## 1. Executive summary: current-state findings and key gaps

### 1.1 What already exists (verified)

- **ADR 0040 shell state is still present.** `ProjectShell` and `ProjectNav` in
  `frontend/src/features/projects/components/project-shell.tsx` render the
  `Project tools` `<details>` disclosure, duplicated mobile/desktop navigation,
  a metadata sentence with `·` separators, an "All projects" link, and
  duplicated Archive/Restore controls. Capability gating and the ADR 0025
  external variant are implemented in that component.
- **Repeated page wrappers.** Project pages repeat `<AuthGuard><main
  className="…"><ProjectShell>…` and use several width classes; the 30 route
  shapes are listed in `frontend/src/lib/route-table.json`. The root
  `frontend/src/app/layout.tsx` renders the skip link targeting
  `#main-content`; `a-axe-sweep.spec.ts` asserts the skip-link behavior.
- **Current forms/navigation are as described by the UX review, with some
  partial progress already:** native `<dialog>` creation already exists for
  room creation (`RoomCreateDialog`) and item creation in room detail
  (`RequirementCreateDialog`), visit creation, and `ConfirmDialog`; other
  creation forms are inline cards (`create-project-form.tsx`, list forms in
  `requirements.tsx` and `suppliers.tsx`). Inline editing remains in rooms,
  requirements, suppliers, visits, products and settings. `<select multiple
  size={4}>` remains in `visits.tsx`; many raw `<select>` elements remain.
- **Room and store types/seeded lists exist:** `RoomType` and `Room.room_type`
  in `backend/apps/requirements/models.py`; `SupplierType` and
  `Supplier.supplier_type` in `backend/apps/suppliers/models.py`;
  `DEFAULT_CATEGORIES`/`seed_default_categories()` in
  `backend/apps/requirements/services.py` (16 seeded categories, run by the
  project-created hook). No model change is needed for type chips.
- **Project fields exist:** `name`, `description`, `address`, `currency`,
  `price_basis`, `default_tax_rate`, `timezone`, `status` in
  `backend/apps/projects/models.py`. `create_project()` checks
  `actor.can_create_projects` (`apps/projects/services.py`), and creates an
  owner membership plus seeded categories.
- **Rooms/items support the record chain:** `Requirement.room` is nullable and
  writable through `PATCH /requirements/{id}/` (`RoomSerializer`/
  `RequirementSerializer`, `services.update_requirement`); requirements list
  filters `room`, `category`, `status`, `priority` and search; rooms/categories
  have create/edit/archive/restore endpoints.
- **Visits support store-first links:** `SupplierVisit` has required
  `supplier`, optional `branch`, `visited_on`, `internal_notes`, M2M
  `requirements` and `options`, plus `VisitAction`; `SupplierVisitViewSet`
  filters by `supplier`, `requirement`, `option`, date range, ordering by
  `visited_on`. `update_visit()` already accepts and replaces `requirements`
  and `options` after creation. Visits are `internal.view` read /
  `catalog.write` write; external members get 403.
- **Capture foundation:** Phase 13 draft/complete flow exists in
  `frontend/src/features/products/components/capture.tsx` with checkpoints,
  photo upload via `uploadAssetXhr`, retry preserving in-memory `File`/values,
  manual/optional supplier + price, draft resume, and `Save and complete`; the
  backend has `POST /options/{id}/complete/`, `?is_draft=true`, and
  `?unassigned=true` asset filter. `barcode-scanner.tsx` implements native
  `BarcodeDetector` plus lazy fallback; Django sets
  `Permissions-Policy: camera=(self)`.
- **Auth/account baseline:** `/` is a static placeholder link page
  (`frontend/src/app/page.tsx`); login has a plain forgot-password `<a>`
  (`components/login-form.tsx`); MFA field already has
  `autocomplete="one-time-code"` and the backend accepts recovery codes;
  `validateNext()` in `lib/auth.ts` enforces same-origin relative paths;
  invitation preview returns `project_name`, `role`, `masked_email`,
  `expires_at`; `AcceptInvitationForm` creates an account and (because accept
  does not start a session) routes to `/login?next=…` — a documented
  limitation. Account page has password/MFA/recovery/sign-out controls.
  Forced password change (`must_change_password`, `/change-password`,
  `AuthGuard`) is implemented by consolidation Phase 3B.
- **Projects/account gap:** project list uses `ProjectSerializer`, which does
  not expose the caller's role; `my_membership` with capabilities is only on
  project detail. No per-device preferences or first-run wizard exist.
- **Read-model gaps:**
  - `ProjectViewSet.list()` resolves memberships only to feed the redaction
    `membership_map`; no role or progress is returned per list row.
  - `DashboardViewSet`/`dashboard.selectors` return `by_status` and
    `by_room` totals only (plus optional `upcoming_deliveries` and
    `recent_audit_events`), with no per-room decided breakdown, no due
    follow-ups, and no cross-project summary.
  - `RequirementComparisonViewSet` returns one preferred offer/price per
    option; there is no item-level "Where to buy" aggregation across all
    alternatives. Offers are only reachable nested under an option
    (`GET options/{option_id}/offers/`), and `visible_to(Offer)` narrows
    external members to preferred offers of approved options.
  - Supplier list/detail has no last-visit date, item count or
    "items seen here" summary; `SupplierVisit` filters can supply timeline
    rows, but a scalable grouped-by-room store summary needs a new higher-layer
    read model.
  - Provenance/seen-at links can already use `GET /visits/?option=` and
    `GET /visits/?requirement=`.
- **Visual/test baseline:** `globals.css` has only background/foreground tokens
  and a `ui-serif` heading rule; `components/ui` has button/card/input/label;
  raw `neutral`/`emerald`/`amber`/`red`/`green`/`stone` classes are widespread;
  Lucide is declared in `components.json` but not installed; Radix only has
  `@radix-ui/react-slot`; no toast/combobox dependency exists. No
  `docs/UX_GUIDE.md`, `docs/ux/` baselines/metrics, web manifest, print
  stylesheet or visual-baseline spec exists.

### 1.2 Key gaps and discrepancies against the UX plan

| ID | Finding / gap | Impact | Planned handling |
|---|---|---|---|
| G-01 | UX plan was written against the ADR 0040/pre-consolidation snapshot; it cites `docs/IMPLEMENTATION_PLAN.md`, ADR 0041 as next free, S33–S36 register additions, Celery/Redis, and the Next proxy/`headers()`/70% gate assumptions. | If followed literally it would collide with ADR 0041/0046/0048, current ADR numbering and the S01–S45 register. | Rebase all process/references in U0: ADRs `0055`–`0060` now record the owner decisions; the next free ADR is **0061+** (verify at action time). Consolidation plan/ADR 0041 win, Procrastinate/single-origin/Django CSP are current, new OCR controls are **S46–S49** and require lockstep updates in U7. |
| G-02 | Current route table has **30** shapes including `/change-password/`; UX plan says 29 routes and its breadcrumb/page tables omit `/change-password`, `/members`, `/settings`, `/audit`, `/files`, `/capture`, auth/reset/invite routes. | Shell/breadcrumb/axe-sweep coverage and static-export checks would miss routes. | U2 maintains one complete route/breadcrumb table covering all 30 shapes; U3 gives `/change-password` a shell-free Auth path that preserves forced-password redirect; U8/U9 update explicit axe-sweep lists. |
| G-03 | Static export forbids server-side per-request redirects and `headers()`; `/` is currently a static page. The UX plan says `/` "redirects" and suggests `app/layout.tsx` keeps `headers()` until Phase 6. | A server redirect or server layout assumption would break the export. | `/` becomes a client-side auth-aware redirect component; `headers()` is already absent. No new route; no URL change. |
| G-04 | UX plan U2-T4 asks for `useRouteIds()` wrapping `useParams()`. Current routes already use `useRouteParams()` from `lib/route-params.ts`, and `app/projects/[id]/layout.tsx` is a static placeholder layout. | Duplicate routing abstraction could break deep links/RSC payload mapping. | Keep `useRouteParams()`; preserve/move `generateStaticParams` placeholder layouts when adding route groups; add route tests. |
| G-05 | UX plan's external shell statement ("Rooms, Approved selections, Files only") conflicts with ADR 0025 and current capability-driven external nav (Overview, Rooms, Approved selections, Files, Schedules, plus optional Budget/Orders). | Would make shared revisions/optional portal features unreachable and reverse a pinned ADR. | Q-02 default accepted (owner did not request a reversal): preserve ADR 0025 capability-driven external navigation and add the new shell/visual variant; external default landing is Approved selections. |
| G-06 | Invitation accept creates an account without starting a session and redirects to `/login?next=…`; UX plan says accept then open the project directly. | Changing auth session creation on a public POST touches S01/S06/S09/S32 and security tests. | Q-03 default accepted: keep login-with-`next` step and update copy/UX expectation. Direct session-on-accept is not implemented. |
| G-07 | Project list lacks role and progress; dashboard is per-project and membership-scoped. | "Continue card" and "progress per project row" cannot be rendered from current API; naively calling dashboard per row creates N+1 and layering issues. | U3 adds `my_role` to project list (additive) and uses the UX plan's own fallback: progress on Continue card from the last-opened project dashboard; row progress deferred unless a later bounded endpoint is approved. |
| G-08 | `RequirementFilterSet` has no `unassigned` filter; no item-level "Where to buy" read model; no supplier overview read model; no project-wide due follow-ups. | Room/item/store screens cannot meet U6 acceptance without new backend reads or N+1 client fetches. | U6 adds `unassigned` filter, extends dashboard read model, adds where-to-buy to comparison, and adds project-scoped internal-only supplier overview/summary read endpoints in the higher layer; each gets permission-matrix/S05/query-count/OpenAPI coverage. |
| G-09 | No OCR code/settings/model exists; current image allowlist rejects HEIC (S28/ADR 0041); current media purge deletes bytes only (rows retained); `OcrResult` retention in the UX plan says "deleted with asset". | OCR would collide with image-only policy, retention rules and the final S01–S45 register; hard-deleting results would conflict with append-only/no-hard-delete conventions. | Owner approved OCR per plan (ADR 0056): default backend local Tesseract in the sandbox child on the existing `default` queue (no new Compose service unless a measured fallback ADR); results use redaction/hide-on-purge (`redacted_at`) rather than hard delete; feature off by default; HEIC policy is ADR 0057 (JPEG/PNG/WebP only; HEIC requires a separate ADR/S28 change). |
| G-10 | Security-register additions in the UX plan (S33–S36) collide with existing S33–S36 (and S37–S45); `test_check_register.py` pins S46/S47 as unexpected. | `make check-register`/`make ci` would fail or silently contradict controls. | U7 registers new OCR controls as **S46–S49** (exact wording pinned in ADR 0056 and both register tables), updates checker/self-tests/next-unallocated assertions in the same commit, and keeps S01–S45 tests intact. |
| G-11 | Decision log has stale/conflicting calls: F1 `v1.1.0-rc1`/recut vs ADR 0041 `v1.0.0-rc2` and untouched legacy tags; F8 `C01–C20` vs S-register; C4 "length 12 only" ignores the existing `CommonPasswordValidator`; C7 HEIC vs S28; B11 IP lookup vs no-third-party rule; A3 owner-only sharing vs editor `schedules.issue`; C1 MFA policy and D6/D7/E5 are substantial new features not in the UX plan. | Blind implementation would reverse accepted ADRs or over-scope the UX release. | Resolved per owner answers and §2: ADR 0041 wins on F1/F8; E7 is committed in U5B (ADR 0058); C1/C2/C4 policy is approved for W1 (ADR 0059); HEIC stays per ADR 0057; B11 uses browser `Intl` (owner decision 6); A3 keeps current editor `schedules.issue` (owner decision 5); D6/D7/E5 remain separate out-of-scope workstreams. |
| G-12 | Current e2e tests hard-code "Project tools", "Project menu", "Capture a product", `/rooms` landing after project create, desktop/360 selectors and old inline forms. | Moving navigation will break journeys and axe sweeps; mobile tests will land on Stores instead of Rooms. | U0 inventories selectors and updates one shared helper; U2/U3 update journeys in one pass; preserve 360px axe and keyboard expectations. |
| G-13 | Existing ARIA/test expectations: skip link targets `#main-content`; axe sweep checks first `Tab` reaches skip link on every route; `ConfirmDialog` native `<dialog>` tests exist. | A new shell with a single `<main>` must retain skip-link target/focus behavior and dialog semantics. | U2 keeps one `<main id="main-content">`, preserves first-tab skip link and focus return; dialogs use a Radix wrapper that preserves the existing `ConfirmDialog` public API and tests. |
| G-14 | Existing UI uses several native dialogs already; UX plan says only five dialogs and all adds are inline. | U4 must migrate rather than assume zero dialog foundation; some "create" flows are partially implemented. | U4 inventories current dialogs/inline forms, preserves existing behavior, replaces native dialogs with shared Sheet/Dialog and moves remaining inline cards/edit sections. |
| G-15 | `a-axe-sweep.spec.ts` explicitly lists routes and uses 1280×900/360×740; UX plan baseline asks for 390×844 and 1440×900 and more open-state axe checks. | New routes/states can escape axe; viewport mismatch could hide issues. | U0 adds the requested baseline viewports and preserves the existing 360/1280 gates; U2/U9 axe covers drawer/sheets/menus open at desktop/360; all new routes/states are added explicitly. |
| G-16 | Capture retry preserves `File`/values only in memory; no durable device queue or idempotency for queued capture writes exists. Owner requires E7 durable queued uploads now. | Poor store signal loses a capture after reload/close, or retrying a queued save could duplicate drafts/assets/offers. | Add phase **U5B** (ADR 0058): bounded IndexedDB pending-capture queue (no service worker, no full offline), user-scoped/cleared on sign-out, explicit status/retry/discard UI, and additive `Idempotency-Key` replay/conflict semantics on the queued capture write path with backend/frontend/e2e tests. |

### 1.3 What is already implemented or partially implemented

| UX revision item | Current state | Phase action |
|---|---|---|
| Room types / store types / seeded renovation types | Implemented backend (`RoomType`, `SupplierType`, `DEFAULT_CATEGORIES`); UI uses plain selects | Reuse values as chips/badges in U3/U4/U8; no model change |
| Project description/address/currency/basis/tax/timezone | Implemented (`Project` fields; create/settings forms) | Collapse into "More details"/"Money and region" in U3/U4; keep currency lock messaging |
| Need room optional + assign room | Implemented (`Requirement.room` nullable; PATCH works) | Add U6 "No room yet" UI and `unassigned` list filter |
| Store visit requirement/option M2M + filtering | Implemented (`SupplierVisitViewSet` filters; `VisitForm` room/category filtering) | Rebuild form as wizard in U5; add requirement preselection; keep API |
| Add requirements/options to existing visit | Implemented in `update_visit()` accepting `requirements`/`options` sets | Add regression tests in U5; no endpoint change |
| Camera permissions policy | Implemented by Django (`camera=(self)`) and mobile file input in capture | Add in-app camera/file fallback in U5/U7 |
| Barcode scanner | Implemented native fallback + manual GTIN validation | Keep; restyle/wire into Alternative form in U5 |
| Capture draft/complete/retry | Implemented Phase 13, including upload retry and draft resume | Split/rework into `ImageCapture`/`AlternativeForm`/context binder in U5; preserve draft model |
| Confirm dialogs | Native `<dialog>` with Escape/focus tests | Wrap via shared Dialog preserving `ConfirmDialog` API in U1/U4 |
| Skip link/focus/axe/360px | Implemented in root layout and axe sweep | Preserve under single-main shell; expand open-state coverage |
| Builder portal capability gating/redaction | Implemented backend + current nav (ADR 0025) | Preserve capability-driven nav in U2; add new shell visuals |
| Seeded rooms/create dialogs | Room create already a native dialog; item create dialog in room detail | Migrate to shared QuickAdd sheets; remove remaining inline forms |
| URL import suggestion pattern | Implemented Phase 14 (`features/imports/`, S26) | Reuse "Use this", no auto-save, untrusted text rendering pattern for OCR in U7 |
| Forced password change | Implemented (`/change-password`, AuthGuard redirect) | Keep shell-free auth route; style consistently in U3/U8 |
| Project currency basis/stock image re-encode/sandbox | Implemented Phase 1B | Reuse sandbox/display variant for OCR in U7 |

---

## 2. Assumptions, resolved ambiguities and open questions

The UX plan and decision log contain contradictions with the post-consolidation
repository or with each other. The owner answered the open plan questions on
2026-12-19 (recorded below as "Owner decision" and in ADRs `0055`–`0060`) and
instructed that all UX changes follow this plan. Questions the owner did not
explicitly mention use the plan's stated recommended/simplest secure default and
are marked "default accepted" (not silently dropped). The only remaining
release/licence/visibility decisions are explicitly justified in Q-18.

| ID | Topic | Sources / conflict | Resolution in this plan | Owner? |
|---|---|---|---|---|
| Q-01 | ADR numbering and process authority | UX plan says next ADR 0041 and cites legacy `IMPLEMENTATION_PLAN.md`; repo has ADRs through 0054 and ADR 0041 already accepted. | Consolidation plan + ADR 0041 are authoritative. ADRs `0055`–`0060` record the 2026-12-19 owner decisions; use the **next free ADR number** (currently 0061+; verify before writing) for later phase ADRs; never reuse 0041. | No |
| Q-02 | External-member navigation | UX plan §4.2 says builder/viewer see "Rooms, Approved selections, Files only"; ADR 0025 and current nav/tests include Overview, Schedules, optional Orders/Budget capabilities. | Preserve ADR 0025 capability-driven external nav under the new shell; external default landing is Approved selections; do not remove shared schedules/optional flags from the portal. Default accepted (owner decision 1: follow the plan; no reduced-nav reversal requested). | Default accepted |
| Q-03 | Invitation accept landing | UX plan §5.5 says accept then open project directly; current `accept_invitation()` creates the user but starts no session and UI redirects to `/login?next=…`. | Keep the login-with-`next` step in U3 (secure, preserves public-POST behavior); update copy/AuthLayout; do not auto-create a session without a dedicated security ADR. Default accepted. | Default accepted |
| Q-04 | `/` redirect and static export | UX plan says `/` redirects signed-in to `/projects`, signed-out to `/login`; static export cannot redirect per session on the server. | Implement a client-side redirect on `/` using `useMe()` with an accessible loading state; no server special-case and no new route. Preserve `must_change_password` redirect handling. Default accepted (plan's secure/static-export default). | Default accepted |
| Q-05 | Project-list progress | UX plan itself says verify if dashboard is cheap for a list; `DashboardViewSet` is project/membership scoped. | U3 adds `my_role` to project list for role badges; show progress on the Continue card (one dashboard request for last-opened project) and not on every row. A future cross-project summary endpoint can add row progress if needed. Default accepted. | Default accepted |
| Q-06 | "Open visit" and finish state | UX plan refers to an open visit to resume/finish; `SupplierVisit` has no open/closed state, only archive; visit creation is a record. | Treat "open visit" as a **local device session** (sessionStorage/localStorage, non-sensitive) with Resume; Start creates/uses a visit record; Finish patches notes/actions and clears local state. No server status model. Default accepted. | Default accepted |
| Q-07 | Visit validation defaults | Purpose: store only required; API currently requires `visited_on` (client defaults today) and `VisitAction.due_on` (client defaults +7 days). | Keep the API contract; wizard supplies today's date under Details and +7 day default follow-up. Do not weaken or change API validation synchronously. Default accepted (plan's conservative API default). | Default accepted |
| Q-08 | First-run location defaults / B11 | Decision log B11 says identify location by IP check; repo rules prohibit third-party calls and new telemetry. | **Owner decision 6:** use client browser `Intl` locale/timezone defaults with a small static locale→currency default mapping, plus server settings fallback; no external IP geolocation or third-party lookup. Document limitation in `docs/UX_GUIDE.md` and B11 disposition. | Owner decision 6 |
| Q-09 | HEIC (C7) vs image-only policy | Decision log C7 says add HEIC for iPhone support if security allows; ADR 0041 and S28 enforce JPEG/PNG/WebP and reject HEIC; sandbox uses Pillow. | **Owner decision 3 (ADR 0057):** keep JPEG/PNG/WebP in this UX release; file inputs accept JPEG/PNG/WebP and in-app camera produces JPEG; document iPhone conversion flow. Adding HEIC requires a separate ADR/spike for decoder support, S28 amendment, image/scanner tests and supply-chain review; deferred follow-up. | Owner decision 3 |
| Q-10 | OCR retention vs no hard delete | UX plan says OCR results are deleted with asset; current media purge deletes bytes only and repo rules forbid hard-deleting business records without an exception ADR. | **Owner decision 2 (ADR 0056):** treat OCR output as derived operational data; on asset soft-delete/purge or retention, **redact in place** (`redacted_at`, clear text/boxes/suggestions, hide from selectors) preserving rows/audit links, matching the ImportJob D-32 soft-retention precedent. No hard-delete exception is approved. | Owner decision 2 |
| Q-11 | OCR backend/topology inside consolidated runtime | UX plan assumes an optional `ocr` compose profile/worker and Celery/Phase 5 replacement; current runtime is `app` runner with `default` worker plus optional `importer` (no `/data`). | **Owner decision 2 (ADR 0056):** default U7 design is Tesseract in the existing sandboxed child, invoked by a `default`-queue task in the existing `app` worker with concurrency 1, feature flag off by default; no new Compose service or published port. Measure memory; if 1 g `app` limit/worker concurrency is insufficient, record an ADR and use an optional `ocr` worker/profile in the same image with media read-only and private network only (update S22/S39/S40 tests); never move OCR to `importer`. | Owner decision 2 + measurement gate |
| Q-12 | Owner/editor sharing of schedule revisions (A3) | Decision log A3 "owner-only sharing"; current `capabilities_for()` grants editors `schedules.issue` and they can set `shared_with_external`. | **Owner decision 5:** keep the current editor capability for schedule sharing; do not restrict sharing to owner-only and do not change the capability matrix in this UX plan. Document the current rule in `docs/UX_GUIDE.md`; no S04/S05 permission change. | Owner decision 5 |
| Q-13 | MFA policy / password policy / lockout (C1/C2/C4) | Decision log asks per-user MFA requirement, severe progressive lockout, max 30 password and breach detection; current code has optional MFA, fixed-window throttles 10/15m email + 30/15m IP, min 12 + `CommonPasswordValidator` (already present), no max 30 or breach check. Breach detection via an external service would violate the no-third-party-calls rule. | **Owner decision 8 (ADR 0059):** C1/C2/C4 policy is approved and the offline-only breach-check approach is approved; implement concrete scope/acceptance in pre-launch workstream **W1**, not in UX phase code. UX phases keep current auth behavior/copy; W1 uses a local/offline breached-password dataset (no external lookup) and preserves no enumeration/atomic throttle rules. | Owner decision 8 |
| Q-14 | Durable offline upload queue (E7) | Decision log says queue/retry uploads; UX plan says offline-tolerant retry using existing upload retry; full offline is a v1 non-goal; current capture retry preserves file/values in memory only. | **Owner decision 4 (ADR 0058):** durable queued uploads are required, not deferred; promote to committed phase **U5B** with bounded IndexedDB pending-capture storage (photos + minimal draft payload), explicit retry/discard/status UI, user-scoping and clear-on-sign-out, additive idempotency for queued capture writes, backend/frontend/e2e tests. No service worker or full offline mode; full offline remains a non-goal. | Owner decision 4 |
| Q-15 | A2 "admin only" project creation | Current rule is `User.can_create_projects` (operator/bootstrap-managed), checked in `create_project()`; no instance-admin role exists. | Treat `can_create_projects` as the current admin-only control; document it and hide creation UI when false. Do not add a new role. Default accepted. | Default accepted |
| Q-16 | B11/A3/decision-log defaults | Owner left some "Your call" cells blank; decision log says recommended defaults apply if unanswered. | **Owner decision 1 (follow the plan):** accept the plan's defaults for G1–G12 and H items as recorded in ADR 0055/UX_GUIDE; retain the U1 gallery as a review checkpoint and apply the stated defaults unless the owner requests a change. H/ops decisions remain operator/separate workstreams. | Owner decision 1 + default accepted |
| Q-17 | Data model for where-to-buy / store overview | Current APIs only expose offers nested per option and supplier lists without stats. | U6 extends the existing comparison response with a clearly named, price-classified `where_to_buy` structure and adds project-scoped internal-only read endpoints in the higher layer (`visits`) for supplier summaries/overview; exact serializer names/contracts pinned in the U6 ADR before coding. Default accepted. | Default accepted |
| Q-18 | Repository licence (B9) and base/release decisions (F1/F4/B7/B8) | Decision log owner answers conflict with ADR 0041/tag policy or repo “no LICENSE file” rule; release/public visibility/architecture changes are outside UX. | **Owner decision 7 (ADR 0060):** no git tags at intermediate UX phases; run the single post-UX tag/release step only after the approved UX scope is complete with gates/owner review recorded. ADR 0041/legacy-tag rules remain in force. Exact next version/tag, public registry/repo visibility, multi-arch and licence (B7/B8/B9/F1/F4) remain explicit owner/release decisions outside this UX plan and are not defaulted (B9 cannot be safely defaulted under the no-LICENSE rule). | Owner decision 7; remaining release/licence decisions open and justified |
| Q-19 | OCR owner approval and evaluation (G10/A6) | A6 says keep current scope with OCR; G10 default says build everything else first and decide at U7 after 30-photo set. | **Owner decision 2 (ADR 0056):** OCR is approved and U7 may proceed per the plan (feature off by default, owner/operator enablement, sandboxed, existing worker, redaction, S46–S49). The 30-photo evaluation is recorded in U7-T4 and targets remain acceptance/accuracy gates; if targets are not met, OCR remains off and no unverified accuracy is claimed. | Owner decision 2 |

---

## 3. Target architecture and integration decisions

### 3.1 Frontend shell and static-export constraints

- **One origin, static export:** Django continues to serve the exported SPA and
  API. Route groups `app/(auth)` and `app/(app)` change only component
  hierarchy, not URLs. Dynamic placeholder `layout.tsx` files must move with
  their pages (or remain at the original dynamic-segment paths) and keep
  `generateStaticParams()` returning `_` for every dynamic segment, including
  `/invite/[token]`, `/projects/[id]`, `/projects/[id]/options/[optId]`,
  `/orders/[oid]`, `/requirements/[reqId]`, `/requirements/[reqId]/compare`
  (static child under dynamic parent), `/rooms/[roomId]`,
  `/schedules/[revId]`, `/suppliers/[sid]` and `/visits/[vid]`.
- **Route metadata** is the single source for navigation, breadcrumbs, add
  menu and default landing; it must cover all 30 shapes in
  `frontend/src/lib/route-table.json`.
- **No new scripts:** new components must not use `dangerouslySetInnerHTML` or
  inline scripts. New runtime assets produced by Next/font/library builds are
  still tagged by `scripts/inject-nonce-placeholder.mjs`; any new script
  preload must be nonce-tagged. Do not add a service worker.
- **Shell lifecycle:** `(app)/layout.tsx` renders `AuthGuard` once, the shared
  header/side menu/bottom tabs/toast region and one
  `<main id="main-content" tabIndex={-1}>`. The root `layout.tsx` skip link
  continues to target `#main-content` and remains the first `Tab` stop.
  `app/projects/[id]/layout.tsx` (moved under the app group) runs `useProject`
  once through a client `ProjectProvider`, renders generic not-found/error
  states (ADR 0025 generic wording) and the archived banner. It must not
  render project chrome while `must_change_password` is true.
- **Route metadata / breadcrumbs:** `useBreadcrumbs()` reads `usePathname()`,
  `useRouteParams()` and existing TanStack Query cache keys
  (`projectKeys.detail`, `requirementKeys.room`, `requirementKeys.requirement`,
  `productKeys.option`, etc.); it must not issue new fetch requests. Unknown or
  not-yet-loaded names fall back to route params/labels.
- **Default landing:** a pure helper chooses phone (<768 px) Stores
  (`/projects/{id}/visits`) only when the membership has `internal.view`;
  otherwise internal phones use Rooms and external members land on Approved
  selections (`/requirements`). Larger screens use Rooms. The helper is used
  by project list links, project creation, first-run completion and invitation
  completion; deep links are never redirected. Remembered tab state is
  non-sensitive localStorage keyed by user/project/device.
- **Add menu and capability visibility:** the UI may hide controls from
  `my_membership.capabilities`, but the backend remains authoritative; hidden
  controls must fire no requests. External members never see write/add controls
  or supplier/visit/internal-only destinations.
- **Team/copy:** one component library in `frontend/src/components/ui/` with
  re-exported legacy paths (`Button`, `Card`, `Input`, `Label`) until U8
  removes old files. Existing feature boundaries (features expose `index.ts`,
  app routes stay thin) remain.
- **Local persistence:** preferences, wizard/visit drafts and the E7
  pending-capture queue. Preferences/wizard/visit drafts stay in
  `localStorage`/`sessionStorage`; the E7 queue uses IndexedDB (ADR 0058) and
  stores only the pending capture payload (the client-downscaled photo blob
  intended for upload, minimal draft fields, context ids, idempotency key and
  retry metadata). Never store auth tokens, cookies, secrets, OCR extracted
  text or raw originals; namespace by authenticated user/project, parse
  defensively, bound queue size/age, clear on successful upload and on sign-out
  (confirm pending discard), and prevent cross-user replay. No service worker
  or background sync; retry runs only while the app is open/foreground and
  online.

### 3.2 Backend read/write model additions needed by UX

| Area | Current behavior | Required additive behavior |
|---|---|---|
| Project list role | `ProjectViewSet.list()` builds `membership_map` only for redaction | Add read-only role/capability-neutral `my_role` (or equivalent pinned in U3 ADR) to project list serialization; redaction-safe; update schema/types/tests |
| Requirements unassigned | `room` filter only | Add declared `unassigned` boolean filter to `RequirementFilterSet` (within `visible_to`; documented in OpenAPI; query/S05 tests) |
| Dashboard progress/needs | `by_status`, `by_room` totals only; optional upcoming deliveries/recent audit | Add per-room decided/total breakdown and internal due follow-ups (or equivalent) in `dashboard.selectors`/serializer/view, bounded queries, external omission/redaction; openapi/types/tests |
| Where to buy | One preferred offer per option in comparison; offers nested per option | Extend `products.selectors.comparison()` / `ComparisonSerializer` / `RequirementComparisonViewSet` with store-grouped offers across alternatives using `visible_to(member, Offer)` and `current_prices_for_offers`; price fields classified, external `prices.view` neutral/null; bounded queries |
| Store summary/detail | Supplier serializer has no visits/items/prices; visits filterable by supplier | Add project-scoped internal-only read endpoints in the higher layer (`visits`) for per-supplier summary (last visit, counts) and store overview (timeline, items grouped by room, prices gated) using bulk selectors; external 403 capability-first; permission/S05/query/OpenAPI coverage |
| Queued capture idempotency (E7) | Capture draft/asset/offer writes have no client idempotency contract; a lost response on retry can duplicate drafts, assets or offers. | U5B adds additive `Idempotency-Key` support on the queued capture write path (draft option create, asset upload, offer/price/complete steps as pinned by ADR 0058/implementation) using the existing core idempotency store: same key+body replays the original response, different body returns `409 idempotency_conflict`, actor/project scoped; missing header preserves current non-queued behavior. OpenAPI/types/audit/idempotency/concurrency tests. |
| OCR | None | New `apps.ocr` app/model/endpoints/worker/sandbox/mapper behind `FEATURE_OCR_IMPORT=false`, owner/operator gating, feature-off fail-closed, internal-only, new S46–S49 controls; retention redaction in place (ADR 0056) |
| Feature visibility | `/auth/me/` returns `features: {}` | U7 adds explicit additive `features.ocr_import` boolean so OCR controls are hidden when disabled; update schema/types/tests |

No existing endpoint URL, method, response meaning or capability is removed or
renamed. Existing `openapi.yaml` and `frontend/src/lib/api/schema.d.ts` must be
regenerated with `make schema` in every phase that changes a serializer or
route.

### 3.3 OCR architecture summary

- **Gate (resolved):** Owner decision 2 approves OCR and ADR 0056 records the
  backend choice (default B: local Tesseract), queue/topology, retention/
  redaction and S46–S49. U7 may proceed once its phase prerequisites land; the
  30-photo evaluation is U7-T4 acceptance evidence for accuracy/tuning, not a
  blocker to starting implementation. The production feature flag remains
  default **off** in base settings/Compose and is enabled only by
  owner/operator configuration after evaluation/review.
- **Flow:** photo uploads through existing `POST assets/` image pipeline
  (mandatory re-encode/EXIF strip). OCR endpoint creates a project-scoped
  `OcrResult`/job and returns `202`; the worker reads the existing **re-encoded
  display variant** from private storage, never the raw upload/quarantine,
  runs a bounded child process (RLIMIT memory/CPU + wall timeout, minimal env,
  no Django/secrets), and stores deterministic suggestions, capped text and
  metadata. The client polls with backoff to a bounded deadline and applies
  suggestions only after an explicit field-level user action.
- **Queue/topology:** Procrastinate `default` queue task in the existing `app`
  worker, concurrency semaphore 1, ids-only task arguments, reload/recheck
  flag/asset/state/capabilities, retries bounded. No new Compose service in the
  default plan; if measured memory (app limit 1 g) is insufficient, record an
  ADR for an optional `ocr` profile/worker in the same image with private
  network and read-only media, and update S22/S39/S40/Compose tests. OCR never
  runs in `importer` (no media mount/secret isolation).
- **Backends:** `OCR_BACKEND=none|tesseract|http`; `none` disables; `tesseract`
  runs locally offline; `http` is an admin-configured service endpoint only
  (never user-supplied, validated/allowlisted in production checks, no client
  fetch from browser). Default feature-off returns 404 after auth/capability
  ordering for owner/editor, maintaining indistinguishable policy with URL
  import.
- **Retention/isolation:** results are project-owned, internal-only, hidden
  from external members, excluded from exports/revisions; asset/result purge
  redacts text/suggestions in place (Q-10); new controls S46–S49 and tests.

### 3.4 Durable queued uploads architecture summary (E7 / ADR 0058)

- **Scope:** phone/in-store capture when signal is poor; user taps Save and the
  capture is durably queued on the device rather than lost to a network error.
  Full offline browsing/editing and service-worker background sync remain
  non-goals.
- **Storage:** bounded IndexedDB queue (max 20 pending captures, 100 MB and
  7 days; values pinned/tested in U5B) per authenticated user/project/device.
  Stores the client-downscaled photo blob intended for upload, minimal draft
  fields/intent (`Save` vs `Save and complete`), context ids, a client-generated
  idempotency key and retry metadata. No tokens/cookies/secrets/OCR text/raw
  originals. Quota/eviction surfaces a clear action; never silently drop data.
- **Sync loop:** foreground/online/manual Retry only while authenticated as the
  same user; exponential backoff with cap; progress and per-item status
  (`queued`, `uploading`, `needs attention`, `done`, `failed`); explicit Retry
  and Discard (with confirmation); stop and prompt on 401/403; 4xx validation
  errors stay visible rather than retrying blindly; 5xx/network retry. Clear
  item after server confirmation; clear all on sign-out (confirm pending
  discard) and never replay across users. No hidden/background uploads.
- **Idempotency/conflicts:** queued writes use the existing core idempotency
  contract on the minimal capture write path; same key+body replay returns the
  original result (audit not duplicated), different body 409 conflict; missing
  header keeps current non-queued behavior. Server remains authority for
  capabilities/project access/validation.
- **UI/UX:** queue status/summary on Stores home, visit session and capture;
  "Saved on this device" copy, pending count badge, Retry/Discard actions,
  progress, error mapping and accessible live-region updates; queued items can
  be reviewed before sync. OCR remains suggestion-only and is not auto-run from
  a queued item; after upload the user may request OCR as usual.

### 3.5 Phase dependency diagram

```mermaid
flowchart TD
  U0[U0 Baseline decisions guardrails] --> U1[U1 Design foundation]
  U0 --> U2pre[U0 decision log reconciliation]
  U1 --> U2[U2 App shell and navigation]
  U2 --> U3[U3 Landing auth onboarding]
  U1 --> U4[U4 Quick-add pop-ups]
  U2 --> U4
  U3 --> U4
  U4 --> U5[U5 Phone store-first flow]
  U5 --> U5B[U5B Durable queued uploads E7]
  U5 --> U6[U6 Desktop room-first flow and read models]
  U5B --> U6
  U3 --> U6
  U6 --> U8[U8 Page-by-page restyle and cleanup]
  U5B --> U8
  U3 --> U8
  U8 --> U9[U9 Quality accessibility performance content]
  U5B --> U9
  U9 --> U10[U10 QA and rollout]
  U4 --> U7[U7 OCR capture approved]
  U5 --> U7
  U5B --> U7
  U1 --> U7
  U7 --> U9
```

U5B runs after U5 and before U6/U7/U8/U9/U10 so the queued capture write path and
capture UI are stable before read-model/OCR/page-restyle work. U7 is approved
under ADR 0056 and may run after U5/U6 (recommended last feature phase) and
before final U9/U10 so OCR surfaces are included in final accessibility/
performance/QA sweeps; production OCR remains feature-off/owner-gated until
evaluation and owner enablement.

---

## 4. Phases and workstreams

Each phase ends with the repository gate for a user-visible change: PostgreSQL
`make ci` (local PostgreSQL via `make test-db-up`), `make schema`/`schema-check`
if API/model shape changed, `make migrations-check` if models changed,
`make layers` if imports changed, `make check-register` if tests/controls
change, `make e2e`, `make test-infra` for Compose/Dockerfile/scripts changes,
and `make security`/CI security where dependencies/images/workflows change.
Update `docs/PROGRESS.md` task list and `CHANGELOG.md` at phase start and gate,
record observed vs unobserved results honestly, use Conventional Commits, and
follow the ADR 0041/ADR 0060 tag/branch policy: commit each phase but do **not**
create git tags at intermediate UX phases (U0–U9); the single post-UX tag/
release step runs only after U10 completion/owner review, and legacy tags are
never moved/deleted.

### Phase U0 — Baseline, decisions, guardrails and decision-log reconciliation

**Goal:** Freeze the real post-consolidation baseline, resolve the UX/ADR
conflicts, create the UX guide/ADR and selector inventory, and make the visual
and task-metric baseline reviewable without changing behaviour.

**Dependencies:** None (first phase). Files are docs/tests only.

**Backend changes:** None. No migration, serializer, URL or settings change.

**Frontend changes:**

- `U0-T1` Add `frontend/tests/e2e/visual-baseline.spec.ts` using deterministic
  seeded/fixture data (reuse the route-enumeration and fixture pattern in
  `frontend/tests/e2e/a-axe-sweep.spec.ts`, not random project names); capture
  every route at 390×844 and 1440×900 with masked dynamic data; save CI
  artifacts and a small approved reference set under the new `docs/ux/baseline/`.
- `U0-T2` Measure today's headline tasks (taps/seconds) and write
  `docs/ux/METRICS.md`: log a product at a previously visited store; create a
  project and first room; find where a tile is sold; assign a room to an item.
  Measure from the current routes/forms and the baseline e2e.
- `U0-T3` Write the UX ADR as **ADR 0055** (created 2026-12-19; never 0041)
  covering: app shell, phone store-first/desktop room-first entry, design
  tokens/type/icons, quick-add pattern, external nav retention, static-export
  client redirect, and the decision-log/UX-plan reconciliation. It supersedes
  ADR 0040's "Project tools" disclosure and project-list-first landing, with
  explicit citations to ADR 0025 (external nav), ADR 0041/0044/0048/0049/0050
  (consolidated architecture/security) and owner-decision ADRs `0056`–`0060`.
  Create `docs/UX_GUIDE.md`: terms/glossary (§3.1), status tone map, tokens,
  microcopy rules, component catalogue, local-preference keys, accessibility
  rules, accepted defaults, OCR/HEIC policy, current A3 sharing rule and
  durable-queue storage/privacy rules.
- `U0-T4` Inventory every selector/test coupling that changes in U2+:
  `frontend/tests/e2e/project-tools.ts` (`openProjectTools`, `clickProjectTool`),
  `Project tools`/`Project menu`/`Capture a product`/`Suppliers`/`Store visits`
  labels, `Sign out`/`Account`/`Settings` reachability, `Create a room`/
  `Create item`/`Create supplier` form labels, `/rooms` landing expectations,
  and the explicit route lists in `a-axe-sweep.spec.ts` (add
  `/change-password/` coverage to the sweep). Record the one-pass update list
  in `docs/ux/BASELINE.md` (created 2026-12-19).
- Record decision-log dispositions in ADR 0055 and §2: explicit owner answers
  are cited; unspecified questions use the stated secure default and are
  marked default accepted. Use `docs/BLOCKERS.md` only for a genuinely
  outstanding owner decision or implementation blocker (currently the
  release/licence/visibility decisions in Q-18 are tracked as out-of-scope
  owner decisions, not UX blockers).

**Tests required:** Baseline spec must be deterministic and pass under the
existing Compose e2e stack; no test may rely on random timestamps/names that
cannot be masked. Add a unit/static test or script assertion only if baseline
help/route lists are generated; otherwise verify via the explicit Playwright
spec. Do not weaken existing axe/keyboard assertions.

**Acceptance criteria:** Baseline images exist and are reviewable; metrics are
recorded with method/date; ADR + `docs/UX_GUIDE.md` merged; selector inventory
complete for all source/test couplings; no source/runtime behaviour changed;
legacy plan/ADR references corrected to the current authoritative docs.

**Owner decision application / markdown-only progress (2026-12-19):** ADRs
`0055`–`0060`, `docs/UX_GUIDE.md` and `docs/ux/BASELINE.md` are complete
documentation artifacts. Remaining U0 work for implementation is code/test/
measurement only: U0-T1 `visual-baseline.spec.ts` and reference images, U0-T2
metrics measurement into `docs/ux/METRICS.md`, selector inventory update in U2,
and the normal `make ci`/baseline verification.

**Verification targets (do not run during planning):** `make test-frontend`,
`make e2e` (or focused baseline spec under the existing e2e stack),
`make ci` for documentation/test-only changes; review `git diff --check`.

---

### Phase U1 — Design foundation: tokens, type, icons, primitives

**Goal:** Establish the single modern visual system and accessible component
library in isolation, backed by contrast/token tests and an owner-reviewed
gallery, before converting any page.

**Dependencies:** U0 (ADR, UX guide, baseline).

**Backend changes:** None. No API/schema change.

**Frontend changes:**

- `U1-T1` Replace `frontend/src/app/globals.css` with semantic Tailwind 4
  `@theme` tokens from UX plan §8.2: plaster/surface/ink/slate/line/edge/
  blueprint/hover/tint/tape/hover/sage/rust/danger (+ tints), spacing, radius
  scale (6/10/12/20/pill), shadows, focus ring, type scale, `color-scheme:
  light`; define room swatches/status tone tokens. Keep `style-src` limitations
  in mind (no inline scripts).
- `U1-T2` Bundle Archivo variable via `next/font/local` or
  `@fontsource-variable/archivo` (verify width axis support before choosing;
  local self-hosted preferred), remove the `ui-serif` rule, add the OFL font
  licence file in the frontend assets (not a repo `LICENSE`), and verify the
  static export includes fonts with `font-src 'self'` compatibility.
- `U1-T3` Add pinned dependencies with documented reasons and `npm audit` /
  security scan review: `lucide-react`, Radix dialog/dropdown-menu/popover/
  tabs/tooltip, a toast solution (prefer a small in-house live-region Toast if
  it avoids extra runtime; otherwise evaluate `sonner` for no inline-script
  requirements), and `cmdk` only if needed for Combobox. Keep package-lock and
  frozen CI installs; do not add unrelated UI frameworks.
- `U1-T4` Build the component library under `frontend/src/components/ui/`:
  Button, Field, Input, Textarea, Select (styled native), Combobox, ChipGroup
  (single/multi), Sheet, Dialog, Menu, Popover, Tooltip, Tabs, Toast, Badge,
  StatusChip, Swatch, ListRow/Card, PageHeader, PageContainer, EmptyState,
  Skeleton/LoadingState, Stepper, Progress/Stat. Preserve the existing public
  `Button`, `Card`, `Input`, `Label` paths via re-exports so features migrate
  gradually. Button variants primary/add/secondary/ghost/destructive; sizes
  default 44 px/compact 36 px; icon-only requires an accessible name (TS type
  or runtime guidance). Sheet/Dialog use Radix focus trap/Escape/scroll lock/
  focus return; `ConfirmDialog` keeps its existing API/tests.
- `U1-T5` Add `frontend/src/lib/ui/tone.ts` mapping every backend requirement
  status (`RequirementStatus`, 13 values), every `OptionStatus` (4 values) and
  every `RoomType` (all 14 backend choices, including Basement/External/Whole
  house/Other) to tones/swatches; tests must iterate the full backend enum
  lists so missing values fail.
- `U1-T6` Add `frontend/scripts/check-ui-tokens.mjs` (or equivalent) that fails
  on raw `neutral-`, `emerald-`, `stone-`, `amber-`, `red-`, `green-` colour
  classes outside `components/ui/`/`globals.css`, with an initial allowlist of
  existing files to be shrunk in U8. Add a Make target (e.g.
  `check-ui-tokens`) and wire it into `make ci`/CI via Make parity. Add a
  Vitest token contrast test asserting every UX plan §8.2 token pair meets its
  WCAG minimum (normal text 4.5:1, UI 3:1; tape only as fill with ink).
- `U1-T7` Add a route-less design gallery component rendered only when
  `NEXT_PUBLIC_DESIGN_GALLERY=1` in test/e2e builds, covered by Vitest and a
  Playwright screenshot; do not add a production route or route-table entry.
  The plan defaults are accepted by owner decision 1 (ADR 0055); the gallery is
  the U1 review checkpoint and owner-requested changes are applied before U2.

**Tests required:** Vitest tests for every primitive (labelled controls,
keyboard Tab/Enter/Escape, focus return, aria-describedby errors, disabled
states, icon-only accessible names, live-region Toast, Tab semantics,
Combobox mobile sheet behavior where applicable); contrast test; token-check
self-test/fixture; full frontend test/coverage gate (≥70% lines); axe clean on
the gallery; `npm run lint`, `npx tsc --noEmit`, `npm run build` static export;
Playwright gallery screenshot at desktop and 360 px.

**Acceptance criteria:** Gallery reviewed at U1 and the accepted palette/type/
icons (plan defaults or owner-requested changes) are recorded in ADR 0055 and
`docs/UX_GUIDE.md`; contrast test green; axe clean; no existing screen
regression; no new script-tagging failure in `npm run build`; `make ci` and
`make e2e` remain green; coverage gate holds (never lower).

**Verification targets:** `make lint`, `make typecheck`, `make test-frontend`,
`make schema-check` (no API change), `make ci`, `make e2e`; `make security`
only if dependencies require it (pinned versions/audit).

---

### Phase U2 — App shell, navigation, breadcrumbs and default landing

**Goal:** Replace repeated per-page chrome with one persistent shell and one
navigation configuration, preserve every URL and capability/external rule, and
make the app usable from the header/menus on phone and desktop.

**Dependencies:** U0, U1.

**Backend changes:** None required for the shell itself. Capabilities and roles
come from existing `ProjectDetailSerializer.my_membership`; generic 403/404
messaging stays as ADR 0025. Do not add an endpoint for static navigation, and
do not change project landing server-side.

**Frontend changes:**

- `U2-T1` Add `frontend/src/app/(auth)/layout.tsx` and
  `frontend/src/app/(app)/layout.tsx` route groups while keeping URLs
  unchanged. Move the dynamic placeholder layouts with their pages or preserve
  the static-export placeholder contract (`generateStaticParams` returning `_`)
  and update `frontend/scripts/*` only if path discovery requires it. Keep
  `/change-password` shell-free while `must_change_password` is true. Add a
  client `ProjectProvider` inside `app/projects/[id]/layout.tsx` (or the moved
  route-group equivalent) so `useProject` runs once per project; render
  generic not-found/error and archived banner there.
- `U2-T2` Add `frontend/src/features/navigation/nav.config.ts` as the single
  source for destinations, icons, capability requirements, groups, surfaces
  (drawer/sidebar/bottom bar/avatar/add) and external variants. Reuse
  `hasCapability`/`getMyMembership`; preserve ADR 0025 external destinations
  (Overview, Rooms, Approved selections, Files, Schedules, optional Orders/
  Budget) and labels (`Stores` for suppliers, `Store visits`, `Renovation
  items`/`Approved selections`, `Overview`, `Files`, `Members`, `Settings`,
  `Audit log`, `Account settings`, `Sign out`). Settings/Account live in menus
  only; no page repeats them.
- `U2-T3` Build shell components: `AppHeader`, `SideMenu` (drawer <1024 px with
  escape/focus trap/focus return/scroll lock; persistent collapsible sidebar
  ≥1024 px with remembered state), `BottomTabs` (<768 px: Stores, Items,
  centre add, Rooms, Home), `AddMenu`, `ProjectSwitcher`, `AvatarMenu`,
  `Breadcrumbs` + `useBreadcrumbs()` (route metadata + cached query data only,
  `<nav aria-label="Breadcrumb"><ol>`, last crumb plain text with
  `aria-current="page"`; mobile `← parent` + page title), and `PageHeader`.
  `AddMenu` is capability-filtered and a no-op for external members; its
  entries open QuickAdd pop-ups (U4/U5/U7) rather than routes.
- `U2-T4` Keep `useRouteParams()` from `frontend/src/lib/route-params.ts` as
  the route-param hook (do not add a duplicate `useParams()`/`useRouteIds()`
  wrapper); verify all 30 route shapes and static export deep links.
- `U2-T5` Remove `ProjectShell`'s metadata sentence, `<details>` project menu
  and Project tools disclosure, duplicated Archive/Restore buttons,
  `OverviewLinks`, and per-page `<main>`/`AuthGuard` wrappers. Move
  Archive/Restore to Project settings Danger zone (settings page implemented in
  U3/U8; keep a temporary compatible path until then, then remove). Keep the
  single `<main id="main-content" tabIndex={-1}>` in the shell and preserve the
  skip-link first-Tab test.
- `U2-T6` Implement default landing helper: phone (<768 px) → Stores/visits
  when `internal.view`, else Rooms; desktop → Rooms; external members →
  Approved selections. Remember the last tab per device; do not override deep
  links. Update project-list links, project creation result, first-run and
  invitation post-accept navigation. Implement `/` as a client-side auth-aware
  redirect (`useMe`; signed in → `/projects`, signed out → `/login`; handle
  forced-password redirect through existing `AuthGuard` behavior).
- `U2-T7` Replace `frontend/tests/e2e/project-tools.ts` usage with a single
  `openMenu()`/`openProjectSwitcher()` helper; update all e2e navigation
  selectors in one pass; add keyboard tests (open/close drawer, focus return,
  Escape, skip link, `aria-current`). Update unit tests in
  `projects-capabilities.test.tsx`, `projects-management.test.tsx` and any
  shell snapshots. Add all 30 route breadcrumb expectations.
- Keep current archived banner behavior and generic error copy; do not expose
  member identity/internal fields in shell metadata.

**Tests required:**

- Frontend unit: nav config capability filtering for owner/editor/builder/
  viewer; external variant (no Suppliers/Visits/Settings/Members/Audit; optional
  Orders/Budget/Schedules per capabilities); breadcrumb generation for all 30
  routes including `/change-password`, `/members`, `/settings`, `/audit`,
  `/files`, `/capture`, invite/reset routes, compare and nested details;
  default-landing helper for viewports/roles/deep links; `/` redirect states.
- Playwright/e2e: updated existing journeys J1–J7 selectors; drawer open/close
  keyboard at phone; focus return; skip link on every route; `aria-current`;
  configured screenshots; axe at desktop (1440/1280) and 360 px with drawer and
  menus open/closed; no horizontal overflow; deep-link refresh for all route
  shapes including compare/capture/static child.
- Accessibility: run `a-axe-sweep.spec.ts` explicit route list including
  `/change-password` and all auth/project states; keep keyboard assertions.

**Acceptance criteria:** All 30 routes render in the shell (or AuthLayout where
appropriate) without URL changes; no page lists navigation options of its own;
Settings/Account are reachable only from menus/avatar (and account route direct
URL still works for deep-linking); breadcrumbs match the complete table on
every route; default landing respects viewport/capability/role and remembers
state; axe and keyboard tests pass at desktop and 360 px; existing journeys
pass with updated selectors; static export build and route manifest include
all routes.

**Verification targets:** `make test-frontend`, `make lint`,
`make typecheck`, `frontend-build` via `make frontend-build`, `make ci` (schema
unchanged), `make e2e`, focused axe/keyboard specs; `make schema-check`.

---

### Phase U3 — Landing, sign-in, projects screen, first run and account preferences

**Goal:** Make onboarding and sign-in one connected, role-aware path; expose
project choice/continuation; gate project creation by the actual capability;
support the three-step first run; preserve forced password change and invitation
security semantics.

**Dependencies:** U1, U2 (shell/AuthLayout patterns), U0 decisions.

**Backend changes:**

- Add read-only caller role to project list responses so the Projects screen
  can render role badges (owner/editor/builder/viewer) and external "shared"
  context without fetching project detail per row. Implement by deriving from
  the existing `membership_map` in `ProjectViewSet.list()`/serializer context;
  keep redaction behavior and list query bounds; add tests for roles/non-member/
  revoked/expired/external redaction and update `backend/openapi.yaml` +
  `frontend/src/lib/api/schema.d.ts` with `make schema`. No migration.
- Do not add a server preference endpoint; preferences are device-local.
- Confirm/project existing behavior: `POST /projects/` remains gated by
  `User.can_create_projects`; `my_role` is not a new authorization mechanism.
- Invitation preview/accept: verify preview fields (`project_name`, `role`,
  `masked_email`, `expires_at`) and role-specific copy; keep current accept
  contract (no session creation). If owner chooses direct session on accept,
  do not implement silently: require a separate security ADR and tests for
  S01/S06/S09/S32/S10.
- No schema change for project creation fields (address/description/currency/
  price_basis/default_tax_rate/timezone already exist). Browser-locale defaults
  are client-provided values using existing optional fields; server defaults
  remain for unset values. No IP lookup.

**Frontend changes:**

- `U3-T1` AuthLayout and restyle login, MFA, reset request/confirm and invite
  pages (`app/login/page.tsx`, `app/mfa/page.tsx`,
  `app/reset-password/page.tsx`, `app/reset-password/confirm/page.tsx`,
  `app/invite/[token]/page.tsx`, `app/change-password/page.tsx`): wordmark,
  one card, one help line; remove middle-dot tagline; show/hide password
  control on login/password forms; use Next `<Link>` for "Forgot your
  password?"; keep `validateNext()` same-origin `next`; add `inputmode` on MFA
  code; add "Use a recovery code" switch that reuses the existing MFA verify
  endpoint (no backend contract change); keep one-time-code autocomplete; error
  copy rules. Forced password change must use an accessible shell-free form
  and redirect to validated `next`/`/projects`.
- `U3-T2` Projects screen (`features/projects/components/projects-list.tsx`,
  `app/projects/page.tsx`): Continue card for last-opened project (localStorage
  id; fetch its `GET /dashboard/` once for progress/needs; stale/inaccessible
  id falls back to list/server error), project rows with status/role badges
  (from new list field), search field when more than six projects, archived
  filter, `+ New project` button opening the quick-add/first-run flow, empty
  state. Hide/disable New project when `me.can_create_projects` is false and
  show a clear access message; server remains authoritative. Continue should
  open the stored project only after membership/list confirms access.
- `U3-T3` First-run wizard (no projects) as a three-step full-screen sheet with
  `sessionStorage` draft: name + optional address; collapsed "Money and region"
  with default currency/price basis/tax/timezone (browser `Intl` default where
  available, no external lookup); room type chips creating rooms via existing
  `POST rooms/` (use `RoomType` labels; avoid duplicates client-side); optional
  work-type chips from seeded `DEFAULT_CATEGORIES` stored locally to rank type
  chips (no records created); skippable except name; error handling preserves
  entered values; completion lands on Rooms with Next steps card. Existing
  endpoints only; no backend wizard state.
- `U3-T4` Next steps card on Rooms (Add first item, Add store visited, Invite
  someone) dismissible and auto-hiding after an item and store exist;
  dismissal per project/device; accessible status, not a modal.
- `U3-T5` Account preferences: restructure `/account` into SettingsLayout tabs
  Security (change password/MFA/recovery/disable), Sessions (sign out/sign out
  everywhere), Preferences ("Open my only project automatically", default on,
  stored per device/user). Destructive actions use ConfirmDialog. Preserve MFA
  recovery-code one-time display and existing security copy. Do not add
  server-managed preferences.
- `U3-T6` Invitation copy per role from preview (builder sees approved
  selections wording); keep accept flow/login `next` per Q-03; add AuthLayout
  styling and one-time invite link copy retained where applicable.
- `U3-T7` Implement preference behavior in login/projects routing: when
  preference is on and list has exactly one accessible project, auto-open it
  (after forced-password check); otherwise show Continue/list; `next` always
  wins for deep links; preferences never override server access.

**Tests required:**

- Backend: project list role field for owner/editor/builder/viewer/anonymous/
  non-member/revoked/expired; list query-count bound; redaction of external
  fields remains; S04/S05 sweeps unchanged but pass; invitation preview copy
  contract; forced password behavior remains covered.
- Frontend unit: projects list Continue/roles/search/archived/empty/
  no-create-permission; wizard step persistence/validation/skips/room chips/
  no-category-creation; preference routing and one-project auto-open; login
  show-password/forgot `<Link>`/next rejection (`validateNext`); MFA recovery
  switch and numeric input; AuthLayout/invite role copy; account tabs and
  destructive confirmations.
- E2E: new J11 first-run onboarding (new user → project with rooms under 90 s
  journey and axe), updated sign-in/project journeys, builder invite accept
  login-with-next, forced-password redirect regression; 390 px and desktop;
  axe every new state; no horizontal overflow at 360.

**Acceptance criteria:** New user from invitation/sign-in to a project with
rooms in <90 seconds in the Playwright J11 scenario; `next` redirects reject
off-origin paths; Continue/list/roles/search/archived/empty states usable;
New project hidden without `can_create_projects`; wizard survives reload and
uses existing endpoints; Next steps card works; account preferences stored
locally and honored; forced-password redirect/axe preserved; no new public
endpoints.

**Verification targets:** `make schema`, `make schema-check`,
`make migrations-check` (no migration expected), `make test-frontend`,
`make e2e`, `make ci`; targeted backend project/permission/S05 tests.

---

### Phase U4 — Quick-add pop-ups and form migration

**Goal:** Replace inline creation cards, native multi-selects and awkward
controls with one accessible Sheet/Dialog quick-add pattern and shared field
components, preserving all validation and server error handling.

**Dependencies:** U1 (primitives), U2 (AddMenu/shell), U3 (Projects screen).

**Backend changes:** None planned. Reuse existing endpoints and zod/RHF
validation. Verify field limits/required fields against serializers
(project name/address/currency/basis/tax/timezone; room name/type/level/
description/internal_notes; requirement name/category/quantity/unit/priority/
needed_by/estimated_unit_cost/notes; supplier name/type/website/phone/email/
internal_notes; member invite fields/flags/expiry). Do not change API request
shapes. Category remains required for a renovation item; the item pop-up must
require/select a type chip (seeded type) rather than sending an invalid blank.
If a required field is missing from a pop-up's primary fields, it lives under
More details or is defaulted as documented in `docs/UX_GUIDE.md`.

**Frontend changes:**

- `U4-T1` Build `QuickAdd`/shared Sheet/Dialog wrapper over the U1 primitives:
  bottom sheet <768 px (full width, max 90% dynamic viewport height, drag
  handle, sticky footer, safe-area padding) and centred dialog ≥768 px
  (32 rem); Alternative form side panel ≥1024 px (36 rem). Preserve existing
  `ConfirmDialog` API/tests. Pattern rules: title verb + noun; camera button
  slot (hidden until OCR; camera only with upload permission); required fields
  first; **More details** disclosure; sticky footer primary action named like
  trigger; "Add and create another" where useful; toast with matching verb and
  View action; `sessionStorage` drafts for long forms; error mapping to fields
  or `role="alert"` summary; focus return to trigger; autofocus first field
  desktop only; failure keeps values and sheet open; close on success and
  invalidate TanStack Query.
- `U4-T2` Implement Project, Room, Renovation item and Store pop-ups
  (`6.2`), reusing existing hooks/API and schemas. Use chips for enumerations
  (room type, supplier type, priority), searchable combobox for long lists
  (rooms/suppliers/items as applicable), styled native select only for short
  fixed lists (unit/status). Project pop-up is the normal create path after
  first run; Room/Item/Store pop-ups open from headers, AddMenu and relevant
  flows. Member invite pop-up can be implemented here or in U8 when the
  Members page is restyled; keep the existing one-time invitation link copy and
  do not auto-send when email is unconfigured beyond existing behavior.
- `U4-T3` Replace inline creation cards and inline edit sections in
  `features/requirements/components/rooms.tsx`,
  `requirements/requirements.tsx`, `features/suppliers/components/suppliers.tsx`
  and `features/projects/components/create-project-form.tsx` with the pop-ups;
  row menus (`⋯`/pencil) open edit mode. Preserve archive/restore confirmations
  and existing success/error semantics; remove the inline "Create a …" cards.
  `RoomCreateDialog`/`RequirementCreateDialog` native dialogs are replaced by
  the shared wrapper while retaining their accessible names.
- `U4-T4` Replace `<select multiple>` and the largest raw `<select>` elements
  with ChipGroup/Combobox patterns; visit and capture forms may temporarily
  retain their shape until U5, but no new native multi-select is introduced.
  Ensure comboboxes open as bottom sheets on phones and inputs are ≥16 px.
- `U4-T5` Wire AddMenu (header and phone centre +) to QuickAdd entities by
  capability: owner/editor get available add actions; external members do not
  see write/add controls. Add menu entries for Store visit/Product photo remain
  hidden/disabled until U5/U7 respectively or open their routes with the new
  flow when implemented.
- Toast/live-region component: one at a time, 5 s, role=status, optional action;
  no JS layout animations beyond reduced-motion-safe feedback.

**Tests required:**

- Frontend unit: each pop-up open/close, Escape, focus return, autofocus
  behavior, field validation (reuse existing zod schemas), server envelope
  errors mapped/summary, failure retains values, Add and create another, More
  details, chip/combobox keyboard interaction, toast + query invalidation,
  sessionStorage draft restore/cleanup, mobile sheet safe-area class/height,
  external member no-fetch/no-add-controls, icon-only accessible names.
- E2E: update migrated pages/journeys to use Add buttons/sheets; verify
  keyboard-only creation at desktop and 360 px with on-screen keyboard/sticky
  footer; focus return; axe on each open sheet at desktop/360; no horizontal
  overflow; existing validation/server-error tests pass (update selectors only,
  not assertions).

**Acceptance criteria:** No page ends in an inline "Create a …" card; each
migrated pop-up is keyboard/screen-reader operable, returns focus, works at
360 px, and preserves validation; old native dialogs for migrated entities are
removed without breaking `ConfirmDialog`; AddMenu capability-gated; toast/copy
consistent with `docs/UX_GUIDE.md`; all existing journeys pass with updated
selectors.

**Verification targets:** `make test-frontend`, `make lint`, `make typecheck`,
`make e2e`, `make ci`; `make schema-check` (no API change expected).

---

### Phase U5 — Phone flow: store → renovation item → room and capture rework

**Goal:** Make the in-store phone flow fast and phone-first: Stores home/visit
wizard, visit session with camera capture, and a product capture workspace that
is store/context first, while reusing the existing visit/option/draft/offer/
price media endpoints.

**Dependencies:** U1, U2, U4; U3 for project landing/navigation.

**Backend changes:**

- Core flow needs **no new endpoint or migration** after verification:
  `GET/POST /suppliers/` and branches; `GET/POST /requirements/` (category
  required) and `PATCH /requirements/{id}/` room; `GET/POST /visits/`,
  `PATCH /visits/{id}/`, visit actions, and `update_visit()` accepting
  `requirements`/`options` sets after creation; `POST /options/` drafts;
  `POST /assets/`; `POST /options/{option_id}/offers/` and
  `/offers/{offer_id}/prices/`; `POST /options/{id}/complete/`.
- Add focused regression tests pinning the U5-T6 behavior: a newly created
  option can be added to an existing visit via `PATCH /visits/{id}/` (and
  removed/replaced), and a requirement can be linked after visit creation;
  cross-project/archived/wrong-branch behavior remains rejected (S02/S03).
  Update `apps/visits/tests/test_visits.py` as needed; no serializer/schema
  change.
- Keep validation honest: supplier required for visit; `visited_on` remains
  required (wizard sends today and exposes Details); follow-up `due_on`
  remains required (wizard defaults +7 days); store/room/type links remain
  project-scoped. No "open/finish" server state is added (Q-06).
- If a future scale requirement shows the existing 200-item/pagination pattern
  is insufficient for Stores home recent lists/wizard search, defer server-side
  search/overview to U6 rather than inventing a new endpoint now. Use existing
  filters/ordering (`supplier`, `ordering`, `search`) and bounded pages.

**Frontend changes:**

- `U5-T1` **Stores home** on `/projects/[id]/visits` for phone: primary "At a
  store" action, Resume for a locally active session, recent stores with last
  visit dates derived from visits/suppliers, store links; desktop keeps the
  visit timeline grouped by month/filter controls (filters may be restyled in
  U8) and adds a clear Start action. Do not show internal-only visit UI to
  external members (existing `internal.view` gate).
- `U5-T2` **`VisitWizard`** (three steps + Start) with sessionStorage state:
  1. Store: searchable combobox; add store inline (QuickAdd store with type
     chips); camera/Scan card hidden until OCR enabled; branch chosen with
     last-used branch default; date today under Details; next disabled until
     store selected.
  2. Items: search/filter chips by room and renovation type; checklist of
     requirements with last-visit items suggested/pre-checked (not forced);
     inline add item (name + type chip/category; creates requirement with no
     room); default room filter All rooms.
  3. Room: chips for rooms ordered by local use; each new/changed item shows
     current/new room; one-tap assign via `PATCH requirement`; Add room inline
     chip; Skip for now allowed because room is optional.
  Start creates the visit via `POST visits/` with selected requirements/
  options if any; on reload/back/forward restore state and show Resume. No
  native multi-select.
- `U5-T3` **Visit session** `/projects/[id]/visits/[vid]`: split the large
  `features/visits/components/visits.tsx` (about 1,040 lines) into
  `VisitSession`, `VisitSummary`, `FollowUps` (and a small edit form/menu).
  Session shows store/branch/date, item chips, captured alternatives, camera
  button bound to the visit store/current item, list updates after capture,
  follow-ups, Finish visit sheet (optional notes, add follow-up default +7
  days) and retains archive/restore/edit behavior. Completed/archived visits
  render read-only summary; preserve linked requirement/option/photo tests.
- `U5-T4` **Capture rework:** split
  `features/products/components/capture.tsx` (about 760 lines) into
  `ImageCapture` (in-app/getUserMedia-on-tap with file-input `capture`
  fallback, track stop on stop/unmount, client downscale ~1,600 px long edge,
  upload through existing `uploadAssetXhr` with progress and retry, HTTPS
  caveat documented), `AlternativeForm` (sheet/panel; name/photo/notes/
  barcode/type/room/supplier/price; More details; existing draft/complete
  semantics), and a context binder that fills store/item/room from the active
  visit or chosen item. Keep `BarcodeField` native/fallback/manual entry;
  keep Phase 13 draft list/Resume and optional supplier+price endpoints.
  Store first on phone; product second.
- `U5-T5` Save + next loop: after Save/Save and next in a visit session, reset
  fields while keeping bound store/item/room, camera remains ready for another
  capture, show a status tick; preserve immediate explicit upload retry with
  in-memory `File`/values and draft id as the fast path. Durable device queuing
  on network failure is added in U5B (ADR 0058), not deferred.
- `U5-T6` Verify/pin visit update after capture: after completing/saving an
  alternative, PATCH the visit `options` array to attach it (existing
  endpoint); do not create alternatives via destructive replacement of other
  links; handle partial failure by preserving draft and showing retry/direct
  link to the visit.
- `U5-T7` "Shop for this": item/alternative action starts the visit wizard with
  item and store preselected via query parameters (extend the existing
  `?supplier=`/`?option=` parsing in `app/projects/[id]/visits/page.tsx` to
  support a requirement; desktop and phone share the wizard); no backend
  change. Store detail "Start a visit here" uses the same path (U6 adds
  detail actions).
- Navigation/default landing: phone opens Stores (`/visits`) only for internal
  members with `internal.view`; if an external member somehow deep-links a
  visit, `ForbiddenState`/403 remains; AddMenu "Store visit" opens wizard.

**Tests required:**

- Backend: existing visits/options/assets/prices suites + new regression tests
  for adding/removing options and requirements via visit PATCH after creation;
  cross-project/archived rejection; query counts for list/get unaffected;
  permission matrix and S05 sweep stay green; no schema change expected.
- Frontend unit: Stores home recent/resume/local session; wizard all steps,
  validation, room skip, inline add, last-visit suggestion, search/filter,
  sessionStorage reload/restore; visit session/capture binder/prefill/store/
  item/room binding, Save + next, retry preserving file/values, camera track
  stop on unmount, no multi-select; follow-up default +7; permissions
  (external no Store visits/Capture; missing upload permission still draft
  flow); barcode scanner tests stay green.
- E2E: new J8 mobile store-first journey at 390 px (tap count ≤6 / under 30 s
  measured for logging a product at a known store; wizard reload survival;
  no multi-select; capture Save + next; Finish visit) plus desktop share of
  the same components; update journey 7 (`a-capture.spec.ts`) and visit
  journey for new labels/sheets; axe desktop+360/390; no horizontal overflow;
  deep-link refresh on `/visits` and wizard state.

**Acceptance criteria:** In Playwright mobile J8 and on a real phone, logging a
product at a known store is ≤6 taps and <30 s; wizard survives reload and
Skip for now; visit session/capture are shared components and Save + next works;
no native multi-select remains in visit/capture; builder/viewer remain denied
and fire no internal requests; all existing visit/capture tests updated
honestly and pass. Immediate upload retry remains the fast path; durable queued
uploads are completed in U5B (ADR 0058).

**Verification targets:** `make test-backend` targeted visits/products/media
tests, `make test-frontend`, `make e2e`, `make ci`; `make schema-check` (no
API shape change expected); optional real-phone test recorded in
`docs/TESTING.md`/U10.

---

### Phase U5B — Durable queued uploads (E7 / ADR 0058)

**Goal:** Make phone capture resilient to poor signal by durably queueing pending
captures on the device and retrying them (automatically in the foreground or
manually) without duplicate drafts/assets/offers, data loss, hidden uploads or
cross-user leakage. This is E7 committed scope per owner decision 4 and ADR
0058; full offline browsing/editing and service-worker background sync remain
non-goals.

**Dependencies:** U0, U1 (primitives/toast), U3 (auth/project context), U4, U5
(`ImageCapture`, `AlternativeForm`, context binder, visit session), and the
existing core idempotency, media and product services. Must land after U5 and
before U6/U7/U8/U9/U10 per §3.5.

**Backend changes:**

1. **Queued capture write idempotency (additive; no server-side queue state):**
   - The device queue replays the user's Save / Save and complete intent through
     the existing capture endpoints. Pin in the implementation and OpenAPI the
     exact minimal write path used by a queued capture: draft option create
     (`POST /options/`), asset upload (`POST /assets/`), and the offer/price/
     complete steps the selected intent requires. No new public endpoint and no
     server-side queue resource are added; queue state lives only on the device.
   - Accept the existing core idempotency contract (`Idempotency-Key` header,
     same key+body replay returns the original response/status, different body
     is `409 idempotency_conflict`, actor+project+operation scoped, TTL/purge
     via existing idempotency cleanup). Reuse the existing idempotency model/
     service; add a migration only if the existing record needs an additive
     scope field and document it. Missing header preserves current non-queued
     behavior; queued requests always send a client-generated UUID key.
   - Replays must not create a second draft option, asset row/file/processing
     task, offer, price or duplicate audit event. Handle a lost response after
     commit (replay returns the existing resource) and concurrent same-key
     requests deterministically. Cross-user/cross-project key reuse is rejected
     or isolated and never leaks responses.
   - Add OpenAPI/schema/docs for the header, replay and `409` behavior; keep
     existing permission/capability checks and error envelope unchanged.
2. **Tests:** idempotency replay/conflict/body-hash/scoping/concurrency/lost-
   response/audit-no-duplicate/no-duplicate-file-processing for the queued path;
   authorization/cross-project/archived/capability rejection remains unchanged;
   query-count/list bounds unaffected; existing S17 idempotency/test coverage
   stays green (no new S-id allocated by this phase; if implementation changes a
   register control it must update the register in lockstep).

**Frontend changes:**

- `U5B-T1` Build a versioned, bounded IndexedDB queue module (for example
  `frontend/src/features/capture-queue/`; no service worker) storing pending
  captures per authenticated user/project/device: client-downscaled photo blob
  (same ≤~1,600 px long-edge upload blob as U5, not raw originals), minimal
  draft fields and save intent, context ids (store/item/room/visit), generated
  idempotency key, timestamps, attempt/backoff and last sanitized error. Enforce
  bounds (max 20 pending captures, 100 MB, 7 days; values tested), defensive
  parsing/migration, quota handling with clear user action (never silently
  drop), no tokens/cookies/secrets/OCR text, and no storage of unrelated PII.
- `U5B-T2` Build the sync engine: runs only while the app is open/foreground
  and online (plus manual Retry), only for the currently signed-in same user;
  single-flight per item; exponential backoff capped; stops and prompts on
  401/403 (session/capability) with no cross-user replay; keeps 4xx validation/
  conflict errors visible as `needs attention` instead of blind retries; retries
  network/5xx; maps API errors to existing copy; invalidates TanStack Query on
  success; removes the item only after server confirmation. Never upload
  without the explicit Save/Save-and-complete user action. No service worker or
  background sync.
- `U5B-T3` Integrate with U5 capture/visit session: when Save, Save and next or
  Complete fails due to network/upload error, persist the queued item and show
  "Saved on this device. Uploading when connection returns." with Retry and
  Discard (confirm); keep immediate in-memory retry as the fast path; allow
  continuing/next-capture while queued; preserve draft/context binding and
  existing Phase 13 draft semantics. Add a clear pending-uploads indicator/list
  accessible from Stores home, visit session and capture (review before sync,
  per-item status, pending count), accessible status/live-region updates, 44 px
  controls and 360 px layout. On sign-out, confirm discard of pending items and
  clear the queue; clearing on success and explicit Discard must remove both
  metadata and stored blobs.
- `U5B-T4` Copy and guide: add the pending-upload copy/storage/privacy/limits to
  `docs/UX_GUIDE.md`; no jargon; no offline-mode claims. Reuse U1 Toast/Sheet/
  Menu primitives; lazy-load the queue module where practical; ensure the queue
  indicator does not fetch forbidden data for external members.

**Tests required:**

- Backend: idempotency replay/conflict/different-body/cross-user/project/
  operation/concurrency/lost-response/no-duplicate-audit/no-duplicate-asset-
  processing for the queued write path; existing S17-style idempotency and
  permission/cross-project/archived/capability tests stay green; query-count
  bounds and OpenAPI/schema tests; no new public endpoint/S-id.
- Frontend unit: IndexedDB persistence across reload, bounds/eviction/quota
  failure, defensive parsing/versioning, sign-out clear/cross-user isolation,
  backoff/single-flight/stop-on-401-403/needs-attention-on-4xx, no upload
  without explicit Save, retry/discard confirmation, success cleanup, pending
  indicator accessibility/copy, no service-worker registration, no storage of
  tokens/secrets/OCR text, capture/visit integration and existing capture/
  scanner/draft tests green.
- E2E: J8 extension (or dedicated offline-queue spec) with network blocked/
  aborted or context offline: Save capture → queued status → reload preserves
  queue → restore network/manual Retry → exactly one draft/asset/offer appears
  and queue clears; simulated lost response/retry proves no duplicate; 401/403
  stop prompt; Discard removes; sign-out clear; axe desktop/360; no horizontal
  overflow; verify no `/service-worker` registration/offline caching.

**Acceptance criteria:** With network blocked in Playwright and on a real phone
check where feasible, a capture saved at a store survives reload/tab discard,
shows clear pending status, and syncs once when connectivity returns or Retry is
tapped; no duplicate draft/assets/offers/audit rows after retry or lost
response; queue is bounded, user/project scoped, cleared on success/sign-out,
never stores tokens/secrets/OCR text, and never replays across users; 4xx/auth
errors are actionable and not blind-retried; no hidden uploads, service worker,
background sync or full offline mode; accessible at desktop/360 with axe clean;
existing capture/visit tests and schema/schema-check/ci/e2e gates green.

**Verification targets:** `make schema` + `make schema-check`,
`make migrations-check` (only if the idempotency model changes), `make layers`,
`make test-backend` (targeted core idempotency/options/media/visits/security),
`make test-frontend`, `make e2e`, `make ci`.

---

### Phase U6 — Desktop flow: room → renovation item → store and read-model extensions

**Goal:** Make the desktop review flow room-first and complete the shared
record chain (room → item → alternatives → stores/prices, plus store view),
adding the minimal bounded backend read models required by the screens.

**Dependencies:** U1, U2, U3/U4, U5, U5B (stable shared capture/queue
components). Backend changes require an ADR using the next free number after
`0060` (`0061+`; verify at action time) for new read shapes and layer placement.

**Backend changes:**

1. **Unassigned requirement filter:** Add declared `unassigned` boolean filter
   to `RequirementFilterSet` (`apps/requirements/views.py`) using
   `room__isnull=True` (or equivalent) composed with `selectors.visible_to`.
   Document in OpenAPI; add filter tests, query-count test and S05 external
   visibility checks. No migration.
2. **Dashboard read extensions:** Extend `apps/dashboard/selectors.py`,
   `serializers.py`, `views.py`/`DashboardSerializer`:
   - per-room decided/total breakdown (bounded grouped aggregate; define
     "decided" statuses in `docs/UX_GUIDE.md`/ADR and test boundary statuses),
     alongside existing `by_status`/`by_room` totals;
   - internal-only due follow-ups (e.g. count/list from `VisitAction` due on or
     before today, not completed, non-archived visit/project) gated on
     `internal.view`; external response omits the field with no leakage;
   - preserve existing `orders.view`-gated `upcoming_deliveries` and
     `audit.view`-gated recent audit; keep budget summary frontend-side as
     ADR 0023 (no double compute).
   Add query-count tests (constant bounds), S05 sentinel tests for external
   responses and status filters, OpenAPI/frontend type regeneration.
3. **Where-to-buy read model:** Extend `apps/products/selectors.py`
   (`comparison()` plus a bounded helper), `serializers.py`
   (`ComparisonSerializer`), and `RequirementComparisonViewSet.retrieve` to
   include a store-grouped offers view across the requirement's visible
   alternatives (store, branch, option/alternative id, availability, lead time,
   current price fields as decimals, captured date, preferred flag). Use
   existing `visible_to(member, Offer)` and `current_prices_for_offers`
   (consider bounding/streaming for volume; note `docs/IDEAS.md` known
   `current_prices_for_offers` streaming concern). Honor `prices.view`:
   - internal members see all non-archived offers for visible non-draft
     alternatives consistent with comparison filters;
   - external members retain approved-only/preferred-offer visibility and see
     price fields only with `prices.view`, with neutral/null price signals
     otherwise.
   Classify any new price-bearing serializer fields in `projects/visibility.py`
   (`PRICE_FIELDS`), add S05 assertions and query-count coverage, regenerate
   OpenAPI/types.
4. **Supplier summary/overview read endpoints (internal-only):** Add
   project-scoped read endpoints in the higher layer (`apps/visits/views.py` +
   `urls.py` or the phase-ADR-chosen higher-layer app) rather than importing
   visits/products upward into layer 5 `suppliers`:
   - a **supplier overview** endpoint (e.g.
     `GET /projects/{pid}/suppliers/{supplier_id}/overview/`) returning the
     supplier summary, branches/contact, visit timeline, and items seen here
     grouped by room (requirements/options linked by visits and/or offers), with
     latest offers/prices by store; capability `internal.view` (external
     capability-first 403, non-member 404);
   - a **supplier summaries** list endpoint (e.g.
     `GET /projects/{pid}/supplier-overviews/`) for last visit date, visit
     count and distinct item count per supplier so the Stores list avoids N+1.
   Define exact contracts in the U6 ADR; selectors bulk-fetch and group in
   Python without money math; price-bearing fields classified and existing
   price-capability rules honored (internal owner/editor have `prices.view`;
   still gate defensively). Add S02/S03/S04 route matrix cases × 8 actors,
   S05 route sweep/sentinel coverage, query-count tests, OpenAPI/types/docs/API.
5. **Provenance/seen-at:** No new backend endpoint required: existing
   `GET /visits/?requirement=` and `?option=` filters support provenance chips
   and visit links; add regression tests if missing. Ensure list pagination/
   ordering and cross-project/S05 behavior remain intact.
6. **No data migrations** are expected for these read-model/filter additions.
   Keep existing `apps` layering valid (`make layers`); add/update
   `.importlinter` only if a new module/app is introduced.

**Frontend changes:**

- `U6-T1` **Rooms tiles:** use room swatches from `lib/ui/tone.ts`, progress
  bar and decided/total from dashboard room progress, needs-decision count,
  `+ Room` QuickAdd, unassigned-items tile (from dashboard/or requirements
  `unassigned=true`), empty state with room-type chips; row/card actions via
  menu/sheet. Room edit via sheet; preserve archive/restore confirms.
- `U6-T2` **Room detail:** header with swatch; Tabs Items / Photos and files /
  Notes; items as schedule rows (status chip/priority/chosen alt/budget where
  permitted); `+ Item` and camera (attach reference photo via existing media
  target), status filter; preserve photos/files gallery/uploader and archive/
  restore; edit via sheet. **Item detail:** header with status control using
  existing transitions (confirm dialog; keep permission/transition rules),
  quantity/unit/estimated budget display; **Alternatives** (existing options
  list/section + `+ Alternative` sheet); **Where to buy** grouped by store
  using the new comparison read model; **Seen at** visit chips via existing
  visit filter; tabs Alternatives/Files/History (history internal-only keeper);
  preserve decisions/comments sections (can be restyled in U8 but keep
  functionality, capability gating and external redaction); compare/Shop for
  this actions.
- `U6-T3` **Store detail** `/suppliers/[sid]`: contact block with safe phone/
  email/website rendering (`safeHttpUrl` http(s)-only, `rel=noopener
  noreferrer`), branches (existing create/edit/archive/restore moved to
  sheets/menus), visit timeline, **items seen here grouped by room** and
  prices from the new overview endpoint, **Start a visit here** primary action,
  photos/files preserved. No automatic third-party map URL is added unless the
  owner approves a documented external link; render address as text with a
  safe optional link only if explicitly configured in a later ADR.
- `U6-T4` **Provenance chips and unassigned items:** alternatives/visits show
  "Added at {store}, {date}" links using cached visit data/endpoint; item lists
  show "No room yet" chip with one-tap Assign room sheet (`PATCH requirement`);
  unassigned items visible/fixable from Rooms; preserve external redaction
  (external never sees internal visits; approved selections remain read-only).
- `U6-T5` **Compare and Overview:** restyle comparison with `wide` container,
  sticky first column, highlighted best price/differences, mobile swipe/picker
  (preserve table focusability/axe), shortlist/approve actions only where
  capability allows and external restrictions respected; Overview becomes
  Needs you + room progress + budget strip + recent activity using dashboard
  data and existing budget block/fetch once, no section-list navigation.
- Lazy-load/query discipline: reuse query cache for breadcrumbs; paginate
  lists; avoid per-row API calls for store summaries/progress; add skeleton
  rows shaped like results.

**Tests required:**

- Backend: new selector/service/route unit tests success/validation/permission;
  query-count bounds at 1,000 rows for dashboard/requirements list/where-to-buy/
  supplier summary/overview; S02 cross-project, S03 FKs, S04 matrix discovery
  cases for every new route × 8 actors, S05 external sentinels for
  where-to-buy/dashboard/supplier endpoints (external 403/omitted price
  fields/no internal notes/visits), visibility-guard classification, OpenAPI/
  schema regeneration, no migration expected.
- Frontend unit: room tiles/progress/unassigned; tabs and detail sections;
  where-to-buy grouping and price redaction; seen-at/provenance; store overview
  rendering and Start visit link; no-room assignment; compare responsive/
  keyboard; overview needs/progress/budget gating; no-fetch for external
  restrictions.
- E2E: new J9 desktop room-first review (Rooms → Room → Item → store selling
  chosen alternative in three clicks; deep-link refresh compare/room/item/store);
  cross-flow test creating an item on phone and seeing store/visit/photos on
  desktop; unassigned assignment; axe desktop+360; visual baselines; update
  existing products/requirements/budgets/purchasing/suppliers/visits journeys
  for moved selectors/sheets.

**Acceptance criteria:** From Rooms a user reaches the store selling an item's
chosen alternative in three clicks; phone-created item shows store/visit/
photos on desktop; unassigned items visible/fixable from Rooms; where-to-buy
and store overview respect all capability/external/redaction rules; no N+1
list regressions; existing UX flows remain intact.

**Verification targets:** `make schema` + `make schema-check`,
`make migrations-check`, `make layers`, `make test-backend` (targeted
dashboard/requirements/products/visits/permission/S05/query-count suites),
`make test-frontend`, `make e2e`, `make ci`.

---

### Phase U7 — OCR capture and suggestions (new capability; approved under ADR 0056)

**Goal:** Add a safe, optional, feature-off-by-default OCR suggestion capability
for store cards, product labels and price tags, using existing image upload/
sandbox privacy controls and suggestion-only UX (nothing auto-saved), with
owner approval recorded in ADR 0056, evaluation, register controls and measured
resource limits.

**Dependencies:** U1 (ImageCapture/primitives), U4 (QuickAdd sheets), U5
(capture/context binder), U5B (durable queue must not conflict with camera/
capture flow), backend consolidation Phases 1B/5 (sandbox/tasking), and
**ADR 0056** (owner decision 2, 2026-12-19). The 30-photo evaluation set is
needed for U7-T4 acceptance/accuracy evidence, not to start implementation.

**Approval gate (resolved):** Owner decision 2 approves OCR per plan and
**ADR 0056** records: reversing the legacy v1 non-goal "AI image extraction"
(decision-log A6; `docs/IDEAS.md` records the prior idea), backend choice
(default local Tesseract = option B), retention/redaction policy (Q-10),
queue/topology (Q-11), image/data limits, `http` backend policy (admin-only,
offline default) and new security-register IDs **S46–S49**. No separate owner
gate is required to start U7; production remains feature-off (`FEATURE_OCR_IMPORT=false`)
and owner/operator-enabled after U7-T4 evaluation/review. If targets are not
met, leave OCR off, hide controls and record the result honestly.

**Backend changes:**

- **Settings/checks:** Add `FEATURE_OCR_IMPORT=false`, `OCR_BACKEND=none|tesseract|http`
  (default `tesseract` when enabled, `none` disables; reject unknown/empty,
  and reject `http` without an admin-set validated `OCR_ENDPOINT` in production
  checks), `OCR_LANGUAGES=eng`, `OCR_TIMEOUT_SECONDS=20`,
  `OCR_MAX_PIXELS`, `OCR_CONCURRENCY=1`, text/suggestion/box caps. No
  user-supplied endpoints; no browser calls to OCR service; no telemetry. Add
  tests for defaults/validation and Compose/dev example wiring (feature stays
  false in release/base Compose; e2e stub override only in e2e config).
- **New app/model:** Add `apps/ocr` (layer placement and independence contract
  in `.importlinter`; the app imports only core/accounts/projects/media and
  never creates FKs to higher-layer target entities). `OcrResult` model +
  migration: project FK, asset FK to `media.MediaAsset`, target enum
  (`supplier_card|product_label|price_tag`), status
  (`pending|running|succeeded|failed`), backend, language, text (capped
  20,000 chars), word boxes/confidence JSON, suggestions JSON, confidence,
  timings, error code, requested_by, timestamps, `redacted_at` for retention
  redaction; check constraints/indexes; explicit serializer fields only; no
  hard-delete operations. Document in `docs/DATA_MODEL.md`.
- **Services/tasks:** `create_ocr_job(actor, project, data, request_id)` in
  `transaction.atomic()` validates feature flag ordering, capability
  (`catalog.write` plus `media.upload`/target write rules per ADR), same-project
  ready image asset, target choices, project not archived; creates `OcrResult`
  + `ocr.requested` audit (ids/enums only) in the same transaction; enqueues
  after commit by id. `process_ocr_job(job_id)` worker reloads/rechecks feature
  flag, project/asset/target, reads the **re-encoded display variant** bytes
  (never quarantine/raw), runs sandbox child, maps deterministic suggestions,
  updates status/result atomically; failures sanitized (`ocr_unavailable`,
  `timeout`, `invalid_job`, etc.), bounded retry policy, idempotent. Add media/
  asset-deletion hook registration (via existing hook/targets registry pattern)
  to redact OCR output when the asset is deleted/purged or retention runs;
  preserve rows/audit links; no hard delete.
- **Sandbox:** `apps/ocr/sandbox.py` + executable `sandbox_ocr.py` using the
  same parent/child pattern as `apps/media/sandbox.py`: minimal environment,
  RLIMIT memory/CPU, wall timeout, temp directory only, no Django settings/
  secrets in child, `tesseract` binary with English data local, output parsed
  with strict caps; non-zero/timeout/missing binary maps to sanitized failure;
  semaphore concurrency 1 in the parent. Test via seams/fake runner; include
  real binary smoke only in CI/integration when available and skip honestly
  locally (never claim unobserved real OCR accuracy).
- **Suggestion mapper:** `apps/ocr/suggestions.py` deterministic rules only (no
  language model): price/currency formats and was/now handling (values remain
  untrusted strings; no money arithmetic/totals), SKU/model/art-no patterns,
  EAN-13/UPC checksum validation, dimensions, phone/email/URL/postcode, store
  name as most prominent top line. Every suggestion carries `field`, `value`,
  `source_text`, confidence, box; cap values/length/counts; prove no HTML/
  script execution path and no auto-save.
- **Endpoints/permissions:** Add `POST /api/v1/projects/{pid}/ocr-jobs/`
  (`202` job) and `GET /api/v1/projects/{pid}/ocr-jobs/{id}/` (status +
  suggestions), both project-scoped `ProjectScopedViewSet` with declared
  `capability_map` (`catalog.write`; service also verifies upload/target
  capability per ADR); external builder/viewer capability-first 403 and never
  receive OCR text/suggestions; anonymous 401; non-member/revoked/expired 404;
  feature-off ordering deterministic 404 after auth/capability (like URL
  import) before throttle/archived behavior; new dedicated `ocr` throttle scope
  (e.g. 30/hour, pinned in production/test settings tests) for POST; GET
  detail unthrottled or appropriately scoped per ADR; no new public endpoints.
  Add `ocr.requested`/`ocr.completed`/`ocr.failed`/`ocr.redacted` audit event
  constants (metadata ids/enums only; no OCR text/notes).
- **Feature visibility:** Add additive `features.ocr_import` boolean to
  `MeSerializer`/`me_payload` from `settings.FEATURE_OCR_IMPORT` so the UI can
  hide all OCR controls when off; update schema/types and auth tests.
- **Image/runtime:** Add `tesseract-ocr` + `tesseract-ocr-eng` to runtime
  Dockerfile apt installs (keep non-root/read-only/no Node; no bundled service,
  no network dependency at runtime); update SBOM/Trivy/allowlist if needed and
  S36 static assertions. Measure memory/CPU of the app runner with OCR; if the
  current `app` resource limits are insufficient, update Compose resource/test
  assertions or adopt the optional `ocr` profile/worker fallback in the ADR
  (private network, media read-only, same image, no published port; never
  importer).
- **Security register:** Add S46 (OCR runs only on re-encoded image in
  sandboxed child with memory/CPU/wall limits), S47 (OCR output is untrusted
  text capped/rendered inert/never auto-saved), S48 (OCR endpoint admin-set
  only/never user-supplied; http backend reachable only from worker), S49 (OCR
  results redacted with asset and hidden from external members). Update
  canonical `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` §11.2 and byte-identical
  `docs/SECURITY.md`, `scripts/check_register.py` (`EXPECTED_IDS` S01–S49,
  docstrings/errors), and `backend/tests/infra/test_check_register.py`
  (including next-unallocated S50+ assertions; currently S46/S47 are asserted
  unexpected). All in the same commit as named tests.

**Frontend changes:**

- `U7-T1` Build `features/ocr/` (`api.ts`, `hooks.ts`, `schemas.ts`,
  `components/`, `index.ts`) with generated types only, TanStack Query
  mutations/polling with exponential/backoff capped at 30 s, stop on terminal
  or error, 404 feature-off notice, polling cancellation on unmount. Extend
  `ImageCapture` (U5) with in-app camera opened only on explicit tap
  (`getUserMedia`; file-input `capture` fallback; stop tracks; HTTPS caveat),
  client-side downscale to about 1,600 px long edge before upload, upload to
  existing asset endpoint, progress/error/retry, no hidden uploads/telemetry.
- `U7-T2` Build `OcrSuggestions` (chips with source text/confidence; "Use
  this" fills one field only; "Use all" shows changed fields; nothing saved
  until pop-up save; all values rendered as escaped text with `break-words`,
  never HTML; failure copy "We couldn't read this photo…"; manual entry always
  available). Wire the camera slot into Store, Alternative and Price pop-ups
  (camera visible only when `features.ocr_import` is true and upload/write
  capability is present; hidden when flag off, and no OCR requests are fired).
  Reuse the suggestion-only UX contract from `features/imports/` (S26).
- `U7-T3` For visit capture, bind the OCR job to the current draft/asset and
  current context (store/item) without changing the draft checkpoint semantics;
  apply suggestions through the same `setValue`/local field updates used by
  URL import; keep barcode scanner unchanged.
- `U7-T4` Evaluation record: owner supplies the 30-photo set; run the local
  backend, record hit rates/latency in `docs/ux/OCR_EVAL.md`; tune mapper
  only within deterministic rules; do not tune with real personal data. If
  targets are not met, keep OCR feature-off/hidden and record the limitation;
  never claim unobserved accuracy.
- E2E: J10 with the OCR stub backend (e2e-only feature flag/stub configuration,
  no real Tesseract requirement in CI) covering capture → upload → suggestions
  → apply one field → save; plus default-off test with real released config
  (no OCR controls, no OCR requests); axe desktop/360; untrusted text/XSS
  rendering; no auto-save.

**Tests required:**

- Backend: service success/validation/permission/feature-off ordering;
  external hidden (403/capability-first, no OCR data sentinel), cross-project/
  archived rejected; worker reload/recheck/idempotence/retry/failure; asset
  re-encoded-only read (never quarantine/raw); sandbox limits and missing
  binary; mapper hostile/edge fixtures (price formats, checksum, lengths,
  unicode, huge text, HTML/script strings); audit ids-only; query-count bounds;
  S46–S49 named tests (`test_s46_*` etc.); S02/S03/S04/S05 extensions
  (permission matrix new routes × actors; S05 sentinel absence for external
  OCR data/suggestions/text); visibility-guard classification; retention
  redaction tests; Compose/Dockerfile S36/S22 assertions if image/Compose
  touched; schema/migrations checks.
- Frontend: unit tests for camera fallback/permission denial/track stop,
  downscale/upload retry, polling/backoff/terminal/error/404 feature-off, no
  auto-save/overwrite, Use this/Use all, untrusted rendering, capability and
  flag gating (external/no OCR requests), store/alternative/price pop-up wiring,
  save failure preservation; existing capture/scanner tests remain green.
- E2E: J10 stub happy path + default-off real config; axe desktop/360; no
  horizontal overflow; visual baselines for OCR surfaces; owner real-phone
  camera test recorded (not claimed if unobserved).

**Acceptance criteria:** Owner approval/ADR 0056 recorded and the 30-photo
evaluation recorded in `docs/ux/OCR_EVAL.md`; UX plan §7.5 targets met and
owner enables the flag, or OCR stays feature-off with controls hidden and no
unverified claims; nothing saved without explicit user tap; external members
never receive OCR text/suggestions and fire no OCR requests; sandbox kills
over-limit/timeout jobs; feature flag off hides every OCR control and returns
fail-closed 404s; S46–S49 registered in the U7 implementation commit and
`make check-register`/`make ci` green; no new external service/network or
published port; memory/topology decision recorded. The production feature flag
remains default false and owner/operator-gated.

**Verification targets:** `make schema` + `make schema-check`,
`make migrations-check`, `make layers` (new app contract), `make check-register`,
`make test-backend` (targeted OCR/media/security/query/register suites),
`make test-infra`/`make compose-check` (image/Compose/config changes),
`make test-frontend`, `make e2e`, `make ci`, `make security` (dependency/image
scan updates); `make e2e`/integration real-Tesseract smoke only when available
recorded honestly.

---

### Phase U8 — Page-by-page restyle and cleanup

**Goal:** Apply the shell/design system to every remaining route and state,
remove legacy primitives/raw colour classes/native multi-selects/inline
creation cards and `·` metadata strings, and align all copy with the glossary.

**Dependencies:** U1, U2, U3, U4, U5, U5B, U6; U7 surfaces (OCR approved under
ADR 0056; production flag may remain off). No backend feature work expected
(only small bug-fix changes, schema checked).

**Backend changes:** None expected. If any page needs an API field, add it in
the owning phase's additive pattern with schema/permission/S05/query tests;
do not add endpoints for presentation-only grouping that can be done with
existing paginated data. Preserve all existing error codes/envelopes.

**Frontend changes:**

- Apply section 9 to every remaining route not rebuilt earlier:
  - **Files** (`features/media/components/files-library.tsx`,
    `photo-gallery.tsx`, `asset-uploader.tsx`) — thumbnail grid, kind/visibility
    filter chips, upload sheet with camera/file input, detail panel; preserve
    unassigned toggle, external visibility, status/reject copy, deletion/share/
    link permissions and authorisation.
  - **Members** (`features/projects/components/members-table.tsx`,
    `invite-form.tsx`, `change-member-form.tsx`, `components/audit-event-list.tsx`
    if shared) — member rows with role badges, `+ Invite` sheet (role/flag
    fields, optional 30/90-day expiry presets per A3 without changing server
    defaults, copy-link behavior), role change/revoke via row menus with
    ConfirmDialog; preserve external member list redaction/forbidden page;
    preserve one-time invitation link semantics.
  - **Settings** — sections Details / Money and region (currency, price basis,
    tax rate, timezone; preserve currency lock message/409 handling) /
    Renovation types (`CategoriesManager` restyled) / **Danger zone** containing
    Archive/Restore project moved out of the shell (project.manage only,
    existing confirm copy/consequences). No new settings backend fields.
  - **Audit** — day-grouped read-only feed with actor/entity chips and existing
    filters/endpoints; no mutation controls.
  - **Budget** — summary strip (estimated/approved/committed/actual/labels),
    room/type CSS bars, allocations/proposals as rows, approve/reject confirm
    sheet, mobile row layout; preserve server-computed money strings,
    `budget.view`/`budget.manage`, external read-only/notes-redacted behavior,
    currency/tax labels.
  - **Orders** — order list rows/status chips/delivery progress, `+ Order`
    sheet or existing create flow, detail header/totals/lines/delivery
    timeline, schedule/receive actions in sheets, idempotency-key handling
    unchanged, price-hidden external rendering unchanged.
  - **Schedules** — revision rows (issue date/number), Issue revision confirm
    sheet stating immutability consequences, CSV-only download links (never
    `PDF`), revision snapshot read-only with print stylesheet hook; preserve
    shared/priced gates and external rules, and preserve the current editor
    `schedules.issue`/sharing capability per owner decision 5 (A3: do not
    restrict schedule sharing to owner-only and do not change the matrix).
  - **Decisions/Comments/Photo gallery/URL import/Categories manager** — restyle
    with the component library while preserving permissions, redaction,
    suggestion-only URL import (`Use this`, no auto-save) and disabled/feature
    off copy; do not add new capabilities/behaviour.
  - **Auth/Account/Change-password/Invite/Reset** — ensure consistent
    AuthLayout/SettingsLayout components and error/loading states; verify
    `/change-password` remains shell-free while forced. Keep current auth
    policy/behavior/copy in UX phases; approved C1/C2/C4 policy and offline
    breach-check implementation belong to follow-up workstream W1 (ADR 0059).
  - Convert remaining raw `<select>` elements to Field/ChipGroup/Combobox as
    appropriate; remove all native `<select multiple>`.
  - Delete old primitive files only after no imports remain; remove the
    `check-ui-tokens` allowlist so any raw colour class fails; remove old
    `<details>`/inline creation/edit cards/metadata `A · B · C` strings and
    dead shell helpers; replace with structured StatusChip/Badge/Project
    metadata components.
  - Keep ConfirmDialog for consequential actions, loading/empty/error states,
    `role=status`/`role=alert`, 44 px targets, 360 px reflow and reduced motion.

**Tests required:**

- Frontend unit tests updated/extended for every restyled page/component
  (existing `api-modules.test.ts`, `budgets`, `purchasing`, `schedules`,
  `media`, `media-unassigned`, `decisions`, `imports`, `rooms-categories-
  dashboard`, `projects-management`, `suppliers`, `visits`, `products`,
  `requirements`, etc.) with no weakened assertions; new tests for settings
  Danger zone, tabs, filter chips, mobile rows, copy strings.
- E2E: update every existing journey for new labels/paths while preserving
  flow assertions; axe every route/state at desktop and 360; no horizontal
  overflow; token/check script test; content grep/test for banned jargon
  (`requirement` in UI, `option`/`supplier` as labels, metadata `·` strings)
  consistent with the agreed glossary exceptions in `docs/UX_GUIDE.md` (for
  example code/API field names remain unchanged).
- Visual baseline screenshots reviewed for all restyled routes; update
  baselines only via owner/reviewed diff, not auto-accept.
- `make schema-check` (no unexpected API drift), coverage gates hold.

**Acceptance criteria:** No raw colour class outside the token layer; every
route uses `PageHeader`, `PageContainer` and shared empty/loading/error states;
no native multi-select, inline creation card, `<details>` project menu or
middle-dot metadata sentence remains; old primitives deleted; all screens
functional and accessible at 360 px and desktop with owner-reviewed
screenshots; all existing capability/external-money/history rules verified.

**Verification targets:** `make lint`, `make typecheck`, `make test-frontend`,
`make e2e`, `make ci`; focused token check target; visual baseline review.

---

### Phase U9 — Quality: accessibility, performance, content, manifest and print

**Goal:** Verify and harden the complete system against the UX plan's quality
gates, remove residual jargon, measure route performance, and add the small
home-screen manifest and print stylesheet without adding offline/service-worker
scope.

**Dependencies:** U1–U8 (including U5B; U7 OCR approved under ADR 0056, with
production flag possibly off).

**Backend changes:** None expected; performance work is bounded read selectors
and query-count/load verification already added in U6/U7. If a performance test
finds a backend N+1, fix it in the owning app selector/service with query-count
tests; regenerate schema only if the contract changes.

**Frontend changes:**

- **Accessibility:** run axe on every route at desktop and 360 px, including
  with each sheet/drawer/menu open; keyboard-only J1 and J8 walks; verify
  focus return, labelled icon-only controls, 44 px targets, reduced motion,
  200% zoom/360 px reflow, heading order/single `<h1>`, live-region
  announcements, error associations, skip link; keep `ConfirmDialog` tests.
  Include the pending-uploads indicator/list, Retry/Discard confirmations and
  queued/error status live regions from U5B.
- **Performance:** measure initial JS per route before/after U1 (record deltas)
  and target ≤180 kB gzipped for each route; LCP ≤2.5 s on a mid-range phone on
  the LAN; CLS <0.1; skeletons shaped like rows; lazy-load barcode and OCR
  feature modules; avoid unnecessary client bundles from the UI library; verify
  static-export chunking and WhiteNoise immutable caching. Add/record a
  repeatable measurement script/notes in `docs/ux/METRICS.md`; do not invent
  numbers.
- **Content:** one vocabulary/copy pass across every route against §8.7 and
  `docs/UX_GUIDE.md`: UI says Renovation item / Renovation type / Alternative
  / Store / Branch / Store visit / Price / Room; errors/empty states actionable;
  dates en-GB, money via `lib/money.ts`; remove stray jargon from toasts,
  headings, labels and helper text; document deliberate exceptions (API/code
  names stay).
- **Manifest (G9 default accepted under owner decision 1):** add a static web
  app manifest (name, short name, theme colour `plaster`, display standalone/
  background, icons self-hosted) and reference it from root metadata/viewport;
  no service worker, no offline caching; verify CSP/static-export serving and
  route unaffected. The U5B durable queue is device-local pending-upload
  storage only (ADR 0058), not offline caching.
- **Print:** add a print stylesheet for schedule revision detail (CSV link/detail
  readable, navigation/actions hidden); verify in e2e or print-media check.
- Ensure `viewport-fit=cover`/safe-area insets on bottom bar/sheets and
  `color-scheme: light` are present; dark mode remains out of scope (tokens are
  semantic-ready).

**Tests required:**

- Playwright: expanded axe sweep for every route and open surfaces at
  desktop/360; keyboard journeys J1/J8; reduced-motion/zoom/reflow assertions;
  manifest link/static asset availability; print stylesheet basic presence;
  bundle/perf measurement recorded; existing journeys remain green; U5B queue
  offline/retry/cleanup and no-service-worker assertions remain green; verify
  queue storage bounds/privacy rules from ADR 0058.
- Vitest: copy/tone/money formatting tests, print class no-logic coverage,
  manifest metadata test if appropriate.
- No gate may be weakened; coverage thresholds remain ≥70% frontend lines
  (and backend gates unchanged).

**Acceptance criteria:** Quality gates in UX plan §11 pass (axe clean on every
route/open surface, no horizontal overflow at 360, token/contrast checks,
coverage, perf budgets measured and recorded, journeys J1–J11 pass, visual
diffs reviewed); user-facing vocabulary consistent with the glossary; manifest
and print stylesheet work on the static export; no service worker/offline mode
(durable queue pending storage only per ADR 0058).

**Verification targets:** `make test-frontend`, `make e2e`, `make ci`,
`make schema-check`; `make security` if dependencies changed; performance and
a11y evidence recorded in `docs/TESTING.md`/`docs/ux/METRICS.md`.

---

### Phase U10 — QA, visual regression, documentation and rollout

**Goal:** Turn the verified UX into a releasable, documented change: complete
journey coverage (J1–J7 updated, J8–J11 new plus durable-queue coverage),
visual regression, owner review on a real phone/desktop, operator-facing notes
describing moved menus/controls, honest gate evidence, and the post-UX tag/
release step per ADR 0060.

**Dependencies:** U0–U9; U7 OCR is approved under ADR 0056 (production flag may
remain off/owner-gated).

**Backend changes:** None expected. Any late defect fix keeps layering,
permission/schema/migration/register rules and gets its own tests. Do not claim
unobserved CI/real-phone/OCR results.

**Frontend changes:**

- Update existing seven Playwright journeys for the shell/sheets while
  preserving their behaviour assertions; add J8 phone store-first capture, J9
  desktop room-first review, J10 OCR suggestion apply (stub), J11 first-run
  onboarding, all at 390 px and desktop with axe and no-overflow checks.
  Include the U5B durable-queue offline/reload/retry-no-duplicate path (inside
  J8 or a dedicated spec) and verify no service-worker registration.
- Add/update visual regression (`toHaveScreenshot`) for key routes with dynamic
  data masked; update baselines only through review.
- Update `docs/UX_GUIDE.md`, `docs/HANDOVER.md`, `docs/TESTING.md`, README
  screenshots/terms and release notes explaining moved menus (Account and
  Settings now in side/avatar menu; Capture is the `+` add button; stores/
  visits naming; forced password route; pending-upload queue behaviour/limits
  per ADR 0058; JPEG/PNG/WebP-only and iPhone conversion flow per ADR 0057;
  OCR feature-off default/owner enablement and HTTPS camera caveat if enabled;
  no intermediate UX tags/post-UX release step per ADR 0060).
- Run the owner review checklist from UX plan §12 on a real phone and desktop
  (Stores tab start, log products, desktop room-to-store path, two-tap return,
  Settings/Account menu-only access, jargon read); add a real-phone poor-signal
  capture/queued-upload/retry check where feasible; record results/limitations.
- OCR is approved under ADR 0056 but production remains feature-off by default.
  If the owner has not enabled it for the reviewed build, verify no OCR
  controls/requests appear and record the decision/traceability in
  `docs/IDEAS.md`; if enabled, include the `OCR_EVAL` results and caveats.

**Tests required:**

- Full `make ci` (PostgreSQL via `make test-db-up`), full `make e2e`,
  `make schema`/`make schema-check` if any API changed,
  `make migrations-check`, `make layers`, `make check-register`,
  `make check-production` if settings changed, `make test-infra` if
  Compose/Dockerfile changed, `make security`/CI security where
  dependencies/images/workflows changed; focused axe/keyboard/visual/perf
  evidence; no unobserved green claims.
- Update `docs/PROGRESS.md` task list/verification, `CHANGELOG.md`, ADRs,
  `docs/UX_GUIDE.md`, `docs/ux/BASELINE.md`, `docs/ux/METRICS.md` (and
  `docs/ux/OCR_EVAL.md` if OCR evaluated), `docs/API.md`,
  `docs/ARCHITECTURE.md`, `docs/TESTING.md`, `docs/HANDOVER.md`,
  `docs/SECURITY.md`/register if changed, README/operator notes. Follow
  Conventional Commits and the ADR 0041/ADR 0060 tag/branch policy: do not
  create tags during U0–U9; after this U10 gate is green and owner review is
  recorded, perform the single post-UX tag/release step (exact version/tag is
  an owner/release decision; never move/delete legacy tags or rewrite history).
  The next free ADR after `0060` remains available for any late decision.

**Acceptance criteria:** Definition of done from UX plan §13 satisfied for the
approved scope (including U5B durable queued uploads and OCR approved under
ADR 0056 when the owner enables it): shared shell/single h1/breadcrumb-only
navigation, menu-only settings/account, 6-tap/3-click targets, quick-add popups
with optional gated OCR suggestions, durable queued uploads with no duplicates,
token/system cleanup, new-user and returning-user timing, all quality gates and
owner phone/desktop review passed. All observed/unobserved verification recorded
honestly. The post-UX tag/release step (ADR 0060) is executed only after this
gate/owner review and is recorded with its exact owner-approved version/tag.

**Verification targets:** `make ci`, `make e2e`, `make schema-check`,
`make migrations-check`, `make layers`, `make check-register`,
`make check-production`, `make test-infra` (if infra touched), `make security`
(if deps/images touched), `git diff --check`, owner manual checklist. No tag or
release is created during U0–U9; only after U10 passes, perform the post-UX
tag/release step per ADR 0060 with the owner-approved version/tag. None are
claimed as run by this planning task.

---

## 5. Cross-cutting concerns and rules to preserve

### 5.1 Access control, redaction and project scoping

- Every new backend route from U3/U6/U7 must use `ProjectScopedViewSet` and
  declare `capability_map`; anonymous → 401, no active membership/wrong
  project/hidden-from-role → 404, visible but lacking capability → 403
  (capability check ordering must stay capability-first where tested). U5B
  adds no public endpoint; its idempotent replay on existing capture writes
  must retain the same authenticated/project-scoped/capability checks and
  never replay another actor's/project's response.
- New routes must be added to the permission matrix discovery/case tables in
  `backend/tests/security/test_permission_matrix.py` and to the external sweep
  in `backend/tests/security/test_s05_full_sweep.py`; otherwise the discovery
  tests fail or the routes escape coverage.
- New serializer fields must be explicit fields, never `__all__`, and must be
  classified in `apps/projects/visibility.py` where their names match
  price/cost/amount/total/budget or notes patterns; external member responses
  must omit/neutralize them where required. New read models
  (`where_to_buy`, supplier summaries, dashboard progress, OCR results) must
  use existing `visible_to` semantics and fail closed with no member context.
- Preserve S01 public set exactly: auth CSRF/login/MFA/reset/invite token
  GET+accept, health endpoints and the static SPA; no new public API endpoint.
  `/` remains a static SPA route with client-side redirect; no unauthenticated
  data is served.
- External members never see `internal_notes`, hidden objects, internal visits/
  suppliers/dashboard follow-ups, or OCR text/suggestions; price fields follow
  `prices.view` and per-member flags. External UI must fire no requests for
  forbidden data (existing no-fetch tests pattern). Do not use member identity
  in shell metadata for external users beyond existing role/shared labels.
- Invitations remain single-use, hashed at rest, token derived by worker
  (`ADR 0046`), CSRF-protected accept, expiry 7 days (`create_invitation`
  currently sets `now + timedelta(days=7)`); `validateNext()` stays same-origin.
- Forced password change stays shell-free and server-enforced; `AuthGuard`,
  `change-password`, logout/revoke flows keep S32 tests green.
- Schedule revision sharing keeps the current editor `schedules.issue`/
  `shared_with_external` capability per owner decision 5 (A3); do not restrict
  it to owner-only in this plan or silently alter S04/S05 capability tests.

### 5.2 Money, Decimal and display

- Do not introduce floats or money arithmetic in frontend or backend. All
  price reads from existing `OfferPrice` (`Decimal(12,4)`, currency/tax basis/
  rate) serialize as decimal strings; where-to-buy/OCR suggestions of price
  remain raw/untrusted display strings, never computed/converted/saved
  automatically. U5B queued draft payloads preserve user-entered values and
  decimal strings verbatim for later validation by the same APIs; queue replay
  performs no money arithmetic/conversion.
- Frontend formats only via `frontend/src/lib/money.ts` (`formatMoney`,
  `formatDecimalString`) and displays project currency/price basis labels
  (inc/ex tax); totals/budget remain backend-computed. `price_basis`/`currency`
  lock behavior is unchanged.
- Quantity/estimated cost/priority inputs retain existing zod validation and
  decimal string rounding; do not round in UI except display helpers. Keep
  `visibility.PRICE_FIELDS` updated for every new price-bearing field and
  preserve neutral external signals without `prices.view`.

### 5.3 Append-only, audit and retention

- All new writes (OCR job creation/state changes, any future attachments) run
  in a service inside `transaction.atomic()` with `audit.record()` in the same
  transaction where applicable; audit metadata contains ids/enums/amounts only,
  never OCR text, notes, URLs, tokens or file contents. U5B idempotency replay
  must not duplicate audit rows or file processing; queued item blobs/fields
  live only in the device IndexedDB queue and are removed on success/discard/
  sign-out (ADR 0058).
- Never edit/delete `AuditEvent`, `OfferPrice`, status events, issued
  `ScheduleRevision` snapshots, or issued CSV assets. No hard deletes of
  business records; media/asset deletion stays soft-delete + purge of bytes
  only under existing rules. OCR results use redaction-in-place (Q-10) rather
  than hard delete; backup retention remains governed by ADR 0041/0045 only.
- Preserve existing archive/restore semantics and `archived_at/by`, revision
  `pdf_asset` legacy expand/contract protections, and permission/visibility
  tests. Moving Archive/Restore buttons to settings changes presentation only,
  not semantics.

### 5.4 Security register and hardening

- Keep S01–S45 untouched except OCR new IDs S46–S49 in U7 (owner decision 2 /
  ADR 0056; or any deliberate behaviour-change phase with coordinated
  updates). Any register change requires named tests (`test_sNN_*` in backend
  test modules or executable frontend `it`/`test` titles containing the token),
  identical rows in `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` §11.2 and
  `docs/SECURITY.md`, `scripts/check_register.py` (`EXPECTED_IDS`, docstrings,
  error text) and `backend/tests/infra/test_check_register.py` self-tests in
  the same commit. U5B adds no register ID by itself; if implementation changes
  a registered control it must update the register in lockstep.
- Preserve S20/S37/S38 single-origin hardening: no inline scripts, all scripts
  nonce-tagged by the build, no SPA fallback for `/api`, `/healthz`, `/media`
  or `/_next`, body cap/traversal/request-id checks untouched. New fonts/icons/
  Radix must not require inline scripts; `style-src 'unsafe-inline'` is already
  the documented allowance. `Permissions-Policy: camera=(self)` stays and
  camera permission is requested only on explicit tap.
- Uploads/OCR reuse image-only magic-byte checks, S28 rejection, S29 sandbox,
  S30 serving headers, S31 scanner modes; do not weaken allowlists or add HEIC
  (ADR 0057 confirms JPEG/PNG/WebP only; HEIC requires a separate ADR and S28
  amendment). If OCR adds packages/image changes, update S35/S36 evidence/
  allowlist/SBOM honestly and never remove scanning gates.
- Preserve S39/S40 runner/importer isolation, S22 single loopback port/no extra
  services unless an OCR fallback ADR explicitly updates tests/docs, S41 egress
  isolation/app SSRF primary, S42 cache/throttle concurrency, S43–S45 backup/
  restore/retention contracts. Keep CI-only Make wrappers and pinned toolchain.

### 5.5 Performance, pagination and query counts

- Add/retain query-count tests at 1,000 seeded rows for every new or affected
  list/read selector (dashboard, requirements unassigned, where-to-buy,
  supplier overviews/summaries, OCR jobs); avoid N+1 in client screens. U5B
  queue storage/work is client-only, bounded, namespaced and lazy-loadable; no
  server list/query grows because of device queuing.
- Use server-side bounded filters/selectors for lists rather than downloading
  unbounded datasets; paginate where UI lists can grow. Revisit known
  `current_prices_for_offers` streaming and per-offer price-history fetching
  notes in `docs/IDEAS.md` when where-to-buy/store overview scales.
- Breadcrumbs use existing query cache only; skeletons match final rows;
  lazy-load heavy feature modules (barcode, camera/OCR); target route JS/Core
  Web Vitals budgets in U9 without lowering any existing gate.
- OCR sandbox concurrency 1, CPU/memory/wall limits, bounded text/box counts;
  measure effect on the app runner's 1 g limit and record the decision.

### 5.6 Backwards compatibility and static export

- Keep all existing URLs, API routes, methods (no PUT; verb POST actions),
  error envelopes/codes, decimal-string formats, pagination semantics,
  idempotency behavior and forced-password route.
- Additive schema changes only (`my_role`, `where_to_buy`, dashboard fields,
  `features.ocr_import`, new OCR/supplier read routes); regenerate
  `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` with `make schema`
  and commit both.
- Keep old UI primitive import paths until U8 removal; keep existing
  `ConfirmDialog` API; keep existing test IDs/copy where tests need them until
  the planned U0 inventory updates them, then update tests honestly (never
  weaken).
- Route groups/dynamic placeholders must preserve static export build,
  `generate-routes.mjs` output, `route-table.json` patterns, deep-link refresh
  and RSC payload mapping (`apps/core/spa.py`). No service worker or offline
  cache; local persistence holds preferences/wizard/visit drafts in
  `localStorage`/`sessionStorage` and the bounded E7 pending-capture queue in
  IndexedDB only under ADR 0058's user/project namespacing, limits, clear-on-
  success/sign-out rules and no secrets/tokens/OCR text.

---

## 6. Documentation and governance updates

At the start of each phase, add/update the task list in `docs/PROGRESS.md`; at
its gate record observed results (exact commands/counts/unobserved items) and
update `CHANGELOG.md`.

- **ADRs:** owner decisions are recorded in `0055` (UX revision/decision-log
  reconciliation), `0056` (OCR), `0057` (HEIC policy), `0058` (durable queued
  uploads), `0059` (auth policy/offline breach check) and `0060` (post-UX tag/
  release gate). Any later per-phase ADR uses the next free number (currently
  `0061+`; verify at action time; never 0041). Record default acceptance
  explicitly. Update/supersede ADR 0040 only where the approved UX shell/
  landing reverses it; do not rewrite historical ADR 0041/0046/0048/0050.
- **New docs:** `docs/UX_GUIDE.md` (created 2026-12-19: terms, tokens,
  component catalogue, microcopy, status tone/decided definitions, preference
  keys, accessibility, accepted defaults, OCR/HEIC policy, current A3 sharing,
  durable-queue storage/privacy rules); `docs/ux/BASELINE.md` (created
  2026-12-19) and `docs/ux/METRICS.md`; `docs/ux/baseline/` reference images;
  `docs/ux/OCR_EVAL.md` for U7 evaluation; update `docs/IDEAS.md` to reflect
  OCR implementation/owner-gated enablement and retain deferred ideas.
- **API/architecture/data model:** update `docs/API.md` for every additive
  endpoint/filter/field and U5B idempotency header/replay semantics;
  `docs/ARCHITECTURE.md` for shell/route groups/new `ocr` app/layer/queue/
  worker/static-export constraints and the device IndexedDB queue (no service
  worker/background sync); `docs/DATA_MODEL.md` for `OcrResult` migration/
  fields/constraints (and any idempotency model change); `docs/EXTENDING.md`
  for layer/independence contract changes if any.
- **Security/testing:** update `docs/SECURITY.md` register mirror and threat/
  control notes in lockstep with `scripts/check_register.py`/self-tests (OCR
  S46–S49 in the U7 implementation commit); `docs/TESTING.md` with new test
  locations, journeys, axe/keyboard/visual/perf instructions, durable-queue
  offline/retry/cleanup evidence and observed results; `docs/HANDOVER.md` with
  operator notes for moved menus, camera HTTPS, JPEG/PNG/WebP-only/iPhone
  conversion (ADR 0057), pending-upload queue limits/behaviour (ADR 0058),
  optional OCR flag/backend/evaluation (ADR 0056) and any new env vars;
  README screenshots/terms/quick-start pointers (no real secrets/hostnames).
- **Canonical/legacy pointers:** keep `AGENTS.md`/`.roo/rules` and ADR 0041
  precedence; do not rewrite `docs/IMPLEMENTATION_PLAN.md` historical text
  beyond the existing supersession marker; update
  `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` only for register/control changes
  in their coordinated commits (and mirror `docs/SECURITY.md` byte-for-byte).
- **Release process (owner decision 7 / ADR 0060):** commit each UX phase, but
  do **not** create git tags at intermediate UX phases (U0–U9). After U10's
  gates are green and owner phone/desktop review is recorded, execute the
  single post-UX tag/release step using the owner-approved version/tag; the
  exact version/tag remains an explicit owner/release decision (Q-18) and is
  not silently invented. Never move/delete legacy `phase-15` or `v1.0.0-rc1`;
  do not reuse `v1.0.0-rc1`; keep ADR 0041's legacy-tag/release rules and
  history intact.

---

## 7. Risks, mitigations and open questions

| Risk | Impact | Mitigation |
|---|---|---|
| R-01 Scope (large frontend, many routes, existing tests) | Regression/merge pain | Phase gates; U1 primitives first; split large components in U5/U8; update selectors in one U0/U2 pass; keep coverage/axe gates. |
| R-02 Static export/route groups/nonce | Deep links or CSP break; inline scripts fail S37 | Preserve route-table + placeholder layouts; test `frontend-build`, RSC/deep links, no untagged scripts; no new routes. |
| R-03 Accessibility regressions in custom shell/sheets | WCAG/axe failures | Radix for behaviour; reuse U1 tested primitives; axe open states; keyboard journey; focus return/skip link; 360/200% checks. |
| R-04 External-nav/new API leakage | Security/privacy regression | Keep ADR 0025 nav; capability-first ordering; matrix discovery + S05 sweep; visibility guard classification; fail-closed contexts. |
| R-05 Read-model N+1 / performance | Slow lists, query test failures | Bounded selectors/aggregates; 1,000-row query tests; Continue-card fallback; no per-row dashboards; measure where-to-buy/store overview. |
| R-06 OCR memory/accuracy/register collision | App OOM, bad accuracy, red CI | Owner approved OCR (ADR 0056); production feature off/owner-gated; U7-T4 evaluation; sandbox limits/concurrency 1; measure; fallback optional profile only with ADR; S46–S49 lockstep; redaction retention; do not promise accuracy before evaluation. |
| R-07 Decision-log conflicts / stale calls | Wrong scope or reversed ADRs | §2 now records owner answers and default-accepted items; ADR 0041 wins; E7 in U5B (ADR 0058); C1/C2/C4 W1 (ADR 0059); HEIC ADR 0057; A3 current editor sharing kept; B11 browser `Intl`; D6/D7/E5 remain separate workstreams. |
| R-08 E2E cumulative throttle/flakes/selector breakage | Red e2e | Keep test-only throttle settings; do not raise production rates; deterministic fixtures; update one helper; pin test execution as needed as existing runs did. |
| R-09 New UI dependencies/bundle/CSP | Supply-chain or bundle growth | Pin exact versions, npm audit/CVE scans, lazy loading, perf budgets, verify no inline script requirement; F9 decision; update SBOM/allowlist only with evidence. |
| R-10 Camera/iOS/HEIC | Poor phone capture in stores | File fallback; HTTPS/Traefik docs; JPEG/PNG/WebP-only and iPhone conversion flow per ADR 0057; real-phone test U10/I11; HEIC remains rejected/deferred to a separate ADR/S28 change. |
| R-11 Data retention/backup/tag rules accidentally changed | Policy violation | No hard deletes; OCR redaction; ADR 0057 HEIC rejection; U5B queue clears on success/sign-out and stores no secrets; keep backup/restore/register tests; no intermediate UX tags per ADR 0060 and no history rewrites. |
| R-12 Owner review latency/gates | Schedule drift | Defaults accepted under owner decision 1 and recorded in ADRs/UX_GUIDE; gallery review checkpoint at U1; OCR production enablement owner-gated after evaluation; Continue-card fallback; remaining release/licence questions listed below. |
| R-13 Durable queue device-storage privacy/quota/duplicates | Data left on device, quota failure, duplicate records on retry, cross-user leak | ADR 0058 bounds (20 items/100 MB/7 days), minimal payload and downscaled blob only, user/project namespacing, clear on success/sign-out, explicit Retry/Discard, no tokens/OCR text, idempotency replay/conflict tests, no service worker/background sync; e2e offline/lost-response coverage. |

**Remaining owner decisions (explicitly outside this UX plan; not UX blockers):**

All UX-plan open questions (Q-01–Q-19) are resolved by owner decisions 1–8,
plan defaults accepted per owner decision 1, or ADRs `0055`–`0060`. The only
remaining decisions are outside the UX scope and are recorded so they are not
silently invented:

1. **Post-UX exact release version/tag and release/public visibility/registry/
   multi-arch decisions (F1/F4/B7/B8, Q-18):** owner decision 7/ADR 0060 fixes
   the tag gate (no tags during U0–U9; one post-UX tag/release step after U10
   gates/owner review), but the exact version/tag and release-channel/registry/
   platform choices are an owner/release decision made at that step. ADR 0041's
   current `v1.0.0-rc2` candidate and untouched legacy tags remain in force
   until then; do not invent a new version/tag.
2. **Repository licence/public-repo licensing (B9, Q-18):** the repository rule
   forbids adding a `LICENSE` file and the owner has not chosen a licence
   (GPL was suggested, not approved). This legal/owner decision cannot be
   safely defaulted; do not add a licence file in the UX work.

---

## 8. Suggested per-phase ADR/decision checkpoints

- **U0:** **ADR 0055** (created 2026-12-19) records shell, flows, design system,
  accepted defaults and decision-log reconciliation; ADRs `0056`–`0060` record
  OCR, HEIC, durable queue, auth policy and post-UX tag/release. Later ADRs use
  the next free number (`0061+`; verify).
- **U1:** no mandatory ADR if the gallery follows the accepted tokens/type/
  icons (owner decision 1 defaults); record the gallery review/defaults in
  PROGRESS/`docs/UX_GUIDE.md`.
- **U2:** record the accepted external-nav default (Q-02) and route-group/
  static-export verification in PROGRESS; no separate ADR needed unless a
  deviation is chosen.
- **U3:** record the accepted invitation landing (Q-03), list `my_role` field
  and browser-`Intl` locale defaults (owner decision 6).
- **U4/U5:** record wizard local-state/open-visit defaults (Q-06/Q-07) and any
  deviation from §6.2 fields; confirm no API contract drift.
- **U5B:** ADR 0058 already records durable queued uploads; if implementation
  changes its storage limits/privacy rules or adds an endpoint/model, record
  the deviation in an ADR/PROGRESS and update tests.
- **U6:** mandatory ADR for read-model shapes/layer placement (`unassigned`,
  dashboard fields, `where_to_buy`, supplier summary/overview endpoints),
  decided-status semantics and price redaction (next free `0061+`); update
  permissions/schema/register tests.
- **U7:** ADR 0056 already records owner approval (v1 non-goal reversal,
  Tesseract vs HTTP, sandbox/queue/topology/memory, retention/redaction, new
  S46–S49 register); record evaluation results/any memory/topology deviation
  in PROGRESS, `docs/ux/OCR_EVAL.md` and an ADR if needed; update
  `docs/IDEAS.md`/`docs/UX_GUIDE.md`.
- **U8/U9/U10:** record any copy/design deviations and performance/visual/
  owner-review evidence; no unrecorded scope changes. After U10 gates/owner
  review, execute the single post-UX tag/release step per ADR 0060 with the
  owner-approved version/tag (no tags during U0–U9).

---

## 9. Traceability matrix

### 9.1 UX revision plan task and decision traceability

| UX plan item | Disposition/phase | Notes |
|---|---|---|
| §0 summary, §3 record chain, §4 IA/navigation, §5 flows, §6 quick-add, §7 OCR, §8 visual system, §9 pages | U1–U8 (incl. U5B/U7 approved) | Implemented with the reconciled current architecture in §3 and constraints in §5; U5B adds E7 durable queue, U7 OCR is approved under ADR 0056 with feature-off/owner enablement. |
| U0-T1 screenshot baseline | U0 | New `visual-baseline.spec.ts`, 390×844/1440×900, masked seeded data, `docs/ux/baseline/`. |
| U0-T2 task metrics | U0 | `docs/ux/METRICS.md`, four headline tasks measured before UI changes. |
| U0-T3 decisions/ADR/UX_GUIDE | U0 | ADR 0055 created 2026-12-19 (plus 0056–0060 owner decisions); `docs/UX_GUIDE.md` created; reconciles ADR 0040/legacy plan; OCR approved in ADR 0056 with feature-off/owner enablement. |
| U0-T4 selector inventory | U0 | `docs/ux/BASELINE.md` created 2026-12-19; inventory `project-tools.ts` + labels + axe route lists; update in U2 in one pass. |
| U1-T1 tokens | U1 | `globals.css` semantic `@theme` tokens, room swatches/status tones, light scheme. |
| U1-T2 Archivo font | U1 | Self-hosted variable font; verify width axis; OFL font licence; CSP font-src self. |
| U1-T3 dependencies | U1 | Pin lucide/Radix/toast; evaluate in-house toast; npm audit/security; no unrelated frameworks. |
| U1-T4 primitives | U1 | New `components/ui` set with legacy re-exports; ConfirmDialog API preserved. |
| U1-T5 tone/swatch maps | U1 | `lib/ui/tone.ts` mapped to all backend enums (13 requirement statuses, 4 option statuses, 14 room types). |
| U1-T6 guardrails | U1 | `check-ui-tokens` script + Make/CI parity, contrast test, shrink allowlist U8. |
| U1-T7 design gallery | U1 | Route-less gallery via `NEXT_PUBLIC_DESIGN_GALLERY=1`, Playwright screenshot; accepted defaults/review checkpoint recorded in ADR 0055/UX_GUIDE. |
| U2-T1 layouts | U2 | `(auth)`/`(app)` groups; preserve `generateStaticParams` placeholders; ProjectProvider; keep `/change-password` shell-free while forced. |
| U2-T2 nav config | U2 | `features/navigation/nav.config.ts`, capability-driven, ADR 0025 external nav preserved (Q-02). |
| U2-T3 shell components | U2 | Header, drawer/sidebar, bottom tabs, AddMenu, ProjectSwitcher, AvatarMenu, Breadcrumbs/useBreadcrumbs, PageHeader. |
| U2-T4 route ids helper | U2 | Existing `useRouteParams()` kept; no duplicate `useParams` wrapper; verify all 30 route shapes. |
| U2-T5 remove old shell pieces | U2 | Remove metadata/disclosures/duplicate archive/OverviewLinks/per-page mains; Archive/Restore to settings Danger zone. |
| U2-T6 default landing | U2 | Phone Stores if internal, else Rooms/Approved selections; desktop Rooms; remember tab; `/` client redirect. |
| U2-T7 tests | U2 | Replace helper, update e2e, keyboard/drawer/skip link/aria-current tests. |
| U3-T1 auth pages/AuthLayout | U3 | Login/MFA/reset/invite/change-password restyle; show-password; Link; recovery switch; keep `validateNext`. |
| U3-T2 Projects screen | U3 | Continue card, role badges via additive list field, search >6, archived filter, New project sheet gated on `can_create_projects`; progress fallback Q-05. |
| U3-T3 first-run wizard | U3 | Three steps, sessionStorage, existing project/room endpoints, seeded type chips; no IP lookup (Q-08). |
| U3-T4 Next steps card | U3 | Dismissible per project/device; auto-hide once item+store exist. |
| U3-T5 account preferences | U3 | SettingsLayout tabs, auto-open only project preference local-only. |
| U3-T6 invitation copy | U3 | Role copy from preview; login-with-next retained (Q-03). |
| U4-T1 QuickAdd wrapper | U4 | Bottom sheet/dialog/side panel, focus/scroll/escape/errors/toast/draft restore. |
| U4-T2 entity pop-ups | U4 | Project/Room/Item/Store pop-ups reuse hooks/schemas; Member invite in U8; visits/alternative/price/follow-up in U5/U7. |
| U4-T3 replace inline forms | U4 | Remove cards/inline edit in rooms/requirements/suppliers/project create; row edit menus. |
| U4-T4 replace multi/selects | U4 | ChipGroup/Combobox; no new native multi-select; visit/capture finalized U5. |
| U4-T5 AddMenu wiring | U4 | Header + bottom centre + by capability; external sees none; U5/U7 entries wired as they land. |
| U5-T1 Stores home | U5 | `/visits` phone landing, At a store/Resume/Recent; desktop timeline; ensure default landing gating. |
| U5-T2 VisitWizard | U5 | Steps store/items/room, sessionStorage, inline adds, skip room, existing endpoints. |
| U5-T3 visit session split | U5 | Split `visits.tsx` into VisitSession/VisitSummary/FollowUps; Finish visit; read-only archived. |
| U5-T4 capture rework | U5 | Split `capture.tsx`; ImageCapture/AlternativeForm/context binder; barcode/draft/retry preserved. |
| U5-T5 Save + next/retry | U5 | Fast loop, status tick, immediate retry preserving file/values; durable on-device queue follows in U5B (ADR 0058). |
| U5-T6 verify visit add options/items | U5 | Existing `update_visit()` supports it; pin regression tests; no endpoint change expected. |
| U5-T7 Shop for this | U5 | Preselect item/store via query params shared desktop/phone. |
| U5B durable queued uploads (E7) | U5B | Owner decision 4/ADR 0058: bounded IndexedDB pending-capture queue, no service worker/full offline, user-scoped/clear-on-sign-out, idempotent replay (`Idempotency-Key`) on capture writes, backend/frontend/e2e tests. |
| U6-T1 rooms tiles/progress | U6 | Uses U1 swatches + dashboard room progress + unassigned filter/tile; `+ Room` sheet. |
| U6-T2 room/item detail/where-to-buy/seen-at | U6 | Tabs/schedule rows; item header/alternatives/where-to-buy/visit chips; new read models + existing visit filters. |
| U6-T3 store detail | U6 | Contact/branches/timeline/items-by-room/prices via new internal-only overview endpoint; Start visit here; no auto map link. |
| U6-T4 provenance/unassigned | U6 | Visit chips/provenance via existing visit filters; "No room yet" assign sheet. |
| U6-T5 compare/overview | U6 | Wide compare sticky/mobile picker; overview Needs you/room progress/budget/recent via extended dashboard. |
| U7-T0 ADR | U7 | ADR 0056 recorded (owner decision 2): approves OCR/reverses legacy non-goal per A6; backend B, S46–S49, retention/topology; feature off default/owner enablement after evaluation. |
| U7-T1 backend | U7 | New `apps/ocr`, model/migration, endpoints, sandbox/task, mapper, checks, OpenAPI, permissions, retention, register, tests (stub). |
| U7-T2 image/compose | U7 | Tesseract in runtime image; default no new service; measure/fallback ADR if needed; S22/S36 tests only if changed. |
| U7-T3 frontend | U7 | ImageCapture camera/file fallback, OcrSuggestions, polling/flag gating, pop-up wiring. |
| U7-T4 evaluation | U7 | Owner 30-photo set, `docs/ux/OCR_EVAL.md`, deterministic tuning; no unverified accuracy claims. |
| U7-T5 e2e J10 | U7 | Stub-enabled path + default-off path, axe/360, no auto-save, XSS-safe. |
| U8 page-by-page restyle/cleanup | U8 | Files/members/settings/audit/budget/orders/schedules/decisions/comments/media/import/categories; delete old primitives, raw classes/selects/metadata strings. |
| U9 accessibility/performance/content | U9 | Axe open states, keyboard J1/J8, 200%/reduced motion, JS/LCP/CLS budgets, skeleton/lazy load, copy pass, manifest, print. |
| U9 web manifest / print / no service worker | U9 | Manifest only (G9 default), print stylesheet for revisions; no offline/service worker. |
| U10 Playwright J1–J11/visual/docs/owner review | U10 | Update journeys (incl. U5B queue offline/retry/no duplicates), screenshots, docs/UX guide/handover/README notes, owner real-phone/desktop checklist, honest gate evidence; execute the single post-UX tag/release step per ADR 0060 after U10 gates/owner review (no tags during U0–U9). |
| UX §12 sequencing with consolidation | U0/U10 | Consolidation Phases 0–8 already landed; preserve static-export/route-table/nonce/register/backup/topology; no parallel-plan assumptions. |
| UX §13 owner decisions 1–10 | U0/U1/U7/U10 | 1 OCR approved ADR 0056 (feature-off/owner-enabled)/U7; 2 palette/type accepted defaults/U1 gallery checkpoint; 3 default landing U2; 4 Stores label U2; 5 wizard U3; 6 manifest U9; 7 preference U3; 8 room swatch U1/U6; 9 dark mode not now; 10 lucide U1. |
| UX §13 risks R1–R11 | §7 | Carried into risks and mitigations; see also new risks. |
| UX §13 definition of done | U10 | Acceptance criteria across U2–U10; owner review required. |

### 9.2 Decision-log traceability (all current-build decisions)

Current-state claims below are from inspected files; "separate" means outside
this UX implementation's gating scope.

| ID | Owner/current disposition | Plan mapping |
|---|---|---|
| M1 PostgreSQL only | Confirmed current; ADR 0041; keep local PostgreSQL via `make test-db-up`. | Cross-cutting; all phases use PostgreSQL `make ci`. |
| M2 local media under `/data` | Confirmed Compose/config; no SMB/NFS. | Cross-cutting; U7 OCR reads media via storage only. |
| M3 PDF uploads/generation removed | Confirmed (image-only, legacy PDF narrow read-only, CSV only). | U8 schedules CSV/print; no PDF resurrection. |
| M4 ClamAV not bundled | Confirmed (`SCAN_BACKEND` none/optional clamav; no bundled service). | U7 OCR must not add ClamAV; U8 uploader copy stays image-only. |
| M5 Traefik external; one local port | Confirmed ADR 0041/0043; current `app` single port. | Cross-cutting; no new published ports (Q-11). |
| M6 trusted forwarded headers only | Confirmed trusted proxy middleware/S27. | Cross-cutting; no proxy reintroduction. |
| M7 URL import kept SSRF-safe importer | Confirmed `apps/imports`/importer profile off default. | U8 restyle preserves suggestion-only/feature-off; no changes to importer. |
| M8 Immich-style distribution | Release workflow exists in repo (ADR 0044/0051); operator release steps out of scope. | U10 docs/handover; separate release decision. |
| M9 app + db + optional importer | Confirmed current GO/GO topology; no Redis/beat/worker/frontend service. | Cross-cutting; U7 default no new service. |
| M10 store-first phone/room-first desktop | UX plan target; current ADR 0040 rooms-first for all and current forms. | U2/U3/U5/U6. |
| M11 settings in side menus; trail breadcrumbs; hamburger | UX plan target; current Project tools/sidebar remains. | U2. |
| M12 icon add buttons/pop-ups with camera OCR | UX plan target; current inline forms/file input. | U4/U5/U7. |
| M13 one uniform modern visual system | UX plan target; current basic tokens/raw classes. | U1/U8/U9. |
| M14 existing URLs unchanged | Current route-table 30 shapes; plan keeps URLs. | Cross-cutting/U2 static export verification. |
| A1 one household/multiple projects | Owner answer; current supports multiple projects/users. | No change. |
| A2 who creates/invites/admin only | Verified current: `User.can_create_projects` gates project creation; `members.manage` (owner) invites; no instance-admin role. Owner "admin only" interpreted as current operator/bootstrapped flag; document and gate UI. | U3 projects screen/NOTES; docs/UX_GUIDE. |
| A3 external defaults/prices hidden/expiry/share | Current: external flags default false, prices hidden without `prices.view`; invitation supports optional expiry; owner wants 30/90-day builder option; owner decision 5 (Q-12) keeps the current editor `schedules.issue` sharing capability (no owner-only restriction). | U4/U8 invite sheet expiry presets (without changing server defaults); price-hidden retained; current editor schedule-sharing retained and documented in UX_GUIDE; no S04/S05 permission change. |
| A4 keep viewer role | Confirmed `Role.VIEWER` and capabilities. | U2 external/viewer UI tests; no removal. |
| A5 glossary | Owner adopts UX plan §3.1; current code has mixed labels. | U0 UX_GUIDE; U8 copy pass; API/code names unchanged. |
| A6 scope + OCR/non-goals | Owner keeps current scope with OCR and future v1 non-goals; owner decision 2 approves OCR per plan (ADR 0056), reversing the legacy "AI image extraction" non-goal; `docs/IDEAS.md` records the prior idea. | U7 approved ADR 0056/implementation with evaluation; production feature off/owner-gated; other future extensions stay X-items; no other new scope. |
| A7 seeded lists | Confirmed room types (`RoomType`), store types (`SupplierType`), seeded categories (`DEFAULT_CATEGORIES`) exist. | U3/U4/U8 reuse; no model change. |
| B1 hosting LAN/VPN/internet/Traefik/cloudflared/Tailscale | Networking/operator decision; ADR 0041 trusted proxy/single port model; no app feature change in UX plan. | Out of scope/operator; reference `docs/NETWORKING.md`/HANDOVER; keep trust model. |
| B2 reverse proxy examples Traefik/Caddy/nginx | Operator/docs concern; not verified as fully implemented for Caddy/nginx; do not claim. | Separate ops/docs workstream; not UI. |
| B3 cert/TLS camera requirement | Owner implements Traefik/cloudflared real certs; HTTPS needed for in-app camera; HTTP falls back to file input. | U5/U7/U10 docs/fallback; camera test I11. |
| B4 plain-HTTP LAN mode supported/documented | Current supports `ALLOW_INSECURE_HTTP`/loopback model and docs; usage is operator. | Cross-cutting; preserve; camera fallback documented. |
| B5 loopback default bind | Confirmed `APP_BIND=127.0.0.1`, Compose default. | Cross-cutting; no change. |
| B6 host limits/min RAM/CPU/disk measured | Owner accepts measured after Phase 5/7; current Compose limits exist (app 1g/db/importer 512m); OCR memory measurement still required. | U7 measure/record; docs/HANDOVER; separate ops evidence. |
| B7 amd64 + arm64 builds | Owner asks both with limitations; current UX task does not change release platforms; release workflow/platform decision not verified/owned here. | Separate release/ops decision (Q-18); do not change silently. |
| B8 public images/public repo | Owner asks public; registry visibility is release/ops decision; no code requirement. | Separate release/ops; keep placeholders/no secrets. |
| B9 licence/public repo | Owner suggests recommending GPL; repo rule says no LICENSE file and licensing not decided; owner decision 1/2 did not choose a licence. | Explicitly justified open owner decision (Q-18); cannot be safely defaulted; do not add LICENSE in this plan. |
| B10 egress block for URL import | Current Phase 8 S41 operator script/network egress; app SSRF primary. | Cross-cutting; U7 no default egress; preserve S41. |
| B11 locale/timezone defaults | Owner decision 6 approves browser `Intl` locale/timezone defaults; no external IP geolocation/third-party lookup; server settings remain fallback. | Q-08 resolved; U3 wizard/settings/client defaults; documented limitation in UX_GUIDE/ADR 0055. |
| C1 MFA policy | Verified current: optional TOTP, no per-user requirement; owner decision 8 approves C1 policy: optional by default, setup/admin option can require MFA for admin-capable accounts, invite/create member can require enrollment. | Implemented in pre-launch workstream W1 (ADR 0059) with concrete scope/acceptance; UX phases keep current MFA UI in U3 and do not claim implementation. |
| C2 lockout/throttle | Verified current login throttles 10/15m email and 30/15m IP, MFA 5/5m, reset scopes; no lockout found; owner decision 8 approves progressive throttle to severe with short lockout (pin threshold/recovery in W1 ADR, optional email notice when configured). | Implemented in W1 (ADR 0059) with atomic/PostgreSQL/cache concurrency tests, no enumeration; U3 keeps current error copy/429 behavior; no silent change. |
| C3 session lengths/external 14d | Current `SESSION_IDLE_SECONDS=43200`, absolute 30d; external 14d not implemented. | Separate security workstream; do not change session middleware in UX plan. |
| C4 password policy | Verified current min 12 + CommonPassword/Numeric/Similarity validators; no max 30, no breach check. Owner decision 8 approves min 12, max 30, common-password (existing validator) and offline-only breach detection. | Implemented in W1 (ADR 0059): local/offline compromised-password dataset check, no network/third-party lookup, pinned list/version/hash, bounded lookup, fail-closed production config; U3 shows current rule until W1; no claim beyond inspection. |
| C5 authorisation testing/CI + one scan | Current S01–S45/permission/S05 tests in CI; external pen test/scan is pre-launch operator/security work. | Cross-cutting tests; separate I2/pen test. |
| C6 optional ClamAV code retained | Confirmed optional backend/no bundled container; owner accepts. | Cross-cutting; no change. |
| C7 HEIC upload | Conflicts with ADR 0041/S28 image-only allowlist; owner decision 3 approves the plan's recommended policy (ADR 0057): keep JPEG/PNG/WebP, file inputs accept those, in-app camera produces JPEG, document iPhone conversion flow; HEIC requires a separate ADR/S28 change/spike (decoder support, supply-chain, tests). | U5/U7/U10 docs/UX_GUIDE copy and file-input restrictions; HEIC remains rejected per S28; no HEIC decoder added in UX plan. |
| C8 upload limits/storage alert/compress+delete originals | Current limits/sandbox re-encode; no storage alert; "delete originals" conflicts with no-hard-delete/current re-encoded original variant. Owner decision 2/plan retention uses redaction/hide, not deletion of retained records. | Default accepted for retention (no hard delete; existing re-encode/quarantine deletion stays); storage alerts/compression policy clarification and D10 remain separate media workstream W2; OCR reuses display variant. |
| C9 secret handling files/0600 | Current env/secret-file resolution implemented; owner accepts. | Cross-cutting; no secrets in new code/logs; U7 no secret exposure in sandbox child. |
| C10 backup encryption/offsite copies | Current backup bundles/secret-key inclusion per ADR 0041/0045; offsite encryption owner responsibility. | Out of scope/operator; preserve S43–S45; no changes. |
| C11 supply chain pin/sign/weekly updates | Current pinned actions/images/cosign/SBOM/Trivy; weekly dependency-update automation not verified here. | U1/U7 dependency hygiene/scans; schedule/ops separate. |
| C12 threat model + web scan before launch | Pre-launch security/ops; not product UX. | Separate security workstream (I2/I3); U7 updates threat model notes for OCR. |
| C13 logging/privacy | Current hashed identifiers/log redaction; retention policy operator. | Cross-cutting; no new PII/telemetry; U7 no OCR text in logs. |
| C14 lost MFA recovery command | Owner recommends owner-run command; not verified as an existing command in reviewed files. | Separate security/ops workstream; do not claim; document. |
| C15 invitation links single-use/expiry | Verified current: single-use token hash/nonce, 7-day `expires_at` in `create_invitation`, hashed; owner accepts. | U3 invite copy/tests; no shortening without ADR. |
| D1 host paths/ownership | Current ADR 0044/Compose bind ownership policy; operator prep. | Out of scope/operator; preserve. |
| D2 backup schedule/retention/media | Current ADR 0041 decision 2/ADR 0045 retention with safety controls; owner accepts. | Out of scope; preserve S45 tests. |
| D3 backup destinations/switch off | Operator configuration; owner default. | Out of scope/operator. |
| D4 restore drills | Operator procedure; not product UX. | Separate ops; HANDOVER. |
| D5 retention operational data | Current S45/ImportJob soft-retention; owner decision 2 approves OCR retention/redaction per ADR 0056 (`redacted_at`, clear text/boxes/suggestions, preserve rows/audit links). | U7 redaction-in-place/asset-deletion hook tests; no hard deletes. |
| D6 full project export CSV+images | Not implemented; owner wants full export before launch; not in UX plan. | Separate pre-launch data-export workstream (new API/job/tests/ADR); out of this UX release. |
| D7 project archive/deletion/grace/external removal | Current archive toggles project status and keeps memberships; no hard delete/grace; owner wants archive keeps data + removes external access, hard delete with confirmation/30-day grace. | Separate lifecycle/security workstream; U2 only moves existing Archive/Restore presentation; do not change archive semantics silently. |
| D8 existing data none | Assumed none; test migration paths. | Cross-cutting migration checks; not UX code. |
| D9 legacy PDFs | Current read-only legacy attachment/report command; owner default none/keep read-only. | Preserve; U8 schedules CSV/print. |
| D10 stored image size/quality | Current sandbox re-encodes display max 1600/thumb 400; original is re-encoded but long edge not capped to 2048; owner default ~2048. | Separate media workstream/ADR (may affect display/OCR/backups); not silently change in UX release; note in U7 evaluation. |
| D11 audit retention/export | Current audit read-only export command; owner default keep forever/export. | Preserve; U8 audit read-only; separate ops. |
| E1 money rules/tax definitions | Current per-project `price_basis`, half-up money conversion, server totals; owner blank default accepted. | U0 docs/UX_GUIDE definitions; U6/U8 display via lib/money; no math changes. |
| E2 one currency per project | Current project currency + lock rules. | Cross-cutting; display labels; no conversion. |
| E3 13 statuses backend/six tones UI | Current 13 `RequirementStatus`; owner default keep backend/show tones. | U1 tone map tests all statuses; U6/U8 chips. |
| E4 items with no room allowed + prompt | Current nullable room/PATCH; owner accepts. | U6 unassigned filter/UI; U5 room skip. |
| E5 simultaneous edits version check | Verified no `If-Match`/versioning on items/alternatives (only media/exports `If-None-Match` GET etags); owner wants If-Match/conflict prompt pre-launch. | Separate backend contract workstream (ETag/If-Match on items/alternatives, 409/conflict UI, S04/S05/query tests); not in UX plan; U4/U5 forms should be ready to show conflict errors later. |
| E6 email SMTP/copy invite link | Current email tasks/console/locmem with `EMAIL_CONFIGURED`; invitation UI already shows one-time link; owner wants SMTP + copy link. | SMTP operator/deployment; copy-link already present and retained in U4/U8 invite sheet; do not change email contracts in UX plan. |
| E7 poor signal upload retry | Current capture explicit retry preserves in-memory File/values; no IndexedDB queue; full offline remains non-goal. Owner decision 4 requires durable queued uploads now. | Committed phase U5B/ADR 0058: bounded IndexedDB pending-capture queue, explicit retry/discard/status, user-scoped/clear-on-sign-out, additive idempotent queued writes, backend/frontend/e2e tests; no service worker/full offline. |
| E8 schedules CSV + print | Current CSV-only generation; print stylesheet absent. | U8/U9 print stylesheet; no PDF. |
| E9 orders records only/no payments | Current purchasing records/deliveries; owner accepts. | U8 orders restyle; no payments. |
| E10 visit rules store only required/follow-up 7d/finish optional | Current supplier required, visited_on/due_on required in API, frontend defaults today; no finish state. | U5 wizard defaults today/+7d, Finish clears local state/optional PATCH; keep API validation; Q-06/Q-07. |
| E11 barcode lookup non-goal | Current scanner only/manual; owner keeps non-goal. | U5/U7 preserve manual/scan; no lookup service. |
| E12 comment/approve rules | Current capabilities/decision/comment rules pinned; owner keeps/documents. | U8 restyle preserves; U0 UX_GUIDE documents. |
| F1 release baseline/tags/version | Conflicts: decision-log suggests re-cut/`v1.1.0-rc1`; ADR 0041 fixes `v1.0.0-rc2`, legacy tags untouched/no rewrite; current tree is RC2 candidate. Owner decision 7/ADR 0060: no git tags at intermediate UX phases; one post-UX tag/release step after U10 gates/owner review. | ADR 0041/0060 win; no tags during U0–U9; exact post-UX version/tag remains owner/release decision at that step (Q-18) and is not invented. |
| F2 background queue | Procrastinate GO ADR 0046; current `apps.core.tasking`/queues. | U7 task uses existing adapter/queue; no Celery/Redis reintroduction. |
| F3 drop Node/static frontend | GO ADR 0048/0049; current static export/Django serving. | Cross-cutting; route groups/route-table tests; no Node runtime. |
| F4 where to stop shipping | Release strategy/owner decision; consolidation Phases 0–8 done. | Separate release decision; not UX code. |
| F5 one-container runtime | Current `app` runner + optional importer; ADR 0050. | Cross-cutting; U7 default same app worker; no new service unless ADR. |
| F6 base images Debian 13 | Current Dockerfile uses trixie digest-pinned; ADR 0036/0044/0051 evidence; maintain. | U7 image changes re-run S36/Trivy; no unmeasured base changes. |
| F7 importer isolation | Current separate key/no media/egress/imports queue; ADR 0050/0051. | Preserve; OCR not in importer. |
| F8 register IDs C01–C20 | Conflicts with canonical S register S01–S45; ADR 0041 decision 6. | Resolved: use S46–S49 for OCR in U7; update checker/self-tests/both tables; never reuse C numbering. |
| F9 frontend deps Radix/lucide/toast | Owner/decision default adopt pinned; not installed yet (only Radix slot). | U1 pinned dependencies/audit; preserve CSP/no inline scripts. |
| F10 CI additions | Existing CI jobs extend consolidation; UX adds token check/perf/visual/e2e assertions; CI must call Make only. | U1/U9/U10 add Make targets/CI parity; no gate weakening. |
| G1 palette | Owner did not override; plan default accepted via owner decision 1 (ADR 0055): plaster/blueprint/tape. | U1 implemented per default; gallery is review checkpoint; UX_GUIDE records tokens. |
| G2 typeface | Plan default accepted: Archivo variable; U1 self-hosted/verify width axis. | U1 gallery checkpoint; UX_GUIDE. |
| G3 icon set | Plan default accepted: lucide-react; U1 pinned. | U1 gallery checkpoint; UX_GUIDE. |
| G4 default landing | Plan default accepted: phone Stores/large Rooms remembered per device, capability fallback. | U2/U3 helper; Q-02/Q-05 accepted defaults. |
| G5 phone tab bar | Plan default accepted: Stores/Items/add/Rooms/Home. | U2 BottomTabs; capability-aware. |
| G6 first-run wizard | Plan default accepted: three steps, name required. | U3 wizard. |
| G7 auto-open lone project | Plan default accepted: on with Account switch. | U3 preference/account. |
| G8 room colours | Plan default accepted: swatch derived from room type; user colours later. | U1 tone map/U6 tiles; X6.3 deferred. |
| G9 home-screen manifest | Plan default accepted: add web manifest; no offline. | U9 manifest only. |
| G10 OCR approval/backend | Owner decision 2 approves OCR per plan (ADR 0056): local Tesseract default, feature off/owner-enabled, sandbox/worker/redaction, S46–S49. | U7 approved implementation + U7-T4 30-photo evaluation; production flag off until owner enablement; no unverified accuracy claims. |
| G11 nav labels | Plan default accepted: "Stores" for suppliers. | U2 nav config; external label Approved selections. |
| G12 review process | Plan default accepted: screenshot reviews at 390×844/1440×900 per gate; real phone review. | U0/U1/U8/U10 visual review; owner checklist. |
| H1 alerts | Pre-launch ops; not UX code. | Separate operations workstream. |
| H2 disk thresholds | Pre-launch ops; not UX code. | Separate operations workstream. |
| H3 update process | Pre-launch release/ops; docs/operator. | Separate release/operations workstream. |
| H4 rollback | Pre-launch backup/restore procedure; existing scripts/docs. | Preserve S24/S43–S45; operator docs. |
| H5 versioning/changelog | Repo uses Conventional Commits/CHANGELOG; owner yes. | U0–U10 update CHANGELOG/PROGRESS; post-UX release naming per ADR 0060/owner decision at release (Q-18/ADR 0041). |
| H6 container logs | Operations/Compose config; not UX. | Out of scope/operator; preserve logging redaction. |
| H7 host maintenance | Owner/operator. | Out of scope. |
| H8 runbooks | Docs/operator; existing HANDOVER/FINAL docs. | U10 docs/HANDOVER update for moved UX/OCR/HTTPS notes; operator-only steps preserved. |
| X1.1–X1.5 Capture/AI extensions | Future extensions (receipt/quote reading, vision/LLM, LAN OCR backend C, barcode lookup, photo specs). | Explicitly deferred; ADR 0056 defines `OCR_BACKEND=none|tesseract|http` with `http` admin-configured only and off by default (no LAN service required/enabled); others out of scope. |
| X2.1–X2.5 Identity extensions | Passkeys, SSO, multi-household, finer roles, API tokens. | Deferred future; not in plan (X2.1 etc). |
| X3.1–X3.4 Connectivity/devices | Full offline, push, native/wrapped app, location store suggestions. | Deferred future; no service worker/full offline/native in plan; E7 durable pending-upload queue is committed in U5B (ADR 0058), not full offline. |
| X4.1–X4.7 Data/integrations | SQLite option, FX, accounting/spreadsheet export, calendar feed, supplier feeds, webhooks, payments. | Deferred future; consumption/export/payments remain non-goals (D6 separate export). |
| X5.1–X5.4 Collaboration/workflow | Builder quoting/approval, task/schedule planning, mentions/notifications, custom workflows. | Deferred future; current comments/decisions/roles unchanged. |
| X6.1 Dark mode | Later second token set; UX plan dark mode not in scope. | Deferred; semantic tokens ready. |
| X6.2 Other languages | Translation process; en-GB only now. | Deferred future. |
| X6.3 User-chosen room colours | Later storage/palette; U6 type-derived swatches only. | Deferred future. |
| X6.4 Command palette and shortcuts | Later desktop extension; no command palette in plan. | Deferred future. |
| X6.5 Customisable dashboard | Later widgets; U6 fixed dashboard only. | Deferred future. |
| X7.1–X7.5 Operations/resilience | Metrics/tracing, object storage, DB host/replica, signed updates, multi-arch. | Deferred ops/future; no telemetry/object store in plan; B7 separate. |
| X8.1–X8.5 Compliance/privacy | Data-subject tooling, encryption at rest, audit log export, pen test, security contact. | Deferred pre-launch/security workstreams (D6/D11/C5/C10/B9); not UX UI scope. |
| I1 cross-project/external tests | Existing S02–S05 tests; new endpoints add matrix/sweep cases. | Cross-cutting/U6/U7; keep green. |
| I2 web scanner | Pre-launch security/ops; not run here. | Separate workstream; do not claim. |
| I3 threat model refresh | Current SECURITY threat notes; OCR adds notes in U7; Traefik/egress/OCR review remains security work. | U7 ADR/SECURITY notes; separate security review. |
| I4 host memory/CPU/disk measurement | Pre-launch/ops; current Compose limits; U7 OCR measurement required. | U7 measure; B6 separate ops. |
| I5 Procrastinate spike | GO ADR 0046; implemented. | Cross-cutting/U7 task uses adapter; no Celery. |
| I6 static export spike | GO ADR 0048; implemented. | U2 route-group/static-export verification; no proxy. |
| I7 Next route-handler peer | NO-GO ADR 0043; trusted-proxy model implemented. | Cross-cutting; `useRouteParams`/API routes unchanged. |
| I8 DOCKER-USER host rules | Phase 8 S41 operator script/docs; no CI host-firewall claim. | Out of scope/operator; preserve U7 no default egress. |
| I9 Debian 13 tags | Current Dockerfile trixie digest-pinned; S36 tests. | Preserve; U7 image changes re-measure Trivy/S36. |
| I10 SMTP delivery test | Operator/email provider; current invitation UI link works without SMTP; no production email claim. | Separate ops; U3/U4 copy-link UX, no SMTP contract changes. |
| I11 real-phone camera/barcode/file | Owner/U10 real-phone test; in-app camera requires HTTPS. | U5/U7/U10 docs/checklist; do not claim unobserved real-phone pass. |
| I12 30-photo OCR evaluation | OCR approved under ADR 0056; U7-T4 owner 30-photo set; record hit rates/latency in `docs/ux/OCR_EVAL.md`; targets are acceptance/accuracy gates. | U7-T4; if targets are not met or set unavailable, keep OCR feature-off/hidden and record honestly; owner enables production flag only after review. |
| I13 verify A2/C1/C2/C15/E5 | Verified in this review: A2 `can_create_projects`; C1 optional MFA/no per-user requirement; C2 fixed-window login/MFA/reset throttles/no lockout in reviewed code; C15 7-day expiry/single-use; E5 no `If-Match` on items/alternatives, only GET ETags/`If-None-Match`. | Recorded in §2/§9; C1/C2/C4 approved policy for W1 (ADR 0059); C3/E5 remain separate workstreams where changes needed; C15 preserved. |
| I14 restore drill on real host | Operator/pre-launch; existing backup/restore scripts and S24/S43–S45 tests. | Out of scope/operator; do not weaken backup tests. |

### 9.3 Follow-up workstreams outside this UX implementation (not deferred forever)

These are recorded so decision-log items are not silently dropped. Each
requires its own phase plan/ADR/tests and owner approval before coding:

1. **W1 — Security/account policy (pre-launch; owner decision 8 / ADR 0059):**
   approved policy to implement as its own phase plan/ADR/tests before launch
   (not in UX phase code):
   - **C1 MFA:** optional by default; a setup/admin option can require MFA for
     admin-capable accounts; inviting/creating a member can set a
     "requires MFA enrollment" flag; viewers remain optional; recovery codes and
     the existing one-time-code flow stay compatible, with onboarding copy/
     enforcement when flagged.
   - **C2 failed logins:** progressive throttle to severe and a short lockout
     after repeated failures (pin exact thresholds/expiry/recovery and whether
     an email notice is sent when email is configured in the W1 ADR);
     account+IP buckets, atomic counters on PostgreSQL/cache, 429/`Retry-After`,
     no account enumeration, recovery/unlock path, and honest copy.
   - **C4 passwords:** min 12, max 30, common-password validation (existing
     `CommonPasswordValidator` retained), and **offline-only breached-password
     detection** using a vetted local/bundled dataset (no network/third-party
     call, no password sent/stored in plaintext; pin list source/version/sha256,
     bounded in-memory lookup, fail-closed production configuration if required
     data is missing; updates via pinned release dependency, not runtime fetch).
   - Also in W1 where still applicable: C3 external 14-day session cap, C12
     threat model/scanner/pen test, C13/C14 logging/retention/lost-MFA
     operator command, C11 weekly dependency-update automation, C5 external
     pen test.
   - **W1 acceptance criteria/scope:** additive settings/checks/models/
     migrations only as needed; serializers/forms/UI for C1/C4; PostgreSQL/real
     cache atomic throttle/concurrency tests; no-enumeration/trusted-IP tests;
     offline breach dataset tests (positive/negative/boundary/unicode/huge
     password/perf/list-missing fail-closed) proving no outbound calls; update
     existing S01/S06/S07/S08/S32/S04/S05 tests (add/register a new S-id only
     in lockstep with both register tables/checker/self-tests if a new control
     requires it); schema/migrations/layers/security/docs/PROGRESS/CHANGELOG;
     full `make ci`/`make e2e` evidence. UX phases keep current auth behavior
     and do not claim W1 implemented.
2. **W2 — Data lifecycle/media (pre-launch):** D6 full project export
   CSV+images; D7 archive removes external access and hard-delete grace-period
   design (new ADR, audit/redaction, S02/S05/S18 tests); C8 storage alerts and
   compression/original policy clarification (no hard delete of retained
   records without ADR); D10 max long-edge 2048 and storage sizing; HEIC
   remains deferred per owner decision 3/ADR 0057 (any future HEIC work needs
   a new ADR/spike, decoder support, S28 amendment, supply-chain/tests);
   backups/offsite/restore drills D1–D5/D8/D9/D11; B6/B7/B8/B9/B10/B1/B2/B3
   hosting/release/licence decisions (B9 remains an explicit owner decision).
3. **W3 — Concurrency/offline (pre-launch):** E5 `If-Match`/version conflict
   checks for items/alternatives (additive API contract, client conflict prompt,
   S04/S05/query tests); full offline X3.1 remains future. E7 durable queued
   uploads are committed in UX phase **U5B** (ADR 0058), not deferred here.
4. **W4 — Operations/release:** H1–H8 alerts/logs/updates/runbooks; post-UX tag/
   release gate follows owner decision 7/ADR 0060 and ADR 0041 (`v1.0.0-rc2`
   current candidate): no tags at intermediate UX phases, one post-UX tag/
   release step after U10 gates/owner review; exact version/tag, multi-arch/
   public registry/repo visibility/licence, and F1/F4 release choices remain
   owner/operator decisions; no changes to legacy tags/history.
5. **W5 — Future product extensions:** decision-log §4 X1–X8 (receipt/quote
   reading, vision/LLM, LAN OCR backend C, lookup, SSO/passkeys/multi-household,
   offline/push/native, SQLite option, FX/accounting/calendar/feeds/webhooks,
   quoting/custom workflows, localization, dark mode/user room colours/command
   palette/custom dashboard, metrics/object storage/DB replication, compliance
   tooling). None is in the UX implementation; ADR 0056's admin-only optional
   `OCR_BACKEND=http` interface exists for a future LAN service but is off by
   default and no LAN service is required.

---

## 10. Planning handoff notes

- This turn applied owner decisions to markdown plan/ADR/U0 artifacts only: no
  application code, configuration, tests, migrations, OpenAPI/schema, package
  files or existing repo docs were modified. Created/updated files:
  `docs/plans/renovation-manager-ux-implementation-plan.md`,
  `docs/decisions/0055`–`0060`, `docs/UX_GUIDE.md` and
  `docs/ux/BASELINE.md`. The 2026-12-19 owner decisions are recorded in §2 and
  ADRs `0055`–`0060`.
- Implementation begins with the remaining U0 code/test/metric work (U0-T1
  `visual-baseline.spec.ts`/reference images and U0-T2 metrics measurement),
  then U1 onward phase by phase with the repository gate and honest observed/
  unobserved reporting. U5B implements durable queued uploads (ADR 0058); U7
  OCR is approved under ADR 0056 but remains feature-off/owner-gated after
  U7-T4 evaluation; no git tags are created during U0–U9 and the single post-UX
  tag/release step follows U10 gates/owner review (ADR 0060).
- Re-verify the next free ADR number (`0061+` after `0055`–`0060`) and current
  register/checker assertions at the start of implementation (S01–S45 currently;
  S46–S49 are added only in the U7 implementation commit with lockstep register/
  checker/self-tests). The repository may have advanced since this planning
  review. Never reuse an existing ADR number or S-id, never move legacy tags,
  and never weaken an existing security, permission, coverage, schema,
  accessibility or test gate.
