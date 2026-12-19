# UX Revision — Baseline and Selector Inventory (U0)

Status: U0 complete (verified 2026-12-19). Planning/review baseline:
Consolidation Phases 0–8 complete in the tree, post-ADR 0054, viewed against
the actual code. This file records the route and selector/test coupling
inventory for the planned U2+ updates, the completed U0 executable
baseline/metrics tasks and the observed U0 gate results:

- **U0-T1 complete:** `frontend/tests/e2e/visual-baseline.spec.ts` captures all
  30 route shapes from `frontend/src/lib/route-table.json` at 390×844 and
  1440×900 (60 captures) with deterministic fixtures and dynamic data masked;
  the CI e2e job uploads `frontend/test-results/visual-baseline/` as the
  `visual-baseline` artifact, and the small reference subset is committed under
  `docs/ux/baseline/` (4 routes × 2 viewports).
- **U0-T2 complete:** `docs/ux/METRICS.md` records the measured taps/seconds
  for the four headline tasks (a = 9 taps / 3.65 s phone, 1.22 s desktop;
  b = 6 taps / 0.35 s, 0.38 s; c = 4 taps / 1.31 s, 2.74 s; d = 6 taps /
  1.15 s, 1.00 s — medians of 3 local runs).
- **Observed verification:** focused baseline e2e 1 passed (17.7 s on the
  final tree; reference images regenerated with the seeded `E2E_SPA_EMAIL`
  owner); `make test-frontend` 25 files / 185 passed / 76.88% lines; `make ci`
  exit 0 (backend 2173 passed, 2 skipped; required paths 98%; register 45/45,
  427 occurrences; security PASS); full `make e2e` 28 Playwright tests passed
  (2.9 m, including the visual-baseline spec). See `docs/PROGRESS.md` UX
  Revision Phase U0 for details.

## 1. Routes (30 shapes; URLs unchanged)

Source: `frontend/src/lib/route-table.json`. The UX revision plan’s “29 routes”
count is stale; `/change-password/` was added by consolidation Phase 3B. No route
URL is changed by the UX revision.

| Route shape | Landing/auth group notes |
|---|---|
| `/` | Client-side auth-aware redirect in U3 (signed in → `/projects`, signed out → `/login`); not a marketing page |
| `/account/` | `(app)` shell? menu-only reachability; SettingsLayout tabs (U3/U8) |
| `/change-password/` | Shell-free Auth path while `must_change_password` is true |
| `/invite/{token}/` | `(auth)` AuthLayout; accept → login-with-`next` retained |
| `/login/` | `(auth)` AuthLayout |
| `/mfa/` | `(auth)` AuthLayout; recovery-code switch |
| `/projects/` | `(app)` Projects screen/Continue card; first-run when zero projects |
| `/projects/{id}/` | `(app)` Overview/dashboard |
| `/projects/{id}/audit/` | `(app)` audit read-only feed |
| `/projects/{id}/budget/` | `(app)` budget |
| `/projects/{id}/capture/` | `(app)` capture (global/phone); camera-first |
| `/projects/{id}/files/` | `(app)` files library |
| `/projects/{id}/members/` | `(app)` members/invite |
| `/projects/{id}/options/{optId}/` | `(app)` alternative detail |
| `/projects/{id}/orders/` | `(app)` orders |
| `/projects/{id}/orders/{oid}/` | `(app)` order detail |
| `/projects/{id}/requirements/` | `(app)` renovation items; external label Approved selections |
| `/projects/{id}/requirements/{reqId}/` | `(app)` item detail |
| `/projects/{id}/requirements/{reqId}/compare/` | `(app)` compare (static child under dynamic parent) |
| `/projects/{id}/rooms/` | `(app)` Rooms; desktop default |
| `/projects/{id}/rooms/{roomId}/` | `(app)` room detail |
| `/projects/{id}/schedules/` | `(app)` schedules revisions/issue |
| `/projects/{id}/schedules/{revId}/` | `(app)` revision snapshot/CSV/print |
| `/projects/{id}/settings/` | `(app)` settings incl. Danger zone Archive/Restore |
| `/projects/{id}/suppliers/` | `(app)` Stores |
| `/projects/{id}/suppliers/{sid}/` | `(app)` store detail |
| `/projects/{id}/visits/` | `(app)` Stores home/visit timeline; phone default for internal members |
| `/projects/{id}/visits/{vid}/` | `(app)` visit session/detail |
| `/reset-password/` | `(auth)` AuthLayout |
| `/reset-password/confirm/` | `(auth)` AuthLayout |

Static-export rules to preserve: dynamic placeholder `layout.tsx` files with
`generateStaticParams()` returning `_`; `useRouteParams()` from
`frontend/src/lib/route-params.ts` (no duplicate `useParams`/`useRouteIds`
wrapper); `/api`, `/healthz`, `/api/v1/health/*`, `/media` and `/_next` never SPA
fallback; no new production route (design gallery is route-less under
`NEXT_PUBLIC_DESIGN_GALLERY=1`); no inline scripts; no service worker.

## 2. Selector and test coupling inventory (one-pass update list)

| Area / current coupling | Current file(s) / evidence | Planned update phase | Notes |
|---|---|---|---|
| `openProjectTools()`, `clickProjectTool()`; `<details>` in `Project` nav | `frontend/tests/e2e/project-tools.ts`; `frontend/src/features/projects/components/project-shell.tsx` (`Project tools`, `Project menu`) | U2 | Replace with one `openMenu()`/`openProjectSwitcher()` helper; update all e2e navigation in one pass; keyboard/focus/Escape/`aria-current` tests |
| Project shell labels: `Project tools`, `Project menu`, `Store visits`, `Capture a product`, `Account settings`, duplicated Archive/Restore, metadata `Status: … · Your role: …` | `project-shell.tsx`, e2e journeys/axe sweep | U2 | New header/side drawer/sidebar/bottom tabs; Settings/Account menu-only; Archive/Restore to Settings Danger zone (temporary compatible path until settings lands); remove metadata strings |
| Inline/creation labels: `Create a project`, `Create a room` (button/dialog heading), `Create item`/`Save item`, `Create supplier`/`Save supplier` | `create-project-form.tsx`, `rooms.tsx`, `requirements.tsx`, `suppliers.tsx` | U4 (and U3 wizard) | Replace inline cards/native dialogs with shared QuickAdd sheets/dialogs; preserve accessible names/validation assertions; update selectors not assertions |
| `/rooms` landing after project create/login; visit default landing | Existing e2e project/create flows; axe route list | U2/U3 | Default landing helper: phone Stores when `internal.view`, else Rooms; desktop Rooms; external Approved selections; deep links not redirected; `/` client redirect |
| Explicit route lists/ready checks in axe sweep (includes public/auth/admin routes; currently omits `/change-password/`) | `frontend/tests/e2e/a-axe-sweep.spec.ts` | U0/U2/U9 | Add `/change-password/` and any new states explicitly; keep 1280×900/360×740 gates and optional baseline 390×844/1440×900; add open-drawer/sheet/menu axe; preserve first-Tab skip-link `#main-content` test and focus visibility |
| Skip link/one `<main>`/heading expectations | root `layout.tsx`, `a-axe-sweep.spec.ts`, page wrappers | U2 | One `<main id="main-content" tabIndex={-1}>` in shell; single `<h1>` per page; `PageHeader`/`PageContainer`; skip link first `Tab` on every route |
| `ConfirmDialog` native `<dialog>` tests (Escape/focus) | unit tests (`confirm-dialog.test.tsx`) and components | U1/U4 | Wrap via shared Radix Dialog/Sheet while preserving existing `ConfirmDialog` public API/tests |
| Visit/capture flows: `Capture a product`, file input/`capture`, visit multi-select `<select multiple size={4}>`, 9-field visit form | `features/visits/components/visits.tsx`, `features/products/components/capture.tsx`, `a-capture.spec.ts`, `a-visits.spec.ts` | U5 | Split into Stores home/`VisitWizard`/VisitSession/ImageCapture/AlternativeForm/context binder; remove multi-select; J8 store-first journey; update labels/sheets |
| Durable queue coverage (new) | U5B capture/visit components + new queue spec/J8 extension | U5B | Offline/abort network Save → queued → reload → online/manual Retry → one draft/asset/offer, no duplicates; Discard/sign-out clear; no service worker; axe/360; unit IndexedDB/quota/cross-user/idempotency |
| Capture barcode/scanner/draft tests | `features/products/components/capture.tsx`, `features/products` tests | U5/U7 | Preserve native `BarcodeDetector`/fallback/manual GTIN, Phase 13 draft/resume/complete/retry, optional supplier+price; U5B queue integrates without changing draft semantics |
| Existing product/requirements/suppliers/media/budgets/purchasing/schedules/imports/decisions unit/e2e selectors | feature tests under `frontend/tests/unit` and `frontend/tests/e2e/a-*.spec.ts` | U6/U8/U10 | Update for moved shell/nav/labels/sheets while preserving behavioural assertions and capability/external/redaction checks; add axe/visual baselines |
| Route-table and static-export assertions | `frontend/src/lib/route-table.json`, `scripts/generate-routes.mjs`, `apps/core/spa.py`, e2e deep-link specs | U2/U10 | Route groups preserve URLs; refresh/deep links for compare/capture/static-child/invite/reset; `frontend-build` includes all 30 shapes; no proxy/Node runtime |
| Layout test viewports | `a-axe-sweep.spec.ts` uses 1280×900 and 360×740 | U0/U9 | Add baseline 390×844 and 1440×900 screenshots; keep 360/1280 gates; no horizontal overflow at 360; 200% zoom/reduced motion checks |

## 3. Current baseline facts relevant to U0

- Static export single origin is implemented (`output: "export"`,
  `trailingSlash: true`); no Next proxy/route-handler/`headers()` in the app;
  Django serves exported HTML/static + `/api/v1/…` and substitutes a per-response
  CSP nonce via `__CSP_NONCE__`. Do not include inline scripts or a service
  worker in new UI.
- Procrastinate `default`/`imports` queues run via the combined `app` runner;
  no Celery/Redis/beat. OCR (U7) uses the existing `app`/`default` worker per
  ADR 0056 unless a measured-memory ADR approves an optional `ocr` profile.
- Media is image-only JPEG/PNG/WebP (S28/ADR 0041/ADR 0057); sandbox re-encodes/
  strips EXIF/GPS and retains display/thumb variants; HEIC is rejected.
- Current security register is S01–S45 (`scripts/check_register.py`
  `EXPECTED_IDS`; `test_check_register.py` pins S46/S47 unexpected). U7 adds
  S46–S49 only in its implementation commit with both register tables, checker
  and self-tests updated in lockstep.
- Existing UI shell still has `ProjectShell`/`ProjectNav` ADR 0040 structure
  (`Project tools` disclosure, duplicated mobile/desktop nav, metadata `·`
  sentence, duplicated Archive/Restore). Inline creation cards/native dialogs
  and raw colour classes/selects described in the implementation plan §1 remain
  targets for U1–U8; no migration is expected for type chips (backend types/
  seeded categories already exist).
- Current auth/account/MFA flows are unchanged in UX phases; approved C1/C2/C4
  policy/offline breach check is W1 (ADR 0059). Current editor schedule-sharing
  capability is retained (A3, owner decision 5; ADR 0055).
- Durable queued uploads (E7) are committed in U5B/ADR 0058; current capture
  retry is in-memory only. No full offline/service-worker/background sync is
  added.

## 4. U0 deliverables status

| U0 item | Status |
|---|---|
| Owner decisions applied to plan/assumptions/traceability | Completed 2026-12-19 (plan §2, ADRs 0055–0060) |
| UX ADR + owner-decision ADRs | Completed: `docs/decisions/0055`–`0060` |
| `docs/UX_GUIDE.md` | Completed 2026-12-19 |
| Selector/route inventory (`docs/ux/BASELINE.md`) | Completed 2026-12-19 |
| U0-T1 `frontend/tests/e2e/visual-baseline.spec.ts` + `docs/ux/baseline/` reference images | **Completed 2026-12-19:** spec asserts the 30 shape set matches `route-table.json`, captures 30 routes × 390×844/1440×900 (60 artifacts), masks dynamic data, exposes `VISUAL_BASELINE_UPDATE_REFERENCE=1`; 4-route × 2-viewport reference set in `docs/ux/baseline/`; CI e2e uploads `visual-baseline` artifact |
| U0-T2 tap/second measurements into `docs/ux/METRICS.md` | **Completed 2026-12-19:** 24 local Playwright measurements (4 tasks × 2 viewports × 3 runs) recorded with method/date |
| U0/U2 selector updates in tests | Remaining; inventory above defines one-pass scope (U2) |
| `make ci`/baseline verification | **Observed 2026-12-19:** `make test-frontend` PASS (25 files, 185 tests, 76.88% lines); `make ci` PASS (backend 2173 passed/2 skipped, required paths 98%, register 45/45/427, security PASS); focused baseline e2e 1 passed; full `make e2e` 28 passed (2.9 m); `docs/ux/METRICS.md` written |

## 5. Visual baseline capture notes

- The spec asserts its route-shape list equals all 30 patterns in
  `frontend/src/lib/route-table.json`; public routes run in a signed-out
  context and project routes in the signed-in owner context (30 shapes × 2
  viewports = 60 screenshots, plus a manifest in the artifact).
- `/change-password/` is captured in the signed-in non-forced state (the
  forced-change state stays covered by `a-change-password.spec.ts`); the
  invitation shape uses a valid fixture invitation token.
- Deterministic fixtures (`Visual Baseline Project`, `Kitchen`, `Sample Tile
  Store`, `Wall tiles`, `Metro 600`, fictional data only) are reused when
  present; dynamic timestamps/dates/UUIDs/generated invitation data and
  timestamped fixtures from other e2e journeys are masked in grey.
- The spec signs in with the second seeded user (`E2E_SPA_EMAIL` /
  `spa@example.com`) because `auth.spec.ts` sorts earlier and enables MFA on
  `E2E_EMAIL`. Refresh instructions are in `docs/ux/baseline/README.md`.
- The reference images were captured on an isolated fresh e2e stack so the
  committed set is clean; the CI artifact captures the full 30-route run.
