# Renovation Manager — UX and Visual Revision Plan

> **Reference only (2026-12-26).** The remaining work and its order are in [`completion-plan.md`](completion-plan.md) (ADR 0064). Its design direction still applies; the room screens follow the completion plan.

Repo: `github.com/Gekko47/renovation-manager` (frontend: Next.js 16, React 19, Tailwind 4, TanStack Query)
Audience: autonomous coding agent, with the owner as reviewer
Written: 2026-12-17
Status: for owner approval
Reviewed code: the latest upload (`renovation-manager-main_1_.zip`, ADR 0040 "Rooms-first workflow")

---

## 0. Summary

The app's data model and permissions are sound; the interface around them is a set of correct but disconnected screens. Navigation is rebuilt inside every page, there is no global header or account menu, creation forms sit at the bottom of lists, capture starts from the product instead of the store, and the visual system is two hard-coded colours with no tokens or icons.

This plan does five things:

1. **One app shell.** A persistent header, side menu (hamburger drawer on small screens, sidebar on large), a breadcrumb that shows only the current trail, and a bottom tab bar on phones. Settings and account move into the side menu.
2. **Two entry paths onto the same records.** On a phone, once in a project, the flow starts at a store: **store -> renovation item -> room**. On a desktop, review starts at a room: **room -> renovation item -> store**. Both write the same data and link to each other.
3. **A guided start.** Landing, sign-in, project selection and first-run onboarding become one connected path.
4. **Quick-add pop-ups with a camera icon.** Every add action is an icon-and-label button that opens a short sheet or dialog. Where it helps, the camera icon captures a photo and reads it with OCR to prefill the fields (new capability, section 6).
5. **A uniform modern visual system.** Tokens, one typeface family, one icon set, one set of components, applied to all 29 routes (section 8).

Order of work: foundation (U1), shell (U2), onboarding (U3), quick-add (U4), store-first flow (U5), room-first flow (U6), OCR (U7), page-by-page restyle (U8), quality and rollout (U9–U10).

---

## 1. How to use this plan

1. Read `AGENTS.md`, `docs/IMPLEMENTATION_PLAN.md` (sections 1.2, 9, 10 and 11), ADR 0025 (external builder portal), ADR 0026 (capture and barcode), ADR 0040 (rooms-first workflow) and `docs/TESTING.md` before starting. Repo conventions win on process; this plan wins on scope.
2. One phase at a time. A phase is done when its acceptance list passes and the repo gate is green (`make ci` equivalents: lint, typecheck, layers, test-frontend with the 70% lines gate, schema-check, e2e, axe sweeps).
3. Every reversal of an existing decision gets a new ADR (the next free number is 0041). Known reversals: ADR 0040's "Project tools" disclosure and project-list-first landing (U2, U3), and the v1 non-goal "AI image extraction" in `docs/IMPLEMENTATION_PLAN.md` section 1.2 (U7).
4. Route URLs do not change. New screens reuse existing routes or open as sheets, so e2e journeys, the Phase 6 static-export route table in the consolidation plan, and external links keep working.
5. **VERIFY** marks an inference not confirmed in the code. Confirm it before acting; if it is false, record it in `docs/BLOCKERS.md` and adapt.
6. Keep everything the code already does well (section 2.2). Do not trade accessibility for looks.

---

## 2. Review of the current UI

### 2.1 Findings

**Navigation and structure**

- There is no global header. Sign out exists only on `/account`, which is reachable only through the "Project tools" disclosure inside a project.
- Every project page repeats `<AuthGuard><main><ProjectShell>…`. Nine different `<main>` width classes are in use (`max-w-7xl` on 19 pages, plus eight other variants). The navigation remounts on every route, and there are no nested layouts.
- On small screens the menu is a `<details>` "Project menu" accordion pushed to the top of every page; on large screens the same links sit in a sidebar. The Archive/Restore button is duplicated in both.
- The project header prints a metadata string on every page ("Status: active · Your role: owner · Currency: GBP · Prices: ex. tax"). Project cards print the same. The app uses 50 middle-dot separators in total.
- The overview page is a dashboard plus a "Project sections" list that repeats the navigation.
- The only breadcrumb is an underlined "All projects" link. Inside a project there is no trail (room -> item -> alternative -> store).
- Navigation arrows are characters (`›`, `⌄`); there is not a single SVG icon in the app, although `components.json` declares `lucide`.

**Onboarding and sign-in**

- `/` is a placeholder page with a link. There is no guided first run.
- After sign-in the user sees a project list with a seven-field "Create a project" form under it (currency, price basis, default tax rate and timezone are asked before the project exists). The empty state says "Create your first project below" and, after creation, the user lands on an empty Rooms page with no next step.
- Sign-in works but is plain: no show-password control, "Forgot your password?" is a plain `<a>` (full page load), and the two-factor step has no one-time-code affordances beyond the form.

**Creation and data entry**

- Creation forms are inline cards at the bottom of pages ("Create a supplier", "Add a renovation item", "Create a project"). Only five native `<dialog>` elements exist, all used for confirmation or edit.
- 51 raw `<select>` elements, including `<select multiple size=4>` for visit items and alternatives, which is awkward on touch screens.
- The store-visit form has nine fields in the order: supplier, branch, date, notes, room, type, items, alternatives. The ADR 0040 filtering is good; the form shape is not.

**Capture**

- Capture is product-first: label, photo (a plain file input with `capture="environment"`), notes, barcode, room, "requirement", supplier and price. The supplier is last and optional, the reverse of how a person standing in a store thinks.
- Terminology drifts: "requirement" (capture, API), "renovation item" (menu), "alternative" and "option" (screens and code), "supplier" and "store" (menu and visits).

**Visual system**

- Colour classes in use: `neutral` 282, `red` 119, `amber` 32, `emerald` 21, `stone` 2. There are no semantic tokens; `globals.css` defines only background and foreground.
- The background is a warm off-white (`#f7f6f2`) with an emerald primary and `ui-serif` system headings on `h1`/`h2` only. The serif depends on the operating system, so the app looks different on every device. This is the common default look, not a choice made for this product.
- Shapes are inconsistent (`rounded-md` 67 times, `rounded` 19, `rounded-lg` 5, `rounded-sm` 4). Primitives are four files (button, card, input, label).

### 2.2 Strengths to keep

- Skip link, visible focus rings, 44 px minimum touch targets, `motion-reduce` handling, `role="status"`/`role="alert"` messaging (66 uses) and axe sweeps at desktop and 360 px in e2e.
- Capability-based navigation and the builder/viewer portal variant (ADR 0025).
- The ADR 0040 intent: rooms first on desktop, store visits filtered by room and renovation type.
- Per-field validation, optimistic server errors, and the existing barcode scanner (`BarcodeDetector` with library fallback and manual entry).
- Suggest-only import behaviour (URL import's per-field "Use this"; S26). OCR will copy this pattern.

---

## 3. What the app is for

A household plans a whole-home renovation: decide what each room needs, look at products and prices in stores, compare alternatives, approve, budget, order, schedule, and share approved selections with a builder.

**Two moments define the experience:**

| Moment | Where | Who | What matters |
|--------|-------|-----|--------------|
| In a store | Phone, one hand, interrupted, patchy signal | Homeowner | Speed. Know where I am, what I'm shopping for, and save a product in two or three taps |
| At a desk | Laptop or desktop, large screen | Homeowners, builder | Overview. See each room's progress, compare alternatives, decide, check budget |

**The record chain (unchanged):** Room ← Renovation item (type = category; the room link is optional) ← Alternative (product option) ← Offer (store, branch, price). A Store visit links a store, the items being shopped for and the alternatives captured.

### 3.1 Terms used in the interface

One name per thing, everywhere (menus, buttons, titles, toasts, errors). The code keeps its own names.

| Interface term | Code | Notes |
|----------------|------|-------|
| Renovation item | Requirement | Never "requirement" in UI copy |
| Renovation type | Category | Seeded defaults; manage under project settings |
| Alternative | ProductOption | "Option" and "product" are not used for this |
| Store | Supplier | The type (retailer, showroom, trade supplier, manufacturer, other) shows as a small badge |
| Branch | SupplierBranch | |
| Store visit | SupplierVisit | |
| Price | Offer | "Price at {store}" |
| Room | Room | |

---

## 4. Information architecture and navigation

### 4.1 Layout model

| Width | Navigation | Header |
|-------|-----------|--------|
| Under 768 px | Bottom tab bar (four tabs and a centre add button) plus a hamburger drawer for everything else | Hamburger, page title or `← parent`, account avatar |
| 768–1023 px | Hamburger drawer, no bottom bar | Hamburger, breadcrumb trail, add menu, avatar |
| 1024 px and up | Persistent left sidebar (collapsible to an icon rail) | Breadcrumb trail, add menu, avatar |

Breakpoints are Tailwind's `md` (768) and `lg` (1024). The smallest supported width stays 360 px.

```
Desktop (>=1024)
+--------------------------------------------------------------------------------+
| Projects > Hillside House > Rooms > Kitchen                  [+ Add v]   (RM)  |
+---------------+----------------------------------------------------------------+
| Hillside  v   | Kitchen                                   [+ Item]  [camera]  |
|               | 6 items · 2 need a decision                                    |
| Plan          | ------------------------------------------------------------   |
|  Rooms        |  Wall tiles          Awaiting decision   3 alternatives        |
|  Items        |  Worktop             Approved            Sage                  |
|  Stores       |  Taps                Researching         1 alternative         |
|  Visits       |  ...                                                          |
| Money         |                                                                |
|  Budget       |                                                                |
|  Orders       |                                                                |
|  Schedules    |                                                                |
| Project       |                                                                |
|  Overview     |                                                                |
|  Files        |                                                                |
|  Members      |                                                                |
|  Settings     |                                                                |
|  Audit log    |                                                                |
| Account       |                                                                |
|  Settings     |                                                                |
|  Sign out     |                                                                |
+---------------+----------------------------------------------------------------+

Phone (<768)
+--------------------------------+
| [=]  Kitchen             (RM)  |   top bar
|--------------------------------|
|  Wall tiles                    |
|  Awaiting decision             |
|  3 alternatives                |
|  ----------------------------  |
|  Worktop                       |
|  ...                           |
|                                |
|--------------------------------|
| Stores  Items  (+)  Rooms  Home|   bottom tabs; (+) opens the add menu
+--------------------------------+
```

### 4.2 Side menu (drawer and sidebar share one source)

One configuration file, `frontend/src/features/navigation/nav.config.ts`, defines every destination, its icon, its required capability and which surfaces show it. The drawer, sidebar, bottom bar, breadcrumbs and add menu all read it, so no page lists navigation options of its own.

| Group | Item | Route | Capability (current names) |
|-------|------|-------|------------------------------|
| Header | Project switcher (current project, other projects, New project) | `/projects` | any member |
| Plan | Rooms | `/projects/[id]/rooms` | any member |
| Plan | Renovation items (External members see "Approved selections") | `/projects/[id]/requirements` | any member |
| Plan | Stores | `/projects/[id]/suppliers` | `internal.view` |
| Plan | Store visits | `/projects/[id]/visits` | `internal.view` |
| Money | Budget | `/projects/[id]/budget` | `budget.view` |
| Money | Orders | `/projects/[id]/orders` | `orders.view` |
| Money | Schedules | `/projects/[id]/schedules` | `schedules.view` |
| Project | Overview | `/projects/[id]` | any member |
| Project | Files | `/projects/[id]/files` | any member |
| Project | Members | `/projects/[id]/members` | `members.manage` |
| Project | Settings | `/projects/[id]/settings` | `project.manage` |
| Project | Audit log | `/projects/[id]/audit` | `audit.view` |
| Account | Account settings | `/account` | signed in |
| Account | Sign out | (action) | signed in |

Rules:

- Settings and account live only here (and in the avatar menu). No page repeats them as links.
- Groups are collapsible; the open state is remembered per device (`localStorage`, non-sensitive).
- The current item shows an indicator bar and `aria-current="page"`.
- Builder and viewer members get the ADR 0025 variant: Rooms, Approved selections, Files only, with the same shell.
- The Archive and Restore actions leave the sidebar and move to Project settings, in a "Danger zone" with the existing confirm dialog.
- `Capture a product` is no longer a menu item; it is the add button (section 5).

### 4.3 Breadcrumbs show the path, nothing else

- A breadcrumb is a read-only trail of where you are, in the form `Projects › Hillside House › Rooms › Kitchen › Wall tiles`. It never lists sibling pages or acts as a menu.
- Built from route metadata plus names already in the TanStack Query cache (`useBreadcrumbs()`), so it never triggers extra requests.
- Desktop: up to four crumbs, middle crumbs collapse to `…` when long. Mobile: a single `← Parent` link above or in the top bar, with the page title as the heading.
- Markup: `<nav aria-label="Breadcrumb"><ol>`; the last crumb is plain text with `aria-current="page"`.
- Trails by route:

| Route | Trail |
|-------|-------|
| `/projects` | (none) |
| `/projects/[id]` | Projects › {project} |
| `/rooms` | {project} › Rooms |
| `/rooms/[roomId]` | {project} › Rooms › {room} |
| `/requirements` | {project} › Renovation items |
| `/requirements/[reqId]` | {project} › Rooms › {room} › {item} (if the item has no room: {project} › Renovation items › {item}) |
| `/requirements/[reqId]/compare` | … › {item} › Compare |
| `/options/[optId]` | … › {item} › {alternative} |
| `/suppliers/[sid]` | {project} › Stores › {store} |
| `/visits/[vid]` | {project} › Store visits › {store}, {date} |
| `/orders/[oid]`, `/schedules/[revId]` | {project} › Orders (Schedules) › {name} |
| `/account` | Account |

### 4.4 Header and add menu

- Left: hamburger (under 1024 px) or the mark (1024 px and up).
- Centre: breadcrumb (768 px and up) or title (phones).
- Right: **Add menu** (`+ Add`, desktop) and **avatar menu** (account settings, sign out, current role badge for external members).
- The add menu lists, by capability: Store visit, Product photo, Renovation item, Room, Store. On phones the same list opens from the centre `+` of the bottom bar as a sheet.

---

## 5. Flow paths

### 5.1 Phone: store first (store -> renovation item -> room)

Opening a project on a phone lands on **Stores** (the visits route), not Rooms. The choice is by viewport on first load and remembered per device (`localStorage`), so a user can pick another tab as their default.

```
Stores home                Step 1: Store            Step 2: Items             Step 3: Room
+--------------------+     +------------------+     +------------------+     +------------------+
| [=] Stores   (RM)  |     | <  Where are you?|     | <  Shopping for? |     | <  Where for?    |
|                    |     | [search stores  ]|     | [search items   ]|     |                  |
| [ At a store  > ]  |     |  Screwfix        |     | Kitchen   v      |     | Wall tiles       |
|                    |     |  B&Q Dundrum     |     | [x] Wall tiles   |     |  (Kitchen)       |
| Resume             |     |  Tile Depot      |     | [ ] Worktop      |     | New: Under-sink  |
|  Tile Depot 14 Dec |     |  [+ Add a store] |     | [+ Add an item]  |     |  (Kitchen)(Bath) |
|                    |     |  [camera] Scan   |     |  name [        ] |     |  (Utility)(+)    |
| Recent stores      |     |                  |     |  type (Tiles)... |     |                  |
|  Tile Depot        |     | Branch: (Dundrum)|     | 2 selected       |     | [ Start visit ]  |
|  Screwfix          |     |  [ Next ]        |     | [ Next ]         |     | Skip for now     |
|--------------------|     +------------------+     +------------------+     +------------------+
| Stores Items + Rooms Home|

Visit session                         Capture (camera)               Review
+----------------------------+        +---------------------+        +----------------------+
| < Tile Depot, today        |        | [x]                 |        | Reading the label... |
| Shopping: (Wall tiles)(+)  |        |   +-------------+   |        | Name     Metro 600   |
|----------------------------|        |   |  viewfinder |   |        |          [Use this]  |
| Captured today             |        |   +-------------+   |        | Price    EUR 24.90   |
|  Metro 600 gloss   24.90   |        |  for: Wall tiles    |        |          [Use this]  |
|  Matt hex          31.50   |        |  at:  Tile Depot    |        | Model    MT-600      |
| Follow-ups  (+)            |        |      ( o )          |        | [ Save ]  [ Save+1 ] |
|                  ( camera )|        +---------------------+        +----------------------+
| [ Finish visit ]           |
+----------------------------+
```

**Steps in detail**

| Step | What the user does | Defaults and shortcuts | Writes (existing API) |
|------|--------------------|------------------------|------------------------|
| Entry | Taps **At a store** (primary, tape-yellow button), or resumes an open visit | Recent stores listed with last-visit date; stores with an open visit show "Resume" | none |
| 1 Store | Picks a store from a searchable list, or adds one: name plus type chips (Retailer, Showroom, Trade supplier, Manufacturer, Other). Camera icon scans a business card, shop sign or receipt header to prefill (section 6) | Last-used branch preselected; visit date is today and changeable under "Details" | `POST suppliers` only for a new store |
| 2 Items | Checks the renovation items being shopped for, filtered by room and type chips, searchable; or adds an item inline: name plus type chips | Items from the last visit pre-checked as a suggestion, not forced; the room filter defaults to "All rooms" | `POST requirements` (no room yet) for new items |
| 3 Room | Confirms where each item goes. Existing items show their current room; new items ask for a room via chips (Add room inline). **Skip for now** is allowed because the room link is optional | Room chips ordered by use; one tap per new item | `PATCH requirement.room` for new or changed items |
| Start | Taps **Start visit** | Lands in the visit session | `POST visits` (store, branch, date, items) |
| Session | Camera button captures a product; the store and current item are already bound; room comes from the item | After saving, the camera stays ready ("Save + next") | existing capture endpoints, then attach the alternative to the visit |
| Finish | **Finish visit** adds optional notes and follow-up actions | Follow-ups default to due in 7 days | `PATCH visit`, `POST visit actions` |

Rules for this flow:

- The wizard keeps its state in `sessionStorage`, so a phone call or tab discard does not lose input; a "Resume" banner restores it.
- **Capture first, sort later:** the centre `+` -> Product photo opens the camera from anywhere. With an open visit it binds that store; without one it saves a draft, as Phase 13 does today.
- Target for the headline task, "log a product at a store I've visited before": from opening the app to saved is **6 taps or fewer** and under 30 seconds (U5 acceptance). Measure the current flow in U0 for comparison.
- Native `<select multiple>` is removed; items are a checklist, rooms are chips.

### 5.2 Desktop: room first (room -> renovation item -> store)

```
Rooms                        Room                           Item
+----------------------+     +------------------------+     +-----------------------------+
| Hillside House       |     | Kitchen   [+ Item][cam]|     | Wall tiles   Awaiting dec. >|
| [tile][tile][tile]   |     | Items | Photos | Notes |     | Alternatives (3)  [Compare] |
|  Kitchen  4/6 ####-  |     | Wall tiles  Awaiting   |     |  Metro 600  24.90  Shortl.  |
|  Bathroom 1/5 #----  |     | Worktop     Approved   |     |  Matt hex   31.50           |
|  Hall     0/2 -----  |     | Taps        Research.  |     | Where to buy                |
| 3 need a decision    |     | Panel: photos, notes   |     |  Tile Depot  Dundrum  24.90 |
+----------------------+     +------------------------+     |  B&Q        Dundrum  26.00 |
                                                            |  Seen at: 2 store visits   |
                                                            +-----------------------------+
```

| Level | Content | Actions | Links onward |
|-------|---------|---------|--------------|
| Rooms | A tile per room: swatch colour, name, items decided / total, count needing a decision, budget used | `+ Room` (pop-up), reorder, filter | Room |
| Room | Items as schedule rows (name, type, status chip, chosen alternative, budget). Tabs: Items, Photos and files, Notes | `+ Item`, camera (attach a reference photo), status filter | Item |
| Item | Header with status control and quantity; **Alternatives** list; **Where to buy** (store, branch, price, availability, lead time, last seen); history | `+ Alternative` (photo or manual), Compare, Shortlist, Approve | Alternative, Compare, Store |
| Store | Contact (tap-to-call, map link), branches, visit timeline, **items seen here grouped by room**, prices | **Start a visit here**, `+ Branch`, Edit | Item, Visit |

Planning ahead is supported: from an item, **Shop for this** starts a visit with that item and a chosen store pre-selected (steps 1–2 skipped).

### 5.3 Both paths meet in the same records

- Every alternative and visit shows where it came from: a chip such as `Added at Tile Depot, 14 Dec` links to the visit; the visit links back to the item and room.
- An item created in a store with no room appears on Items with a "No room yet" chip and a one-tap "Assign room" action; on the desktop Rooms page, the count of unassigned items is shown as a tile.
- Same data, same permissions. Only the entry point and the default landing differ.

### 5.4 Sign-in to project selection

```
/ --signed out--> /login --> /mfa (if enabled) --> /projects
  --signed in---> /projects

/projects
  0 projects : first-run wizard (5.5)
  1 project  : "Continue" opens it straight away (turn off under Account)
  2+ projects: list with a Continue card for the last-opened project

Inside a project
  phone (<768)   -> Stores
  large screens  -> Rooms
```

- `/` redirects: signed in to `/projects`, signed out to `/login`. It is not a marketing page (self-hosted, invite-only).
- Login, two-factor, reset-password and invitation pages share one **AuthLayout**: wordmark, one card, one line of help text. The current tagline built from middle dots goes. Add a show/hide password control, a `Link` for "Forgot your password?", `autocomplete="one-time-code"` and `inputmode="numeric"` on the code field, and a "Use a recovery code" switch.
- The `next` parameter keeps working and must only accept same-origin paths (existing `validateNext`).
- **Projects screen:** a Continue card (last project, last opened, progress), project rows with progress and role badge for shared projects, archived projects behind a filter, search once there are more than six, and a `+ New project` button that opens the quick-add sheet.
- The last-opened project id is remembered per device; the server remains the source of truth for access (a stale id falls back to the list).

### 5.5 First run

Triggered when a user has no project. A three-step full-screen sheet, all steps skippable except the project name:

1. **Name your project.** Name and optional address. Currency, price basis, tax rate and timezone move to a collapsed "Money and region" section with defaults, also editable later in Project settings.
2. **Pick your rooms.** Tap chips from the room types (Kitchen, Bathroom, Bedroom, Living room, Hallway, Utility, Office, Garage, Loft, Other); each creates a room.
3. **Choose the work.** Optional chips from the seeded renovation types (for example Flooring, Tiles, Lighting) that pre-create nothing but remember the choice to rank the type chips elsewhere.

It ends on Rooms with a **Next steps** card: Add your first renovation item · Add a store you have visited · Invite someone. The card hides after the first item and store exist, or can be dismissed.

Invited users (`/invite/[token]`) land in the same AuthLayout with role-specific copy, accept, set a password if needed, then open the project directly. External builders and viewers land on Approved selections.

---

## 6. Quick-add pop-ups

Every add action is a button with an icon and a visible label (`+ Room`, `+ Item`, `+ Store`). Pop-ups hold only what is needed to create the record; everything else sits under **More details** and can be filled in later. Inline "Create a …" cards at the bottom of pages are removed.

### 6.1 Pattern

- **Container:** a bottom sheet under 768 px (full width, up to 90% of the dynamic viewport height, drag handle, sticky footer, safe-area padding) and a centred dialog from 768 px (32 rem). The Alternative form uses a right-side panel on desktop (36 rem) because it is longer. Built on one shared `Sheet`/`Dialog` wrapper over Radix Dialog (focus trap, Escape, scroll lock, focus returns to the trigger).
- **Anatomy:** title as verb plus noun ("Add a room"); optional camera button in the header ("Scan to fill", only where OCR applies and is enabled); one to three required fields; **More details** disclosure; sticky footer with the primary action named like the trigger ("Add room") and, for lists, a secondary "Add and create another".
- **After saving:** the sheet closes, the list updates (TanStack Query invalidation), and a toast in the same words says what happened ("Room added") with a **View** action. The button, title and toast use one verb.
- **Fields:** chips for short enumerations (room type, renovation type, store type, priority), a searchable combobox for long lists (stores, items, rooms), native `<select>` only for short fixed lists (unit, status). On phones, comboboxes open as a bottom sheet. Inputs are 16 px or larger so iOS does not zoom.
- **Validation:** existing zod schemas and react-hook-form; per-field errors tied with `aria-describedby`; server errors mapped to fields where the API returns them, otherwise a `role="alert"` summary.
- **Focus:** autofocus the first field on desktop only (it would open the keyboard on phones and hide the form).
- **Edit mode:** the same sheet opens from a row menu (`⋯` or a pencil icon). The inline expanding "Edit room" sections go away.
- **Failure:** nothing is lost when the request fails; the sheet stays open with the entered values and a clear message.

### 6.2 Per entity

| Entity | Opened from | Required | Under More details | Camera icon does | OCR fills |
|--------|-------------|----------|--------------------|------------------|-----------|
| Project | Projects screen, drawer switcher | Name | Address, description, currency, price basis, tax rate, timezone | not shown | none |
| Room | Rooms header, add menu, first-run | Type chip (suggests the name, editable) | Level, description, notes | Attach a room photo | none |
| Renovation item | Items header, room detail, visit step 2, add menu | Name, type chip | Room, quantity and unit, priority, needed by, estimated cost, notes | Attach a reference photo | none (v1 of OCR) |
| Store | Stores header, visit step 1, add menu | Name, type chip | Branch and address, phone, website, notes | **Scan** a business card, shop sign, receipt header or quote letterhead | Name, phone, website, email, address |
| Store visit | Stores home, store detail, item "Shop for this" | Store | Branch, date, notes, items | not shown | none |
| Alternative | Item detail, visit session, global capture | Photo or name | Manufacturer, model, SKU, barcode, colour, finish, size, price, notes | **Scan** a product label, shelf price tag, box or spec plate; barcode scan stays | Name, manufacturer, model, SKU, barcode, size, price |
| Price (offer) | Alternative detail | Store, amount | Branch, availability, lead time | Scan a shelf price tag | Amount, currency, SKU |
| Follow-up | Visit session, visit detail | Description | Due date | not shown | none |
| Member invite | Members header | Email, role | Message | not shown | none |

Where there is no sensible OCR, the camera icon just attaches a photo. It is shown only when the user has upload permission.

---

## 7. Camera capture and OCR import

OCR is a **new capability**. `docs/IMPLEMENTATION_PLAN.md` section 1.2 lists "AI image extraction" as a v1 non-goal and `docs/IDEAS.md` records photo specification OCR as a later idea. This section proposes the design; the owner approves it in the U7 ADR before any work starts. It follows the same safety model as URL import: suggestions only, nothing saved without a tap (S26).

### 7.1 What the user sees

1. Taps the camera icon in a pop-up or the capture button in a visit.
2. An in-app camera opens (camera permission is requested on tap only). A guide frame says what is being read ("Fit the label inside the frame"). Fallback: the system camera or photo picker (`<input type="file" capture>`) if `getUserMedia` is unavailable.
3. The photo is saved as an asset straight away; the sheet stays usable. A line says "Reading the label…".
4. Suggestions appear as chips under each field with the source text, for example `Price: EUR 24.90 · Use this`. **Use this** fills one field; **Use all** fills every suggested field and shows what changed. Nothing is saved until the person saves the pop-up.
5. If nothing useful is read: "We couldn't read this photo. Try again closer to the label, or type the details." Manual entry is always available.

```
Add an alternative
+--------------------------------------+
| [photo thumbnail]       [camera]     |
| Reading the label...                 |
|                                      |
| Name           [Metro 600 gloss    ] |
|   suggested: Metro 600 gloss [Use]   |
| Price          [                   ] |
|   suggested: EUR 24.90 [Use]         |
| Model / SKU    [                   ] |
|   suggested: MT-600 [Use]            |
| Barcode        [ scan ]              |
|                       [Use all]      |
| [ Add alternative ]                  |
+--------------------------------------+
```

### 7.2 Architecture (recommended)

| Option | How | For | Against |
|--------|-----|-----|---------|
| A. In the browser | WebAssembly OCR in a worker | No server load; image stays on the phone | Large download, slow on older phones, needs CSP changes (`worker-src`, `wasm-unsafe-eval`), weaker on curved or glossy labels |
| **B. In the app (default)** | Tesseract run in the same sandbox child process pattern as image decode, on a background queue | Works offline from the internet; no extra service; reuses the upload pipeline | CPU-bound on a NAS; adds about 40 MB to the image; accuracy is moderate on price tags |
| C. A service on your LAN | `OCR_BACKEND=http` posts the re-encoded image to an OCR or vision service you run | Best accuracy; offloads CPU | Another thing to run; endpoint must be admin-set and isolated |

Build B first behind a backend interface (`none`, `tesseract`, `http`), so C can be added without touching the UI. Option A is not planned.

### 7.3 Backend design

- **Feature flag and settings** (default off, like URL import): `FEATURE_OCR_IMPORT=false`, `OCR_BACKEND=none|tesseract|http`, `OCR_LANGUAGES=eng`, `OCR_TIMEOUT_SECONDS=20`, `OCR_MAX_PIXELS`, `OCR_ENDPOINT` (admin-set, `http` backend only).
- **Flow:** the photo uploads through the existing asset pipeline (decode, re-encode, strip metadata). `POST /api/v1/projects/{pid}/ocr-jobs/` with `{asset_id, target}` (target is `supplier_card`, `product_label` or `price_tag`) returns `202` with a job id; `GET …/ocr-jobs/{id}/` returns status and suggestions. The client polls with backoff for up to 30 seconds.
- **Worker:** an `ocr` queue task runs OCR on the **re-encoded** copy only, inside the sandbox child with memory, CPU and wall-clock limits, concurrency 1. Result stored as `OcrResult` (project-owned: asset, target, status, backend, text capped at 20,000 characters, word boxes and confidence, suggestions JSON, timings).
- **Suggestion mapping** is deterministic, no language model: price (currency symbols and decimal formats, "was/now" handling), SKU and model (`SKU`, `Model`, `Art. No`, `Item No` patterns), EAN-13 and UPC with checksum validation, dimensions (`600 x 300 mm`, `W600 H300`), phone, email, URL, postcode, and store name as the most prominent line near the top. Each suggestion carries a confidence (OCR word confidence combined with rule strength) and its source text and box.
- **Isolation:** with the consolidated container design, OCR runs in an optional `ocr` worker (same image, `private` network only, no egress, media volume mounted read-only), the same pattern as the `importer`.
- **Authorisation:** needs upload permission plus write permission on the target entity. External members (builder, viewer) never see OCR text or suggestions.
- **Retention:** OCR results are deleted with their asset (same purge) and are not part of exports or schedule revisions.

### 7.4 Security register additions (continue after the consolidation plan's S27–S32)

| ID | Control |
|----|---------|
| S33 | OCR runs only on the re-encoded image, in the sandbox child with memory, CPU and time limits |
| S34 | OCR output is untrusted text: length-capped, rendered as text, never executed, never auto-saved |
| S35 | The OCR service endpoint is admin-configured only, never user-supplied, and reachable only from the OCR worker |
| S36 | OCR results are deleted with their asset and hidden from external members |

### 7.5 Requirements and caveats

- **HTTPS is needed for the in-app camera.** `getUserMedia` and the barcode scanner work only in a secure context. A LAN address over plain HTTP falls back to the file-input camera. Serve the app through Traefik with a real certificate (the consolidation plan's recommended local route).
- **Client-side downscale** to about 1,600 px on the long edge before upload keeps uploads quick; the server re-encodes anyway.
- **Targets:** suggestions within 5 seconds at the 50th percentile for a 1,600 px photo on the target NAS; at least 80% of price tags and 70% of product labels yield a usable price or name on a 30-photo test set the owner supplies (U7 acceptance).
- **Memory:** Tesseract adds a few hundred megabytes at peak; reconcile with the consolidation plan's memory limits when the `ocr` worker is sized.

---

## 8. Visual design system

### 8.1 Brief and direction

**Subject:** planning a home renovation. **Audience:** householders on a phone in a shop, and the same people at a desk comparing options; builders as read-only guests. **Primary job:** capture and compare quickly, then decide. **Tone:** calm, precise, site-office practical.

**Concept: the site folder.** Plaster-white pages, blueprint-blue ink, and one tape-measure yellow reserved for the action that adds or captures. Rooms carry paint-chart swatches so they are recognisable at a glance. Lists read like a builder's schedule: rows with hairline dividers instead of a grid of identical cards.

**Review against the defaults.** The first idea was cream paper with a clay accent and a serif display; the current app already sits near that. It was dropped as the generic result for "home" briefs. A near-black-and-acid-green look was dropped as the generic "tool" look. Navy plus yellow reads as construction branding; it is kept because it comes from the trade (blueprint, pencil, tape), and it is limited to two roles so it does not become a theme: navy for structure and links, yellow only for add and capture. The spec-row lists, swatches and one family with a width axis carry the distinctiveness. Spend the boldness in one place: the yellow capture button and the room swatches. Everything else stays quiet. Dropped on purpose: all-caps eyebrow labels, spaced middle-dot metadata strings, monospace data labels, arrow-suffixed links, gradient washes, entrance animations on every section.

### 8.2 Colour tokens

Defined once in `globals.css` under `@theme` (Tailwind 4) and used only through semantic names.

| Token | Hex | Role | Contrast (WCAG) |
|-------|-----|------|-----------------|
| `plaster` | `#F2F4F3` | Page background | Ink on it 14.75:1 |
| `surface` | `#FFFFFF` | Sheets, rows, fields | Ink on it 16.29:1 |
| `ink` | `#17212B` | Body text, icons | |
| `slate` | `#52606D` | Secondary text | 5.84:1 on plaster, 6.46:1 on surface |
| `line` | `#D5DCE0` | Decorative dividers only | not used for component edges |
| `edge` | `#76848F` | Field and control borders | 3.84:1 on surface, 3.48:1 on plaster (meets the 3:1 UI minimum) |
| `blueprint` | `#1F4E79` | Primary actions, links, selected state, focus ring | 8.66:1 on surface, 7.84:1 on plaster |
| `blueprint-hover` | `#173E63` | Pressed and hover | 11.02:1 on surface |
| `blueprint-tint` | `#E3EDF6` | Selected row, info chip | blueprint on it 7.31:1 |
| `tape` | `#F5B82E` | Add and capture button fill only | ink on it 9.14:1 |
| `tape-hover` | `#E9A912` | Hover and pressed | ink on it 7.87:1 |
| `sage` / `sage-tint` | `#256B49` / `#E3F1EA` | Approved, delivered, success | 6.41:1 on surface, 5.50:1 on tint |
| `rust` / `rust-tint` | `#9C4616` / `#F8E9DE` | Needs attention, awaiting decision | 6.36:1 on surface, 5.36:1 on tint |
| `danger` / `danger-tint` | `#B3261E` / `#FBE7E5` | Errors, destructive actions | 6.54:1 on surface, 5.50:1 on tint |

Yellow is never used as text or as a border on light backgrounds (1.61:1 against plaster); it is only a fill with ink text. Focus ring: 2 px `blueprint` with a 2 px `surface` offset on every interactive element.

**Room swatches** (paint-chart chips, a left edge or tile fill; ink text on all of them stays above 11:1):

| Swatch | Hex | Default for room type |
|--------|-----|-----------------------|
| Sage | `#CFE0D3` | Kitchen |
| Mist | `#D4E1EA` | Bathroom |
| Lilac | `#DAD6E3` | Bedroom |
| Oat | `#E7DFCC` | Living room |
| Rose plaster | `#EBD6D3` | Dining room |
| Slate chip | `#C9D3DA` | Hallway, garage |
| Moss | `#C6D8C2` | Office, loft |
| Chalk | `#E9EDEA` | Utility, other, any unmapped type |

The swatch is derived from the room type in the client, so no backend change is needed. A user-chosen colour is out of scope.

**Status tones** (one chip component, text plus icon, never colour alone):

| Requirement status | Tone | Chip |
|--------------------|------|------|
| To research, researching | slate (outline) | quiet |
| Options available, shortlisted | blueprint tint | comparing |
| Awaiting decision | rust tint | needs you |
| Approved, ready to purchase | sage tint | decided |
| Ordered, partially delivered | blueprint solid | in delivery |
| Delivered, installed | sage solid | done |
| On hold | slate (outline, pause icon) | paused |
| Cancelled | slate, struck through | cancelled |

Alternative statuses map the same way (candidate = slate, shortlisted = blueprint tint, approved = sage tint, rejected = slate struck through).

### 8.3 Typography

- **One family: Archivo (variable, weight and width axes)**, self-hosted. It has signage and industrial roots that suit the trade, and the width axis lets headings run slightly wider than body text without adding a second typeface. Delivered with `next/font/local` (or `@fontsource-variable/archivo`, VERIFY it exposes the width axis), bundled by the build so the CSP stays `font-src 'self'`. Include the SIL Open Font License file in the repo.
- Scale (mobile / desktop):

| Role | Size and line | Weight and width |
|------|---------------|------------------|
| Page title | 26/30 / 32/36 | 650, width 112 |
| Section title | 20/26 | 620, width 106 |
| Item and row title | 16/22 | 600, width 100 |
| Body and inputs | 16/24 | 400, width 100 |
| Secondary | 14/20 | 400 |
| Caption | 12/16 | 450, used only for non-essential detail |

- Numerals: `font-variant-numeric: tabular-nums lining-nums` for prices, quantities, dates and budget tables.
- Sentence case everywhere. No all-caps labels, no eyebrow text above headings, no accenting a single word in a heading.
- Line length at most 68 characters for running text.

### 8.4 Shape, space, depth, motion

- **Spacing:** 4 px base (4, 8, 12, 16, 24, 32, 48). Page padding 16 px on phones, 24 px from 768 px.
- **Radius scale:** 6 px chips and status labels, 10 px fields and buttons, 12 px cards and tiles, 20 px top corners of sheets, full pill only for the yellow add button. One value per role, not one for everything.
- **Elevation:** rows and fields are flat with hairlines; only overlays (sheets, menus, toasts) use shadow. One shadow value for menus, one for sheets.
- **Page widths:** one `PageContainer` with `narrow` (40 rem: forms, auth, settings), `standard` (64 rem: lists, detail) and `wide` (80 rem: compare, budget). It replaces nine `<main>` variants; the single `<main id="main-content">` lives in the shell and the skip link points to it.
- **Motion:** only in response to an action: sheet and drawer slide (200 ms ease-out), toast fade, a quick tick when a captured product lands in the visit list. Nothing animates on page load. `prefers-reduced-motion` removes all of it.
- **Phones:** `viewport-fit=cover` with `env(safe-area-inset-*)` on the bottom bar and sheets; bottom bar 64 px plus inset.
- **Dark mode:** not in scope. Tokens are semantic so a dark set can be added later; set `color-scheme: light` now.

### 8.5 Icons

`lucide-react` (already named in `components.json`, tree-shakeable). 24 px in navigation and 20 px inline, 1.75 px stroke, always paired with a text label except for universally known controls (menu, close, camera, plus, back) which carry an `aria-label`. Suggested set:

| Use | Icon |
|-----|------|
| Rooms | `layout-grid` |
| Renovation items | `clipboard-list` |
| Stores | `store` |
| Store visits | `map-pin-check` (or `calendar-check`) |
| Budget | `wallet` |
| Orders | `package` |
| Schedules | `calendar-range` |
| Overview | `layout-dashboard` |
| Files | `folder` |
| Members | `users` |
| Settings | `settings` |
| Audit log | `history` |
| Account, Sign out | `circle-user`, `log-out` |
| Add, Camera, Scan card, Barcode | `plus`, `camera`, `scan-text`, `scan-barcode` |
| Menu, Close, Back, More | `menu`, `x`, `arrow-left`, `ellipsis` |
| Search, Filter | `search`, `sliders-horizontal` |

### 8.6 Component library

One set in `frontend/src/components/ui/`, replacing today's four primitives. Radix packages are used only where behaviour (focus, keyboard, ARIA) is hard to get right.

| Component | Replaces | Notes |
|-----------|----------|-------|
| Button | `button.tsx` | Variants: primary (blueprint), add (tape), secondary, ghost, destructive. Sizes default (44 px) and compact (36 px, desktop only). Icon-only requires `aria-label` (type-checked) |
| Field, Input, Textarea | `input.tsx`, `label.tsx`, raw textareas | Label, hint, error with `aria-describedby`; 16 px text |
| Select (native, styled), Combobox | 51 raw `<select>` | Combobox searchable; bottom sheet on phones |
| Chip group (single and multi) | `<select multiple>`, enum selects | Radio and checkbox semantics |
| Sheet, Dialog | five native dialogs, inline forms | Radix Dialog; `ConfirmDialog` keeps its API |
| Menu, Popover, Tooltip | none | Radix |
| Tabs | none | Radix; used on room, alternative and settings pages |
| Toast | `role="status"` paragraphs after actions | Live region, one at a time, 5 s, action button |
| Badge, StatusChip, Swatch | ad hoc spans | Tone map from 8.2 |
| List row, Row group | cards in lists | Hairline rows with leading swatch or thumbnail, trailing status and menu |
| Card | `card.tsx` | Only for entities with an image (alternatives, files) and dashboards |
| PageHeader, Breadcrumbs, PageContainer | per-page `h1` and `main` | Title, one subtitle line, primary action slot |
| EmptyState | `states.tsx` | One sentence, one action; plain language |
| Skeleton, LoadingState, ErrorState | `states.tsx` | Skeletons shaped like the final rows |
| Stepper (visit wizard), Progress, Stat | none | Progress is a bar with a text value |
| AppHeader, SideMenu, BottomTabs, AddMenu, ProjectSwitcher, AvatarMenu | `ProjectShell`, `ProjectNav` | Section 4 |
| ImageCapture, OcrSuggestions | `capture.tsx` file input | Section 7 |

### 8.7 Writing in the interface

- Name things by what the user does, in the terms of section 3.1. No "requirement", "option" or "supplier" in user-facing text.
- Buttons are verbs that say what happens: "Add room", "Start visit", "Save changes". The same verb appears in the sheet title and the toast ("Room added").
- Sentence case, active voice, no filler, no exclamation marks, no "Please".
- Metadata is shown as structured pieces (a status chip, a role badge, a currency value in Project settings), not as `A · B · C` strings.
- Empty states name the next step: "No rooms yet. Add the first room to start planning." with an `+ Room` button.
- Errors say what happened and what to do: "Couldn't save the room. Check your connection and try again." They do not apologise.
- Dates use `en-GB` formats; money goes through `lib/money.ts`.

---

## 9. Page-by-page revision

All routes keep their URLs. "Shell" means the persistent layout from section 4; every page below also drops its own `<main>` and `AuthGuard` wrapper and uses `PageHeader` with the page's single `<h1>`.

### 9.1 Before sign-in

| Route | Today | Revised |
|-------|-------|---------|
| `/` | Placeholder with a link | Redirect: signed in to `/projects`, signed out to `/login`. No marketing page |
| `/login` | Two-column intro with a middle-dot tagline, a card with email and password | AuthLayout: wordmark, one card, one help line. Show-password control, `Link` for forgot password, clear error text, remembers `next` |
| `/mfa` | Separate card | AuthLayout. Numeric one-time-code field, "Use a recovery code" switch, back to sign in |
| `/reset-password`, `/reset-password/confirm` | Two cards in different widths | AuthLayout, same field and button components, same copy rules |
| `/invite/[token]` | Plain accept form | AuthLayout with role-specific welcome (builders see "approved selections"); lands in the project after accepting. VERIFY what the invitation preview API returns before accepting |

### 9.2 Account and projects

| Route | Today | Revised |
|-------|-------|---------|
| `/account` | Long page: password, two-factor, recovery codes, disable, sign out | SettingsLayout with sections in a tab list: Security (password, two-factor, recovery codes), Sessions (sign out, sign out everywhere), Preferences (open my only project automatically). Opened from the avatar menu or side menu. Destructive actions use the confirm dialog |
| `/projects` | Heading, project cards, seven-field create form | Projects screen: Continue card, project rows with progress and role badge, search above six projects, `+ New project` sheet. Empty state opens the first-run wizard |
| `/projects/[id]` (Overview) | Status line, dashboard summary, "Project sections" link list | Dashboard: **Needs you** (items awaiting decision, orders due, follow-ups due), room progress tiles, budget strip, recent activity. The section list goes |

### 9.3 Plan

| Route | Today | Revised |
|-------|-------|---------|
| `/rooms` | Rooms list with inline create and edit | Room tiles with swatch, progress bar, needs-decision count; `+ Room` sheet; unassigned items tile; empty state with room-type chips |
| `/rooms/[roomId]` | Room details, items, photos, inline edit | Header with swatch; tabs Items, Photos and files, Notes; items as schedule rows; `+ Item` and camera; edit through a sheet |
| `/requirements` | Filters, sort, long list, inline "Add a renovation item" | Filter chips (room, type, status), search, sort menu; rows on phones and tables on desktop; `+ Item` sheet; "No room yet" chip with one-tap assign |
| `/requirements/[reqId]` | Detail, status change, alternatives, history, files, edit | Header with status control (stepper or menu), quantity and budget; **Alternatives**; **Where to buy** (prices by store); **Seen at** visit chips; tabs Alternatives, Files, History; `+ Alternative` |
| `/requirements/[reqId]/compare` | Comparison table | `wide` container; sticky first column; best price and differences highlighted; phones swipe between alternatives with a picker; shortlist and approve in place |
| `/options/[optId]` | Alternative form and detail | Tabs Overview, Prices (offers by store), Specifications, Files, History; offers table links to stores; provenance chip; edit in a side panel |
| `/suppliers` | List with inline create | Searchable list with type badges; `+ Store` sheet with Scan card; last visit and item count per store |
| `/suppliers/[sid]` | Details, branches, files, inline create and edit | Contact block with tap-to-call and map link; branches; visit timeline; **items seen here, grouped by room**; **Start a visit here** primary action |
| `/visits` | Visit list with a nine-field form | **Stores home** on phones: At a store button, Resume, Recent stores. On desktop: visit timeline grouped by month with filters. Wizard replaces the form |
| `/visits/[vid]` | Visit details, photos, capture, follow-ups | **Visit session**: store and item chips, captured alternatives, camera button, follow-ups, Finish visit. Completed visits open read-only with a summary |
| `/capture` | Product-first form | Camera-first global capture: bound store and item shown as chips, OCR suggestions, Save and Save + next. Same component as the visit session |

### 9.4 Money and delivery

| Route | Today | Revised |
|-------|-------|---------|
| `/budget` | Long page (565-line component) with proposals and approvals | Summary strip (estimated, approved, committed), breakdown by room and type with CSS bars, proposals as rows, approve and reject in a confirm sheet; tables become rows on phones |
| `/orders` | Order list | Rows with status chips and delivery progress; `+ Order` sheet |
| `/orders/[oid]` | Order detail and lines | Header with status and totals; lines as rows; delivery timeline; receive action in a sheet |
| `/schedules` | Revision list and issue | Revision rows with issue date and number; **Issue revision** in a confirm sheet that states what becomes immutable |
| `/schedules/[revId]` | Revision snapshot, CSV | Read-only snapshot with CSV download (PDF removed in the consolidation plan); print stylesheet |

### 9.5 Project administration

| Route | Today | Revised |
|-------|-------|---------|
| `/files` | File library | Thumbnail grid with kind filter chips; upload from a sheet with camera; file detail in a panel |
| `/members` | Members table, invite form | Member rows with role badges; `+ Invite` sheet; revoke and role change in menus with confirm dialogs |
| `/settings` | Project settings form | Sections: Details, Money and region (currency, price basis, tax rate, timezone), Renovation types (categories manager), **Danger zone** (Archive or Restore, moved from the sidebar) |
| `/audit` | Event list | Feed grouped by day with actor and entity chips; filters; read-only |

### 9.6 Shell files

| File | Revised |
|------|---------|
| `app/layout.tsx` | Fonts, `viewport` (cover, theme colour), `lang`, skip link; keeps the `headers()` call until the consolidation plan's Phase 6 removes it |
| `app/(auth)/layout.tsx` (new) | AuthLayout |
| `app/(app)/layout.tsx` (new) | `AuthGuard` once, `AppHeader`, `SideMenu`, `BottomTabs`, toast region, single `<main>` |
| `app/projects/[id]/layout.tsx` (new) | `ProjectProvider` (one `useProject`), not-found and error states, archived banner |

---

## 10. Implementation phases

Each phase lists its tasks, files and acceptance criteria. Components named below live under `frontend/src/` unless stated.

### U0 — Baseline and guardrails (no visible change)

- **U0-T1 Screenshot baseline.** Add `frontend/tests/e2e/visual-baseline.spec.ts` capturing every route at 390×844 and 1440×900 with the seeded e2e data. Save to CI artifacts; commit a small reference set under `docs/ux/baseline/`.
- **U0-T2 Measure today's task cost** (taps and seconds, written to `docs/ux/METRICS.md`): log a product at a store I've visited; create a project and first room; find where a tile is sold; assign a room to an item.
- **U0-T3 Decisions.** ADR 0041 "UX revision: app shell, store-first and room-first flows, design system" (supersedes the "Project tools" disclosure and project-list-first parts of ADR 0040). Create `docs/UX_GUIDE.md` (terms, tokens, microcopy rules, component catalogue).
- **U0-T4 Selector inventory.** List every e2e selector that will change (labels such as "Project tools", "Capture a product", "Project menu"; the `project-tools.ts` helper) so U2 updates them in one pass.

Acceptance: baseline images exist; metrics recorded; ADR and guide merged; `make ci` equivalents green.

### U1 — Foundation: tokens, type, icons, primitives

- **U1-T1 Tokens.** Replace `globals.css` with the `@theme` token set from section 8 (colours, radii, spacing, type scale, shadows, focus ring), `color-scheme: light`.
- **U1-T2 Font.** Add Archivo (variable) via `next/font/local` or `@fontsource-variable/archivo`; remove the `ui-serif` heading rule; include the OFL licence file.
- **U1-T3 Dependencies** (pin exact versions, run `npm audit`): `lucide-react`, `@radix-ui/react-dialog`, `-dropdown-menu`, `-popover`, `-tabs`, `-tooltip`, a toast (`sonner` or a small in-house live-region toast), and `cmdk` if the combobox needs it. The current CSP already allows inline styles (`style-src 'self' 'unsafe-inline'`) that Radix positioning uses.
- **U1-T4 Primitives** from section 8.6, with unit tests: Button, Field, Input, Textarea, Select, Combobox, ChipGroup, Sheet, Dialog, Menu, Tabs, Toast, Badge, StatusChip, Swatch, ListRow, Card, PageHeader, PageContainer, EmptyState, Skeleton, Stepper, Progress. Keep the old `Button`, `Card`, `Input`, `Label` import paths working (re-export) so features migrate gradually.
- **U1-T5 Status and swatch maps** in `lib/ui/tone.ts` (requirement and alternative status to tone; room type to swatch) with tests for every status value in the backend enums.
- **U1-T6 Guardrails.** `scripts/check-ui-tokens.mjs` fails CI on raw `neutral-`, `emerald-`, `stone-`, `amber-`, `red-`, `green-` colour classes outside `components/ui/` and `globals.css` (start with an allowlist of existing files, shrink it in U8). A Vitest test asserts every token pair in section 8.2 meets its contrast minimum.
- **U1-T7 Design gallery.** A route-less gallery rendered only when `NEXT_PUBLIC_DESIGN_GALLERY=1` in e2e builds; Playwright screenshots it for owner review of palette, type and components before U2 starts.

Acceptance: gallery reviewed and approved by the owner (palette, type, icons); contrast test green; axe clean on the gallery; no existing screen regresses; coverage gate holds.

### U2 — App shell and navigation

- **U2-T1 Layouts.** Add `(auth)` and `(app)` route groups and `app/projects/[id]/layout.tsx` (URLs unchanged). Move `AuthGuard` into `(app)/layout.tsx`; add `ProjectProvider` so `useProject` runs once per project and navigation never remounts.
- **U2-T2 Navigation config** `features/navigation/nav.config.ts` (section 4.2) with capability checks reusing `hasCapability` and the ADR 0025 external variant.
- **U2-T3 Components:** `AppHeader`, `SideMenu` (drawer under 1024 px with focus trap and Escape; sidebar from 1024 px, collapsible, state remembered), `BottomTabs` (under 768 px: Stores, Items, centre add button, Rooms, Home), `AddMenu`, `ProjectSwitcher`, `AvatarMenu`, `Breadcrumbs` plus `useBreadcrumbs()` (section 4.3), `PageHeader`.
- **U2-T4 Route ids helper.** Read ids through one `useRouteIds()` hook that wraps `useParams()` now, so the consolidation plan's static-export phase can swap the implementation in one place.
- **U2-T5 Remove** `ProjectShell`'s metadata line, the `details` menus, the duplicated archive buttons, `OverviewLinks`, and every per-page `<main>`. Move Archive and Restore to Project settings, Danger zone.
- **U2-T6 Default landing.** Phones open Stores, larger screens open Rooms; remember the user's last tab per device.
- **U2-T7 Tests.** Replace the `project-tools.ts` helper with `openMenu()`; update e2e navigation; add keyboard tests (open and close drawer, focus return, skip link, `aria-current`).

Acceptance: all 29 routes render inside the shell; no page lists navigation links of its own; breadcrumbs match the table in 4.3 on every route; settings and account are reachable only from the menus; axe passes at desktop and 360 px with the drawer open and closed; existing journeys pass with updated selectors.

### U3 — Landing, sign-in, onboarding

- **U3-T1** `/` redirect; AuthLayout; restyle login, two-factor, reset and invite pages (section 9.1). Replace the plain forgot-password anchor with `Link`.
- **U3-T2 Projects screen** with Continue card, progress per project (computed from the dashboard summary API, VERIFY it is cheap for a list, otherwise show progress only on the Continue card), role badges, search, archived filter.
- **U3-T3 First-run wizard** (section 5.5) as a full-screen sheet, state kept in `sessionStorage`; creates the project, then rooms, using existing endpoints; seeded types already exist (`seed_default_categories`).
- **U3-T4 Next steps card** on Rooms (dismissible, auto-hides once an item and a store exist; dismissal stored per project on the device).
- **U3-T5 Preferences.** "Open my only project automatically" toggle on the account page (default on, stored on the device).
- **U3-T6 Invitation copy** per role once the preview API is confirmed.

Acceptance: a new user goes from the invitation or sign-in page to a project with rooms in under 90 seconds without reading help text (Playwright journey J11); empty and error states use the copy rules; `next` redirects still reject off-origin paths.

### U4 — Quick-add pop-ups

- **U4-T1** Build `QuickAdd` (sheet and dialog wrapper, footer actions, toast on success, per-field and summary errors, sessionStorage draft for long forms).
- **U4-T2** Implement Project, Room, Renovation item and Store pop-ups from section 6.2, reusing existing zod schemas, API hooks and cache invalidation.
- **U4-T3** Replace the inline creation cards and inline edit sections in `rooms.tsx`, `requirements.tsx`, `suppliers.tsx` and `create-project-form.tsx` with the pop-ups; row menus open edit mode.
- **U4-T4** Replace `<select multiple>` and the largest raw selects with chip groups and the combobox (visit and capture forms are finished in U5).
- **U4-T5** Wire the AddMenu (header and bottom bar) to the pop-ups by capability.

Acceptance: no page ends in a "Create a …" card; each pop-up is operable by keyboard and screen reader, returns focus, and works at 360 px with the on-screen keyboard open (sticky footer stays visible); existing validation tests pass.

### U5 — Phone flow: store -> renovation item -> room

- **U5-T1 Stores home** on the visits route (section 5.1): At a store, Resume, Recent stores.
- **U5-T2 `VisitWizard`** (three steps and Start) with persisted state; store step with add-a-store and Scan card (hidden until OCR ships); items step with room and type filter chips, checklist, inline add; room step with chips and Skip.
- **U5-T3 Visit session screen** in `visits.tsx` (split the 1,040-line component into `VisitSession`, `VisitSummary`, `FollowUps`): item chips, captured list, Finish visit.
- **U5-T4 Capture rework** (`capture.tsx`, 759 lines): split into `ImageCapture` (camera, file fallback, downscale), `AlternativeForm` (the pop-up), and a context binder that fills store, item and room from the current visit or the chosen item. Store first, product second. Keep barcode scanning and the draft model from Phase 13.
- **U5-T5 Save + next** loop and success tick; offline-tolerant retry of uploads (existing upload retry).
- **U5-T6** VERIFY the visits API accepts adding alternatives and items after creation; if not, add the smallest endpoint change and record it in an ADR.
- **U5-T7** Shop for this: item action that starts a visit with item and store preselected (also used on desktop).

Acceptance: logging a product at a known store takes 6 taps or fewer and under 30 seconds in the Playwright mobile journey (J8) and on a real phone; works at 360 px; the wizard survives a reload; no native multi-select remains in visit or capture.

### U6 — Desktop flow: room -> renovation item -> store

- **U6-T1 Rooms tiles** with progress. Compute items decided and total per room from the items query (VERIFY volume; fall back to a small stats field on the rooms endpoint, recorded in an ADR, only if needed).
- **U6-T2 Room detail** tabs and schedule rows; **Item detail** with Alternatives, **Where to buy** (offers across the item's alternatives, grouped by store) and **Seen at** visit chips (VERIFY the visits list can filter by item; otherwise derive from the item's alternatives).
- **U6-T3 Store detail**: items seen here grouped by room, visit timeline, Start a visit here.
- **U6-T4 Provenance chips** on alternatives and visits (section 5.3) and the "No room yet" assign action.
- **U6-T5 Compare page** restyle; **Overview** dashboard (Needs you, room progress, budget strip, recent activity).

Acceptance: from Rooms, a user reaches the store that sells an item's chosen alternative in three clicks; an item created on a phone shows its store, visit and photos on the desktop item page; unassigned items are visible and fixable from Rooms.

### U7 — OCR capture (needs owner approval of section 7)

- **U7-T0 ADR** reversing the v1 non-goal, naming the backend choice (default B), the S33–S36 controls and the memory budget.
- **U7-T1 Backend:** settings and flag, `OcrResult` model and migration, `ocr` queue task, sandboxed Tesseract call, suggestion mapper, endpoints, OpenAPI, permissions, retention, register entries and tests (including an `ocr_stub` backend for CI).
- **U7-T2 Image and compose:** add `tesseract-ocr` with English data to the backend image; optional `ocr` compose profile and worker command (private network, media read-only, concurrency 1).
- **U7-T3 Frontend:** in-app camera in `ImageCapture` with file fallback; `OcrSuggestions` (Use this, Use all, confidence and source text); wire into Store, Alternative and Price pop-ups; polling with backoff; clear failure copy.
- **U7-T4 Evaluation.** Owner supplies a 30-photo set (price tags, labels, business cards); record hit rates in `docs/ux/OCR_EVAL.md`; tune the mapper.
- **U7-T5 E2E** journey J10 with the stub backend: capture, see suggestions, apply one field, save.

Acceptance: targets in 7.5 met; nothing is saved without a tap; external members never receive OCR data; the sandbox kills an over-limit job; flag off hides every OCR control.

### U8 — Page-by-page restyle and clean-up

- Apply section 9 to every route not already rebuilt in U2–U7: files, members, settings, audit, budget, orders, schedules, decisions, comments, photo gallery, URL import, categories manager.
- Convert remaining raw `<select>` elements (about 51 at the start) to Field, ChipGroup or Combobox as appropriate; remove native `<select multiple>` entirely.
- Delete the old primitive files once nothing imports them; remove the allowlist from `check-ui-tokens`; the check now fails on any raw colour class.
- Replace every `A · B · C` metadata string with structured elements.

Acceptance: no raw colour class remains outside the token layer; every page uses `PageHeader`, `PageContainer` and the shared empty, loading and error components; screenshots at 390×844 and 1440×900 reviewed by the owner.

### U9 — Quality: accessibility, performance, content

- **Accessibility:** axe on every route at desktop and 360 px, also with each sheet, drawer and menu open; keyboard-only run through J1 and J8; icon-only controls named; focus return; 200% zoom and 360 px reflow without horizontal scroll; 44 px targets; reduced motion verified.
- **Performance:** initial JavaScript per route at most 180 kB gzipped (measure before and after U1, report deltas); Largest Contentful Paint at most 2.5 s on a mid-range phone over the LAN; layout shift under 0.1; skeletons shaped like final rows; lazy-load the barcode and OCR code.
- **Content:** one pass over every string against section 8.7 and the glossary; remove "requirement", "option" and "supplier" from user-facing text; check empty and error states route by route.
- **Optional:** a web app manifest (name, theme colour `plaster`, icons) so the app can be added to a phone's home screen for faster store entry. No service worker or offline mode (still out of scope).
- **Print:** a print stylesheet for schedule revisions.

### U10 — QA and rollout

- Playwright journeys: the existing seven updated for the new shell, plus **J8** phone store-first capture, **J9** desktop room-first review, **J10** OCR suggestion apply, **J11** first-run onboarding. All run at 390 px and desktop with axe.
- Visual regression (`toHaveScreenshot`) for the key routes with data masked; update baselines only through review.
- Update `docs/UX_GUIDE.md`, `docs/HANDOVER.md`, `docs/TESTING.md` and README screenshots; add release notes explaining the moved menus (Account and Settings are now in the side menu; Capture is the `+` button).
- Owner review on a real phone and a desktop using the checklist in section 12.

---

## 11. Quality gates

| Gate | Rule |
|------|------|
| Repo gate | `make ci` equivalents green, including `schema-check` for any API change (OCR, any endpoint tweaks) |
| Accessibility | axe clean on every route and every open sheet at desktop and 360 px |
| Layout | No horizontal overflow at 360 px (existing sweep) |
| Tokens | `check-ui-tokens` passes; contrast test passes for every token pair |
| Coverage | Frontend lines at or above 70% (existing gate) |
| Performance | Per-route JavaScript and Core Web Vitals budgets from U9 |
| Visual | Screenshot diffs reviewed, not auto-accepted |
| Journeys | J1–J7 (updated), J8–J11 pass |

---

## 12. Sequencing with the consolidation plan

The two plans touch the frontend in different places and can run in parallel with these rules:

- **Route set is unchanged**, so the consolidation plan's static-export route table (nine dynamic page segments plus the API handler) stays valid.
- **Do U2 before the consolidation plan's Phase 6.** Nested layouts and route groups are compatible with a static export. Read route ids through `useRouteIds()` (U2-T4) so Phase 6 swaps in its placeholder-aware hook in one place.
- **No inline scripts** in new components (the CSP nonce mechanism depends on it). Radix's inline style attributes are allowed by the current CSP.
- **OCR (U7)** needs the sandbox from consolidation Phase 1 and a background queue. Build against whichever queue exists then (Celery today, the Phase 5 replacement later). Register ids continue after S32 (S33–S36). The `ocr` worker is sized with the consolidated memory limits.
- **HTTPS** for the in-app camera matches the consolidation plan's recommended local route (Traefik with a real certificate); the plain-HTTP LAN mode keeps the file-input camera.
- **PDF removal** in the consolidation plan means the schedule page shows CSV only; U8 designs for that.
- Both plans edit `docs/IMPLEMENTATION_PLAN.md` section 11.2 and `docs/SECURITY.md`; coordinate the register numbers in one PR each.

**Owner review checklist (U10):** on a phone, start at the Stores tab and log two products at a store without help; on a desktop, start at a room and reach that store from the item; sign out and back in and reach a project in two taps; open Settings and Account only from menus; read three pages at random for stray jargon.

---

## 13. Risks, open decisions, done

### Risks

| # | Risk | Mitigation |
|---|------|------------|
| R1 | Scope is large (about 17,000 frontend lines; three components exceed 1,000 lines) | Phase gating; split large components as part of U5 and U8; shared components first |
| R2 | OCR accuracy on glossy or curved labels | Manual entry always available; evaluation set; confidence shown; option C later |
| R3 | In-app camera needs HTTPS | File-input camera fallback; document the Traefik route |
| R4 | e2e selectors break when menus move | U0-T4 inventory, one helper, updated in U2 |
| R5 | Custom menus and sheets regress accessibility | Radix for behaviour, axe on open states, keyboard journeys |
| R6 | New dependencies grow the bundle | Pinned versions, `npm audit`, per-route budgets, lazy loading |
| R7 | The navy and yellow palette may not suit the owner | Gallery review at the end of U1 before any page is converted |
| R8 | Two entry flows drift apart | One set of components and one record model; provenance chips; shared tests |
| R9 | Muscle memory: Account, Settings and Capture move | Release notes; avatar menu and add button are in standard places |
| R10 | iPhone photo format | File inputs limited to JPEG, PNG and WebP make iOS convert on selection; the in-app camera produces JPEG; test on a real iPhone |
| R11 | Conflicts with the consolidation plan's register and docs edits | Section 12 rules; one PR per register change |

### Decisions for the owner (defaults apply if unanswered)

1. Approve OCR (reverses a v1 non-goal) and backend B. Default: build everything else first and decide at U7.
2. Palette and type: navy `#1F4E79`, tape yellow for add and capture only, Archivo. Default: decide at the U1 gallery review.
3. Phones open on **Stores**; larger screens on **Rooms**. Default as stated.
4. Menu name **Stores** for suppliers (the type shows as a badge). Default yes.
5. First-run wizard length (three steps, all skippable but the name). Default as in 5.5.
6. Web app manifest for home-screen install. Default yes (small, optional).
7. "Open my only project automatically" default on. Default on.
8. Room swatch from the room type, user-chosen colours later. Default as stated.
9. Dark mode later. Default not now.
10. Icon set `lucide-react`. Default yes.

### Definition of done

1. Every route renders in the shared shell with a single `<h1>`, the breadcrumb trail only, and navigation, settings and account reachable only from the menus.
2. A phone user can start at a store, pick or add the store, choose or add a renovation item, confirm the room, and capture a product in six taps or fewer; a desktop user can go from a room to an item to the stores that sell it in three clicks.
3. Every add action is an icon-and-label button opening a short sheet or dialog; where OCR applies and is enabled, the camera icon fills suggestions the user must accept.
4. No raw colour class, native multi-select, middle-dot metadata string or inline creation card remains; one font, one icon set and one component library are used throughout.
5. New user to first project in under 90 seconds; sign-in to project in two taps for a returning user.
6. All quality gates in section 11 pass at 390×844 and 1440×900, and the owner has reviewed the screens on a phone and a desktop.
