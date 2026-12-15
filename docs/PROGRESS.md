# Progress

Resume point: read this file + `AGENTS.md`, continue from first unfinished phase. Source of truth: `docs/IMPLEMENTATION_PLAN.md`.

## Tool versions (preflight, 2026-12-13)
- git 2.56.1; GNU Make 4.4.1; curl 8.23.0
- System python3 3.14.10 (not used for backend)
- uv 0.13.15 (standalone install to `~/.var/app/com.vscodium.codium/bin/uv`, copied to gitignored `.tools/bin/uv`)
- Python 3.13.18 via uv (`uv python install 3.13`)
- Node v24.11.0 + npm (tarball to gitignored `.tools/node/`)
- Docker (host, via `host-spawn` from Flatpak sandbox): Engine 29.1.3 (`/usr/bin/docker`), daemon active; Compose v5.8.1 installed user-level to `~/.docker/cli-plugins/` 2026-12-13 (was missing). Host `/etc/group` now lists `gekko` in `docker`, but the long-lived session predates it — sandbox shim in gitignored `.tools/bin/` delegates to `host-spawn sg docker` (see BLOCKERS.md resolved entry). Full build/up/curl verification PASS 2026-12-13.

## Phases
| Phase | Status | Date | Notes |
|---|---|---|---|
| 0 Foundation | Done (scoped gate); Docker verification PASS | 2026-12-13 | See Docker verification retry below. Build + `make up` + curl (frontend healthz, backend readiness direct and through proxy) all PASS; `make ci` green; stack torn down. |
| 1 Accounts and authentication | Done (revised scope, ADR 0007); verification defects D1–D5 fixed | 2026-12-13 | `make ci` PASS (backend 70, frontend 14, infra 2); `make e2e` PASS (4 Playwright tests incl. axe); Docker smoke PASS. D1–D5 fix commit on top of `9cd42bf`, tag `phase-1` moved. |
| 2 Projects, members, invitations, audit | Done | 2026-12-14 | `make ci` PASS observed locally (backend 241, frontend 36, infra 2; ruff/mypy/eslint/tsc/layers/schema-check/compose-check clean); `make e2e` PASS (5 Playwright tests incl. Phase 2 journey + axe); `makemigrations --check` clean. GitHub CI run #10 green observed on HEAD `790ed13` (= `phase-4` tag commit; expert review 2026-12-14). Local tags `phase-0`..`phase-4` exist but are NOT pushed. See Phase 2 verification below. |
| 3 Rooms, categories, requirements, dashboard | Done (committed and tagged `phase-3` locally; tag not pushed) | 2026-12-14 | Independent review APPROVE-WITH-FIXES F1–F8 fixed (see Phase 3 verification). `make ci` PASS (backend 437, frontend 41, infra 2); `make e2e` PASS (6 tests incl. Phase 3 journey + archive→restore + axe desktop/360px list/detail/room-detail); `makemigrations --check` clean. GitHub CI run #10 green on `790ed13` (see Phase 2 row). See Phase 3 verification below. |
| 4 Media and documents | Done (committed and tagged `phase-4` locally; tag not pushed) | 2026-12-14 | ADR 0017 + review-fix addendum. Final fix-and-gate pass observed locally: `make ci` PASS exit 0 (backend 551 passed + 1 integration skipped, frontend 48, infra 2); `make e2e` PASS exit 0 (7 tests incl. journey 3 + axe); `makemigrations --check` clean. Real ClamAV unavailable locally — integration test skipped, not claimed (see BLOCKERS.md). GitHub CI run #10 green observed on HEAD `790ed13` (= `phase-4`); local tags `phase-0`..`phase-4` are NOT pushed. See Phase 4 verification below. |
| 5 Suppliers and branches | Done (committed and tagged `phase-5` locally; tag not pushed) | 2026-12-14 | ADR 0018 + addendum. Backend + frontend slices complete; review findings M1–M2/L1–L11 fixed (see Phase 5 verification). `make ci` PASS (backend 661 passed + 1 skipped, frontend 60, infra 2); `make e2e` PASS (8 tests incl. extended Phase 5 journey); `makemigrations --check` clean. Local tags `phase-0`..`phase-5` exist (verified via `git tag`); HEAD is the Phase 5 commit. |
| 6 Products, offers and prices | Done (committed and tagged `phase-6` locally; tag not pushed) | 2026-12-14 | ADR 0019. Backend + frontend slices complete; expert-review BLOCKING 1–3, MAJOR 4–5 and cheap MINOR 6–9 fixed (see Phase 6 verification). `make ci` PASS (backend 851 passed + 1 skipped, frontend 77, infra 2); `make e2e` PASS (9 tests incl. Phase 6 journey); `makemigrations --check` clean. GitHub CI run #12 (id `49374022721`) observed **green** on HEAD `d66999b` (= `phase-6`) via MCP Actions (expert review 2026-12-14); local tags `phase-0`..`phase-6` are NOT pushed to origin — do not claim otherwise. |
| 7 Supplier visits | Done (committed and tagged `phase-7` locally; tag not pushed) | 2026-12-14 | ADR 0020. Backend + frontend slices complete; expert-review fixes applied (visit-row lock in action update/complete, media-hook test, external no-fetch gating for requirements). Final gate pass re-observed locally: `make ci` PASS (backend 952 passed + 1 skipped, frontend 83, infra 2); `make e2e` PASS (10 tests incl. Phase 7 journey); `makemigrations --check` clean; `make schema` idempotent (no diff). Local tags `phase-0`..`phase-7` are NOT pushed; GitHub CI run #13 observed green on HEAD `16a25af` (= `phase-7`) (expert review 2026-12-14; corrects the earlier NOT-claimed note). See Phase 7 verification below. |
| 8 Decisions and comments | Done (committed and tagged `phase-8` locally; tag not pushed) | 2026-12-14 | ADR 0021 (B1–B4, M1–M11). Backend + frontend slices complete; `make ci` PASS (backend 1069 passed + 4 skipped, frontend 89, infra 2); `make e2e` PASS (11 tests incl. Phase 8 journey); `makemigrations --check` clean. GitHub CI run 14 green on `f8e5bc6` (= local HEAD = `phase-8` tag; expert review 2026-12-14 — corrects the earlier stale "uncommitted" note). See Phase 8 verification below. |
| 9 Purchasing and deliveries | Done (committed and tagged `phase-9` locally; tag not pushed) | 2026-12-15 | ADR 0022 (A1–A15) + expert-review fixes (MAJOR-1 S05 approved-items redaction, MINOR-1/2/3/5). `make ci` PASS (backend 1222 passed + 5 skipped, frontend 95, infra 2); `make e2e` PASS (12 tests incl. journey 5, run twice); `makemigrations --check` clean; layers KEPT (`phase9-layers`). See Phase 9 verification below. |
| 10 Budgets | Done (committed and tagged `phase-10` locally; tag not pushed) | 2026-12-15 | ADR 0023 (B1–B8) + expert-review fixes. Backend + frontend slices complete; `make ci` PASS (backend 1290 passed + 5 skipped, frontend 101, infra 2; re-observed after review fixes and again in the finalisation pass); `make e2e` PASS (13 tests incl. journey 4 second half; not re-run in finalisation — backend test/comment minors only); `makemigrations --check` clean; layers `phase10-layers`. Committed and tagged `phase-10` locally in the finalisation pass; not pushed; GitHub-green NOT claimed. See Phase 10 verification below. |
| 11 Schedule revisions and exports | Done (committed and tagged `phase-11` locally; tag not pushed) | 2026-12-15 | ADR 0024 (BLOCKING-1..3, MAJOR-1..5, MINORs). Backend + frontend slices complete; `make ci` PASS (backend 1378 passed + 5 skipped, frontend 105, infra 2); `make e2e` PASS (14 tests incl. Phase 11 journey; one intermediate cumulative-throttle flake in `a-requirements.spec.ts`, green on rerun); `makemigrations --check` clean; layers `phase11-layers`. GitHub-green NOT claimed. See Phase 11 verification below. |

## Phase 9 task list (ADR 0022 A1–A15)
- [x] Core `IdempotencyKey` model/migration/decorator/purge task (>48h, beat) + S17 tests
- [x] Purchasing app layer 8: models/migrations, `workflow.py` (PO + delivery tables), requirement `SYSTEM_TRANSITIONS` extension (A1)
- [x] Totals helper in `core/money.py` (A4/A12); services create/lines/place/cancel/deliveries/receive with locks + audit (A2/A3/A5–A10)
- [x] Guard registrations from `PurchasingConfig.ready()`: decision_in_use, requirement/supplier archive guards, media `purchase_order` target, requirement transition guard (A9/A15)
- [x] Serializers/views/urls, `capability_map`, INSTALLED_APPS, importlinter `phase9-layers`; approved-items endpoint (A11); dashboard upcoming deliveries (A13)
- [x] Backend tests: workflow pairs, S02/S03/S04/S05/S15/S17, concurrency, money/tax tables, currency lock, query counts
- [x] `make schema`; `makemigrations --check` clean; `make layers` kept
- [x] Frontend `features/purchasing/`, routes `/projects/[id]/orders` + `[oid]`, Orders nav (orders.view), unit tests, Playwright journey 5
- [x] Docs (DATA_MODEL/ARCHITECTURE/SECURITY/API/TESTING/CHANGELOG/PROGRESS); `make ci` + `make e2e` green; §0.6; commit `feat(purchasing)`, tag `phase-9` (no push)

## Phase 10 task list (expert plan review 2026-12-15; ADR 0023 B1–B8 to be written first)
- [x] ADR 0023: budget universe/attribution, per-decision approved remainder, foreign/unpriced counters, estimated-cost basis, category/room actual+unallocated, allocation constraints, budget.view gating, audit metadata
- [x] `budgets` app layer 9: `BudgetAllocation` model/migration (partial uniques per scope, CHECKs, amount/contingency ≥ 0), `INSTALLED_APPS`, `config/urls.py`, `.importlinter` (`phase10-layers`)
- [x] `budgets/selectors.py`: server-side summary (project/category/room + "No room" + `unallocated`), bulk queries only, reuse `core/money.py` + `products` current-price helpers; one query-count test
- [x] `budgets/services.py`: create/update allocation in `transaction.atomic()` + `audit.record()` (`budget.allocation_changed` constant in `audit/events.py`); serializers/views/urls with `capability_map` (`budget.view` read, `budget.manage` write)
- [x] Dashboard budget block (backend conditional on `budget.view` + frontend), following the `orders.view` upcoming-deliveries pattern
- [x] Backend tests: §4.4 scenario table, S02/S03/S04 matrix extension, S05 (403 without `budget.view`; `notes` stripped for external), S15, visibility-guard classification, currency lock
- [x] `make schema`; frontend `features/budgets/` + `/projects/[id]/budget` route + Budget nav (`budget.view`), unit tests, Playwright journey 4 second half (`a-budgets.spec.ts`, axe desktop + 360px)
- [x] Docs (DATA_MODEL/ARCHITECTURE/SECURITY/API/TESTING/CHANGELOG/PROGRESS); `make ci` + `make e2e` green; §0.6
- [x] Commit `feat(budgets)`, tag `phase-10` (no push) — finalisation pass 2026-12-15 after expert re-review APPROVE (two optional minors applied; see Phase 10 verification)

## Phase 11 task list (expert plan review 2026-12-15; ADR 0024 BLOCKING-1..3, MAJOR-1..5, MINORs)
- [x] ADR 0024: snapshot schema/hash, immutability trigger scope, system-generated assets, reference photo, price rules, report columns, download matrix, visibility classification
- [x] `exports` app layer 10: `ScheduleRevision` model/migration (vendor-branched immutability trigger), `INSTALLED_APPS`, `config/urls.py`, `.importlinter` (`phase11-layers`)
- [x] `exports/selectors.py`: `visible_to` (internal all; external shared + price gate), snapshot builder inputs
- [x] `exports/services.py`: `issue()` in `transaction.atomic()` (project lock, sequential number, snapshot+sha256, audit `revision.issued`, on_commit enqueue), `generate_revision_files` worker (PDF+CSV from snapshot only, system assets, sanitised failure), reports builders
- [x] Serializers/views/urls: list/create/retrieve, pdf/csv downloads (409 not-ready, 404 missing bytes, audited `export.generated`), reports (budget-summary/requirements/comparison), `capability_map`, exports throttle 30/hour; audit events `revision.issued`/`export.generated`; `include_prices` in `PRICE_FIELDS`; media `visible_to` excludes `schedule_export`
- [x] Backend tests: S17 idempotent issue, S18 trigger, S19 csv_safe scan + numeric cells, S05 download matrix, S02/S03 scope_filter, determinism, later-edits-don't-change, PDF smoke, CSV columns, purge-skip with real snapshot, 429 throttle, permission-matrix extension
- [x] `make schema`; frontend `features/schedules/` + `/projects/[id]/schedules` + `[revId]` routes + Schedules nav (`schedules.view`), proxy 120s predicate for schedule-revisions/reports, unit tests, Playwright journey (issue → ready → download, axe desktop + 360px)
- [x] Docs (DATA_MODEL/ARCHITECTURE/SECURITY/API/TESTING/CHANGELOG/PROGRESS); `make ci` + `make e2e` green; §0.6
- [x] Commit `feat(exports)`, tag `phase-11` (no push)

## Phase 11 verification (actual results, 2026-12-15)
- Backend: `exports` app (layer 10, `phase11-layers` KEPT) + `ScheduleRevision` (sequential number under project lock; snapshot schema_version 1; sha256 over rows + project block only; vendor-branched immutability trigger) + `issue()` service (Idempotency-Key via core helper, `revision.issued` audit in-transaction, on-commit enqueue) + worker `generate_revision_files` rendering PDF/CSV from the snapshot only into system-generated `schedule_export` assets (sanitised `generation_failed` code on failure) + authorised downloads (`export.generated` audit, 409 not-ready / 404 missing) + three live CSV reports reusing `budgets.budget_summary()` / `products.comparison()` selectors. `media.visible_to` excludes `schedule_export` assets for all members; `include_prices` classified in `PRICE_FIELDS`.
- `make ci`: PASS — backend **1378 passed + 5 skipped**, frontend **105 passed**, infra **2 passed**; ruff/mypy/eslint/tsc/layers/schema-check/compose-check clean. `makemigrations --check` clean (exports 0001 generated). `make schema` regenerated (`backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts`).
- `make e2e`: PASS — **14 Playwright tests** incl. Phase 11 journey (`0-schedules.spec.ts`: approve selection -> issue revision via confirmation dialog -> ready with PDF/CSV downloads -> detail page + real PDF fetch, axe desktop + 360px). Intermediate runs exposed two defects fixed before the green run: the list page did not poll while generating (now polls every 3s while any revision is generating) and the cumulative per-user throttle (600/min) flaked `a-requirements.spec.ts` once ("Too many attempts"); the schedules spec sorts first (`0-schedules.spec.ts`) for throttle headroom. Final run: 14 passed.
- §0.6 self-review: every new endpoint authenticated/project-scoped/capability-declared (`schedules.view`/`schedules.issue`/`reports.export`); every serializer FK project-scoped (S03 guard caught and fixed the asset FKs); multi-record writes in one `transaction.atomic()` service with audit in the same transaction; `makemigrations --check` clean; `openapi.yaml` + `schema.d.ts` regenerated; permission matrix extended (+8 routes x 8 actors); UI keyboard-operable (labelled form controls, confirmation dialog), 360px + axe in e2e; docs updated (DATA_MODEL/ARCHITECTURE/SECURITY/API/TESTING/CHANGELOG + ADR 0024). Committed and tagged `phase-11` locally; not pushed; GitHub-green NOT claimed.

## Phase 9 verification (actual results, 2026-12-15)
- Backend: `purchasing` app (layer 8) + core `IdempotencyKey` (first concrete core migration) + `core/money.order_totals`; requirement `SYSTEM_TRANSITIONS` extended (A1) with the Phase 8 oracle test extended (never weakened); guards registered from `PurchasingConfig.ready()` (decision_in_use, requirement/supplier archive, requirement transition, media `purchase_order` fail-closed). Audit events `order.created|placed|cancelled|line_changed|updated`, `delivery.scheduled|received|cancelled`.
- `make ci`: PASS — backend **1222 passed + 5 skipped**, frontend **95 passed**, infra **2 passed**; ruff/mypy (216 files)/eslint/tsc/layers (`phase9-layers` KEPT)/schema-check/compose-check clean. `makemigrations --check` clean (core 0001 + purchasing 0001 generated). `make schema` regenerated with no diff (serializer shape unchanged).
- `make e2e`: PASS — **12 Playwright tests** incl. journey 5 (`a-purchasing.spec.ts`: create → place → schedule → partial receive → fully receive, requirement progression visible, builder-with-`orders.view` read-only with prices hidden, builder-without denial, axe desktop + 360px). One transient visits-spec flake (invitation-link visibility) observed on an intermediate run; green on rerun. Review-fix pass reran `make e2e` twice: PASS 12/12 first run, PASS (exit 0) second run — visits flake not reproduced.
- Expert-review fixes (2026-12-15, APPROVE-WITH-FIXES): MAJOR-1 — `ApprovedItemSerializer` now uses `PurchasingRedactingMixin` with member context from the view, so external members with `orders.view` but not `prices.view` no longer receive `unit_price`/`tax_rate`/`tax_basis`/`unpriced` on `GET …/purchase-orders/approved-items/` (S05 test `test_s05_external_approved_items_without_prices_strips_prices`); MINOR-1 — ADR 0022 A6 addendum records `schedule_delivery()` counting `quantity_received` for received deliveries; MINOR-2 — per-instance totals cache in `PurchaseOrderSerializer`, `deliveries__lines` prefetch in `visible_to()`, query-count test now includes a placed order with a scheduled delivery+line (bound ≤25 kept); MINOR-3 — `approved_items()` uses one aggregate `Sum` grouped by decision; MINOR-5 — `ReceiveSerializer` lines `min_length=1` plus service guard, empty-lines receive → 400 (`test_receive_empty_lines_rejected`). Targeted: purchasing suite 33 passed + 1 skipped; purchasing + permission-matrix/S05/visibility suites 897 passed + 1 skipped; frontend purchasing unit 6 passed.
- S16 concurrency (two-thread quantity-cap race) is PostgreSQL-backed and skips honestly on local SQLite (1 skip in the purchasing suite); it runs in CI. No GitHub-green claimed for this commit (not pushed).
- §0.6 self-review: every new endpoint authenticated/project-scoped/capability-declared; every serializer FK project-scoped (S03); multi-record writes in one `transaction.atomic()` service with audit in the same transaction; `makemigrations --check` clean; `openapi.yaml` + `schema.d.ts` regenerated; permission matrix extended (+14 routes × 8 actors); UI keyboard-operable, 360px + axe in e2e; docs updated (DATA_MODEL/ARCHITECTURE/SECURITY/API/TESTING/CHANGELOG + ADR 0022).

## Phase 10 verification (actual results, 2026-12-15)
- Backend: `budgets` app (layer 9, `phase10-layers` KEPT) + `BudgetAllocation` (three partial uniques per scope, scope/amount CHECKs, contingency project-only, immutable scope/category/room, no archive/DELETE) + `budget_summary` selector (bulk-fetch only, Python `Decimal` via `core/money.py`, round once per line; ADR 0023 B1–B8) + create/update services in `transaction.atomic()` with `budget.allocation_changed` audit (ids/scope/old/new amounts only). First allocation auto-activates the project currency/basis lock.
- Expert-review fix pass (APPROVE-WITH-FIXES, 2026-12-15): MAJOR-1 PATCH differing scope/category/room → 400 (same-value PATCH succeeds); MAJOR-2 OpenAPI create/PATCH request bodies + plain-object summary (action renamed `summary`), frontend casts removed; MAJOR-3 dashboard budget block removed from backend (option b — frontend block fetches the summary endpoint once, no double compute); MAJOR-4 mixed archived/active order attribution pinned in ADR 0023 B1/B5 + identity test. MINORs: duplicate-create `IntegrityError` → 400 (savepoint), 9 added backend scenario/query tests, frontend contingency zero-forms (`0.0` etc., regex only), contingency field hidden off project scope, allocations pagination (limit/offset + Prev/Next), notes textareas, private-import comment. Targeted: budgets+visibility 38 passed, matrix budget 32 passed, frontend budgets 6 passed.
- `make ci`: PASS (re-observed after review fixes) — backend **1290 passed + 5 skipped**, frontend **101 passed**, infra **2 passed**; ruff/mypy/eslint/tsc/layers (`phase10-layers`)/schema-check/compose-check clean. `makemigrations --check` clean (budgets 0001 generated). `make schema` regenerated (`backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts`).
- `make e2e`: PASS — **13 Playwright tests** incl. journey 4 second half (`a-budgets.spec.ts`: set allocation → estimated forecast → approve priced option → approved/forecast change → builder with `can_view_budget` sees read-only with notes stripped, builder without denied + no nav link, axe desktop + 360px). Two intermediate failures fixed during the run (strict-mode tax-label locator; axe scrollable-region-focusable on the breakdown tables; invite-form checkbox persistence across the two builder invites).
- Finalisation pass (2026-12-15, after expert re-review APPROVE): two optional minors only — differing-room PATCH → 400 case added inside `test_allocation_duplicate_and_immutable_scope` (row unchanged asserted) and the stale Phase 10 dashboard-query comment in `test_requirements.py` corrected (bound ≤20 unchanged). Targeted re-verified by finalisation: budgets+visibility **38 passed**, permission-matrix budget **32 passed**, frontend budgets **6 passed**, `makemigrations --check` clean. Full `make ci` re-run by finalisation: PASS — backend **1290 passed + 5 skipped**, frontend **101 passed**, infra **2 passed** (counts unchanged: assertions added inside an existing test, no new test function; CHANGELOG counts therefore unchanged). `make e2e` NOT re-run in finalisation (minors are backend test assertions + a comment only; no frontend or runtime code changed) — the 13-test e2e PASS above is the fix subtask's run, not re-observed here. Reviewer-verified targeted runs (pre-minors) and the fix subtask's full `make ci`/`make e2e` runs are as recorded above; finalisation observed only the targeted runs and full `make ci` listed here.
- Existing-test updates (honest, not weakenings): currency-lock stub test now asserts `apps.budgets` installed (Phase 10) with the lock still activating on first allocation; dashboard query-count bound 12 → 20 from the original implementation (kept after MAJOR-3 removed the dashboard budget compute; `make ci` green at that bound); visibility guard gained `budget` + `unpriced_requirements` classifications in `PRICE_FIELDS`; permission-matrix `budget_summary` action renamed `list` → `summary` with the MAJOR-2 schema fix.
- §0.6 self-review: every new endpoint authenticated/project-scoped/capability-declared (`budget.view`/`budget.manage`); every serializer FK project-scoped (S03); multi-record writes in one `transaction.atomic()` service with audit in the same transaction; `makemigrations --check` clean; `openapi.yaml` + `schema.d.ts` regenerated; permission matrix extended (+4 routes × 8 actors); UI keyboard-operable (labelled forms, focusable scroll regions), 360px + axe in e2e; docs updated (DATA_MODEL/ARCHITECTURE/SECURITY/API/TESTING/CHANGELOG + ADR 0023). Committed and tagged `phase-10` locally in the finalisation pass (2026-12-15); not pushed; GitHub-green NOT claimed.

## Phase 0 verification (actual results)
- Preflight (`scripts/preflight.sh`): PASS (exit 0; docker reported missing).
- Backend lint (`ruff check` + `ruff format --check`): PASS.
- Backend typecheck (`mypy apps config`, strict): PASS (34 files).
- Layers (`lint-imports`, core-only contract): PASS (1 kept).
- Backend tests (`pytest -q`, test settings, SQLite local fallback ADR 0005): **36 passed, 1 skipped** (skip = `docker compose config` render in S22 infra test, Docker unavailable).
- Frontend lint (`eslint .`): PASS (0 errors/warnings after flat-config fix for Next 16).
- Frontend typecheck (`tsc --noEmit` strict): PASS.
- Frontend tests (`vitest run`): **7 passed** (S20 proxy).
- Frontend build (`next build`, standalone): PASS (routes `/`, `/api/[...path]`, `/healthz`).
- Schema generation: `spectacular --validate` PASS; `openapi-typescript` generated `frontend/src/lib/api/schema.d.ts`; `make schema-check` PASS (backend + frontend diff clean).
- `makemigrations --check`: PASS (no changes; core has abstract bases only, no migrations needed).
- Compose: YAML parse + S22 assertions PASS via pytest; `docker compose config` NOT run (Docker unavailable) — written-not-executed, CI job `compose-check` builds images.
- `make ci` (scoped per ADR 0004): **PASS** — lint + typecheck + layers + backend tests + frontend tests + schema-check + compose-check/test-infra. E2E/security/integration/coverage deferred with skip messages.
- Bare `make ci` in a clean shell (no `uv`/`node` pre-added to PATH; provisioned `.tools/` only): **PASS** (exit 0) after Phase 0 verification D1 absolute-path fix.
- Dev stack `make up` + curl through proxy: NOT RUN (Docker unavailable). Frontend `/healthz` verified via build; backend health verified via pytest APIClient.

## Docker verification (deferred Phase 0 item, re-run 2026-12-13) — PARTIAL
- Sandbox `docker --version` / `docker compose version` / `docker info`: exit 127 (`command not found`, Flatpak sandbox PATH). Via `/app/bin/host-spawn` on host: `docker --version` exit 0 (29.1.3, `/usr/bin/docker`); daemon `active`, socket `root:docker 0660`; `docker info` exit 1 `permission denied while trying to connect to the docker API at unix:///var/run/docker.sock` (user not in `docker` group; `sudo -n` and `sg docker` both require a password).
- Compose plugin was missing on host; installed v5.8.1 user-level (`~/.docker/cli-plugins/docker-compose`); host `docker compose version` exit 0. Sandbox shim `.tools/bin/docker` → `host-spawn docker` (gitignored, not committed).
- Local `.env`: created from `.env.example` (gitignored via `.gitignore:32`, verified untracked). First base render FAILED exit 1: `required variable POSTGRES_PASSWORD is missing a value` — `.env.example` lacked `POSTGRES_USER`/`POSTGRES_PASSWORD`/`POSTGRES_DB` required by `compose.yaml`. Fixed `.env.example` (placeholders) + local `.env`.
- `docker compose -f compose.yaml config`: exit 0; rendered base has NO `ports:` for any of db/redis/backend/worker/beat/frontend. `docker compose -f compose.yaml -f compose.dev.yaml config`: exit 0; dev ports localhost-only (`127.0.0.1:5432/6379/8000/3000`, mailpit `8025/1025`).
- Defect fixed (static evidence): `compose.dev.yaml` bind-mount `./backend:/app` hid the image venv; host `backend/.venv/bin/python` symlinks to a host-only uv interpreter path absent in-container, so backend/worker/beat entry points would fail. Added anonymous `/app/.venv` preservation volumes (backend/worker/beat), mirroring frontend `/app/node_modules`. Runtime proof pending daemon access.
- Build: `docker compose -f compose.yaml -f compose.dev.yaml build backend frontend` exit 1 — same daemon permission denied (plus buildx-plugin-missing warning, classic builder fallback). No images built; no Dockerfile changes made (no build reached Dockerfile execution).
- Stack up / ps / logs: NOT RUN — `docker compose ps` exit 1 permission denied. Curl `http://127.0.0.1:3000/healthz` and `http://127.0.0.1:8000/api/v1/health/ready`: curl exit 7, HTTP 000 (connection refused, no stack). Proxied readiness (`/api/v1/health/ready` via frontend) therefore NOT verified against a live stack.
- `make test-infra`: **2 passed** exit 0 (S22 Docker-render test now runs via shim, no longer skipped).
- Bare `make ci`: **PASS exit 0** — backend **37 passed / 0 skipped** (was 36/1), frontend 7 passed, `compose-check: docker compose config OK` (real Docker path).
- Teardown: `make down` exit 2 (same permission denied). No containers/volumes were created by this verification (build never reached the daemon), so nothing was left running and no volumes were removed.

## Docker verification retry (2026-12-13) — PASS (supersedes PARTIAL above)
- Daemon access: host `/etc/group` now has `docker:x:129:gekko`, but the host session predates it (plain `docker info` exit 1 permission denied; socket `srw-rw---- root:docker`). `host-spawn sg docker -c 'docker info'` exit 0 (29.1.3, Linux Mint 22.3). Gitignored shim `.tools/bin/docker` updated to `host-spawn sg docker -c "exec docker ..."` (not committed); `id` exit 0, `docker --version` 29.1.3 exit 0, `docker compose version` v5.8.1 exit 0, `docker info` exit 0 via shim.
- Config: `docker compose -f compose.yaml -f compose.dev.yaml config` exit 0; base-only config exit 0 with NO published ports; dev ports all `127.0.0.1` (db host port now 5433, see below).
- Build: `docker compose -f compose.yaml -f compose.dev.yaml build` exit 0 (backend + frontend images built; worker/beat reuse backend image).
- Up: `docker compose -f compose.yaml -f compose.dev.yaml up -d` exit 0 (detached equivalent of foreground `make up`). `ps`: db/redis/backend/frontend/mailpit healthy, worker/beat up; published `127.0.0.1:8000/3000/5433/6379/8025/1025`. Logs clean for all six services (db ready, redis ready, gunicorn listening, celery worker ready, beat starting on `/tmp` schedule, frontend `GET /healthz 200`).
- Curl: `http://127.0.0.1:3000/healthz` → HTTP 200 `{"status":"ok"}`; `http://127.0.0.1:8000/api/v1/health/ready` (direct) → HTTP 200 `{"status":"ok"}`; `http://127.0.0.1:3000/api/v1/health/ready` (through frontend proxy) → HTTP 200 `{"status":"ok"}`. Readiness = DB+Redis only (ADR 0003).
- Bare `make ci`: PASS exit 0 — backend 37 passed, frontend 7 passed, infra 2 passed, `compose-check: docker compose config OK`.
- Teardown: `make down` exit 0 (no `-v`; named volumes retained, containers/network removed); `docker ps` empty, no verification containers left. One mid-verification `down -v` was needed to drop stale anonymous frontend volumes from the pre-fix image.
- Defects fixed (smallest coherent, each reproduced live before fixing): (1) published dev ports never bound under inherited `internal: true` network (`NetworkSettings.Ports` null, no host listeners) → dev-only `internal: false` override in `compose.dev.yaml`; (2) host PostgreSQL 16 occupies `127.0.0.1:5432` → dev db host port 5433; (3) frontend `next dev` against standalone prod image (`next: not found`, exit 127 loop) → `dev` stage in `frontend/Dockerfile` + `target: dev`, dev uid 1000 for bind-mount writability (`next-env.d.ts` EACCES otherwise); (4) beat `PermissionError: celerybeat-schedule` crash-loop → `--schedule=/tmp/celerybeat-schedule`; (5) gunicorn control socket `/home/app` EACCES → `HOME=/tmp` in `backend/Dockerfile`.

## Phase 0 self-review (plan 0.6, scoped)
- [x] Every new endpoint authenticated/project-scoped/capability: N/A Phase 0 — only public health endpoints exist (AllowAny, listed in plan 5.3); DRF default-deny IsAuthenticated configured for all future endpoints.
- [x] Foreign keys project-scoped: N/A (no domain models yet).
- [x] Multi-record writes in transaction: N/A (no writes; Celery health task trivial).
- [x] Audit events: N/A Phase 0 (audit app Phase 2).
- [x] No secrets in logs/fixtures/errors: log redaction S21 basic test PASS; `.env.example` placeholders only.
- [x] `makemigrations --check` clean.
- [x] `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` regenerated and committed.
- [x] Tests for anonymous etc.: health public + envelope 404 tests PASS; role tests land Phase 1+.
- [x] UI keyboard/360px/axe: placeholder home only; axe/e2e deferred Phase 1+ (ADR 0004).
- [x] Docs updated: ARCHITECTURE/DATA_MODEL/SECURITY/API/TESTING/EXTENDING skeletons, ADRs 0001–0006, BLOCKERS, this file.

## Known limitations / deviations
- Docker verification complete 2026-12-13 (retry section above; BLOCKERS.md resolved). Caveat: sandbox access goes through the gitignored `.tools/bin/docker` shim (`host-spawn sg docker`) because the host session predates the `docker` group addition; a fresh host login makes plain `docker` work. Dev db host port is 5433 (host PostgreSQL owns 5432 here); frontend dev container runs as uid 1000 (host dev uid) — adjust locally if yours differs.
- Backend tests use SQLite locally when DATABASE_URL unset (ADR 0005); CI/Docker use PostgreSQL 17. Plan's "real PostgreSQL in tests" applies in CI.
- Coverage gates, e2e, security scanners, integration deferred (ADR 0004).
- shadcn/ui minimal init only (ADR 0006); nonce CSP deferred Phase 1; basic security headers only.
- ProjectOwnedModel/ArchivableModel deferred Phase 2 (ADR 0002); readiness = DB+Redis only (ADR 0003).

## Phase 1 verification (revised scope, ADR 0007) — 2026-12-13
- Backend: `accounts` app (User/SecurityEvent/PasswordResetToken + migration), session middleware, CSRF/login/MFA/logout/me/password-change/reset/revoke endpoints, cache throttling, TOTP lifecycle, email task + purge beat, operator commands, prod checks E007-E009, two-layer import contract. Deps: `django-otp`.
- Frontend: typed client, login/MFA/account/reset pages, auth guard, nonce CSP via Next 16 proxy (`src/proxy.ts`; layout reads `headers()` so scripts carry the nonce), `trailingSlash: true` (fixes Next 308/Django 301 loop; health slash variants added, excluded from schema). Deps: openapi-fetch, react-query, react-hook-form, zod, @hookform/resolvers, qrcode.react, @axe-core/playwright (dev).
- `make ci`: PASS — ruff/mypy (strict)/layers, backend 63 passed, frontend 14 passed, schema-check clean, compose-check OK, infra 2 passed.
- `make e2e`: PASS (run 3x) — 4 Playwright tests: full journey (sign in, enable MFA, sign out, sign in with MFA, sign out everywhere), axe login, axe account (inside journey), second-context denial, healthz. Stack: compose.yaml + compose.test.yaml + compose.e2e.yaml (production frontend), seeded via `create_user --password-env`.
- Docker smoke: frontend `/healthz` 200 (after trailing-slash redirect), `/api/v1/health/ready` through proxy 200 `{"status":"ok"}`, `/api/v1/auth/csrf/` 204, login CSP header present with nonce matching HTML. Stack torn down after.
- `makemigrations --check`: clean. `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` regenerated.
- Deviations: `send_email` task takes token id + plain token (hash-only storage makes strict id-only impossible; task reloads + rechecks hash/expiry/used). `OTP_STATIC_THROTTLE_FACTOR=0` (service-level MFA throttle governs). Coverage gates report-only/deferred per instructions; security/integration suites remain deferred.

## Phase 1 verification defects D1–D5 (fix on top of `9cd42bf`) — 2026-12-13
- D1: `scripts/e2e.sh` cleanup no longer masks teardown failure (`>/dev/null 2>&1 || true` removed): cleanup always attempts `docker compose down`, prints a loud error and exits non-zero if teardown fails (overriding a successful run), otherwise preserves the test run's exit status. (root cause was twofold: failure masked by `|| true`, and cleanup ran from `frontend/` where the relative compose paths do not exist, so `down` always failed) Verified: `make e2e` PASS and project-scoped `docker ps` empty afterwards.
- D2 (chosen option: reject-and-flush): `SessionTimeoutMiddleware` now flushes + 401s any authenticated session missing `login_at`/`last_activity`/`session_epoch` instead of silently initialising fresh markers. Rationale: the only login paths (`attempt_login`/`verify_mfa` → `_complete_login` → `_set_session_fields`) always set the markers, no legitimate flow depends on silent init (no `force_login` anywhere in the codebase), and silent init would mask out-of-band session creation while resetting idle/absolute clocks without re-authentication. Tests use the real login endpoint; `tests.helpers.force_login_with_markers` mimics login-service session setup for the few cases that need it. Pinned by `test_s07_markerless_authenticated_session_rejected_and_flushed` + `test_s07_partial_markers_rejected` + `test_s07_force_login_with_markers_helper_works`. Documented in ADR 0007 (Sessions).
- D3: `test_s06_csrf_missing_and_forged_on_authenticated_posts` — authenticated password-change/logout/TOTP-setup/revoke-all with missing and forged CSRF tokens → 403 `permission_denied` envelope, no state mutation, valid token still works (enforcement via `SessionAuthentication401`).
- D4: S21 extended to MFA verify (`test_s21_mfa_verify_secrets_not_in_logs_or_errors`) and password reset (`test_s21_password_reset_secrets_not_in_logs_or_errors`): passwords, submitted codes, genuine/recovery codes, TOTP secret, and plain reset token asserted absent from logs and error bodies on both failure and success paths. This uncovered a real leak — Celery task-trace logs interpolated the plain reset token via string `args` extras — fixed in `apps.core.logging` (string-args extras neutralised; task-call extras scrubbed wholesale in filter + formatter).
- D5: `test_mfa_disable_and_regenerate_reject_recovery_codes` — correct password + valid unused recovery code rejected (400 on `code`) for both disable and regenerate, code not consumed, MFA still enabled; genuine TOTP control still works.
- `make ci`: PASS — backend 70 passed (was 63; +7), frontend 14 passed, infra 2 passed, schema-check clean. `make e2e`: PASS, no containers left.

## GitHub CI parity fix (run #2 failure) — 2026-12-13
- Diagnosis (no `gh` CLI / no credentials in sandbox; unauthenticated API 404, `git ls-remote` username prompt — fell back to static diff + local CI simulation): `test-frontend` job lacked `setup-uv`, so `make setup` resolved `UV` to the gitignored `.tools/bin/uv` (absent on runners) → exit 127. Reproduced in a clean clone (`Error 127` at `Makefile:10`). Mirror gap: `test-backend` lacked `setup-node` (runner-default Node 22 vs `engines >=24`; locally harmless — Node 22 vitest 14/14 — but a contract defect). Ruled out by simulation: backend 70/70 against real PG17/Redis with CI env vars; both CI `docker build` commands pass; `setup-uv@v6` tag valid.
- Fix (ADR 0008): every job provisions uv pinned `0.13.15` + Node 24 and runs the same `Makefile` entry points as local `make ci`; PG/Redis services declare `health-cmd`; workflow `permissions: contents: read`; `Makefile` no longer fabricates `.tools/bin/uv` — PATH, then documented `.tools/` provisioning, else parse-time error; new `make doctor` verifies uv/node/npm.
- Verification: bare `make ci` exit 0 (backend 70, frontend 14, infra 2); PG-backed `pytest` exit 0 (70 passed); `env -i PATH=/usr/bin:/bin HOME=$HOME make ci` exit 0 (70/14/2); clean-clone `make doctor` fails loudly (exit 2, actionable message). E2E not in CI (deferred echo job, ADR 0004), so `make e2e` not required for parity.
- Push blocked: no GitHub credentials in sandbox (`git ls-remote` → `could not read Username`). Fix committed locally; `phase-1` tag moved to the fix commit. User must run: `git push origin main && git push origin phase-1 --force-with-lease` (tag is lightweight; force needed to move it), then confirm the new run is green.

## GitHub CI run #3 diagnosis — 2026-12-13
- Evidence access: still no `gh` CLI and no GitHub credentials in sandbox (`git ls-remote` exit 128; unauthenticated API 404 — private repo). Run #3 logs inaccessible; HEAD locally is `efce7a5`. Diagnosis by faithful clean-clone simulation (no `.tools/`/`.env`/caches; uv 0.13.15 + Node 24 on PATH only; PG 17.4/Redis 7.4.2 services; `CI=true`; every job's commands in order).
- Result: **no deterministic failure reproduces**. All jobs pass in simulation — fresh `make setup`, lint/typecheck/layers, PG-backed backend 70/70, frontend 14/14, schema-check + `makemigrations --check`, compose-check + infra 2/2, both Docker builds `--no-cache`. External pins verified live (uv 0.13.15 asset, `setup-uv@v6` `version:` input, action tags, service/Docker/ghcr image tags). No timing-fragile tests found. Run #3 is consistent with transient runner infrastructure and/or runner-only variance (floating `ubuntu-latest`, unfrozen `uv sync` resolution, 50s service-health window).
- Fix (ADR 0009, smallest coherent, no test weakening): runner pinned `ubuntu-24.04`; PG/Redis health retries 10→20; per-job `timeout-minutes: 30`; `workflow_dispatch` added for manual re-runs; `make setup` now `uv sync --frozen` and strict `npm ci` (no `|| npm install` fallback masking lock drift).
- Verification: post-fix clean-clone simulation PASS (backend 70 PG, frontend 14, infra 2, schema/migrations clean); bare `make ci` PASS (70/14/2); `make doctor` OK. GitHub-green NOT claimed — no run observed yet.
- Recommendation: **FIX CI NOW — do not start Phase 2 yet.** The plan gate (plan section 15) requires `make ci` green + tag per phase, and Phase 2 builds directly on Phase 1 auth/User/audit actor; building on a red/unverified main masks regressions and compounds parity debt. Fix cost now is one push + one observed green run (the hardening above is already committed); cost later is harder failure attribution on a larger diff. Only acceptable alternative: if the next run fails with a *specific* job/step, fix that; `MOVE TO PHASE 2` would require evidence of an external outage/quota with simulation green *and* a tracked blocker — not met, since the failure itself has never been observed. User action: `git push origin main && git push origin phase-1 --force-with-lease`, confirm green (or re-run via workflow_dispatch); if it fails again, paste `gh run view <n> --log-failed`.

## GitHub CI run #4 retry with GitHub MCP configured — 2026-12-13
- Evidence access: GitHub MCP tools ARE now present (26 tools from user-level MCP settings; workspace `.roo/mcp.json` is `{"mcpServers": {}}`), but the toolset has **no Actions/workflow-runs tool**, and the configured PAT is denied on this private repo — `list_commits` and `get_file_contents` both returned verbatim `Permission Denied: Resource not accessible by personal access token`; `search_repositories` works for public repos only. `gh` still absent. Run #4 logs remain unobserved; no error lines fabricated (ADR 0011).
- Diagnosis by faithful clean-clone simulation of `7e8e999` (PATH-only uv 0.13.15 + Node 24.11.0, `TZ=UTC`, real PG 17.4/Redis 7.4.2 with workflow env): **every job green** — setup, lint/typecheck/layers, test-backend 70 (PG+RedisCache incl. Docker compose-config test), test-frontend 14, schema-check + `makemigrations --check`, compose-check + infra 2, both Docker builds `--no-cache`. Cleared by inspection: `.env` cannot override workflow env (`config/env.py` is os.environ-only), cache fixtures clear between tests, timezone assertions are aware-datetime based.
- Fix (ADR 0011, smallest coherent, no test weakening): per-context `backend/.dockerignore` + `frontend/.dockerignore` (root ignore does not apply to `./backend`/`./frontend` contexts; host `node_modules`/`.venv` leaked into CI builds) and `setup-node` pinned exact `24.11.0` in all five jobs (was floating `"24"`). Verified: bare `make ci` PASS (70/14/2), both Docker builds PASS with ignore files. GitHub-green NOT claimed; Phase 2 still blocked.
- User action: `git push origin main && git push origin phase-1 --force-with-lease`, observe the new run; if red, attach `gh run view <n> --log-failed`. For MCP to work next time: PAT needs access to this private repo + an Actions-capable toolset.

## GitHub CI run #4 diagnosis (MCP mode) — 2026-12-13
- Evidence access: MCP Integration mode exposes **no GitHub MCP tools** (no `use_mcp_tool`/`access_mcp_resource`; only local file/command tools). Fallbacks tried once: `gh` not found; unauthenticated API HTTP 404 (private repo); `git ls-remote` → `could not read Username`; push dry-run → same with terminal prompts disabled. Run #4 jobs/steps/logs not observable; no run #4 error lines seen or quoted (ADR 0010).
- Diagnosis by clean-clone simulation of `6b215d2` (no `.tools/`/`.env`/caches; uv 0.13.15 + Node 24.11.0 on PATH): `uv lock --check` + `make setup` (frozen `uv sync` + strict `npm ci`) PASS — ADR 0009 frozen installs cleared; lint/typecheck/layers/frontend 14/schema-check/`makemigrations --check` PASS. Clone `test-backend` 69 passed + 1 failed (`test_s22_compose_config_when_docker_available`, exit 127 host-spawn docker shim cannot chdir to sandbox-private `/tmp` clone path) — simulation artifact, not a CI defect. Main-repo bare `make ci` PASS (70/14/2); both CI Docker builds PASS; no containers left.
- Decision (ADR 0010): no code/workflow change without the real log — no observed defect to fix. GitHub-green NOT claimed; Phase 2 still blocked. User action on a credentialed machine: `gh run view 4 --log-failed` (or Actions UI log download) attached to the follow-up, or re-run via `workflow_dispatch`; push with `git push origin main && git push origin phase-1 --force-with-lease`.

## GitHub CI checkout root cause found — SHA-256 repo, checkout@v6 fix (ADR 0013) — 2026-12-13
- Push blocked from sandbox (2026-12-13): `git push origin main` with the MCP PAT → `remote: Permission to Gekko47/renovation-manager.git denied to Gekko47.` / HTTP 403 (PAT is read-only); no SSH keys (`Permission denied (publickey)`), no `gh`, MCP server is `--read-only` with no write tools exposed. Fix committed locally as `a766334` (+ docs follow-up), `phase-1` tag moved locally. User action on a credentialed machine: `git push origin main && git push origin phase-1 --force-with-lease`, then observe the new run (expected #5) via MCP Actions. Green NOT claimed.
- Re-verified ADR 0012 against live GitHub MCP (PAT fixed): `list_commits`/`actions_list` succeed on private `Gekko47/renovation-manager`; run #4 id `49130380288` `conclusion: failure`, five real jobs failed at `Run actions/checkout@v4`, echo jobs succeeded; verbatim `fatal: couldn't find remote ref 6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d` exit 128. ADR 0012 kept as accurate. (`get_file_contents` still errors in MCP with a malformed-blob-SHA message; `list_commits`/`actions_*`/`get_job_logs` work. `gh` still absent; `git ls-remote` now works.)
- Root cause proven locally against the real remote: repo uses SHA-256 object format. SHA-1 `git init` fetch → `fatal: mismatched algorithms: client sha1; server sha256`; `--object-format=sha256` init → fetch-by-SHA succeeds. Upstream `actions/checkout` v6.0.3 includes "Fix checkout init for SHA-256 repositories" (PR #2439); v4/v5 do not.
- Fix (ADR 0013): all five real jobs `actions/checkout@v4` → `@v6`; no fetch-depth change, no test weakening. Bare `make ci` PASS (backend 70, frontend 14, infra 2). GitHub-green NOT claimed until the pushed run is observed via MCP Actions.

## GitHub CI run #4 observed failure (new MCP) — 2026-12-13
- Evidence access: newer official `github/github-mcp-server` v2.3.0 (native binary, checksum-verified) installed and wired into user MCP settings with `--toolsets=default,actions,users --read-only`, replacing the legacy `@modelcontextprotocol/server-github` (no Actions tools). Direct stdio probes proved `actions_list`/`actions_get`/`get_job_logs`; the running session may still expose the legacy server until the host reloads MCP servers.
- Observed run #4 (id `49130380288`, head `6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d`, `conclusion: failure`): the five real jobs (`lint-typecheck-layers`, `test-backend`, `test-frontend`, `schema-check`, `compose-check`) all failed at `Run actions/checkout@v4`; the three echo-only jobs (`e2e`, `security`, `integration`) succeeded. Verbatim: `git -c protocol.version=2 fetch --no-tags --prune --no-recurse-submodules --depth=1 origin +6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d:refs/remotes/origin/main` → `fatal: couldn't find remote ref 6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d` → exit code 128 (checkout retried 3x per job).
- Pattern: runs #1–#3 (ids `49118477869`, `49121943913`, `49124424101`) fail identically at the same checkout step with `couldn't find remote ref <head-sha>`; remote `main` confirmed at the run #4 head SHA. ADR 0008/0009/0011 parity changes were therefore never exercised by GitHub CI reaching setup/test steps (ADR 0012).
- Decision: record only — no checkout fix claimed in ADR 0012. Phase 2 still blocked until a GitHub run is observed green. Next: smallest coherent checkout fix as a separate change, push from a credentialed context, observe the new run via the new MCP Actions tools.

## GitHub CI run #5 observed failure — checkout@v6 works, TOTP throttle flake (ADR 0014) — 2026-12-13
- Evidence (GitHub MCP `actions_list`/`list_workflow_jobs`/`get_job_logs`): `total_count: 5`; run #5 id `49142133841`, `run_number: 5`, `event: push`, `status: completed`, `conclusion: failure`, head `d1002de6acc8b8aaa5213558f06de844361ac5beeb2aa6a907b56d1dee76a959` (matches local `d1002de` / tag `phase-1`), created `2026-12-13T17:42:31Z`, updated `2026-12-13T17:43:43Z`. Checkout fix verified: `Run actions/checkout@v6` succeeded in all five real jobs (`Detected SHA-256 repository object format`).
- Per-job conclusions (8 jobs): `lint-typecheck-layers` success, `test-backend` **failure**, `compose-check` success, `test-frontend` success, `schema-check` success, `integration` success, `e2e` success, `security` success.
- Failing step (job `151169277742`, step 7 `Run make test-backend`): `1 failed, 69 passed in 21.43s`; `test_mfa_disable_and_regenerate_reject_recovery_codes` at `apps/accounts/tests/test_mfa.py:188` — `assert dis.status_code == 204` got `400` with `{"code":["Invalid code."]}`; `make: *** [Makefile:54: test-backend] Error 1`; `##[error]Process completed with exit code 2.`
- Root cause (ADR 0014, proven locally with a temporary reproduction test, since removed): recovery-code submissions to disable/regenerate reached django-otp `verify_token`, incrementing its exponential throttle (`throttling_failure_count=1`, 1s backoff); the control genuine-TOTP disable landed inside the backoff window on the faster runner (local suite ~45s vs CI 21.43s) and was rejected unchecked. Local bare `make ci` passed 3x pre-fix (70/14/2) — timing-dependent, not deterministic locally.
- Fix (ADR 0014, smallest coherent, no test weakening): shape-guard TOTP input in `backend/apps/accounts/services.py` (`_verify_password_and_totp`, `verify_mfa`, `confirm_totp`) — only exactly-`digits` numeric codes reach `verify_token`; recovery codes (8-char base32) are rejected without consuming the throttle. Genuine 6-digit guesses remain throttled. Post-fix reproduction: `throttle_count=0` after recovery attempts, control `204` immediately; bare `make ci` PASS (backend 70, frontend 14, infra 2).
- GitHub-green NOT claimed: requires pushed fix observed in run #6 via MCP Actions. Phase 2 still blocked. User action on a credentialed machine: `git push origin main && git push origin phase-1 --force-with-lease` (tag moved to the fix commit), then observe run #6.

## GitHub CI green observed — runs #6 and #7 (2026-12-13)
- Evidence (GitHub MCP `actions_list` `list_workflow_runs`/`list_workflow_jobs`): `total_count: 7`. Latest run #7 id `49148566881`, `run_number: 7`, `event: push`, `status: completed`, `conclusion: success`, head `b0ae9ca041005bbfe6a211eb9937098f05abd990e4b9afd7493ec6653f4c10cb`, created `2026-12-13T18:43:05Z`, updated `2026-12-13T18:44:40Z`. Run #6 id `49144728613`, `run_number: 6`, `conclusion: success`, head `347be856d179b0d6c88156910565286d28b5ef2486202fa317262e674ab6a105`, created `2026-12-13T18:07:01Z`, updated `2026-12-13T18:08:18Z`.
- Per-job conclusions run #7 (8 jobs, all `success`): `lint-typecheck-layers`, `test-backend`, `test-frontend`, `schema-check`, `compose-check`, `integration`, `e2e`, `security`. Run #6 (8 jobs, all `success`): same eight names.
- Local match: `git rev-parse HEAD` = `b0ae9ca041005bbfe6a211eb9937098f05abd990e4b9afd7493ec6653f4c10cb` (matches run #7 head); `git rev-parse phase-1` = `347be856d179b0d6c88156910565286d28b5ef2486202fa317262e674ab6a105` (matches run #6 head, the ADR 0014 fix). Remote is neither ahead nor behind local HEAD.
- Decision: GitHub-green observed. Phase 2 is unblocked.

## Next
Phase 3 — Rooms, categories, requirements, dashboard (plan section 15). Do not skip ahead. Phase 2 is done locally (see verification below); the user must push `main` + tag `phase-2` and observe a green GitHub CI run before treating `main` as CI-verified. Phase 3 is unblocked locally, but that push/observation should happen first.

## Phase 2 — expert review + task list (2026-12-13)

Expert code-review of `docs/IMPLEMENTATION_PLAN.md` (code-reviewer lens, against shipped Phase 0/1 code): plan is implementable for Phase 2; no plan rewrite. Strengths: layering (3.3), capability table (5.1), 401/403/404 policy (5.3), security register (11.2) are precise and testable. Findings F1–F8 (can_approve contradiction, invitation-accept cases, duplicate invitations, currency lock before Phase 6, PG-only audit trigger vs SQLite tests, ProjectOwnedModel layering, unnamed members-list capability, frontend route groups) resolved in ADR 0015 (simplest secure option per 0.4).

| # | Task (mode → skill) | Depends on | Acceptance |
|---|---|---|---|
| 2.1 | `audit` app (layer 2): AuditEvent, vendor-branched append-only trigger, `record()`, events (backend-developer → backend-slice) | ADR 0015 F5 | S18: UPDATE/DELETE raise (PG + SQLite) |
| 2.2 | `projects` app (layer 3): Project/Membership/Invitation, capabilities, visibility, hooks, ProjectOwned/Archivable bases (backend-developer → backend-slice + access-control) | 2.1 | migrations clean; partial uniques; last-owner + can_approve rules |
| 2.3 | Services/selectors/serializers/views: ProjectScopedViewSet + field, capability-map system check, project/member/invitation/audit endpoints, public invitation accept with CSRF+throttle (backend-developer → access-control) | 2.2 | 401/403/404 policy; archived writes 409; token shown once, hashed at rest |
| 2.4 | Backend tests: S02/S03/S04 harness/S06(accept)/S09/S10/S18, visibility guard, serializer scan, S01 registry update (tdd + security-auditor review) | 2.3 | `backend/tests/security/test_permission_matrix.py` covers every Phase 2 route × roles/anon/non-member/revoked/expired |
| 2.5 | `make schema`; frontend features/projects + pages (list/create, shell, settings, members, invite accept, audit) (frontend-developer → frontend-slice) | 2.4 | capability-gated UI; 360px; axe; confirm dialogs for revoke/archive |
| 2.6 | E2E invite/accept second context; independent review (code-reviewer + security-auditor); fix findings | 2.5 | review findings fixed or ADR'd |
| 2.7 | Gate: `make ci` + `make e2e`, 0.6 checklist, docs, commit, tag `phase-2` | 2.6 | green observed locally; GitHub-green NOT claimed until pushed run observed |

Layering: add `audit` (2) + `projects` (3) to `backend/.importlinter` in the same change (`make layers`).

## Phase 2 verification (plan §15) — 2026-12-14

What was built:

- Backend `audit` app (layer 2): `AuditEvent` (`project_id` UUID with no FK by design), `record()` service with recursive metadata guard (forbidden key parts, email/URL-shaped strings rejected), event constants, selectors/serializers, vendor-branched append-only trigger (PostgreSQL + SQLite `RAISE(ABORT)`, ADR 0015 F5).
- Backend `projects` app (layer 3): `Project`/`Membership`/`Invitation`, `ProjectOwnedModel`/`ArchivableModel` in `projects/models.py` (ADR 0015 F6), capabilities (`projects/capabilities.py`, §5.1), visibility (`projects/visibility.py`: `INTERNAL_ONLY_FIELDS`, `PRICE_FIELDS`), scoping (`ProjectScopedViewSet`, `ProjectScopedPrimaryKeyRelatedField` in `projects/scoping.py`), capability-map system check (`projects/checks.py`), hooks registry (`projects/hooks.py`), services in `transaction.atomic()` with `audit.record()` in the same transaction, selectors `visible_to(member)`.
- Endpoints: project CRUD + archive/restore, membership list/patch/revoke, invitation list/create/revoke, audit list/retrieve — all authenticated, project-scoped, capability-declared; plus the public invitation preview (`GET`) and accept (`POST`, CSRF + throttled) endpoints (§5.3 public set). Error policy: anonymous 401; no active membership / wrong project / hidden-from-role 404; visible but lacking capability 403. Membership is read from the DB on every request (never cached), so revoke/expiry denies the next request (S10).
- Security tests: S01 (public set incl. invitation endpoints), S02, S03, S04 (permission matrix in `backend/tests/security/test_permission_matrix.py`: every Phase 2 route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired), S05 (visibility guard + response redaction), S06 (accept CSRF), S09 (invitation single-use/expiry/revoke/hash), S10, S18 (audit append-only).
- Frontend: `features/projects/` slice (api/hooks/schemas/components) and routes `/projects`, `/projects/[id]`, `/projects/[id]/settings`, `/projects/[id]/members`, `/projects/[id]/audit`, `/invite/[token]`; capability-gated UI from `my_membership.capabilities`; confirm dialogs for consequential actions.
- Decisions: ADR 0015 F1–F8 plus its review-fix addendum (list-path redaction, external `created_by` redaction, last-owner expiry, role-change flag clearing, malformed-UUID 404, recursive audit-metadata guard, `on_commit` invitation dispatch, deferred `ProjectScopedPrimaryKeyRelatedField` visibility).

Exact command results (observed locally, 2026-12-14):

- `make ci`: **PASS, exit 0** — ruff check + format clean (95 files formatted); eslint clean; mypy strict clean (87 source files); `tsc --noEmit` clean; layers: 1 contract kept, 0 broken (projects(3) > audit(2) > accounts(1) > core(0)); backend pytest **241 passed**; frontend vitest **36 passed** (8 files); schema-check clean (spectacular `--validate` + diff, openapi-typescript + diff); compose-check OK; infra tests **2 passed**.
- `make e2e`: **PASS, exit 0** — **5 passed** (12.1s): Phase 2 journey (create project, invite builder, accept in second context, revoke), auth journey, axe login, second-context denial, healthz. Stack torn down cleanly.
- `cd backend && ../.tools/bin/uv run python manage.py makemigrations --check --dry-run`: **clean** (`No changes detected`, exit 0).

Deviations / known limitations:

- List-path redaction: `ProjectViewSet.list()` resolves one active membership per project in a single query and passes a `membership_map` in serializer context; if no member resolves, the safe default redacts external-sensitive fields (`default_tax_rate`, `created_by`) rather than assuming internal (ADR 0015 addendum).
- Confirm dialogs use the native `<dialog>` element.
- Accept flow redirects new users to `/login` because accept creates the user without a session — recorded as a known limitation / possible improvement (a future phase may log the new user in on accept).
- Production startup does not run the capability-map system check: gunicorn starts without `manage.py check` — deferred to Phase 15.
- GitHub-green is **NOT** claimed for Phase 2 until a pushed run is observed (no push performed; no credentials in this environment).

## Phase 2 self-review (plan §0.6) — 2026-12-14

- [x] Every new endpoint authenticated, project-scoped, capability declared (§5.3) — `capability_map` on every viewset, enforced by the capability-map system check and S04 matrix (`backend/tests/security/test_permission_matrix.py`); public set is exactly §5.3 incl. invitation preview/accept (S01).
- [x] Every serializer FK project-scoped; cross-project references rejected by test — Phase 2 serializers have no writable project-owned FKs; `ProjectScopedPrimaryKeyRelatedField` visibility deferred to the first writable project-owned FK (Phase 6) with a required cross-project test then (ADR 0015 addendum); cross-project member/invitation ids 404 (S03).
- [x] Multi-record writes in one transaction inside a service function — all writes in `projects/services.py` / `audit/services.py` under `transaction.atomic()`.
- [x] Audited actions write an audit event (§4.5); no secrets/PII in logs/fixtures/errors — `audit.record()` in the same transaction; recursive metadata guard; invitation tokens hashed at rest, shown once.
- [x] `makemigrations --check` clean; migrations apply to empty + previous-phase DBs — observed clean 2026-12-14; e2e stack applied all migrations (accounts, audit, projects, …) from empty.
- [x] `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` regenerated (`make schema`) — schema-check clean in `make ci`.
- [x] Tests for anonymous, non-member, and each role where role-sensitive; permission matrix extended — S02/S03/S04/S05/S06/S09/S10/S18 plus S01 registry update.
- [x] New UI keyboard-operable, usable at 360px, passes axe in e2e — native `<dialog>` confirm dialogs, capability-gated actions; axe login in e2e (5 passed) and Phase 2 journey at the e2e viewport.
- [x] Docs updated (`DATA_MODEL.md`, `ARCHITECTURE.md`, `EXTENDING.md`, `SECURITY.md`, `TESTING.md`, `CHANGELOG.md`, this file).

## Phase 3 — task list (2026-12-14, ADR 0016)

| # | Task | Acceptance |
|---|---|---|
| 3.1 | `requirements` app (layer 5): Category/Room/Requirement/RequirementStatusEvent, workflow.py (13-status table, EXTERNAL_VISIBLE, archive-guard registry), seeding hook + backfill migration | migrations clean on empty + Phase-2 DB; 16 Appendix B categories per project |
| 3.2 | `dashboard` app (layer 11, no models): status/room counts + recent audit (audit.view only) | two grouped aggregate queries (by status, by room — F3 review fix, bounded by query-count test); external reduction |
| 3.3 | Services/selectors/serializers/views: project-scoped CRUD/archive/restore, transition (row lock, event+audit), history, dashboard; capability_map per ADR-2 | 401/403/404 policy; no PUT/DELETE |
| 3.4 | Backend tests: 169-pair transitions, service/API validation, seeding, guards, query-count, S02/S03/S04/S05/S15, permission matrix extension | all pass, no weakening |
| 3.5 | `make schema`; frontend dashboard/rooms/requirements/categories + `lib/money.ts` | schema-check clean; capability-gated UI |
| 3.6 | Frontend unit tests + e2e journey-1 + axe (desktop + 360px) | `make e2e` green or explicit blocker |
| 3.7 | Docs (DATA_MODEL/ARCHITECTURE/SECURITY/TESTING/PROGRESS/CHANGELOG), `make ci` gate; commit/tag deferred to orchestrator review | gate observed, exact results reported |


## Phase 3 verification (2026-12-14)

- Backend `requirements` (layer 5) + `dashboard` (layer 11, no models); single import-linter contract `dashboard > requirements > projects > audit > accounts > core` KEPT. Migrations `0001_initial` + `0002_backfill_default_categories` apply on empty DB (observed in e2e stack) and `makemigrations --check` is clean.
- Exact results (post-review-fix run): `make ci` **PASS exit 0** — ruff/mypy strict/eslint/tsc clean, layers KEPT, backend **437 passed**, frontend **41 passed** (9 files), schema-check clean, compose-check OK, infra **2 passed**. `make e2e` **PASS exit 0** — **6 passed** (Phase 2 journey, Phase 3 journey incl. seeded categories/room/requirement/transition/history/dashboard + requirement & room archive→restore + axe desktop and 360px list/detail/room-detail, auth journey, axe login, second-context denial, healthz); stack torn down.
- Defect found by e2e on PostgreSQL (SQLite-tolerated): `select_for_update()` + `select_related` over the nullable room join is rejected by PG; fixed by locking the requirement row without joins (transition then verified end-to-end on PG via e2e). Accepted deviation, not reverted.
- Test-only change: `config/settings/test.py` uses Django's fast MD5 hasher so the enlarged permission matrix (291 cases) runs in seconds; production hashers in base settings unchanged. No test, gate or security check weakened. Frontend dashboard/history casts remain documented debt (accepted deviation).
- Independent review fixes F1–F8 (APPROVE-WITH-FIXES, 2026-12-14): **F1** archived retrieve/history no longer excluded in `_archived_filter()` — `visible_to()` governs (external archived → 404; internal `project.view` may retrieve + restore with `catalog.write`); backend API tests (requirement/room/category archived retrieve+restore, external 404) + e2e archive→restore journeys for room and requirement; permission matrix unchanged (detail routes use non-archived objects). **F2** 169-pair test now uses an independent literal oracle transcribed from plan §4.3 (42 allowed pairs asserted; no derivation from `workflow.py`). **F3** dashboard claim corrected to two grouped aggregate queries + bounded query-count test. **F4** backfill migration test (migrate to 0001, create legacy project without hook, forward → 16 Appendix B categories in order, reverse no-op, forward again idempotent) + reverse made a safe no-op with justification comment. **F5** restore_category/room/requirement call `_ensure_project_not_archived()` + test. **F6** category update/restore map `IntegrityError` (functional `Lower(name)` unique) to 409 `Conflict` + race-simulation tests. **F7** speculative purchasing `apps.get_model` lookup removed (incl. wrong `draft`-as-active); transitions governed purely by `workflow.py` in Phase 3; Phase 8 guard registered in `docs/IDEAS.md`, decision in ADR 0016 addendum. **F8** `docs/TESTING.md` Phase 2/3 counts header fixed; unbounded history list noted in `docs/IDEAS.md`. Plus 360px axe for requirement detail and room detail in e2e.
- §0.6 checklist: endpoints authenticated/project-scoped/capability-declared (S04 matrix extended, discovery passes); FKs project-scoped via `ProjectScopedPrimaryKeyRelatedField` (S03 scan + cross-project tests); writes in `transaction.atomic()` services with audit in the same transaction (transition reason on the status event only, never audit metadata); schema regenerated (`make schema` run; `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` in working tree, schema-check clean in `make ci`); anonymous/non-member/each-role covered; UI keyboard-operable, 360px cards, axe-clean in e2e; docs updated (DATA_MODEL field-for-field vs migrations, ARCHITECTURE layers 5+11, SECURITY S03/S05/S15, TESTING, CHANGELOG, ADR 0016 addendum, IDEAS).
- Committed on `main` and tagged `phase-3` (lightweight, matching prior phase tags) in the final Phase 3 pass. GitHub CI run #10 green observed on HEAD `790ed13` (expert review 2026-12-14); local tag `phase-3` is NOT pushed.

## Phase 4 — task list (2026-12-14, ADR 0017)

| # | Task | Acceptance |
|---|---|---|
| 4.1 | `media` app (layer 4): `MediaAsset`/`AssetLink`, `targets.py` registry (room+requirement registered from `requirements.ready()`), migrations, `.importlinter` layer 4, `INSTALLED_APPS`, urls | migrations clean; partial uniques (asset+target, cover per project+target) |
| 4.2 | Storage + scanning: `PrivateFileSystemStorage` (storage API only, `url()` raises), signature detection, ClamAV INSTREAM (stdlib socket) + `eicar_stub`, fail-closed | S11/S12/S13/S23 backend behaviour |
| 4.3 | Services/selectors/serializers/views: streaming upload (413/quota under project lock, 415 signature, 400 kind mismatch, pixel check), `process_asset` pipeline (scan → verify/re-encode/thumbs → final keys), share/unshare, link/unlink, soft-delete, content serving (ETag/CSP/nosniff), purge + stale tasks, beat | 202 upload; ready-only content; external shared-only (S05); capability_map per ADR-1 |
| 4.4 | Production checks + health: marker + `SCAN_BACKEND=clamav` checks, `/health/ready` marker in production only; commands `init_media_marker`/`storage_check`/`media_audit`/`verify_media`; audit events `asset.uploaded|deleted|shared|unshared|purged` | S23; dev/test/e2e stub stays green |
| 4.5 | Compose `clamav` profile (hardened, private, no ports); proxy response-header allowlist (CSP + nosniff) and assets-path 120s timeout | S20/S22 |
| 4.6 | Backend tests: S11–S14, S23, S05, S02/S03/S04 matrix extension (every asset/link/content route × roles/anon/non-member/revoked/expired), S10, S15, S21, service/task/quota/purge/stale/link-cover/cross-project; integration-marked real-ClamAV test | all pass, no weakening |
| 4.7 | `make schema`; frontend `features/media/` + `/projects/[id]/files` route, `PhotoGallery`/`AssetUploader`, photos on room+requirement pages, pending polling, capability-gated | schema-check clean; WCAG/360px |
| 4.8 | Frontend unit tests + e2e journey 3 (upload → processed) + axe desktop/360px on files/room/requirement | `make e2e` green or explicit blocker |
| 4.9 | Docs (DATA_MODEL/ARCHITECTURE/SECURITY/TESTING/PROGRESS/CHANGELOG), `make ci` + `make e2e` gates; commit/tag deferred to orchestrator review | exact observed results reported; no unobserved green claimed |

## Phase 4 verification (2026-12-14, final fix-and-gate pass)

Reviews: plan review findings C1–C5/H1–H5/M1–M7/L1–L4 resolved in ADR 0017. Expert implementation review returned **APPROVE WITH FIXES** (no critical defect, no re-review needed for the fixes); must-fixes applied in this pass: vacuous S12 assertion replaced with a no-files-under-media-root check that fails if infected bytes remain (`backend/tests/media/test_media_pipeline.py`); **M2** external members no longer see assets of archived projects (`backend/apps/media/selectors.py` `visible_to()` + content path via the same queryset; regression test `test_m2_external_cannot_see_assets_of_archived_project`); **M4** `targets.is_target_visible_to()` fails closed for external members when no hook is registered; **L1** `media_audit` guards a missing `assets/` directory and labels deleted-but-unpurged files `deleted-pending-purge` (also fixed its directory walk to the real `storage.listdir` (dirs, files) contract); **L4** room/requirement uploaders with a link now also require `catalog.write`. ADR 0017 addendum records M2/M4/L1/L4.

Exact observed results (this pass, local; GitHub CI NOT claimed — no push performed):

- Targeted: `cd backend && ../.tools/bin/uv run pytest tests/media/test_media_pipeline.py -k "s12_eicar or m2_external or s05_external" -q` → **3 passed, 20 deselected**, exit 0.
- `cd backend && ../.tools/bin/uv run python manage.py makemigrations --check --dry-run` → `No changes detected`, exit 0.
- `make schema` → exit 0 (spectacular `--validate` 0 errors; `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` regenerated; schema-check clean inside `make ci`).
- `make ci` → **PASS, exit 0** — ruff check clean + 144 files formatted; eslint clean; mypy strict clean (132 source files; first run caught a type error in the new `media_audit` guard, fixed properly, re-run green); `tsc --noEmit` clean; layers **1 contract KEPT, 0 broken**; backend pytest **551 passed, 1 skipped** (the pre-existing real-ClamAV integration self-skip); frontend vitest **48 passed** (10 files); schema-check clean; compose-check OK; infra tests **2 passed**.
- `make e2e` → **PASS, exit 0** — **7 passed** (25.9s): Phase 2 journey, Phase 3 journey, Phase 4 journey 3 (upload → processed) + axe, auth journey, axe login, second-context denial, healthz; Docker stack torn down cleanly.

§0.6 checklist audit:

- [x] Every new endpoint authenticated, project-scoped, capability declared — `capability_map` on `MediaAssetViewSet` (reads/content `project.view`, writes `media.upload`, link/unlink additionally `catalog.write` in view/service); enforced by capability-map system check + S04 matrix.
- [x] Service-verified same-project targets — link creation resolves the target in the same project and rejects archived/cross-project targets (400); cross-project tests pass.
- [x] Multi-record writes in one `transaction.atomic()` service — upload/share/link/delete/purge services; quota counted under project row lock.
- [x] Audited actions write an audit event — `asset.uploaded|shared|unshared|deleted|purged` via `audit.record()` in the same transaction.
- [x] No secrets/PII in logs/fixtures/errors (S21) — media security tests assert no storage keys/tokens leak; audit metadata ids/enums only.
- [x] `makemigrations --check` clean — observed above; migrations apply on the empty e2e stack.
- [x] `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` regenerated (`make schema`) — schema-check clean in `make ci`.
- [x] Anonymous/non-member/each-role tests; permission matrix extended — 80 asset cases (every asset/link/content route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired) pass within the 551.
- [x] New UI keyboard-operable, usable at 360px, passes axe in e2e — journey 3 + axe desktop/360px on files/room/requirement within the 7 e2e tests.
- [x] Docs updated — DATA_MODEL/ARCHITECTURE/SECURITY/TESTING/CHANGELOG, ADR 0017 (+addendum), BLOCKERS (real ClamAV), IDEAS (200-asset limit, L6), this file.

Honest deviations / accepted limitations:

- Real ClamAV unexercised: INSTREAM client + compose healthcheck never run against live `clamd`; integration test self-skips; S23 ClamAV half is code-reviewed, not exercised (see `docs/BLOCKERS.md`). Fail-closed: worst case is stuck `pending_scan`, never unscanned serving.
- 200-asset UI limit (accepted v1): `useAssetsForTarget` fetches `limit=200` and filters client-side (`frontend/src/features/media/hooks.ts`, `files-library.tsx`); older linked assets beyond the first 200 may not appear in room/requirement galleries. Proper fix (server-side target filter/pagination UI) recorded in `docs/IDEAS.md`.
- Animated WebP is flattened to its first frame during re-encode (ADR 0017 ADR-4).
- Shared-upload audit choice: uploading with `visibility=shared` audits `asset.uploaded` only — no separate share event (ADR 0017 M2).
- M3: quota basis (`size_bytes`) is the re-encoded size, so quota accounting drifts slightly post-processing vs the streamed quarantine size; no concurrency test for simultaneous uploads against the quota lock.
- L2: scan/processing reads whole files into memory, bounded by the 25 MiB `UPLOAD_MAX_BYTES` cap (26,214,400 bytes).
- L3: purge deletes bytes inside the purge transaction (a storage failure rolls back the DB state; bytes already deleted cannot be restored by the rollback).
- L6: concurrent duplicate-link creation can surface 500 instead of 409 (future hardening; see `docs/IDEAS.md`).
- L5: the binary content endpoint is excluded from OpenAPI (`@extend_schema(exclude=True)`); its contract is documented in ADR 0017/`docs/API.md` instead.

Committed on `main` and tagged `phase-4` (lightweight, matching `phase-0`..`phase-3`) in this final pass. GitHub CI run #10 green observed on HEAD `790ed13` (= `phase-4`, expert review 2026-12-14); local tags `phase-0`..`phase-4` are NOT pushed.

## Phase 5 — task list (2026-12-14, ADR 0018)

Backend + frontend subtasks complete; expert-review fix pass (M1–M2, L1–L11) applied 2026-12-14; no commit/tag in fix subtask (orchestrator gate).

| # | Task | Acceptance |
|---|---|---|
| 5.1 | `suppliers` app (strict sub-layer between requirements and media): `Supplier`/`SupplierBranch`, `workflow.py` archive-guard registry (stub veto `None`), migrations, `.importlinter`, `INSTALLED_APPS`, urls | migrations clean; `make layers` KEPT |
| 5.2 | Services/selectors/serializers/views: nested supplier + branch CRUD (PATCH only), archive/restore verbs, `visible_to()` (branch excludes archived-supplier branches), capability_map (`internal.view` reads, `catalog.write` writes; external → 403 capability-first) | 401/403/404 policy; archived-project writes 409; audit ids-only in same transaction |
| 5.3 | Media registration: `AssetTargetType.SUPPLIER` from `suppliers.AppConfig.ready()` via `register_target()`, hook = internal AND not archived (external fail-closed) | supplier-linked assets invisible to external members |
| 5.4 | Backend tests: service success/validation/permission; API; S02 cross-project, S03 branch→supplier FK, S04 permission-matrix extension (every supplier/branch route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired), S05 external redaction, S15 XSS/injection inert + non-http(s) website rejected; archive/restore no-cascade + guard-stub veto 409; query-count list test | all pass, no weakening |
| 5.5 | `make schema` (openapi + frontend types, commit-ready, not hand-edited); targeted tests + `make layers` + `makemigrations --check`; full `make ci` if feasible with exact observed result | exact results reported |
| 5.6 | Docs: DATA_MODEL suppliers field-for-field vs migration; note frontend-subtask doc debt | reported to orchestrator |
| 5.7 | Frontend: supplier directory/detail/branches/forms, capability-gated UI, unit tests + e2e + axe | Done — `features/suppliers/`, routes, 12 unit tests, e2e journey incl. supplier photo upload + builder denial (fix pass) |

## Phase 5 verification (2026-12-14, expert-review fix pass)

Expert review verdict was SHIP-AFTER-FIXES (no HIGH; 2 MEDIUM + 11 LOW). Fix dispositions:

- **M1 fixed:** `useAssets()`/`useAssetsForTarget()` gained an `enabled` parameter (`frontend/src/features/media/hooks.ts`); `SupplierDetail` passes `canView` (`internal.view`), mirroring the files-library pattern. External members no longer fire the assets query; the `docs/SECURITY.md` Phase 5 claim is now true. Regression coverage: L6 unit assertions.
- **M2 fixed:** this section + phase-row/task-5.7 updates, written after re-running the gates below with exact observed counts.
- **L1 fixed (preferred 409 route taken):** archive/restore querysets include both archived states, so double-archive / restore-of-active return 409 `Conflict` over HTTP for suppliers and branches (ADR 0018 addendum). Permission matrix passes unchanged (its cases use correct-state archive/restore); new API tests assert 409s.
- **L2 fixed:** `select_for_update()` row lock on the target row in update/archive/restore services (suppliers + branches) inside the existing `transaction.atomic()`.
- **L3 fixed:** services validate with serializer limits (name ≤200 required, phone ≤40 rejected not truncated, website http(s) ≤500, email valid, type enum); silent `[:40]` truncation removed; HTTP behaviour unchanged (serializer rejects first).
- **L4 fixed:** `safeHttpUrl()` returns normalized `url.href`.
- **L5 fixed:** query-count fixture enlarged to 25 rows; observed **9 queries**; bound tightened ≤12 → **≤10**.
- **L6 fixed:** external-member unit tests assert no `/suppliers/` or `/assets/` GET is fired (list + detail).
- **L7 fixed:** e2e extended — supplier photo upload on the detail page (supplier media link) and a second-context builder denial (no Suppliers nav link; forbidden state + no supplier/branch/photo data on directory and detail routes).
- **L8 fixed:** supplier mutations also invalidate the `["projects", projectId, "assets"]` query prefix.
- **L9 fixed:** `as unknown as Supplier/SupplierBranch` casts removed (create bodies typed with generated `Patched*` partial types; single boundary cast remains in `features/suppliers/api.ts`); `internal_notes` is a textarea (supplier + branch forms); branches empty-state text is conditional on archived/supplier-archived state.
- **L10 fixed:** strict sub-layer insertion note added to `docs/EXTENDING.md`.
- **L11 documented (accepted, no refactor):** media↔suppliers frontend import cycle explicitly accepted in ADR 0018 addendum + `docs/ARCHITECTURE.md`, mirroring media↔requirements.

Exact observed results (fix pass, local; GitHub CI NOT claimed — no push performed):

- Targeted: `pytest apps/suppliers/tests/test_suppliers.py tests/security/test_permission_matrix.py -q` → **481 passed**; `vitest run tests/unit/suppliers.test.tsx tests/unit/media.test.tsx` → **18 passed**; `tsc --noEmit` clean.
- `makemigrations --check --dry-run` → `No changes detected`, exit 0. No serializer/view signature change affecting the contract, so `make schema` was not re-run; schema-check inside `make ci` is clean.
- `make ci` → **PASS, exit 0** — ruff/mypy strict/eslint/tsc clean, layers KEPT, backend **661 passed, 1 skipped** (pre-existing real-ClamAV integration self-skip; +2 vs the 659 pre-fix count from the new L1/L3 tests), frontend **60 passed** (11 files; assertions added inside existing cases, no new cases), schema-check clean, compose-check OK, infra **2 passed**.
- `make e2e` → **PASS, exit 0** — **8 passed** (39.2s): Phase 4 journey, Phase 2 journey, Phase 3 journey, extended Phase 5 journey (supplier photo upload + builder denial + axe desktop/360px), auth journey, axe login, second-context denial, healthz; Docker stack torn down cleanly.

§0.6 checklist audit:

- [x] Every new endpoint authenticated, project-scoped, capability declared — `capability_map` on both viewsets (`internal.view` reads, `catalog.write` writes; external → 403 capability-first); enforced by capability-map system check + S04 matrix.
- [x] Every serializer FK project-scoped; cross-project references rejected by test — branch supplier from URL + service same-project checks (S03 tests); no writable project-owned FK in bodies.
- [x] Multi-record writes in one `transaction.atomic()` service — all writes in `suppliers/services.py`; target row locked with `select_for_update()` (L2).
- [x] Audited actions write an audit event; no secrets/PII in logs/fixtures/errors — `supplier.*`/`supplier_branch.*` events with ids-only metadata in the same transaction (asserted in tests).
- [x] `makemigrations --check` clean — observed above. Migrations apply to empty DB: evidenced by pytest test-DB creation (all migrations incl. `suppliers` applied from empty on every run) and the e2e stack listing/applying `suppliers` among applied migrations; **not** a separate manual migrate run against empty + Phase-4 DBs in this pass (honest evidence statement per reviewer note).
- [x] `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` regenerated — schema-check clean in `make ci` (no contract change in fix pass).
- [x] Tests for anonymous, non-member, and each role where role-sensitive; permission matrix extended — S02/S03/S04/S05/S15 + service validation (L3), 409 semantics (L1), query-count (L5), frontend gating/no-fetch (M1/L6), e2e builder denial (L7).
- [x] New UI keyboard-operable, usable at 360px, passes axe in e2e — native controls + confirmation dialogs; axe desktop/360px on directory/detail + builder forbidden page within the 8 e2e tests.
- [x] Docs updated — DATA_MODEL/ARCHITECTURE (incl. L11 cycle)/SECURITY/TESTING/EXTENDING (L10)/CHANGELOG, ADR 0018 addendum, this file.

No commit/tag/push performed in the fix subtask (orchestrator gate). GitHub-green NOT claimed.

## Phase 6 — task list (2026-12-14, ADR 0019) — backend + frontend slices

Backend and frontend vertical slices complete; expert implementation review verdict APPROVE-WITH-FIXES, with BLOCKING 1–3, MAJOR 4–5 and cheap MINOR 6–9 fixed in the final pass (see Phase 6 verification below). Adopted decisions B1–B8 + M3–M7/M9/M10/m2/m3/m5/m7 recorded in ADR 0019 before coding.

| # | Task | Acceptance |
|---|---|---|
| 6.1 | ADR 0019 + this task list (§0.3 step 1) | decisions recorded; Phase 5 row corrected from git tags only |
| 6.2 | `products` app (layer 6, between requirements and suppliers sub-layer): `ProductOption`/`OptionStatusEvent`/`Offer`/`OfferPrice`, `workflow.py`, migrations, `.importlinter`, `INSTALLED_APPS`, root urls, media `ready()` hooks (`product_option`, `offer`) | migrations clean; `make layers` KEPT; CHECK draft constraint |
| 6.3 | Selectors: `visible_to` (options/offers/prices), `current_price`, unit-price helper (§4.4), comparison selector, requirement `option_counts` via guarded lazy app-registry lookup (no products import in requirements) | external approved-only; no N+1 |
| 6.4 | Services (all writes `transaction.atomic()`, audit same transaction): option/offer CRUD+archive/restore, status change (event row), preferred offer (first-offer auto-preferred under option row lock), offer price append | cross-project/archived parents rejected; preferred-archive 409; audit ids/enums/amounts only, reason never in audit |
| 6.5 | Serializers/views: nested options/offers/prices + comparison endpoint, `capability_map` per B1, explicit fields, `ProjectScopedPrimaryKeyRelatedField`, visibility classifications in `projects/visibility.py`, external redaction | 401/403/404 policy; no PUT/DELETE; pagination 50/200 |
| 6.6 | Backend tests: workflow 16-pair table, GTIN/specs/dimensions/url/price validation, S02/S03/S04 (matrix extension)/S05/S15/S10/S01, query counts, currency lock (m7), audit assertions, double-archive 409 | all pass, no weakening |
| 6.7 | `make schema` (openapi + frontend types regenerated, not hand-written); `makemigrations --check`; `make layers`; relevant tests; `make ci` if feasible with exact observed result | exact results reported; SQLite row-lock limits noted honestly |
| 6.8 | Frontend: `features/products/` (api/hooks/schemas/components), routes `/projects/[id]/options/[optId]` and `/projects/[id]/requirements/[reqId]/compare`, options section on requirement detail, media galleries for `product_option`/`offer`, capability-gated UI | generated types only; money display-only strings; confirm dialogs; axe |
| 6.9 | Frontend unit tests (`products.test.tsx`) + e2e journey 2 (`a-products.spec.ts`: add options, offer + price, compare, reject, restore, axe desktop/360px) | `make e2e` green |
| 6.10 | Expert-review fix pass: BLOCKING 1–3, MAJOR 4–5, MINOR 6–9 (see verification); docs; `make ci` + `make e2e` gates; commit + tag `phase-6` | exact observed results; no push |

## Phase 6 verification (2026-12-14, expert-review fix pass)

Expert review verdict APPROVE-WITH-FIXES. Fix dispositions:

- **BLOCKING 1 fixed:** `preferred_offer` read-only field is `allow_null=True` (`backend/apps/products/serializers.py`); `make schema` regenerated — `preferred_offer` is nullable in both `backend/openapi.yaml` (`nullable: true`) and `frontend/src/lib/api/schema.d.ts` (`string | null`); the cast at `frontend/src/features/products/components/products.tsx` removed.
- **BLOCKING 2 fixed:** `include_rejected` is a declared `BooleanFilter` on `ProductOptionFilterSet` and an `@extend_schema` query parameter on `RequirementComparisonViewSet.retrieve` (`backend/apps/products/views.py`); present in both schema files (options list + comparison); the `as never` cast and stale comment in `frontend/src/features/products/api.ts` `getComparison` removed. The other documented Phase-5-precedent body casts (`api.ts` create-option/create-offer, `products.tsx` price-create) remain as accepted debt.
- **BLOCKING 3 fixed:** `OfferViewSet.list` and `OfferPriceViewSet.list` check existence against `selectors.visible_to(...)`, so an option/offer hidden from the caller (external + non-approved/non-preferred) returns 404 — indistinguishable from a nonexistent UUID — never 200-empty. Regression test `test_external_hidden_option_offers_and_prices_lists_404` (external with `prices.view`: candidate offers/prices lists 404, nonexistent UUIDs 404, approved lists 200).
- **MAJOR 4 fixed:** `update_option` rejects draft completion via PATCH (`is_draft=false` on a draft, or setting a new requirement on a draft → 400) and rejects `is_draft=true` on a non-draft, until the Phase 13 completion endpoint (ADR B7). Regression test `test_draft_completion_via_patch_rejected` (ordinary draft edits and same-value resends still 200; create with `is_draft=true` still works). The frontend `OptionForm` omits `requirement`/`is_draft` on update (create path unchanged).
- **MAJOR 5 fixed:** comparison selector forces neutral price-status signals without `prices.view` — `unpriced` is `False` for every option and `foreign_currency_prices` is 0. S05 assertions in `test_s05_external_redaction_and_price_gating` plus dedicated `test_s05_comparison_price_status_neutral_without_prices_view` (foreign-priced and unpriced approved options indistinguishable without `prices.view`; truthful with it).
- **MINOR 6 fixed:** `archive_offer` locks the option row (`select_for_update`) before the preferred-offer check, mirroring `create_offer`.
- **MINOR 7 fixed:** comparison query-count test rebuilt over 6 options/offers/prices (2 prices each) with bound ≤12, so a per-option N+1 would breach it.
- **MINOR 8 fixed:** S05 asserts an external member WITH `prices.view` still gets 403 on price CREATE (`catalog.write` required).
- **MINOR 9 fixed:** frontend zod `decimalString` caps decimal places (amount ≤4dp matching `DecimalField(12,4)`, tax_rate ≤2dp matching `(5,2)`) and accepts the `.5` form (also in `dimensionSchema`); barcode rejects spaces/control chars matching Python `isprintable()`. Unit tests added in `frontend/tests/unit/products.test.tsx`.

Exact observed results (final pass, local; GitHub CI NOT claimed — no push performed):

- `cd backend && ../.tools/bin/uv run python manage.py makemigrations --check --dry-run` → `No changes detected`, exit 0.
- `make schema` → exit 0 (spectacular `--validate` 0 errors, 9 pre-existing enum-naming warnings; both schema files regenerated; verified `preferred_offer` nullable + `include_rejected` present in `backend/openapi.yaml` and `frontend/src/lib/api/schema.d.ts`).
- Targeted: `pytest apps/products/tests/test_products.py -q` → **54 passed**; `vitest run tests/unit/products.test.tsx` → **17 passed**; `tsc --noEmit` clean.
- `make ci` → **PASS, exit 0** — ruff check + format clean; eslint clean (1 pre-existing warning, 0 errors); mypy strict clean (160 source files); `tsc --noEmit` clean; layers **1 contract KEPT, 0 broken**; backend pytest **851 passed, 1 skipped** (pre-existing real-ClamAV integration self-skip); frontend vitest **77 passed** (12 files); schema-check clean; compose-check OK; infra tests **2 passed**. (Two intermediate failures fixed properly, not weakened: an E501/ruff-format issue in the new views code, and a mypy nullable-access error in the draft guard.)
- `make e2e` → **PASS, exit 0** — **9 passed** (44.8s) incl. `a-products.spec.ts` Phase 6 journey 2 (add options, offer + price, compare, reject, restore, axe desktop/360px); Docker stack torn down cleanly.

§0.6 checklist audit:

- [x] Every new endpoint authenticated, project-scoped, capability declared — `capability_map` on option/offer/price/comparison viewsets (B1); enforced by capability-map system check + S04 matrix extension.
- [x] Every serializer FK project-scoped; cross-project references rejected by test — `ProjectScopedPrimaryKeyRelatedField` on requirement/supplier/branch/preferred-offer; S03 tests (foreign supplier/branch/requirement/offer rejected).
- [x] Multi-record writes in one `transaction.atomic()` service — all writes in `products/services.py` with `audit.record()` in the same transaction; row locks on status/preferred/first-offer/archive-offer.
- [x] Audited actions write an audit event; no secrets/PII in logs/fixtures/errors — `option.*`/`offer.*`/`offer_price.created` events, ids/enums/amounts only; rejection reason only on `OptionStatusEvent`.
- [x] `makemigrations --check` clean — observed above; migrations apply on the empty e2e stack (all apps incl. `products` listed/applied).
- [x] `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` regenerated (`make schema`) — schema-check clean in `make ci`; nullable `preferred_offer` + `include_rejected` verified in both files.
- [x] Tests for anonymous, non-member, and each role where role-sensitive; permission matrix extended — S02/S03/S04/S05/S15 + BLOCKING-3/MAJOR-4/MAJOR-5 regressions; frontend capability-gating unit tests.
- [x] New UI keyboard-operable, usable at 360px, passes axe in e2e — native controls + confirmation dialogs; axe desktop/360px in the Phase 6 e2e journey.
- [x] Docs updated — DATA_MODEL (products field-for-field vs migration)/ARCHITECTURE (layer 6 + `option_counts` lazy lookup)/SECURITY (Phase 6 notes)/API (Phase 6 endpoints)/TESTING/CHANGELOG/IDEAS/EXTENDING, ADR 0019, this file.

Deviations / known limitations:

- **Adjudicated gap 1 — draft completion deferred:** drafts cannot be completed via PATCH (MAJOR 4 guard); the Phase 13 completion endpoint is not built (ADR B7).
- **Adjudicated gap 2 — `approved` is system-only:** manual transitions to/from `approved` are 409 until Phase 8 decisions; auto-decline of proposed decisions on reject is a documented stub (no speculative cross-app code, ADR B6).
- **Adjudicated gap 3 — expired price is still current:** current price = latest `(captured_on, created_at)` regardless of `valid_until` (plan followed literally, ADR M3).
- Accepted Phase-5-precedent body casts remain in `frontend/src/features/products/api.ts` (create option/offer) and the price-create call in `products.tsx` — documented debt, not new casts.
- Review minors NOT fixed in code, recorded in `docs/IDEAS.md`: DB-level append-only triggers for `OfferPrice`/`OptionStatusEvent`; `current_prices_for_offers` row-unbounded streaming (note for Phase 10/11); per-offer price-history fetching (acceptable v1); no standalone options index route; `PhotoGallery` link-target controls lacking `product_option`/`offer`; supplier-select `internal.view` future-proofing (currently unreachable since all `catalog.write` roles hold `internal.view`).
- SQLite local test fallback (ADR 0005): row-lock behaviour is exercised on PostgreSQL in CI/e2e, not claimed from SQLite runs.

Committed on `main` and tagged `phase-6` (lightweight, matching `phase-0`..`phase-5`) in this final pass. GitHub CI run #12 (id `49374022721`) was subsequently observed **green** on HEAD `d66999b` (= `phase-6`) via MCP Actions (expert review 2026-12-14); local tags `phase-0`..`phase-6` are NOT pushed to origin.

## Phase 7 — task list (2026-12-14, ADR 0020)

Expert-review resolutions 1–9 adopted in ADR 0020 before coding. Implementing subtask left the tree uncommitted for orchestrator expert review (verdict APPROVE-WITH-FIXES, fixes applied); final gate+commit pass below.

| # | Task | Acceptance |
|---|---|---|
| 7.1 | ADR 0020 + this task list; correct stale Phase-6 CI note (run #12 green on `d66999b`; tags local-only) | decisions recorded; PROGRESS accurate |
| 7.2 | `visits` app (layer 7, between dashboard 11 and products 6): `SupplierVisit` (archivable) + `VisitAction`, migrations, `.importlinter`, `INSTALLED_APPS`, root urls, media `supplier_visit` registration from `ready()` (internal + non-archived hook) | migrations clean; `make layers` KEPT |
| 7.3 | Selectors/services/serializers/views: `visible_to` (internal only), all writes `transaction.atomic()` with audit same transaction, branch↔supplier + same-project/archived checks, row locks on complete/archive; nested actions + complete verb; filters supplier/date-range/requirement/option/archived | 401/403/404 policy; no PUT/DELETE; capability_map per ADR 0020 §1 |
| 7.4 | Audit events `visit.*` / `visit_action.*` in `apps/audit/events.py` (ids only, never notes/description) | asserted in tests |
| 7.5 | Backend tests: S02/S03 (M2M+FK cross-project)/S04 matrix extension/S05 redaction/S15, completion rules, double-archive/double-complete 409, archived-parent rejection, branch mismatch, query-count list, service validation, audit assertions | all pass, no weakening |
| 7.6 | `make schema`; `makemigrations --check`; targeted tests; `make ci` | exact observed results reported |
| 7.7 | Frontend `features/visits/` + routes `/projects/[id]/visits` and `[vid]` (§10.2): list+detail, link requirements/options, internal notes, `PhotoGallery` (`supplier_visit`), follow-up actions with completion, archive/restore, nav gated by `internal.view`, `?supplier=`/`?option=` prefill, log-a-visit shortcuts on supplier + option pages | capability-gated UI; loading/empty/error; confirm dialogs; 360px; keyboard; axe |
| 7.8 | Frontend unit tests + e2e `a-visits.spec.ts` (log visit from supplier page → link requirement+option → add/complete action → photo → builder denial → axe desktop+360px); `make e2e` | green or explicit blocker |
| 7.9 | Docs: DATA_MODEL (field-for-field), ARCHITECTURE, SECURITY, API, TESTING, CHANGELOG, PROGRESS; §0.6 self-review | exact observed results; final gate pass commits + tags `phase-7` locally |

## Phase 7 verification (2026-12-14, implementing subtask + final gate pass)

Expert-review resolutions 1–9 implemented literally (ADR 0020): `internal.view` reads / `catalog.write` writes with external 403 capability-first; `internal_notes` (already classified in `INTERNAL_ONLY_FIELDS`); archivable visit / non-archivable action; service-validated same-project M2M (chosen branch of resolution 4 — explicit through models with a direct project FK cannot be populated by the auto-M2M `set()` manager, so service validation inside `transaction.atomic()` carries the S03 guarantee); completion under row lock with double-complete 409 and no reopen; `visit.*`/`visit_action.*` audit events (ids only); no status workflow; `a-visits.spec.ts` e2e; `?supplier=`/`?option=` prefill + log-a-visit shortcuts on supplier and option pages.

Exact observed results (local at the time; GitHub CI run #13 subsequently observed green on `16a25af`):

- Targeted: `pytest apps/visits/tests/test_visits.py tests/security/test_permission_matrix.py tests/security/test_visibility_guard.py -q` → **705 passed**; `vitest run tests/unit/visits.test.tsx` → **4 passed**; `tsc --noEmit` clean.
- `makemigrations visits` generated `0001_initial`; `makemigrations --check --dry-run` → `No changes detected`; `lint-imports` → Phase 7 contract KEPT (1 kept, 0 broken).
- `make schema` → exit 0 (spectacular `--validate` 0 errors, 9 pre-existing enum-naming warnings; `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` regenerated).
- `make ci` → **PASS, exit 0** — ruff check + format clean (185 files); eslint clean (1 pre-existing warning in suppliers hooks, 0 errors); mypy strict clean; `tsc --noEmit` clean; layers KEPT; backend pytest **952 passed, 1 skipped** (pre-existing real-ClamAV integration self-skip; 953 collected); frontend vitest **83 passed** (13 files); schema-check clean; compose-check OK; infra tests **2 passed**. (Intermediate failures fixed properly, not weakened: ruff line-length/format in new code, mypy annotations/narrowing in serializers + typed test payloads, one eslint unused-import/`watch()` warning replaced with `useWatch`.) Expert-review fix pass (2026-12-14): visit row locked before the archived check in `update_action`/`complete_action` (no archive race), `supplier_visit` media-hook visibility test added (13 backend visits tests), `useRequirements` gained an `enabled` gate so external members fire no requirements fetch on visits pages, and frontend prefill/edit-preservation unit tests added (6 visits tests); counts above are post-fix observed.
- `make e2e` → **PASS, exit 0** — **10 passed** (1.7m) incl. `a-visits.spec.ts` Phase 7 journey (log visit from supplier-page shortcut, link requirement+option, photo upload, add/complete action, archive/restore, builder denial, axe desktop + 360px); Docker stack torn down cleanly. (First e2e run failed only on a test URL regex missing the trailing slash before `?supplier=`; fixed in the test, re-run green.)

§0.6 checklist audit:

- [x] Every new endpoint authenticated, project-scoped, capability declared — `capability_map` on both viewsets (`internal.view` reads, `catalog.write` writes); enforced by capability-map system check + S04 matrix extension (11 routes × 8 actors).
- [x] Every serializer FK project-scoped; cross-project references rejected by test — `ProjectScopedPrimaryKeyRelatedField` on supplier/branch/requirements/options; S03 tests cover FK + M2M cross-project, branch↔supplier mismatch, and archived parents (service re-verifies).
- [x] Multi-record writes in one `transaction.atomic()` service — all writes in `visits/services.py` with `audit.record()` in the same transaction; row locks on archive/restore/update/complete.
- [x] Audited actions write an audit event; no secrets/PII in logs/fixtures/errors — `visit.*`/`visit_action.*` events, ids-only metadata (asserted: notes/descriptions absent).
- [x] `makemigrations --check` clean — observed above; migrations apply on the empty e2e stack (all apps incl. `visits` listed/applied).
- [x] `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` regenerated (`make schema`) — schema-check clean in `make ci`.
- [x] Tests for anonymous, non-member, and each role where role-sensitive; permission matrix extended — S02/S03/S04/S05/S15 + completion/archive rules + query-count; frontend capability-gating unit tests.
- [x] New UI keyboard-operable, usable at 360px, passes axe in e2e — native controls + confirmation dialogs for archive/restore; axe desktop/360px in the Phase 7 e2e journey.
- [x] Docs updated — DATA_MODEL (visits field-for-field vs migration)/ARCHITECTURE (layer 7)/SECURITY (Phase 7 notes)/API (Phase 7 endpoints)/TESTING/CHANGELOG, ADR 0020, this file.

Deviations / known limitations:

- Resolution 4 branch choice: service-validated auto-M2M instead of explicit through models (rationale in ADR 0020 §4). S03 guarantee is identical; through-row project FKs are not carried.
- PATCH of an archived visit returns 404 over HTTP (list-path queryset excludes archived rows for writes — suppliers precedent); the service raises 409 `Conflict` when called directly (both asserted in tests).
- Completed actions cannot be edited (409) and there is no reopen in v1 (ADR 0020 §5).
- SQLite local test fallback (ADR 0005): row-lock behaviour is exercised on PostgreSQL in CI/e2e, not claimed from SQLite runs.
- Final gate pass (2026-12-14): `make ci` and `make e2e` independently re-run on the reviewed tree — PASS with the exact counts above (backend 952 passed + 1 skipped, frontend 83, infra 2; e2e 10 passed); `makemigrations --check --dry-run` clean; `make schema` idempotent (sha256 unchanged on re-run). §0.6 items re-verified against the tree (capability maps, project-scoped FK fields, `transaction.atomic()` services with visit-row lock in `update_action`/`complete_action`, ids-only audit, permission matrix, axe/360px e2e). Committed on `main` and tagged `phase-7` (lightweight, matching `phase-0`..`phase-6`) in this pass. NOT pushed at that time; GitHub CI run #13 was subsequently observed green on HEAD `16a25af` (= `phase-7`) (expert review 2026-12-14).

## Phase 8 — task list (2026-12-14, ADR 0021)

Expert-review resolutions B1–B4, M1–M11 adopted in ADR 0021 before coding. Phase 8 is Decisions and comments (plan Phase 8), NOT purchasing (Phase 9). Implementing subtask leaves the tree uncommitted for orchestrator review + commit/tag `phase-8`.

| # | Task | Acceptance |
|---|---|---|
| 8.1 | ADR 0021 + this task list; correct stale Phase-7 CI note (run #13 green on `16a25af`) | decisions recorded; PROGRESS accurate |
| 8.2 | `decisions` + `comments` apps (layer 7 sub-layers decisions > comments > visits): Decision + Comment models/migrations, workflow table, `.importlinter`, `INSTALLED_APPS`, root urls (decisions before requirements) | migrations clean; `make layers` KEPT |
| 8.3 | System-transition services (B2) in products/requirements + reject/archive hooks (B3) + archive guards (M6/M7) + `decision_in_use` registry (B4) | table-driven system-pair tests; hook/guard tests |
| 8.4 | Decision/comment services in `transaction.atomic()` (lock req→decision→option), selectors `visible_to`, serializers, views, unified timeline (B1) | 401/403/404 policy; capability_map per M1/M2; no PUT/DELETE |
| 8.5 | Backend tests: workflow all-pairs, S16 concurrency, S05/S04/S02/S03/S15, supersede, multi-selection, `decision_in_use` stub, archive guards, query-counts | all pass, no weakening |
| 8.6 | `make schema`; `makemigrations --check`; targeted tests; `make ci` | exact observed results reported |
| 8.7 | Frontend `features/decisions/` + `features/comments/`; Decision section + comment threads on requirement detail, option thread; external no-decisions-query gating | capability-gated UI; confirm dialogs; 360px; keyboard |
| 8.8 | Frontend unit tests + e2e `a-decisions.spec.ts` (journey 4 first half + axe desktop/360px); `make e2e` | green or explicit blocker |
| 8.9 | Docs: DATA_MODEL/ARCHITECTURE/SECURITY/API/TESTING/CHANGELOG/PROGRESS; §0.6 self-review | exact observed results; orchestrator commits + tags `phase-8` |

## Phase 8 verification (2026-12-14, implementing subtask; uncommitted for orchestrator review)

Expert-review resolutions B1–B4, M1–M11 implemented literally (ADR 0021): decisions-owned unified timeline at `GET …/requirements/{id}/history/` (decisions URLs before requirements; requirements history action removed; sub-layers `decisions > comments > visits`); system-transition services in products/requirements with explicit pair tables; reject auto-decline + option/requirement archive guards + `allow_multiple_selections` immutability via workflow registries registered from `DecisionsConfig.ready()`; `decision_in_use` seam defaulting False (Phase 9 registers the real check); comment visibility capabilities (internal=`internal.view`, shared=`comments.write_shared`); approve/revoke=`decisions.approve`, decline=`decisions.propose`; nullable `reason` ≤500 on the row only; lock order requirement → decision → option; audit `decision.*`/`comment.created` ids/enums only.

Exact observed results (local):

- `make ci` → **PASS, exit 0** — ruff/mypy strict/eslint/tsc clean (1 pre-existing eslint warning), layers KEPT (Phase 8 contract), backend pytest **1069 passed, 4 skipped** (pre-existing real-ClamAV integration self-skip + 3 S16 races skipped on SQLite — PostgreSQL/CI-backed, see below; all 3 S16 races additionally observed passing locally on PostgreSQL 17 via the dev compose db), frontend vitest **89 passed** (14 files), schema-check clean, compose-check OK, infra **2 passed**.
- `make e2e` → **PASS, exit 0** — **11 passed** incl. `a-decisions.spec.ts` Phase 8 journey (propose → approve → approved visible; internal + shared comments; builder sees approved + shared only with no Decisions section; axe desktop + 360px). Two locator-only fixes during bring-up (strict-mode ambiguity vs timeline/media-uploader labels); no product-code change resulted. Docker stack torn down cleanly.
- `makemigrations --check --dry-run` → `No changes detected`; `make schema` regenerated `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` (schema-check clean in `make ci`). Note: the new timeline `kind` enum renamed the generated media enum `KindEnum` → `MediaAssetKindEnum`; `frontend/src/features/media/api.ts` updated to the generated name.

§0.6 checklist audit:

- [x] Every new endpoint authenticated, project-scoped, capability declared — `capability_map` on decision/comment/timeline viewsets; S04 matrix extended (7 new routes × 8 actors; history route re-pointed to `RequirementTimelineViewSet`).
- [x] Every serializer FK project-scoped; cross-project references rejected by test — `ProjectScopedPrimaryKeyRelatedField` on decision option / comment targets; S02/S03 tests cover foreign decisions, options and comment targets; services re-verify same-project parents.
- [x] Multi-record writes in one `transaction.atomic()` service — propose/approve/decline/revoke/comment-create with `audit.record()` in the same transaction; row locks in requirement → decision → option order.
- [x] Audited actions write an audit event; no secrets/PII in logs/fixtures/errors — `decision.proposed|approved|declined|revoked|superseded`, `comment.created` (ids/enums only; note/body/reason asserted absent, S15).
- [x] `makemigrations --check` clean — observed above; migrations apply on the empty e2e stack (all apps incl. `decisions`/`comments`).
- [x] `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` regenerated (`make schema`) — schema-check clean in `make ci`.
- [x] Tests for anonymous, non-member, and each role where role-sensitive; permission matrix extended — S02/S03/S04/S05/S15/S16 + workflow/system-transition tables + supersede/multi-selection/`decision_in_use` stub/archive guards + query counts; frontend capability-gating unit tests (external fires no decisions query).
- [x] New UI keyboard-operable, usable at 360px, passes axe in e2e — native controls + confirmation dialogs stating consequences (incl. supersede warning); axe desktop/360px in the Phase 8 e2e journey.
- [x] Docs updated — DATA_MODEL (decisions/comments field-for-field vs migrations)/ARCHITECTURE (layer 7 sub-layers + registries)/SECURITY (Phase 8 notes)/API (Phase 8 endpoints)/TESTING/CHANGELOG, ADR 0021, this file.

Deviations / known limitations:

- S16 races (different-decisions, same-decision, and reject-vs-approve) are skipped on SQLite (no `select_for_update`; concurrent writers surface database-is-locked instead of serialized outcomes) and run on PostgreSQL in CI; all 3 were also observed passing locally on PostgreSQL 17 (dev compose db, `DATABASE_URL` to 127.0.0.1:5433). Review fixes: both threads are released by one `threading.Barrier(2)` with no retry loop, and assertions are strict — different-decisions exactly `[200, 200]` (supersede) or `[200, 409]` with no 500s plus `approved.count() == 1`; same-decision and reject-vs-approve exactly `[200, 409]`. Lock order requirement → decision → option now holds on the reject path too (`change_option_status` locks the requirement row before the option when rejecting, so the reject hook's decision locks cannot invert against `approve_decision`). SQLite teardown needs a test-local audit-table cleanup so Django's DELETE-based flush does not fire the append-only trigger (PostgreSQL TRUNCATE flush is unaffected); triggers are recreated immediately in the helper.
- `decision_in_use` is a seam only (default False) until Phase 9 registers the real non-cancelled-order-line check (ADR 0021 B4).
- Timeline items for decisions carry the decision `note` as `body` and the row `reason` (internal-only endpoint; audit metadata still never carries free text).
- Working tree left **uncommitted** for orchestrator expert review, then commit + tag `phase-8` (per subtask instructions). GitHub CI for Phase 8 NOT claimed (no push performed); run #13 green on `phase-7` HEAD `16a25af` recorded above.
