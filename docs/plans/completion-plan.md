# Renovation Manager: completion plan

Status: approved by the owner on 2026-12-26 (ADR 0064). Progress is recorded in `docs/PROGRESS.md`.

## Context

Five planning documents overlap, and parts of each are out of date. This plan replaces them as the single "what is left" list.

**What the app is for (my reading, correct me if wrong):** one household picks a room, sees every renovation planned there, compares products and decides what to buy. The phone is used in stores to capture products into the same records. Builders see only what is shared.

**Goal:** finish the product with a one-file install and a simple, room-first interface.

### What the review found

| Area | State |
|---|---|
| Original build, phases 0–15 | Done |
| Consolidation, phases 0–8 | Done: one `app` image (web, worker and static frontend) plus `db`, with an optional `importer` |
| UX U0–U2 (baseline, design system, app shell) | Done |
| UX U3–U10, including U5B | Not started. The room, item, store, visit and capture pages still use the old layouts |
| Account security, export, edit conflicts (C1, C2, C4, D6, D7, E5) | Not started |
| PR #29 (release stack fixes) | Merged 2026-12-26 |

**Problems the existing plans miss**

1. **Nobody can install the release today.** `compose.yaml` and `scripts/release.sh` point to `ghcr.io/renovation-manager/...`, but that GitHub account does not exist. The release workflow has never run, and origin has only the `v1.0.0-rc1` tag.
2. **The room page cannot show what was chosen.** The requirements API returns status and counts only, with no chosen product, price or photo.
3. **Setup asks for more than it needs.** It takes two folders, two `sudo chown` commands and repeated host/origin settings that can be derived from `PUBLIC_APP_URL`.
4. **The project skills are invisible to Claude Code.** They live in `.roo/skills`, and `renovation-phase-loop` still says Phase 2 is blocked.
5. **There are two different copies of the consolidation plan.** The root copy is the older one.

### Decisions taken

- **Room view:** room switcher with the chosen room's items directly below. This replaces the tiles and tabs in UX plan U6-T1/T2.
- **Storage:** Docker volumes by default, host folders optional. This amends ADR 0041 and ADR 0044.
- **Order:** rooms first. This replaces the U3–U10 order in ADR 0055.
- **Required before v1.0.0:** account security, export and edit conflicts, offline photo queue, and OCR (shipped switched off).
- **Blank answers in decision-log sections E–H:** use the recommended defaults, except where a later ADR already decided otherwise (0055–0063).
- **HEIC** stays rejected, with the iPhone JPEG route documented (ADR 0057).

---

## Phases

Each phase is one branch and one PR. At the start of each phase, expand it into a task list with `superpowers:writing-plans`. The detailed U-phase and ADR text still applies unless this plan changes it.

### R0. Baseline and tooling

1. PR #29 is merged. Leave the ESLint 10 PR (#18) on hold.
2. **Skills:** `git mv .roo/skills .claude/skills`, and leave a `.roo/skills` symlink so Roo still works. Update `renovation-phase-loop` (current sources, no "Phase 2 blocked") and `renovation-frontend-slice` (new `components/ui` primitives).
3. **Hooks** in `.claude/settings.json`, with scripts in `.claude/hooks/`:
   - After an edit: `ruff format` and `ruff check` on backend Python, ESLint on frontend TypeScript.
   - Before an edit: block `.env`, lockfiles, `backend/openapi.yaml` and `frontend/src/lib/api/schema.d.ts`. The last two come only from `make schema`.
4. **Subagent** `.claude/agents/access-control-reviewer.md`: checks new endpoints for project scoping, declared capability, external redaction and matrix coverage.
5. **MCP:** no new servers. Playwright, Context7 and `gh` cover the need.
6. **Docs:** save this plan as `docs/plans/completion-plan.md` and point `AGENTS.md` to it. Mark the older plans as reference, and delete the stale root `renovation-manager-consolidation-plan.md`. Keep `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`, because `check_register.py` reads it.
7. **ADR 0064:** record the decisions above.

### R1. One-file install

Target experience:

```
curl -O <release>/compose.yaml
curl -o .env <release>/.env.example     # set PUBLIC_APP_URL and POSTGRES_PASSWORD
docker compose up -d
docker compose exec app cat /data/secrets/bootstrap/admin-credentials.txt
```

- **`compose.yaml`:** use `${DATA_LOCATION:-app-data}:/data` and `${DB_DATA_LOCATION:-db-data}:/var/lib/postgresql/data`, and declare both volumes. I checked that Compose renders a volume when the variable is unset and a folder mount when it is a path.
- **Settings:** when `DJANGO_ALLOWED_HOSTS` is unset, derive it from the `PUBLIC_APP_URL` host plus `app` and `localhost`. Origins are already derived. Production checks stay fail-closed.
- **Image name:** change to `ghcr.io/gekko47/renovation-app` in `compose.yaml`, `scripts/release.sh`, tests and docs.
- **`.env.example`:** two required values at the top and everything else commented under "Optional". Add a short plain-HTTP LAN block that states the camera limitation.
- **Folder mode:** keep the exact `chown` advice in `bootstrap_preflight.py`. Document that Compose now creates a missing folder as root.
- **Files:** also attach `.env.example` to the GitHub release. Dev, test and e2e overlays stay in the repo but are not part of the user install.
- **Tests:** update the S22 bind assertions in `backend/tests/infra/test_compose_render.py` for both modes, keeping the hardening and single-port checks. Run `scripts/prod_boot.sh` in volume mode, plus one folder-mode start.
- **Docs:** README quick start of one screen, with backup and restore commands for volumes.

### R2. Rooms, items and quick-add (the main screen)

```
[Kitchen 4/6] [Bathroom 1/5] [Hall 0/2] [No room 3] [+]
Kitchen              4 of 6 decided          [+ Add item]  [...]
(All) (Needs decision) (To buy) (On the way) (Done)
[img] Wall tiles   Needs decision   3 alternatives            >
[img] Worktop      Approved   Oak 40mm, Tile Depot  €42.00/m² >
Photos and files (5) >     Notes >
```

**Backend** (read-only, no migration)

- **New endpoint** `GET /projects/{pid}/room-items/?room=<id>` or `?unassigned=true`, in `apps/products` because it needs both requirements and options.
  - Returns item, status, quantity, type, alternative counts, chosen product, store, unit price and cover photo id.
  - Reuse `requirements.selectors.visible_to`, `current_prices_for_offers`, `option_unit_price` and `media.selectors.visible_to`.
  - Paginated with a constant query count. Prices appear only with `prices.view`; external members see approved products only.
  - It shows unit prices, not totals. Totals stay in Budget, so the two screens cannot disagree.
- **Dashboard** `by_room`: add `total`, `decided` and `needs_decision`.
- **Requirements list:** add the `unassigned` filter.
- **Comparison:** add `where_to_buy`, grouped by store (UX plan U6, backend item 3).

**Status groups** (record in `docs/UX_GUIDE.md`)

| Group | Statuses |
|---|---|
| Needs decision | options available, shortlisted, awaiting decision |
| To buy | approved, ready to purchase |
| On the way | ordered, partially delivered |
| Done | delivered, installed |

"Decided" means To buy, On the way or Done. Cancelled items are hidden and not counted; on-hold and research items appear under All.

**Frontend** (split `rooms.tsx` and `requirements.tsx` in `frontend/src/features/requirements/components/`)

- **`RoomSwitcher`:** real links with `aria-current`, scrolling sideways on phones.
- **`RoomWorkspace`:** serves `/rooms/[roomId]`. `/rooms` opens the last-used room, then the first one. `/rooms?unassigned=1` shows items with no room. All 30 route shapes stay.
- **`RoomItemRow`:** built on `ListRow`, `StatusChip` and `RowGroup`. "Assign room" is one tap on unassigned items.
- **Room menu:** edit, archive, and manage rooms (order, archived, restore). Archive no longer sits on every card.
- **Empty states:** no rooms offers room-type chips; an empty room offers Add item.
- **`QuickAdd`** (U4): one wrapper over the existing `Sheet`, used for room, item, store and alternative. All sheets share one submit and error handler, so R6 adds the conflict prompt once. Wire it into the existing Add menu.
- **Item page:** status, alternatives, where to buy, "seen at" visits, then files and history.

**Done when**

- Changing room is one tap, and every item in the room is visible without opening another page.
- Room to item to the store selling the chosen product takes three clicks.
- It works at 360 px and by keyboard, and axe is clean.

**Then publish `v1.0.0-rc2`** so you can install it and try it on a real phone. This changes ADR 0060, which allows no tags until all UX work is finished. You push the tag, make the GHCR package public if needed, and we confirm an anonymous pull.

### R3. Getting in (U3)

- Restyle sign-in, MFA, reset, invite and forced password change.
- Projects screen with a Continue card and role badges (`my_role` added to the project list).
- Three-step first run: project name, region defaults from the browser, rooms by chip. It ends in the room workspace.
- Account tabs: Security, Sessions, Preferences. A single project opens automatically.

### R4. Phone store flow and offline queue (U5, U5B)

- Stores home, the three-step visit wizard and the visit session.
- Split `capture.tsx` and `visits.tsx`. Add camera capture and "Save and next".
- Offline queue per ADR 0058: limited device storage, idempotent writes, retry and discard, cleared on sign-out, no service worker.
- **Done when:** logging a product at a known store takes at most 6 taps (9 today), and a capture saved with no signal uploads exactly once.

### R5. Remaining screens (rest of U6, U8)

- Store detail with items seen there grouped by room, using the internal-only supplier overview endpoints.
- Compare, Overview, Files, Members (30 or 90-day builder expiry), Settings, Audit, Budget, Orders and Schedules.
- Remove the old styles and empty the `check-ui-tokens` allowlist.

### R6. Accounts and data safety

- **Accounts (ADR 0059):** optional MFA with a per-person requirement, progressive throttle and lockout, 12–30 character passwords, an offline breached-password list, and a 14-day session limit for external members.
- **Edit conflicts (E5):** `ETag`/`If-Match` on items and alternatives, with a "changed by someone else" prompt.
- **Project export (D6):** background job producing CSV files plus images, for owners only.
- **Archive (D7):** archiving a project removes external access. Permanent deletion is not included; it conflicts with the no-hard-delete rule and moves to the follow-up list.
- **Storage (D10, C8):** cap stored images at 2,048 px and show admins a low-disk warning.

### R7. Read text from photos (U7, ADR 0056)

- Local Tesseract in the existing worker and sandbox. Suggestions only, nothing saved automatically.
- Add S46–S49 to both register tables, the checker and its tests in the same commit.
- Ships switched off. **You supply 30 test photos** before it can be turned on. Missing photos do not block the release.

### R7B. Sort many photos (added by the owner on 2026-12-27, ADR 0070)

- Take or choose all photos first. The app reads them in the background, joins close-ups with the photo of the whole product, recognises the kind of product and suggests the item.
- One button saves everything that fits. Unsure photos, and photos of several products, become questions with the likeliest place first.
- Same switch as R7. A trained model can later replace one function; it is not part of v1.0.0.

### R7C. Room first (added by the owner on 2026-12-27, ADR 0071)

- One Add sheet that asks for the photo, the room and the type. One place per photo. Plain words and an icon per type.
- Goals, and how each one is checked: `docs/plans/room-first-goals.md`. Released as `v1.0.0-rc4`.

### R8. Quality and v1.0.0 (U9, U10)

- Accessibility, performance, wording, home-screen manifest and print stylesheet.
- Caddy and nginx examples beside Traefik, plus Tailscale and cloudflared notes.
- arm64 image alongside amd64, with measured memory needs.
- ZAP scan, threat-model refresh, and a restore drill on your host.
- Review `docs/security-allowlist.md`: several exceptions expire on **2027-01-15**, which may fall before this phase.
- Your phone and desktop review, then the `v1.0.0` tag.

---

## Needed from you

| When | What |
|---|---|
| After R2 | Push the `rc2` tag, check the package is public, try it on a phone |
| R7 | 30 photos of labels and price tags |
| R8 | Choose a licence. I suggest AGPL-3.0: like the GPL you mentioned, but it also covers people who host a modified version |

## Not in v1.0.0

Permanent project deletion, HEIC, automatic email sending, full offline mode, dark mode, other languages, SSO and passkeys, SQLite, payments.

## Rules that apply to every phase

- Writes go through `services.py`. Every endpoint is project-scoped with a declared capability, and external redaction is tested.
- Each new route joins `test_permission_matrix.py`, `test_s05_full_sweep.py` and the query-count tests.
- Money stays as decimal strings. No test or gate is weakened.
- Run `make schema` after API changes. Update `docs/PROGRESS.md` and `CHANGELOG.md` briefly.

## Verification

- **Every phase:** `make ci` and `make e2e`, then the PR's CI. If database connections hang locally, use the Unix-socket workaround.
- **R0:** in a new session the project skills are listed, a hook formats a Python file, and an edit to `schema.d.ts` is blocked.
- **R1:** `make compose-check`, `make test-infra` and `make prod-boot`. From an empty folder holding only `compose.yaml` and a two-value `.env`, sign in, upload a photo, recreate the containers and confirm the data survived.
- **R2:** new e2e at 390 and 1440 px: switch rooms, filter, add an item, assign a room, reach the store in three clicks, refresh a room link. Repeat as a builder without price access and confirm no prices or internal notes are returned.
- **After `rc2`:** repeat the R1 check using the published image, pulled without signing in.
- **R4:** save a capture offline, reload, reconnect, and confirm one draft, one photo and one price.
- **R6:** two sessions edit the same item, repeated failed logins lock out and recover, and an archived project denies the builder.
- **R8:** all journeys pass, and the restore drill and owner review are recorded.
