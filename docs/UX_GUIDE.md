# Renovation Manager — UX Guide

Status: U0 guide (created 2026-12-19) recording the accepted UX revision terms,
design system, microcopy, components, local storage keys, accessibility rules
and owner decisions in ADRs `0055`–`0060`. U1 implementation recorded
2026-12-19: accepted defaults below are implemented in the frontend token
layer, Archivo font assets, UI primitives, tone map, token guardrail and design
gallery (see §2 and `docs/ux/gallery/`). U2 implementation recorded
2026-12-19: `(auth)`/`(app)` route groups preserve all 30 URLs; one persistent
app shell provides the header, desktop sidebar, phone drawer and bottom tabs,
breadcrumbs, capability-filtered menus, default landing and `/` redirect
(ADR 0061; component notes in §4). Implementation follows
`docs/plans/renovation-manager-ux-implementation-plan.md` and the repository
rules (`AGENTS.md`, `.roo/rules/`).

Sources: UX revision plan §3.1/§6/§8, implementation plan §2/§3/§5/§9, decision
log, ADR 0025 (external portal), ADR 0040 (partially superseded by ADR 0055),
ADR 0041 (consolidation), ADR 0055 (UX owner decisions), ADR 0056 (OCR), ADR
0057 (HEIC policy), ADR 0058 (durable queued uploads), ADR 0059 (auth policy/
offline breach check) and ADR 0060 (post-UX tag/release gate).

## 1. Interface terms (glossary)

One name per thing in menus, buttons, titles, toasts, empty/error states and
help text. Code/API names stay unchanged.

| Interface term | Code model/field | Notes |
|---|---|---|
| Room | `Room` | |
| Item | `Requirement` | Something to choose for a room. Never “requirement” or “renovation item” |
| Type | `Category` | Flooring, tiles, sofa and so on, each with its own icon (`Category.kind`). Never “category” |
| Alternative | `ProductOption` | One way to fill an item. Never “option”, “product” or “candidate”. Only the question “One product / Different products” uses that word, because it is about a photo |
| Photo | `Asset` of kind photo | Has one place: a room, an item or an alternative (ADR 0071). Papers are “quotes, receipts and other files” |
| Store | `Supplier` | Show the store type as a badge; menu name is **Stores** |
| Branch | `SupplierBranch` | |
| Store visit | `SupplierVisit` | Menu name is **Store visits** |
| Price | `Offer` / `OfferPrice` | Copy such as “Price at {store}” |
| Decision | `Decision` | “Choose this one”, “Propose this one”, “Undo”. An alternative is then “Chosen”. States in the history: Proposed, Approved, Declined, Replaced, Undone |
| Schedule | `ScheduleRevision` | Numbered; never “revision” or “issue” |
| Order | `PurchaseOrder` | Never “purchase order” |
| Project | `Project` | |
| Account | account pages | Account settings open from avatar/side menus only |

External builder/viewer copy uses **Approved selections** where the internal
label is **Items**. External navigation/capabilities follow ADR 0025
(Overview, Rooms, Approved selections, Photos, Schedules, optional Orders/Budget),
not a reduced fixed list (Q-02 default accepted).

## 2. Design tokens and typography

Canonical token source: `frontend/src/app/globals.css` Tailwind 4 `@theme`
(U1-T1). Use semantic token names only; raw colour classes (`neutral-`,
`emerald-`, `stone-`, `amber-`, `red-`, `green-`) are disallowed outside
`components/ui/`/`globals.css` by `check-ui-tokens` (U1-T6, enforced fully in
U8).

**U1 implementation (2026-12-19):** the accepted defaults below are implemented
and verified. `frontend/src/app/globals.css` defines the semantic `@theme`
tokens, room swatches, status tones, radius/spacing/shadow/container/type
scales and `color-scheme: light`; `frontend/src/app/layout.tsx` loads
self-hosted Archivo via `next/font/local` (weight 100–900, stretch 62–125%)
from `frontend/src/app/fonts/archivo-latin-wdth-normal.woff2` with
`frontend/src/app/fonts/Archivo-OFL.txt`; `frontend/src/components/ui/` holds
the U1 primitives (legacy Button/Card/Input/Label paths preserved);
`frontend/src/lib/ui/tone.ts` maps all 13 requirement statuses, 4 alternative
statuses and 14 room types; `make check-ui-tokens` enforces the raw-colour ban
with a 40-file U8 allowlist and `frontend/tests/unit/ui-contrast.test.ts`
checks every §2.1 pair (plus swatches) against WCAG. The U1 gallery review
checkpoint is `/?design-gallery=1` in `NEXT_PUBLIC_DESIGN_GALLERY=1` builds
(screenshots in `docs/ux/gallery/`); no production route was added and the
production build aliases the gallery import to a stub so it is not shipped.
Owner-requested changes to the accepted defaults remain possible before U2
(ADR 0055 owner decision 1).

### 2.1 Colour tokens (accepted defaults, owner decision 1)

| Token | Hex | Role / constraint |
|---|---|---|
| `plaster` | `#F2F4F3` | Page background |
| `surface` | `#FFFFFF` | Sheets, rows, fields |
| `ink` | `#17212B` | Body text, icons |
| `slate` | `#52606D` | Secondary text (meets 4.5:1 on plaster/surface) |
| `line` | `#D5DCE0` | Decorative dividers only; not component edges |
| `edge` | `#76848F` | Field/control borders (meets 3:1 UI minimum) |
| `blueprint` | `#1F4E79` | Primary actions, links, selected state, focus ring |
| `blueprint-hover` | `#173E63` | Hover/pressed |
| `blueprint-tint` | `#E3EDF6` | Selected row, info chip |
| `tape` | `#F5B82E` | Add/capture button fill only — never text/border on light |
| `tape-hover` | `#E9A912` | Hover/pressed |
| `sage` / `sage-tint` | `#256B49` / `#E3F1EA` | Approved, delivered, success |
| `rust` / `rust-tint` | `#9C4616` / `#F8E9DE` | Needs attention, awaiting decision |
| `danger` / `danger-tint` | `#B3261E` / `#FBE7E5` | Errors, destructive actions |

Focus ring: 2 px `blueprint` with 2 px `surface` offset on every interactive
element. Colour is never the only status signal; pair with text and/or icon.
The U1 contrast test must verify every accepted token pair against WCAG
(normal text 4.5:1, UI 3:1).

### 2.2 Status tones

Requirement statuses (13 backend values):

| Backend status | Tone | Chip meaning |
|---|---|---|
| `to_research`, `researching` | slate outline | quiet |
| `options_available`, `shortlisted` | blueprint tint | comparing |
| `awaiting_decision` | rust tint | needs you |
| `approved`, `ready_to_purchase` | sage tint | decided |
| `ordered`, `partially_delivered` | blueprint solid | in delivery |
| `delivered`, `installed` | sage solid | done |
| `on_hold` | slate outline + pause icon | paused |
| `cancelled` | slate, struck through | cancelled |

Option statuses (4 backend values): `candidate` = slate, `shortlisted` =
blueprint tint, `approved` = sage tint, `rejected` = slate struck through.
`lib/ui/tone.ts` must map every backend enum value; tests iterate all values.

#### Status groups on the room screen

The server puts every item in one group (`backend/apps/requirements/workflow.py`,
`STATUS_GROUPS`); the room filters use that value and never re-derive it.

| Group | Statuses |
|---|---|
| Needs decision | options available, shortlisted, awaiting decision |
| To buy | approved, ready to purchase |
| On the way | ordered, partially delivered |
| Done | delivered, installed |

A room shows two parts: **To choose** (still looking, on hold or needs a decision) and
**Chosen** (the other groups). “4 of 6 chosen” counts To buy, On the way and Done.
Cancelled items are hidden and not counted; the list of all items shows them when it
is grouped by status.

### 2.3 Room swatches

Swatch is derived from `RoomType` in the client (no backend field; user-chosen
colours are future X6.3). All 14 backend room types map:

| Room type | Swatch |
|---|---|
| Kitchen | Sage (`#CFE0D3`) |
| Bathroom | Mist (`#D4E1EA`) |
| Bedroom | Lilac (`#DAD6E3`) |
| Living room | Oat (`#E7DFCC`) |
| Dining room | Rose plaster (`#EBD6D3`) |
| Hallway, Garage | Slate chip (`#C9D3DA`) |
| Office, Loft | Moss (`#C6D8C2`) |
| Utility, Basement, External, Whole house, Other | Chalk (`#E9EDEA`) |

### 2.4 Typography

One family: **Archivo** (variable weight/width, self-hosted; U1-T2). Remove the
`ui-serif` rule. Bundle via `next/font/local` or verified width-axis
`@fontsource-variable/archivo`; include the SIL OFL font licence file in
frontend assets (not a repository `LICENSE`). Scale: page title 26/30 mobile,
32/36 desktop (650 width 112); section title 20/26 (620 width 106); item/row
title 16/22 (600 width 100); body/inputs 16/24 (400 width 100); secondary 14/20;
caption 12/16 non-essential detail only. Prices/quantities/dates use
`font-variant-numeric: tabular-nums lining-nums`. Sentence case; no all-caps
labels or eyebrow text; running text ≤68 characters.

### 2.5 Shape, space, depth, motion, widths

- Spacing 4 px base (4, 8, 12, 16, 24, 32, 48); page padding 16 px phone / 24 px
  from 768 px.
- Radius: 6 px chips/status labels; 10 px fields/buttons; 12 px cards/tiles;
  20 px sheet top corners; pill only for the yellow add button.
- Rows/fields flat with hairlines; overlays only use shadow.
- Page containers: `narrow` 40 rem (forms/auth/settings), `standard` 64 rem
  (lists/detail), `wide` 80 rem (compare/budget); one `<main
  id="main-content">` in the shell.
- Motion only in response to action (sheet/drawer 200 ms ease-out, toast fade,
  capture tick); nothing on page load; `prefers-reduced-motion` removes it.
- Phones: `viewport-fit=cover`, safe-area insets on bottom tab bar (64 px +
  inset) and sheets. Dark mode is not in scope; `color-scheme: light`.

### 2.6 Icons

`lucide-react` pinned in U1-T3; 24 px in navigation, 20 px inline, 1.75 px
stroke. Always paired with a text label except universally known controls
(menu, close, camera, plus, back), which require `aria-label`. Suggested
mapping: Rooms `layout-grid`, Items `clipboard-list`, Stores `store`,
Store visits `map-pin-check`, Budget `wallet`, Orders `package`, Schedules
`calendar-range`, Overview `layout-dashboard`, Photos `images`, Members `users`,
Settings `settings`, Audit log `history`, Account `circle-user`, Sign out
`log-out`, Add `plus`, Camera `camera`, Scan card `scan-text`, Barcode
`scan-barcode`, Menu `menu`, Close `x`, Back `arrow-left`, More `ellipsis`,
Search `search`, Filter `sliders-horizontal`.

## 3. Microcopy rules

- Use the glossary in §1; never “requirement”, “option” or “supplier” in
  user-facing text. Code/API field names remain unchanged and are documented
  exceptions.
- Buttons are verbs describing what happens (“Add room”, “Start visit”, “Save
  changes”); title, trigger and toast share the same verb (“Room added”).
- Sentence case, active voice, no filler, no exclamation marks, no “Please”.
- Metadata is structured (status chip, role badge, currency value) — never
  `A · B · C` middle-dot strings.
- Empty states name the next step and one action: “No rooms yet. Add the first
  room to start planning.” with `+ Room`.
- Errors say what happened and what to do, without apologising: “Couldn't save
  the room. Check your connection and try again.”
- Dates use `en-GB` formats; money display goes through
  `frontend/src/lib/money.ts` (`formatMoney`, `formatDecimalString`) with
  project currency/price-basis labels; totals/budget come from the backend.
- No HTML injection: user text is rendered as text; user URLs are http(s) only
  with `rel="noopener noreferrer"`; external suggestions/OCR text are escaped
  and never auto-saved.

## 4. Component catalogue (accepted plan)

Build one set under `frontend/src/components/ui/` in U1; keep legacy
`Button`/`Card`/`Input`/`Label` import paths as re-exports until U8 removal.
`ConfirmDialog` keeps its existing public API/tests.

| Component | Purpose / notes |
|---|---|
| Button | Variants primary (blueprint), add (tape), secondary, ghost, destructive; default 44 px, compact 36 px desktop; icon-only requires accessible name |
| Field, Input, Textarea | Label, hint, error `aria-describedby`; 16 px input text |
| Select (styled native), Combobox | Native select only for short fixed lists; combobox searchable, bottom sheet on phones |
| ChipGroup | Single/multi radio/checkbox semantics; replaces enum selects and `<select multiple>` |
| Sheet, Dialog | Radix Dialog bottom sheet <768 px/centred dialog ≥768 px; focus trap/Escape/scroll lock/focus return; Alternative panel ≥1024 px |
| Menu, Popover, Tooltip | Radix behaviour |
| Tabs | Radix; room, alternative, settings |
| Toast | Live region `role=status`, one at a time, 5 s, optional action; no inline-script dependency |
| Badge, StatusChip, Swatch | Tone map from §2; icon+text for status |
| ListRow, RowGroup, Card | Hairline rows; Card only for image entities/dashboards |
| PageHeader, PageContainer, Breadcrumbs | Single `h1`; page widths; nav trail `<nav aria-label="Breadcrumb"><ol>` with `aria-current` |
| EmptyState, Skeleton, LoadingState, ErrorState | Plain language, action; skeletons shaped like rows |
| Stepper, Progress, Stat | Visit wizard; progress bar with text value |
| AppHeader, SideMenu, BottomTabs, AddMenu, ProjectSwitcher, AvatarMenu | Shell §4 |
| ImageCapture, OcrSuggestions | Camera/file fallback, downscale, suggestion-only OCR UX |

**U2 implementation (2026-12-19):** `AppHeader`, `SideMenu` (persistent
collapsible sidebar ≥1024 px; drawer <1024 px), `BottomTabs` (<768 px),
`AddMenu`, `ProjectSwitcher`, `AvatarMenu`, `Breadcrumbs` + `useBreadcrumbs()`
and `ProjectEntryLink` live in `frontend/src/features/navigation/`;
`ProjectProvider` and `ProjectDangerZone` live in
`frontend/src/features/projects/components/`; `AuthLayout` and `HomeRedirect`
live in `frontend/src/components/`. Each route renders one
`<main id="main-content" tabIndex={-1}>` (including `/change-password`, the
route-less gallery and `/`); `ProjectShell` was removed. Breadcrumbs use route
metadata plus TanStack Query cached data only (no fetches). Default landing:
external builder/viewer → Approved selections; everyone else → Rooms, unless a
valid remembered tab exists; deep links are never overridden. External members get no Add
controls. `/` is a
client-side auth-aware redirect (`HomeRedirect`; ADR 0061).

**R2 implementation (2026-12-26):** the rooms screens live in
`frontend/src/features/requirements/components/`. `/rooms` opens the last-used
room, or the first; `/rooms?unassigned=1` lists items without a room.
`RoomSwitcher` uses real links with `aria-current`. `RoomSheet`, `ItemSheet`,
`StoreSheet` and the Add alternative sheet share `useSubmit` and `FormFooter`
(`frontend/src/components/form-submit.tsx`), so save errors behave the same
everywhere. The Add menu opens room, item and store sheets in place; store visit
and product photo still open their own screens until R4. ADR 0071 replaced the
Add menu and these sheets for adding with the one Add sheet below.
`components/ui/disclosure.tsx` holds secondary content such as files and history.

**R5 implementation (2026-12-27):** every screen uses these parts, and
`scripts/check-ui-tokens.mjs` has no exceptions left. Each page has one
`PageHeader`: `actions` holds the main button, `menu` the "…" menu, which stays
beside the title on phones. Edits open in a `Sheet`; `FormDetails`
(`components/ui/form-details.tsx`) folds fields few people need, and opens by
itself when one of them has an error. A whole row opens its page. Only actions
that take something away ask for confirmation. The audit log translates event
names to the words in §1 (`auditEventLabel`).

Quick-add anatomy (U4): title verb+noun, optional camera slot only when OCR is
enabled and upload permission exists, 1–3 required fields, More details
disclosure, sticky footer primary action, `Add and create another` where useful,
toast with View, error mapping, failure preserves values/sheet, close+invalidate
on success, focus return; autofocus only on desktop. Drafts for long forms use
`sessionStorage`.

**Edit conflicts (R6, ADR 0067):** `useSubmit` takes a `loadLatest` function for forms that edit a
shared record. When someone else saved first, `FormFooter` replaces the save button with "Show their
version" and "Save mine anyway". Nothing is merged automatically.

**Room first (ADR 0071, 2026-12-27):** goals and checks are in
`docs/plans/room-first-goals.md`.

- **One Add sheet.** `AddProvider` (`features/capture/add-context.tsx`) opens it from the round button,
  the header, a room, an item, a visit and a photo without a place. The page tells it what is known with
  `useAddStart`, so the room and item are filled in.
- **Order of the form:** photo, room, type, then what is optional: price, store, name, and under a fold
  barcode, currency and notes. The save button names the place: “Save to Kitchen, Flooring”.
- **Types follow the room.** `place-options.tsx` offers the types already in the room, then the usual
  ones for that kind of room (`lib/ui/item-types.ts`). “Show all types” shows the rest.
- **Choose the place later** appears only with a photo. Such photos are counted on the Photos tab and on
  their room, and come first on Photos.
- **Rooms** are tabs in the colour of the room above picture tiles. A tile without a photo shows the icon
  of its type.
- **An item** starts with its alternatives as large pictures. Status, editing and archiving are in the menu.
- **Bottom bar:** Rooms, Items, Add, Photos, Stores.
- `tests/unit/ui-words.test.ts` fails when an old word returns to the interface.

## 5. Local storage, preferences and durable queue keys

All keys are non-sensitive, namespaced by user/project/device and parsed
defensively; never store auth tokens, cookies, secrets, OCR extracted text or
unrelated PII. No key overrides server access/capability checks.

| Purpose | Recommended location/key | Contents / rules |
|---|---|---|
| Preferences | `localStorage`: `rm:prefs:<userId>` | `openOnlyProject` (default true), sidebar collapsed, last-opened project id; non-sensitive |
| Per-project UI state | `localStorage`: `rm:ui:<userId>:<projectId>` | remembered tab, last-used room id, visit defaults, Next steps dismissal, last-opened marker; no PII/prices |
| Visit wizard/session | `sessionStorage`: `rm:visit:<userId>:<projectId>` | The unfinished “Start a store visit” form; cleared when the visit starts. Open visits come from the server (ADR 0066) |
| Long-form quick-add drafts | `sessionStorage`: `rm:draft:<userId>:<projectId>:<kind>` | Minimal form fields to survive reload; clears on success/discard |
| Durable pending captures (U5B / ADR 0058) | IndexedDB database `renovation-manager-capture-queue` (versioned) | Per-user/project/device; max **20 items / 100 MB / 7 days**; downscaled upload blob + minimal draft fields/intent + context ids + idempotency key + retry metadata; no tokens/cookies/secrets/OCR text/raw originals; clear on success/discard/sign-out (confirm discard); never replay across users; no service worker/background sync |

Exact key names may be adjusted in implementation if equivalent namespacing,
privacy, clear-on-sign-out and tests are kept; update this guide and tests in
the same change. U7 OCR feature state comes from `/auth/me/`
`features.ocr_import`, never local storage.

## 6. Accepted defaults and policy decisions (owner decisions 1–8)

| Topic | Decision | Record |
|---|---|---|
| UX scope | Follow `docs/plans/renovation-manager-ux-implementation-plan.md` for all UX changes | Owner decision 1; ADR 0055 |
| Palette/type/icons/G/H defaults | Plan defaults accepted (plaster/blueprint/tape, Archivo, lucide, gallery checkpoint, landing/tabs/wizard/preference/manifest/print, room swatches); U1 gallery remains review checkpoint | ADR 0055; §2 tokens |
| External nav | Preserve ADR 0025 capability-driven external navigation | §1; ADR 0055 |
| Invitation accept | Keep accept → login-with-`next`; no session on accept | ADR 0055 |
| Project creation | Current `User.can_create_projects` control; hide UI when false; no new role | ADR 0055 |
| Locale/timezone | Browser `Intl` locale/timezone defaults + static locale→currency mapping + server fallback; no external IP geolocation/third-party lookup | Owner decision 6; ADR 0055 |
| Schedule sharing (A3) | Keep current editor `schedules.issue` / `shared_with_external` capability; do not restrict to owner-only; no capability/S04/S05 matrix change | Owner decision 5; ADR 0055; §7 |
| OCR | Built in R7, off by default, evaluated on 39 real photos (`docs/ux/OCR_EVAL.md`); read on this server only, one photo at a time in the existing `app` worker, S46–S49 | Owner decision 2; ADR 0056, 0068, 0069 |
| HEIC | Keep JPEG/PNG/WebP; HEIC rejected; iPhone JPEG conversion flow documented; HEIC requires separate ADR/S28 change/spike | Owner decision 3; ADR 0057 |
| Durable queued uploads (E7) | Required; phase U5B; bounded IndexedDB queue, foreground/online/manual retry, idempotent capture writes, no service worker/full offline, privacy rules | Owner decision 4; ADR 0058; §5 |
| Auth policy (C1/C2/C4/offline breach) | Policy approved; implement in pre-launch W1 (not UX code): optional MFA default with admin/invite requirement option, progressive throttle/lockout, min 12/max 30 + common-password + local offline breach dataset; no external lookup | Owner decision 8; ADR 0059 |
| Tag/release | No git tags at intermediate UX phases U0–U9; one post-UX tag/release step after U10 gates/owner review; exact version/tag/visibility/licence/owner decisions at release; legacy tags untouched | Owner decision 7; ADR 0060 |

### 6.1 OCR safety copy and behavior

- Only show camera/scan OCR controls when `features.ocr_import` is true and the
  user has upload/write capability; when off, controls are hidden and no OCR
  requests fire.
- The photo comes from `PhotoField` (camera app or files, reduced to 1,600 px).
  `PhotoReader` adds "Read text from photo" below it; `FillFromPhoto` is for forms
  that keep no photo (alternatives, stores).
- Suggestions are rows with the value, the line on the photo and "Hard to read"
  below 70%: `Use this` fills one field; `Use all` fills them all and lists them;
  nothing saves until the user saves the form.
  Failure copy: “We couldn't read this photo. Try again closer to the label, or
  type the details.” Manual entry is always available.
- A photo waiting on the device is never read. Photos added as "Different products" are read
  after their upload, because the user asked for that.
- **Several photos of different things** (ADR 0070, 0071) go through the Add sheet: choose the photos, "Different
  products" and the room. Suggestions stay in that room and wait on Photos. "Ready to save" has one button for
  everything that fits together. "Needs your choice" opens one product with its photos, the places as radio
  buttons (likeliest first, with the reason) and the read values to correct. Nothing is saved before
  that. Copy says "Perhaps" and "Looks like", never that the app is certain.

### 6.2 HEIC / iPhone conversion flow

Current uploads accept JPEG/PNG/WebP only; HEIC/HEIF is rejected. On iPhone,
use the in-app camera (produces a JPEG-compatible capture over HTTPS) or convert/
share the photo as JPEG through the system picker/file flow (iOS can convert on
selection for accepted types). Do not claim HEIC upload support; any future HEIC
work requires ADR/spike, decoder support, S28 amendment, tests and supply-chain
review (ADR 0057).

### 6.3 Durable queued uploads copy (E7)

- While queued: “Saved on this device. Uploading when connection returns.”
- Pending indicator/list accessible from Stores home, visit session and capture;
  per-item status (waiting, uploading, or the reason it needs attention),
  Retry and Discard (with confirmation); sign-out with pending items confirms
  discard and clears the queue.
- Do not promise full offline mode/background uploads.

## 7. Current schedule-sharing rule (A3)

Current capability behavior: editors hold `schedules.issue` and can set
`shared_with_external` on schedule revisions alongside the owner; external
members see shared schedule content according to existing visibility/
`prices.view` rules. Owner decision 5 keeps this behavior; this UX revision
must not restrict sharing to owner-only or change the capability matrix/S04/S05
tests. If the owner ever wants owner-only sharing, that is a separate security/
permissions ADR and test change, not a UX restyle.

## 8. Accessibility and quality rules

- Target WCAG 2.2 AA; axe clean on every route and every open sheet/drawer/menu
  at desktop (1440/1280) and 360 px; no horizontal overflow at 360 px.
- Root skip link targets `#main-content` and is the first `Tab` stop; exactly one
  `<main id="main-content" tabIndex={-1}>` in the shell and one `<h1>` per page.
- Visible 2 px `blueprint` focus ring with 2 px surface offset; 44 px minimum
  targets (compact 36 px desktop only); inputs ≥16 px to avoid iOS zoom.
- Labels and errors tied with `aria-describedby`; icon-only controls have an
  accessible name; status/empty/error use `role=status`/`role=alert` where
  appropriate; status never relies on colour alone.
- Radix focus trap/Escape/scroll lock/focus return for Sheet/Dialog/Menu;
  `ConfirmDialog` semantics/tests preserved; focus returns to trigger; autofocus
  desktop only.
- Keyboard journeys for J1 and J8; 200% zoom/360 px reflow; reduced-motion
  verified; no animation on page load; print stylesheet for schedule revisions;
  manifest adds no service worker/offline caching.
- Never lower coverage (frontend ≥70% lines) or weaken axe/keyboard/security
  gates; record performance/accessibility evidence in `docs/ux/METRICS.md` and
  `docs/TESTING.md` when measured.

## 9. Related artifacts

- `docs/plans/renovation-manager-ux-implementation-plan.md` — authoritative
  implementation scope, phases U0–U10 + U5B, assumptions and traceability.
- `docs/ux/BASELINE.md` — current route/selector inventory, U0 baseline and
  U2 selector/e2e/visual-baseline updates.
- `docs/decisions/0055`–`0060` — owner decisions and policies above; ADR
  `0061` records the U2 route-group RSC payload and root-redirect details.
- `docs/ux/gallery/` — U1 design gallery review screenshots and refresh steps.
- `frontend/src/app/fonts/Archivo-OFL.txt` — third-party Archivo font licence
  (not a repository `LICENSE`).
- `docs/SECURITY.md` and `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` §11.2 — the
  canonical S01–S49 register; S46–S49 were added in R7 (ADR 0068),
  together with the checker and its self-tests.
