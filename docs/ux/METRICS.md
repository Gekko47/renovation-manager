# UX Revision — Baseline Task Metrics (U0-T2)

Measured: 2026-12-19 (UTC) against the current application at HEAD `243d3a3`
(the U0 planning docs and visual-baseline test are uncommitted; no
application source, schema, migrations or runtime config were changed for
this measurement).

## Method

- **Environment:** local Docker Compose e2e stack (`compose.yaml` +
  `compose.build.yaml` + `compose.test.yaml` + `compose.e2e.yaml`) under a
  fresh, isolated Compose project (`rm-u0-baseline`, fresh PostgreSQL/media
  volumes), `APP_ENV=test`, `SCAN_BACKEND=eicar_stub`, PostgreSQL 17.4;
  single-origin Django app on `http://localhost:3000`. Browser: Playwright
  1.66 Chromium (headless), `workers=1`, localhost LAN-equivalent latency.
- **Fixtures:** deterministic seeded owner fixtures (`UX Metrics Baseline
  Project`, `Kitchen`, `Wall tiles`, `Loose tile`, `Sample Tile Store` with
  a prior visit on `2026-01-15`, alternative `Metro 600` with an in-stock
  offer and price). Photo fixture:
  `frontend/tests/e2e/fixtures/capture-photo.png`.
- **Start state:** signed in as the seeded owner at `/projects/` with the
  `Your projects` heading and seeded project link visible. Sign-in time is
  excluded.
- **Timing:** wall-clock elapsed from immediately before the first task
  action until the task's end state is visible/confirmed. Three measured
  runs per task per viewport (no artificial delays). Local timings include
  localhost API/UI latency only; they are a relative baseline, not a claim
  about real-phone or WAN performance.
- **Tap count:** one discrete user activation — link/button click, opening
  the Project menu/tools disclosure, selecting one value in a control,
  focusing/typing into one field (individual keystrokes are not counted),
  or choosing one photo via the file picker. Waiting, scrolling and
  navigation time are not taps.
- **Harness:** a temporary Playwright measurement spec was run locally
  against the live e2e stack, wrote the raw values below and was removed
  before commit (no app source change; U0-T2 is a measurement task).

## Headline task results (median of 3 runs)

| Task | Viewport | Taps | Median | Range | Path / end state |
|---|---|---:|---:|---:|---|
| **a. Log a product at a previously visited store** | 390×844 | **9** | **3.65 s** | 1.43–3.89 s | `/projects` → project → open Project menu → `Capture a product` → Label, Photo, Requirement, Supplier (store with prior visit), Price amount → `Save and complete` → `Saved and completed.` |
| | 1440×900 | **9** | **1.22 s** | 1.21–1.55 s | same flow via `Project tools` disclosure |
| **b. Create a project and first room** | 390×844 | **6** | **0.35 s** | 0.35–0.36 s | `/projects` inline `Create a project` → `Create project` → (lands Rooms) → `Create a room` → Room name, Room type Kitchen, `Create room` → room link visible |
| | 1440×900 | **6** | **0.38 s** | 0.32–0.50 s | same flow |
| **c. Find where a tile is sold** | 390×844 | **4** | **1.31 s** | 0.58–3.01 s | `/projects` → project (Rooms) → `Kitchen` → `Wall tiles` → `Compare alternatives` → Supplier column shows `Sample Tile Store` |
| | 1440×900 | **4** | **2.74 s** | 1.54–3.16 s | same flow |
| **d. Assign a room to an item** | 390×844 | **6** | **1.15 s** | 1.01–1.29 s | `/projects` → project (Rooms) → open Project menu → `Renovation items` → `Loose tile` → Edit requirement `Room` select Kitchen → `Save item` → PATCH 200 confirmed by GET; no visible success state |
| | 1440×900 | **6** | **1.00 s** | 0.68–1.39 s | same flow via `Project tools` disclosure |

### Raw run values (ms)

| Task | 390×844 (runs 1–3) | 1440×900 (runs 1–3) |
|---|---|---|
| a | 3887, 3646, 1426 | 1548, 1209, 1222 |
| b | 351, 353, 361 | 502, 375, 323 |
| c | 1313, 577, 3005 | 3158, 2736, 1540 |
| d | 1151, 1294, 1011 | 1392, 997, 679 |

Taps were identical across all three runs per task/viewport: a = 9, b = 6,
c = 4, d = 6.

## Observations against the UX revision targets

- **a (log a product at a visited store):** 9 taps today vs the U5 target of
  ≤6 taps. Capture is a separate full page reached through the Project
  menu/tools disclosure; the form exposes supplier, requirement and price
  inline with no store-first entry, prior-visit prefill or capture-from-store
  binding. Local timing is short on localhost, but the extra navigation and
  taps are the main baseline gap.
- **b (create project and first room):** 6 taps; both creation surfaces are
  inline/native-dialog forms rather than the planned quick-add/guided
  first-run flow, and there is no onboarding/connected path after account
  creation.
- **c (find where a tile is sold):** 4 taps from `/projects` (3 clicks once
  on the room) to the `Compare alternatives` table's Supplier/Branch columns.
  The item page has no item-level "Where to buy" summary and store offers
  are only visible via comparison or per-alternative offers.
- **d (assign a room to an item):** 6 taps; unassigned items are not
  surfaced on Rooms, so the user must open the Project menu/tools →
  `Renovation items` → item → inline `Edit requirement` → Room select →
  `Save item`. The item detail shows no room field/success confirmation
  after saving, and the baseline screenshot shows the edit-form Room select
  not preselecting the stored room when room options load asynchronously.
- **Scope note:** no production/host timings, real-phone measurements or
  network conditions were measured; only the deterministic local Playwright
  baseline above. U0-T1 visual screenshots capture the same screens at
  390×844 and 1440×900.
