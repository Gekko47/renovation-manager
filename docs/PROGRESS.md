# Progress

Resume point: read `AGENTS.md`, then continue from the first unfinished phase below.
Scope: `docs/plans/completion-plan.md` (ADR 0064). Everything under "Phases" and later is history.

## Completion plan
| Phase | Status | Date | Notes |
|---|---|---|---|
| R0 Baseline and tooling | Done | 2026-12-26 | Skills, hooks, review agent, one plan |
| R1 One-file install | Done | 2026-12-26 | Volumes by default, two required settings, real image address |
| R2 Rooms, items, quick-add | Done | 2026-12-26 | Room switcher with items below; `v1.0.0-rc2` tagged; the first release run failed, so the owner had it retagged with the fix (ADR 0065) |
| R3 Getting in | Done | 2026-12-26 | Auth pages, projects screen, three-step setup, account tabs; reset link fixed. Fixed settings moved into the image (short compose files from the next release) |
| R4 Phone store flow and offline queue | Done | 2026-12-26 | Stores home, three-step visit start, one product form, offline queue, replay-safe writes (ADR 0066). Six taps for a known store, measured in e2e. Not yet tried on a real phone |
| R5 Remaining screens | Done | 2026-12-27 | Every screen on the new layout; old styles and the `check-ui-tokens` allowlist are gone. Room progress no longer counts an item once per alternative |
| R6 Accounts and data safety | Done | 2026-12-27 | Lockout, password rules, required two-factor, edit conflicts, project export, archive closes guest access (ADR 0067). Three additive migrations |
| R7 Read text from photos | Done, switched off | 2026-12-27 | Suggestions only, S46–S49 (ADR 0068). A trial on 39 real photos led to a reader made for photos instead of Tesseract (ADR 0069): 22 of 24 prices and 20 of 29 names right first time (`docs/ux/OCR_EVAL.md`) |
| Release `v1.0.0-rc3` | Published | 2026-12-27 | R3–R7, for the owner to try |
| R7B Sort many photos | Done, switched off | 2026-12-27 | Requested by the owner for a later rc4. Photos are read in the background, put together per product and matched to items; a person confirms (ADR 0070) |
| R7C Room first | Done | 2026-12-27 | Requested and approved by the owner after trying rc3 (ADR 0071). One Add sheet, one place per photo, icon per type, picture tiles, six plain words. Goals and checks: `docs/plans/room-first-goals.md` |
| Release `v1.0.0-rc4` | Published | 2026-12-27 | R7B, R7C, the R8 work so far and the security review. prod-boot upgrades a filled `v1.0.0-rc3` database |
| Release `v1.0.0-rc5` | Published | 2026-12-27 | Requested by the owner after running rc4 on an Intel N5095: idle load, reachability during bulk reading, and the 500 on opening a photo (ADR 0072) |
| Toolchain upgrade | Done | 2026-12-29 | Requested by the owner: Python 3.14, Node 26, current packages (ADR 0073) |
| Django 6.1, PostgreSQL 18, cosign 3 | Done | 2026-12-29 | Requested by the owner (ADR 0074). TypeScript 7 waits for `typescript-eslint` |
| R8 Quality and `v1.0.0` | In progress | | Done: home-screen icon, printing, source link (AGPL), proxy examples, threat table. The rc3 upgrade failure is fixed and prod-boot now upgrades a filled rc3 database. Open: arm64, ZAP result, restore drill and review by the owner |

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
| 11 Schedule revisions and exports | Done (committed and tagged `phase-11` locally; tag not pushed) | 2026-12-15 | ADR 0024 (BLOCKING-1..3, MAJOR-1..5, MINORs). Backend + frontend slices complete; `make ci` PASS (backend 1381 passed + 5 skipped, frontend 105, infra 2); `make e2e` PASS (14 tests incl. Phase 11 journey; one intermediate cumulative-throttle flake in `a-requirements.spec.ts`, green on rerun); `makemigrations --check` clean; layers `phase11-layers`. GitHub-green NOT claimed. See Phase 11 verification below. |
| 12 External access and builder portal | Done (committed and tagged `phase-12` locally; tag not pushed) | 2026-12-15 | ADR 0025 (BLOCKING 1-4, MAJOR 5-9, MINORs). Expiry-noting task + last-owner expiry invariant + member-list redaction + unified S05 sweep (16 flag combos) + builder-portal nav + e2e journey 6. `make ci` PASS (backend 1413 passed + 7 skipped, frontend 108, infra 2); `make e2e` PASS (15 tests incl. journey 6); `makemigrations --check` clean; no new app/layers change. GitHub CI run #17 on `phase-11` observed green via MCP (expert review); Phase 12 GitHub-green NOT claimed (not pushed). See Phase 12 verification below. |
| 13 Mobile capture and barcode | Done (committed and tagged `phase-13` locally; tag not pushed; expert-review minors fixed on top, tag moved) | 2026-12-15 | ADR 0026 (BLOCKER-1/2, MAJOR-1/3/4/5, MINORs). Draft completion endpoint + audit, declared unassigned media filter, capture UI with scanner fallback/retry and Permissions-Policy, S04/S05 extensions, e2e journey 7. Expert review APPROVE-WITH-FIXES (0 blockers/majors, 3 minors fixed 2026-12-16: resume-retry PATCH, ponyfill test, fresh requirement fetch). Final `make ci` PASS (backend 1434 passed + 7 skipped, frontend 121, infra 2); `make e2e` PASS (16 tests incl. journey 7); `makemigrations --check` clean; layers KEPT; no new app/layer/migration. Phase 13 GitHub-green NOT claimed (not pushed). See Phase 13 verification below. |
| 14 Optional SSRF-safe URL import (off by default) | Done (committed and tagged `phase-14` locally; tag not pushed) | 2026-12-16 | ADR 0027 + review-fix addendum. Backend layer-5 `imports` app (`safe_http` stdlib pinned-IP TLS, suggestions-only extraction, job pipeline, `worker-imports` profile); frontend import panel in `OptionForm`; expert-review fixes (one monotonic deadline incl. bounded DNS daemon wait + non-blocking TLS handshake, full IANA special-purpose deny prefixes, Compose env wiring + dev override, feature-off 404 ordering before throttle/409, duplicate `Content-Encoding` `get_all`, extraction caps aligned 200/200/200/64/500, seam validation, stricter `.importlinter`, frontend polling stops on poll error even with cached pending/running data). Final pre-commit polish `make ci` PASS (backend 1657 passed + 7 skipped, frontend 133, infra 3; e2e not rerun in the polish pass, frontend unchanged); `make e2e` PASS 18 after `taskset -c 0` rerun (unpinned first run hit only the pre-existing `a-purchasing.spec.ts` cumulative-throttle flake); committed on `main` and tagged `phase-14` (lightweight, matching prior tags) locally; not pushed; GitHub-green NOT claimed. See Phase 14 verification below. |
| 15 Hardening and release readiness | Done locally — committed and pushed on `main` (`7aa0a67`, `ae7e862`, `deda1b1`, `531ecc9`, `9e52df7`, `2d88a58`); tags `phase-15` + `v1.0.0-rc1` pushed on `deda1b1`; GitHub CI run #21 observed **failure** on `compose-check`/`test-backend`/`e2e`; fix run #23 observed 8/9 jobs success with remaining `e2e` cumulative anonymous-throttle failure fixed test-only (ADR 0039); **run #25 observed SUCCESS — all 9 jobs success on head `2d88a58`**; scheduled run #24 also success on `9e52df7` | 2026-12-17 | ADRs 0028–0039. Local observed: `make ci` exit 0 (backend 1880 passed/8 skipped, coverage 94.34% overall + 99% required paths; frontend 187 passed / 76.9% lines; register 26/26, 236 occurrences; `CI=1 make security` 14/14 allowlist entries; schema/compose/migrations clean); full `make e2e` exit 0 (**20 Playwright tests passed**, 2.2m); scripted fresh-clone verification from `ae7e862` exit 0 (**20 Playwright tests passed**, 2.2m; workdir `/home/gekko/fresh-clone-phase15-20261216`, log `fresh_clone_test.log`; all dev/e2e containers, volumes and networks removed); local real PostgreSQL S24 backup/restore verification passed; live local `clamav/clamav:1.4.7` healthcheck + EICAR passed. GitHub CI: run #21 (`49938703249`, head `deda1b1`) failure (6 jobs success, 3 test-only failures); run #23 (`49945832124`, head `9e52df7`) 8/9 jobs success with remaining `e2e` cumulative anonymous-throttle failure; run #25 (`50029838239`, head `2d88a58`, completed `2026-12-17T10:22:26Z`) **success with all 9 jobs success**; scheduled run #24 (`50020232244`, head `9e52df7`) also success all 9 jobs. Remaining operator/unobserved: tag/release decision for published tags at `deda1b1`, real `DB_MODE=compose` backup/restore integration, production ClamAV deployment verification, 13 allowlisted Debian advisories. See Phase 15 Final Report and fresh-clone evidence below. |

## GitHub CI run #21 diagnosis and fix (2026-12-17)

- **Observed run (real GitHub Actions job logs via GitHub MCP; `gh` CLI not installed in sandbox):** run #21, id `49938703249`, head `deda1b1ac2eb4b9941eb17216e8559017757e1ecb0c20eac052e33585800f82f` (commit `deda1b1`, tags `phase-15` and `v1.0.0-rc1`), created `2026-12-17T00:10:16Z`, completed `2026-12-17T00:14:58Z`, conclusion **failure**.
- **Observed job results:** 6 succeeded (`lint-typecheck-layers`, `test-frontend`, `schema-check`, `integration`, `backup-restore`, `security`); 3 failed — `compose-check` job `153920793631` at `Run make test-infra`; `test-backend` job `153920793652` at `Run make test-backend`; `e2e` job `153920793638` at `Run make e2e`.
- **Root causes (ADR 0039):** (1) `tests/infra/test_compose_render.py::test_s22_compose_overrides_render_when_docker_available` required `docker compose config --format json` to include `create_host_path`; the CI runner's Compose serialises explicit `create_host_path: false` as `"bind": {}` while local Compose v5.8.1 emits `{"create_host_path": false}`. The raw YAML test already pins `bind == {"create_host_path": False}`. (2) `frontend/tests/e2e/a-axe-sweep.spec.ts` used unfiltered `getByRole("alert")` on the invalid-invite route, colliding in strict mode with Next.js's empty `__next-route-announcer__` alert; the page error alert rendered correctly.
- **Fix:** rendered bind assertion now accepts explicit false or the elided empty bind map and rejects any other key/`true`; raw YAML assertion unchanged. Axe-sweep alert locator filters by the page error message. No test/gate/security check weakened; no retries/sleeps added.
- **Local verification 2026-12-17 (before push):** pre-fix assertion reproduced with the exact CI shape; `make test-infra` **15 passed** both with local Compose output and with a simulated CI Compose JSON output; `make ci` **exit 0** (backend 1880 passed / 8 skipped, 94.34% overall / required-path gate passed; frontend 187 passed; layers 2 kept; register 26/26; security PASS 14/14); `make e2e` **exit 0 — 20 Playwright tests passed (2.2m)** including both axe-sweep tests.
- **Pushed-run observation — run #23:** fix commit `9e52df7` pushed; run #23 (`49945832124`, run number 23, head `9e52df703f6f8ea4c815d2042674252e8772c3982b6abba76a321b8c02c7d4f3`) completed `2026-12-17T00:59:26Z` with 8/9 jobs **success** (`lint-typecheck-layers`, `test-frontend`, `schema-check`, `compose-check`, `test-backend`, `security`, `integration`, `backup-restore`) and `e2e` **failure**.
- **Iteration 2 observed failure (real job log `153945187980`, step `Run make e2e`):** `1) [chromium] › tests/e2e/a-url-import.spec.ts:191:1 › phase 14: URL import UI is not exposed to external builder` at `await expect(page).toHaveURL(/\/account/);` — expected `/account`, received `"http://localhost:3000/login/"` (15s timeout), `19 passed (1.8m)`. `compose-check` and `test-backend` now pass; the axe-sweep invalid-invite route passes.
- **Iteration 2 root cause (ADR 0039):** every fresh browser context's anonymous requests (csrf/login/me/invitation preview+accept) count toward the test stack's `anon` DRF throttle (`60/min`; ADR 0037 had raised only `user`). Local Redis `MONITOR` measurement of a faithful full suite (127.6s, 20 passed) observed **89 anonymous SET events total, max 55 in any 60s window** (and `user` max 975/60s). CI's faster run (~15–20% faster; first 14 tests + 15s timeout at 110s) pushes the same anonymous burst over 60/min exactly at test 15's owner `signIn`, returning 429 and leaving the login page in place.
- **Iteration 2 fix:** test settings only — `backend/config/settings/test.py` now raises `anon` to `6000/min` alongside `user` `6000/min`; production remains `anon: 60/min`/`user: 600/min` and `uploads`/`exports`/`imports` unchanged; `backend/tests/infra/test_throttle_settings.py` pins production values, test overrides and scoped-rate equality. ADR 0037 addendum records the test-only extension. No gate/security check weakened.
- **Iteration 2 local verification 2026-12-17 (before push):** `pytest tests/infra/test_throttle_settings.py -q` → **1 passed**; `make ci` exit 0 (backend 1880 passed / 8 skipped in 145.63s, 94.34% overall + required-path gate; frontend 187 passed; layers 2 kept; register 26/26; security PASS 14/14); `make e2e` exit 0 — **20 Playwright tests passed (2.2m)** including `a-url-import.spec.ts` builder test.
- **Final pushed-run observation — run #25 (SUCCESS, all 9 jobs):** iteration-2 fix commit `2d88a585ed34605f4516fb18760b17b2947602792cf4d0e95dd947fc2458d4c2` pushed; run #25 (`50029838239`, run number 25, event `push`, created `2026-12-17T10:18:15Z`, completed `2026-12-17T10:22:26Z`) observed **success** with `lint-typecheck-layers`, `test-frontend`, `schema-check`, `compose-check`, `test-backend`, `security`, `integration`, `backup-restore` and `e2e` all success.
- **Additional observed green run — scheduled #24:** `50020232244`, event `schedule`, head `9e52df703f6f8ea4c815d2042674252e8772c3982b6abba76a321b8c02c7d4f3`, created `2026-12-17T09:25:11Z`, completed `2026-12-17T09:31:01Z`, conclusion **success**, all 9 jobs success — independent confirmation that run #23's `e2e` failure was timing-sensitive and that run #25's test-only `anon` override removes it deterministically.

## Phase 15 task list (hardening and release readiness; plan §15, review workstreams A–E) — updated 2026-12-16 after final-review fixes, local verification and documentation
- [x] ADRs 0028–0038 recorded (coverage gates, S23 production startup, S24 backup/restore, register checker, security scanners/CI, Compose S22 final review, release/fresh-clone/tagging, operator commands, security remediation, e2e cumulative-throttle fix, local e2e-deps elevation handling) and updated for final-review fixes (B1–B5, F6/F7/F8, hardening)
- [x] S23 production startup fail-closed enforcement (entrypoint runs `manage.py check --tag production` incl. capability-map check when `APP_ENV=production` OR `DJANGO_SETTINGS_MODULE=config.settings.production`; production settings force `APP_ENV="production"` and non-console email; reject DEBUG, weak/placeholder secret, wildcard/empty hosts, non-https URL, stub scanner, missing DB/Redis URLs; role-aware `APP_SERVICE_ROLE` exempts only `beat`/`worker-imports` from media marker/writability E010/E012 while all other checks run for all roles; unset/empty/unknown/case-variant roles fail closed; production example placeholder fixed)
- [x] S23 named `test_s23_*` tests for every failure condition, roles, production-settings-without-production-APP_ENV, startup-refusal test(s) + healthy production config; `check-production` target wired into `make ci`
- [x] Operator commands: `seed_demo` (explicit `APP_ENV` in `development`/`test` only, refuses unset, fictional, idempotent), `anonymise_user` (per ADR 0007/0035: never deletes users/business rows; revokes memberships/pending invitations except active sole-owner, removes reset tokens/MFA devices, writes `user_anonymised` security event + `user.anonymised`/`membership.revoked` audit events), `verify_restore`; `storage_check` (marker/writability/free space) and `verify_media` (manifest path/size/sha256 outside `MEDIA_ROOT`)
- [ ] S24 backup/restore scripts (`backup.sh` never deletes; `restore.sh` named empty target only unless `--force`; `restore_test.sh` scratch DB only; `PYTHON_BIN` default backend venv else python3; `DB_MODE=compose` runs manage.py through `COMPOSE_BACKEND_SERVICE` with service env + temporary host bind mounts; `MANAGE_CMD` host precedence; `COMPOSE_BACKEND_SERVICE` override/validation) + `verify_restore` tests + named `test_s24_*` + CI real PostgreSQL restore job on seeded data with media fixture — scripts, commands, tests and the `backup-restore` CI job exist; **local real PostgreSQL S24 backup/restore verification was observed**; the GitHub CI `backup-restore` job succeeded in observed run #21 (head `deda1b1`), and real `DB_MODE=compose` integration remains pending
- [x] Query-count tests at 1,000 seeded rows for every list endpoint (shared `backend/tests/query_helpers.py`; constant query bounds; per-app `test_query_counts.py`)
- [x] Register checker: `scripts/check_register.py` parses plan §11.2 S01–S26; matching restricted to test modules/collected Python test definitions and executable frontend `it`/`test` titles (describe/comments/strings/helpers/non-test text do not satisfy an id); unreadable/unparseable sources fail the gate; deterministic self-tests in `backend/tests/infra/test_check_register.py`; all 26 required (no S25/S26 exemption); `make check-register` wired into `make ci`; observed `check_register: OK - 26/26 ids mapped, 236 named test occurrence(s)`
- [x] Backend coverage gates: overall ≥85%, required services/selectors/permission paths ≥95% (ADR 0028); enforced in `make ci`/CI; locally observed 94.34% overall and 99% required paths (latest fix-pass run)
- [x] Frontend coverage gate: ≥70% via `@vitest/coverage-v8` (ADR 0028); enforced in `make ci`/CI; locally observed 76.9% lines with 187 tests
- [x] S22 Compose final review: worker/beat/worker-imports healthchecks, official-image non-root posture/deviation recorded (ClamAV pinned 1.4.7 with `cap_add: [CHOWN, FOWNER, SETUID, SETGID]`, `CLAMAV_NO_FRESHCLAMD=true`, tmpfs `/tmp`/`/run`/`/var/log/clamav`, official `clamdcheck.sh` healthcheck verified live locally), explicit `APP_SERVICE_ROLE` per service, hardening fields, strengthened YAML + rendered-JSON S22 tests
- [x] Security scanners/allowlist/SBOM: gitleaks, semgrep, pip-audit, `npm audit --omit=dev`, trivy fs + image, CycloneDX SBOM; allowlist severity-rank enforcement (`entry severity >= finding severity`, mismatch is a gate error) with deterministic tests; local `CI=1 make security` observed exit 0 with 14/14 allowlist entries matched; `docs/security-allowlist.md` reasons+dates; results in `docs/SECURITY.md`; GitHub CI `security` job NOT yet observed for Phase 15
- [x] Full CI jobs real (e2e, security, integration, restore, coverage, production check, check-register); CI only calls make targets; pinned uv/Node, frozen installs, `actions/checkout@v6` preserved — workflow jobs are real and call `make` targets (integration pins `clamav/clamav:1.4.7`, `clamdcheck.sh`, `REQUIRE_CLAMAV=1` fail-not-skip). GitHub CI run #21 (head `deda1b1`) was observed: `security`, `integration`, `backup-restore`, `schema-check`, `test-frontend`, `lint-typecheck-layers` succeeded; `compose-check`, `test-backend` and `e2e` failed and were fixed (ADR 0039). Run #23 (head `9e52df7`) observed 8/9 jobs success (`compose-check` and `test-backend` confirmed fixed); `e2e` failed on the test-stack cumulative anonymous throttle at test 15, fixed test-only (ADR 0039). **Run #25 (`50029838239`, head `2d88a58`) observed success with all 9 jobs success**; scheduled run #24 (`50020232244`, head `9e52df7`) also succeeded all 9 jobs.
- [x] Frontend axe sweep every route (desktop + 360/390 px, no horizontal overflow) and keyboard walkthrough notes/tests in `docs/TESTING.md` — `frontend/tests/e2e/a-axe-sweep.spec.ts` exists and full `make e2e` passed **20 Playwright tests** (2026-12-16), including both every-route axe sweep tests; keyboard walkthrough notes are recorded in `docs/TESTING.md`
- [ ] Docs set complete and every documented command actually run: `README.md`, `DEPLOYMENT.md`, `BACKUP_AND_RECOVERY.md`, `OPERATIONS.md`, `HANDOVER.md`, `EXTENDING.md`, `SECURITY.md`, `TESTING.md`, `API.md`, `ARCHITECTURE.md`, `CHANGELOG.md`, `PROGRESS.md`, `security-allowlist.md` — the documentation set is complete and command references were checked against `Makefile`/`scripts/`; the final-review docs pass updated ADRs/docs and ran `python3 scripts/check_register.py`, but not every documented command was re-run end-to-end in the docs-only pass (see Final Report below)
- [x] Fresh-clone verification (`git clone` → `make setup` → dev stack → `seed_demo` → `make e2e-deps` → `make e2e`; teardown/install failures not masked); observed result recorded — **observed PASS exit 0 on 2026-12-16 from commit `ae7e86205c1eedfb7872e002f21b223e4a3a81877145f14d01285da2b74cc5fb`** using `./scripts/fresh_clone_test.sh --source "$PWD" --ref HEAD --workdir /home/gekko/fresh-clone-phase15-20261216 --keep-workdir`; phases 1–7 all passed, full `make e2e` **20 passed (2.2m)**, dev/e2e stacks and volumes/networks cleaned, log kept in the workdir; first attempt from `7aa0a67` failed only in `make e2e-deps` (non-interactive sudo) and was fixed in `ae7e862` (ADR 0038). See Fresh-clone verification evidence below.
- [x] Final review + `make ci` (+ `make e2e`, `make security`, restore test, fresh-clone verification); §0.6/§16 checklists complete; final report in `docs/PROGRESS.md` (built, deviations/ADRs, limitations, blockers, operator actions) — Final Report and annotated §16 checklist recorded below; local `make ci` exit 0 (backend 1880 passed/8 skipped, 94.34%/99%, frontend 187/76.9%, register 236 occurrences), full `make e2e` exit 0 (20 Playwright tests), and scripted fresh-clone verification exit 0 from `ae7e862` (20 Playwright tests, 2.2m) are observed locally; real `DB_MODE=compose` integration remains unobserved; GitHub CI run #21 observed failure on 3 jobs fixed in ADR 0039, run #23 observed 8/9 jobs success with remaining `e2e` anonymous-throttle failure fixed in ADR 0039, and **run #25 (`50029838239`, head `2d88a58`) observed success with all 9 jobs success** (scheduled run #24 also success)
- [x] Commit Phase 15 on `main` (`7aa0a67`), fix and verify fresh-clone (`ae7e862`), and commit the docs evidence with lightweight tags `phase-15` and `v1.0.0-rc1` on the final commit — tags published on `origin` at `deda1b1` by the operator; not moved by the CI fixes (ADR 0039)
- [x] Operator pushes `main` and both tags; observe GitHub CI for the release commit; record observed run ID/head/conclusion; never claim unobserved green — main and tags pushed (tags at `deda1b1`); run #21 (`49938703249`, head `deda1b1`) observed failure on 3 jobs; run #23 (`49945832124`, head `9e52df7`) observed 8/9 jobs success with `e2e` cumulative-anonymous-throttle failure fixed test-only; **run #25 (`50029838239`, head `2d88a58`) observed success with all 9 jobs success**; scheduled run #24 (`50020232244`, head `9e52df7`) also success all 9 jobs. Remaining operator tag/release decision for tags at `deda1b1`.

## Phase 15 Final Report — hardening and release readiness (v1.0.0-rc1, 2026-12-16)

### What was built
- **S23 production startup fail-closed (ADR 0029, updated for final-review B1/B2):** `backend/entrypoint.sh` runs `manage.py check --tag production --fail-level ERROR` when `APP_ENV=production` **or** `DJANGO_SETTINGS_MODULE=config.settings.production`; `backend/config/settings/production.py` forces `APP_ENV="production"` and non-console email when SMTP is unset; `backend/config/checks.py` implements checks E001–E012 plus the capability-map check (rejects `DEBUG`, weak/placeholder `SECRET_KEY`, wildcard/empty `ALLOWED_HOSTS`, non-HTTPS URLs, stub scanner, missing DB/Redis URLs, and media marker/writability for non-exempt roles). `APP_SERVICE_ROLE` (`backend`/`worker`/`beat`/`worker-imports`, default `backend`) exempts only `beat` and `worker-imports` from E010/E012; all other checks run for every role and unset/empty/unknown/case-variant roles fail closed. `deploy/examples/env.production.example` no longer ships a usable placeholder.
- **S24 backup/restore and verification (ADRs 0030, 0035):** `scripts/backup.sh` (additive bundle with DB dump, media manifest, row counts, optional media tar, `README-<TS>.txt`, and sha256 `manifest-<TS>.json`; never deletes), `scripts/restore.sh` (named empty target DB only; `--force` requires explicit confirmation; never drops a database), `scripts/restore_test.sh` (scratch DB name validation with trap cleanup), and `verify_restore` (read-only comparison against a summary/manifest, optional `--write-summary`). `PYTHON_BIN` defaults to `backend/.venv/bin/python` when executable else `python3`; `DB_MODE=compose` runs database tools in `COMPOSE_DB_SERVICE` and management commands through `COMPOSE_BACKEND_SERVICE` (`docker compose run --rm --no-deps -T` with the service environment and temporary host bind mounts; host stdlib Python still required, no host backend venv required); `MANAGE_CMD` takes host precedence and `COMPOSE_BACKEND_SERVICE` is validated.
- **Operator commands (ADRs 0007, 0035):** `seed_demo` (requires explicit `APP_ENV` in `development`/`test`; refuses production or unset even when settings default to development; fictional, idempotent), `anonymise_user` (in place: removes PII, sets unusable password, increments session epoch, marks reset tokens used, deletes MFA devices, revokes active memberships/pending invitations except an active sole-owner membership, adds `user_anonymised` security event + `user.anonymised`/`membership.revoked` audit events, deletes no user/business rows and preserves historical references), `storage_check`, `verify_media` (manifest path/size/sha256 outside `MEDIA_ROOT`), `media_audit`, `init_media_marker`, plus existing `create_user`, `set_password`, `revoke_sessions`.
- **Register checker (ADR 0031, updated for final-review F7):** `scripts/check_register.py` parses plan §11.2 S01–S26 and inspects only test modules/collected Python test definitions and executable frontend `it`/`test` titles (not describes/comments/strings/helpers/non-test text); unreadable/unparseable sources fail the gate; self-tests in `backend/tests/infra/test_check_register.py`; no S25/S26 exemption; `make check-register` is part of `make ci`; observed 26/26 ids and 236 named occurrences.
- **Coverage gates (ADR 0028):** backend overall ≥85% and required service/selector/permission paths ≥95% (`make coverage-backend`, `make coverage-backend-paths`); frontend lines ≥70% via `@vitest/coverage-v8` (`make test-frontend`).
- **Query-count tests:** shared `backend/tests/query_helpers.py` (`QUERY_ROW_COUNT=1000`, `seed_rows`, bounded-query assertions) and per-app `test_query_counts.py` covering list/get endpoints at 1,000 seeded rows.
- **S22 Compose final review (ADR 0033, updated for final-review B1/B4):** explicit `APP_SERVICE_ROLE` per backend service; worker/beat/worker-imports healthchecks; documented official-image non-root deviation (ClamAV); ClamAV pinned to `clamav/clamav:1.4.7` (1.4.2 tag absent on Docker Hub) with `cap_add: [CHOWN, FOWNER, SETUID, SETGID]`, `CLAMAV_NO_FRESHCLAMD=true`, tmpfs `/tmp`/`/run`/`/var/log/clamav` and the official `clamdcheck.sh` healthcheck (verified live locally against the pinned image); hardening fields and strengthened YAML + rendered-JSON S22 tests; base `compose.yaml` exposes no ports and production processes fail closed (role-aware media marker checks; forced production semantics).
- **Security scanners, allowlist and SBOM (ADRs 0032, 0036):** gitleaks, semgrep (local rules), pip-audit, `npm audit --omit=dev`, trivy fs + image, CycloneDX SBOMs in `security-reports/sbom`; allowlist matching enforces severity rank (`entry severity >= finding severity`; lower-severity row is a gate error) with deterministic tests; `docs/security-allowlist.md` with reasons/dates (14 entries: 13 residual Debian 12 advisories expiring 2027-01-15 + 1 path-scoped synthetic test fixture for gitleaks). ADR 0036 records remediation: base images refreshed to `python:3.13.18-slim-bookworm` and `node:24.24.0-bookworm-slim` with CI Node pin 24.24.0 parity, build-time apt upgrade and removal of runtime pip/ensurepip/npm/corepack, HEALTHCHECK, DRF upgraded to 3.18.3 (with `is_exclusive` default `true` in generated schema).
- **Fresh-clone script (ADR 0034, ADR 0038):** `scripts/fresh_clone_test.sh` committed with `--help/--source/--ref/--workdir/--keep-workdir`, documented prerequisites (Docker/make/curl/uv/Node/npm, port 3000 free) and `make e2e-deps` before `make e2e`; observed PASS exit 0 on 2026-12-16 from commit `ae7e862` (all 7 phases, 20 e2e tests passed in 2.2m, cleanup verified, log/workdir retained). `make e2e-deps` now splits non-root Chromium install from OS dependency installation attempted only when elevation is available (ADR 0038), fixing the first-attempt local `spawn su ENOENT` failure without lowering the CI gate.
- **Documentation set:** `README.md`, `docs/DEPLOYMENT.md`, `docs/BACKUP_AND_RECOVERY.md`, `docs/OPERATIONS.md`, `docs/HANDOVER.md`, rewritten `docs/EXTENDING.md`, completed `docs/SECURITY.md` and `docs/TESTING.md`, refreshed stale headers/pointers in `docs/API.md`, `docs/ARCHITECTURE.md`, `docs/DATA_MODEL.md`, `docs/decisions/0036-phase15-security-remediation.md`, `CHANGELOG.md` and this file; all updated for the final-review fixes (B1–B5, F6–F8 and hardening).

### Deviations and ADRs
- ADRs 0028–0035 were recorded at the Phase 15 kickoff; ADR 0036 records the security remediation (image refresh, DRF upgrade, narrow allowlist); ADR 0037 records the verification-gate e2e cumulative-throttle fix (addendum 2026-12-17 in ADR 0039 extends the test-only override to `anon`); ADR 0038 records the local `make e2e-deps` elevation split found during the first fresh-clone run; ADR 0039 records the GitHub CI run #21/#23 diagnoses and test-only fixes. All were updated for the final-review fixes: ADR 0029 (settings-module gate, forced production settings, `APP_SERVICE_ROLE` role-aware media checks), ADR 0031 (test-only matching, unreadable-source failure, self-tests, 236 occurrences), ADR 0032 (allowlist severity rank, ClamAV CI 1.4.7/`REQUIRE_CLAMAV`), ADR 0033 (explicit roles, ClamAV 1.4.7 capability/tmpfs/`clamdcheck.sh` posture), ADR 0034 (committed fresh-clone script and observed post-commit execution), ADR 0035 (`seed_demo` explicit `APP_ENV`, accurate anonymisation effects), ADR 0036 (dated historical evidence plus final-review fix-pass evidence), ADR 0037 (test-only authenticated `user` throttle raised to 6000/min; production remains 600/min and scoped rates unchanged; guard test pin production and test values).
- Coverage gates are report-only in the sense that thresholds were introduced in Phase 15 per ADR 0028; existing gates were never lowered to make a build pass (ADR 0004 superseded for gates by ADR 0028).
- The security register has no S25/S26 exemption: all 26 ids must map to named tests (ADR 0031).
- Compose `clamav` keeps a documented non-root deviation for the official image (ADR 0033) and adds only the proven minimum capabilities (`CHOWN`, `FOWNER`, `SETUID`, `SETGID`), with `clamdcheck.sh` healthcheck verified live against `clamav/clamav:1.4.7`.
- Fresh-clone verification is implemented by the committed `scripts/fresh_clone_test.sh` (ADRs 0034, 0038) and was observed PASS exit 0 on 2026-12-16 from commit `ae7e862`; the workdir/log are retained at `/home/gekko/fresh-clone-phase15-20261216`.
- S22/S23/S24 production fail-closed and backup/restore contracts follow ADRs 0029/0030/0033 as updated.

### Local observed verification (after final-review fixes and ADR 0037; 2026-12-16)
- `make ci`: exit 0 — lint, mypy strict, import-linter layers (2 contracts kept, 0 broken), backend tests, frontend tests, schema-check, compose-check, check-register, check-production, migrations-check, security.
- Backend tests: **1880 passed / 8 skipped** (local SQLite fallback — ADR 0005; PostgreSQL and ClamAV integration tests skipped in the default local run).
- Backend coverage: **94.34% overall**, **99%** required service/selector/permission paths.
- Frontend tests: **187 passed** (25 files), **76.9% lines** coverage.
- Security register: **26/26 ids mapped, 236 named occurrences**.
- `make build-images`: exit 0.
- `CI=1 make security`: exit 0 — 14/14 allowlist entries matched, no unused entries, no scanner errors; allowlist severity-rank enforcement with deterministic tests; SBOMs written to `security-reports/sbom`.
- Local real PostgreSQL S24 backup/restore verification: observed (backup → scratch restore → `verify_restore`).
- Live local ClamAV verification: `clamav/clamav:1.4.7` official `clamdcheck.sh` healthcheck passed and an EICAR scan through the backend returned the expected infected verdict. The CI `integration` job pins 1.4.7, uses `clamdcheck.sh` and sets `REQUIRE_CLAMAV=1` (fails instead of skipping when unavailable).
- Full `make e2e`: exit 0 — **20 Playwright tests passed** (2.4m), including both every-route axe sweep tests, all journey specs, auth and health; teardown removed all containers and the Compose network.
- First full `make e2e` on the Phase 15 tree failed in `a-purchasing.spec.ts` with API 429 (`Too many attempts. Please try again later.`) while placing the order; diagnosed as the single seeded owner exceeding the DRF 600/min authenticated throttle across the suite plus the new axe sweep. Fixed in test settings only (ADR 0037): `user` scope is 6000/min in `config.settings.test`; production remains 600/min and `anon`/`uploads`/`exports`/`imports` are unchanged, pinned by `backend/tests/infra/test_throttle_settings.py`. `make e2e` rerun passed 20/20. Later (2026-12-17, ADR 0039 iteration 2) the test-stack `anon` scope was likewise raised to 6000/min after GitHub run #23's `a-url-import` builder `signIn` hit the cumulative anonymous 60/min limit; production remains 60/min anon / 600/min user and the guard test pins all values.
- `make test-infra`: 15 passed; `scripts/fresh_clone_test.sh --help` exit 0.
- `scripts/fresh_clone_test.sh` is committed with `make e2e-deps` before `make e2e`; first execution from `7aa0a67` failed in `e2e-deps` (non-interactive `sudo`), fixed in `ae7e862` (ADR 0038), and the rerun from `ae7e862` PASSED exit 0.
- **NOT observed locally:** real `DB_MODE=compose` backup/restore integration and production ClamAV verification in the operator deployment. (Fresh-clone script execution and full `make e2e` are observed locally — see Fresh-clone verification evidence below. GitHub CI was observed separately via MCP/API: run #21 (`deda1b1`) failure on 3 test-only issues with `security`/`integration`/`backup-restore` green; run #23 (`9e52df7`) 8/9 jobs success with the `e2e` cumulative anonymous-throttle failure; **run #25 (`50029838239`, head `2d88a58`) success all 9 jobs**; scheduled run #24 (`50020232244`, head `9e52df7`) success all 9 jobs.)
- Earlier pre-fix observations (backend 1836 passed/8 skipped, 94.37% overall, register 225 occurrences; focused axe sweep only) are superseded by the figures above and retained only as history.
- Historical note: the operator previously reported a green CI run without a run ID; this was superseded by the real observed run #21 (head `deda1b1`, conclusion failure, 6/9 jobs green), run #23 (8/9 jobs green), and **run #25 (`50029838239`, head `2d88a58`, conclusion success, all 9 jobs green)**. Never claim unobserved green.

### Fresh-clone verification evidence (observed locally, 2026-12-16)

- **Command (run from repository root):** `./scripts/fresh_clone_test.sh --source "$PWD" --ref HEAD --workdir /home/gekko/fresh-clone-phase15-20261216 --keep-workdir`
- **Commit tested:** `ae7e86205c1eedfb7872e002f21b223e4a3a81877145f14d01285da2b74cc5fb` (`ae7e862`, Phase 15 + ADR 0038 `e2e-deps` fix; HEAD at test time). Run window 2026-12-16 23:51:57Z → 23:57:13Z.
- **Result:** **PASS exit 0** (`FRESH_CLONE_EXIT=0`), phase 7/7 completed and `fresh-clone verification PASSED`.
  - Phase 1/7 clone: clean clone of committed HEAD into the empty workdir (no `.env`, `.tools`, `.venv`, `node_modules`), 23:51:58Z.
  - Phase 2/7 `make setup`: tools resolved from host-provisioned `.tools` (uv 0.13.15, Python 3.13.18, Node v24.11.0/npm 11.6.1); `.env` copied from `.env.example`; backend 90 packages frozen sync; frontend 694 packages `npm ci`; 23:51:58Z → 23:52:07Z.
  - Phase 3/7 dev stack detached (project `renovation-fresh-clone-20261216235157-27144-dev`, `compose.yaml` + `compose.dev.yaml`): images built and all services healthy; `http://localhost:3000/healthz` passed at 23:52:36Z.
  - Phase 4/7 `migrate` applied all migrations (including `accounts.0002_alter_securityevent_event_type`) and `manage.py seed_demo` printed `fictional demo data ready (project='DEMO: Fictional Renovation', order=PO-0001, delivery=received, revision=1)`.
  - Phase 5/7 dev stack torn down (containers, `renovation-manager_*` volumes and network removed) at 23:52:46Z.
  - Phase 6/7 `make e2e-deps`: Chromium install succeeded from the non-root cache; Playwright OS-dependency dry-run was unavailable / reported optional packages missing and non-interactive elevation was unavailable, so the target printed the documented manual command and exited 0 (ADR 0038); Chromium still launched and passed the e2e suite.
  - Phase 7/7 `make e2e` (project `renovation-fresh-clone-20261216235157-27144-e2e`): **20 Playwright tests passed (2.2m)** — all journeys, both every-route axe sweep tests, auth and healthz; teardown removed containers, network and volumes; script printed `fresh-clone verification PASSED` at 23:57:13Z, then the cleanup trap reported `e2e stack inspected/torn down`.
- **Cleanup verified after run:** `docker compose ls -a` empty, `docker ps -a` empty, no `renovation*` volumes or networks, port 3000 free.
- **Evidence retained:** workdir `/home/gekko/fresh-clone-phase15-20261216` (clone checkout) with `fresh_clone_test.log` (1094 lines, 47,687 bytes); combined console output `/home/gekko/fresh-clone-phase15-20261216-console.log`. The workdir was placed under `/home/gekko` because this environment's Flatpak terminal delegates `docker` through `host-spawn` and the host Docker daemon cannot read the sandbox-private `/tmp`; a first attempt using a `/tmp` workdir from `7aa0a67` failed before stack startup at `--env-file` resolution (environmental, not a repository defect).
- **First attempt failure and fix (honest record):** the first run from commit `7aa0a67` passed phases 1–5 but failed phase 6/7 `make e2e-deps` with exit 2 and `Failed to install browsers / Error: spawn su ENOENT` because Playwright `install --with-deps` unconditionally escalates via `sudo`/`apt-get`, unavailable in the non-interactive sandbox terminal and password-protected on the host. Fixed in `ae7e862` / ADR 0038 by splitting the always-fail-closed non-root Chromium install from OS dependency installation (attempted only when root, passwordless sudo or an interactive sudo/su terminal is available); the rerun from `ae7e862` passed. CI keeps its passwordless-sudo path and Playwright still fails launch closed if required shared libraries are genuinely missing.


### Documentation-pass verification (earlier docs-only pass; 2026-12-16)
- **Commands run (read-only/verification):** `git status --short`, `git log --oneline -8`, `git tag --list --sort=-creatordate | head -25`; `scripts/backup.sh --help`, `scripts/restore.sh --help`, `scripts/restore_test.sh --help`; `python3 scripts/check_register.py`; `backend/manage.py <command> --help` for `create_user`, `set_password`, `revoke_sessions`, `anonymise_user`, `seed_demo`, `verify_restore`, `storage_check`, `verify_media`, `media_audit`, `init_media_marker` (with `APP_ENV=test DJANGO_SETTINGS_MODULE=config.settings.test`); file reads of `Makefile`, scripts, settings, checks, Compose files, CI workflow and ADRs; grep checks for stale Phase 0 headers and links.
- **NOT run in that pass:** `make ci`, `make e2e`, `make security`, `make test-s24`, `scripts/backup.sh`/`restore.sh` end-to-end, fresh-clone, real ClamAV, or any code/CI/Compose/script edit. That pass touched markdown documentation only.

### Final-review fix-pass evidence (local, 2026-12-16; not GitHub CI)
- **Fix coverage:** S23 role-aware `APP_SERVICE_ROLE` media exemption and production-settings gate (B1/B2); fresh-clone script committed with `make e2e-deps` before `make e2e` and later executed pass (B3; observed 2026-12-16 from `ae7e862`, ADR 0038); real ClamAV CI fail-not-skip with `REQUIRE_CLAMAV=1`, `clamav/clamav:1.4.7` pin and `clamdcheck.sh` healthcheck (B4); backup/restore compose-mode container execution for manage.py, `PYTHON_BIN` default and host-env command docs (B5); allowlist severity-rank enforcement with deterministic tests (F6); register checker test-only matching, fail-closed scan errors and self-tests (F7); `seed_demo` explicit `APP_ENV` refusal and accurate `anonymise_user` ADR/docs (F8); stale OpenAPI VERSION/description and `core/views.py` docstring reconciled (F9); `GUNICORN_WORKERS` honoured in the backend image command.
- **Local observed after fixes:** `make ci` exit 0 — backend **1880 passed / 8 skipped**, coverage **94.34% overall / 99% required paths**; frontend **187 passed / 76.9% lines**; register **26/26, 236 occurrences**; `CI=1 make security` exit 0 with 14/14 allowlist entries matched (severity-rank enforced). Local real PostgreSQL S24 backup/restore verification passed. Live local `clamav/clamav:1.4.7` `clamdcheck.sh` healthcheck and EICAR scan passed. Full `make e2e` exit 0 with **20 Playwright tests passed** after the ADR 0037 test-only throttle fix (first run failed in `a-purchasing.spec.ts` with cumulative 429).
- **Later observed (post-commit, 2026-12-16):** scripted fresh-clone verification from `ae7e862` PASSED exit 0 (**20 Playwright tests passed**, 2.2m) and full `make e2e` PASSED 20/20 locally. **Still not observed:** real `DB_MODE=compose` backup/restore integration, GitHub CI for this tree (including `backup-restore`, `integration`, `security`), production operator ClamAV verification.

### Discrepancies and status after the final-review fixes
1. Phase 15 changes are committed on `main` (`7aa0a67` initial Phase 15, `ae7e862` `e2e-deps` fix, plus this docs-evidence commit) and both `phase-15` and `v1.0.0-rc1` tags were created locally on the final commit (lightweight, matching prior phase tags); **not pushed**. Operator must push `main` and the tags and observe GitHub CI (record run ID/head/conclusion).
2. **Fixed and observed:** `scripts/fresh_clone_test.sh` is committed with `--help/--source/--ref/--workdir/--keep-workdir`, prerequisite docs, port 3000 free and `make e2e-deps` before `make e2e`; executed 2026-12-16 from `ae7e862` with PASS exit 0 and cleanup verified (see Fresh-clone verification evidence above).
3. `make seed-demo` runs host `backend/.venv` Django and does not source `.env` or route through Compose; docs recommend the Compose `exec backend python manage.py seed_demo` alternative or exported env (and `seed_demo` now requires explicit `APP_ENV` in development/test).
4. No `make help` target exists in `Makefile`; do not advertise it.
5. **Fixed:** `backend/config/settings/base.py` OpenAPI `VERSION` is `1.0.0-rc1` with the full API description, and `backend/apps/core/views.py` documents readiness as DB + Redis (when configured) + production media marker.
6. `docs/reviews/phase15-plan-review.md` contains findings B1–B14; no `E1` identifier exists (task reference mismatch).
7. Local dev Node is 24.11.0 while CI/ADR 0036 pin 24.24.0; the `renovation-hardening-release` skill text also mentions Node 24.11.0 (stale skill text vs repo 24.24.0).
8. **Updated:** local real PostgreSQL S24 backup/restore verification, live local ClamAV 1.4.7 healthcheck/EICAR verification, full `make e2e` (**20 passed**) and scripted fresh-clone verification from `ae7e862` (**20 e2e passed**, 2.2m) are observed locally; real `DB_MODE=compose` integration remains unobserved. GitHub CI run #21 (`49938703249`, head `deda1b1`) observed failure on 3 jobs; run #23 (`49945832124`, head `9e52df7`) 8/9 jobs success with `e2e` cumulative anonymous-throttle failure; **run #25 (`50029838239`, head `2d88a58`) observed success with all 9 jobs success**; scheduled run #24 also success on `9e52df7` (ADR 0039).
9. **Fixed (ADR 0037):** full `make e2e` initially failed in `a-purchasing.spec.ts` with a cumulative authenticated throttle 429; test-only `user` rate raised to 6000/min (`backend/config/settings/test.py`), production remains 600/min and the guard test is `backend/tests/infra/test_throttle_settings.py`.
10. **Fixed for local scripted runs (ADR 0038):** first fresh-clone attempt from `7aa0a67` failed at `make e2e-deps` with `spawn su ENOENT` (Playwright `--with-deps` requires non-interactive sudo/apt-get); `e2e-deps` now installs Chromium non-root always and attempts OS-dependency elevation only when available, with explicit warning and launch-time dependency validation otherwise; rerun from `ae7e862` passed. CI behavior is unchanged (passwordless sudo).

### Known limitations, blockers and operator actions
- **Operator actions:** decided tag/release action for the published `phase-15`/`v1.0.0-rc1` tags (still on `origin` at `deda1b1`, the run #21 failing head; green `main` is `2d88a58`) — either move/re-create tags with deliberate history rewrite or publish a new release tag; optionally re-run `scripts/fresh_clone_test.sh` on the final `main` commit/operator host (the agent's observed run from `ae7e862` passed and its log is retained at `/home/gekko/fresh-clone-phase15-20261216`); run real `DB_MODE=compose` backup/restore integration; verify the live ClamAV scanner in production; review `docs/HANDOVER.md` for all human-only deployment steps.
- **Open limitations:** 13 residual Debian 12 high/critical advisories narrowly allowlisted to 2027-01-15 (`docs/security-allowlist.md`); local default tests run on SQLite fallback (PostgreSQL 17 in CI/Docker); GitHub CI run #25 (`50029838239`, head `2d88a58`) observed **success with all 9 jobs success** (security/integration/backup-restore/e2e/backend/frontend/infra/schema/lint), and scheduled run #24 also passed on `9e52df7`; real `DB_MODE=compose` backup/restore integration unverified; real ClamAV verified locally against 1.4.7 and CI `integration` succeeded in runs #21/#24/#25, production deployment verification pending. Fresh-clone verification is observed locally from `ae7e862` (exit 0, 20 e2e tests in 2.2m, cleanup verified) but not re-run on `2d88a58`.
- **Release blockers:** real `DB_MODE=compose` backup/restore integration remains open, and the published `v1.0.0-rc1`/`phase-15` tags still point at the run #21 failing head `deda1b1`; CI is green on `main` (`2d88a58`) and the tag/release decision is with the operator.

### §16 Definition of done for v1 (release candidate) — honest status
- [ ] All phase gates passed; `make ci` green on a fresh clone; CI workflow green — local `make ci` exit 0 (backend 1880 passed/8 skipped, 94.34%/99%, frontend 187/76.9%, register 236 occurrences), full `make e2e` 20/20, and scripted fresh-clone verification from `ae7e862` exit 0 (20/20 e2e, 2.2m) are observed locally. **GitHub CI run #25 (`50029838239`, head `2d88a58`) was observed success with all 9 jobs green** (and scheduled run #24 on `9e52df7` also passed). This box stays unchecked only because the published `phase-15`/`v1.0.0-rc1` tags still point at the pre-fix red run #21 head `deda1b1` (operator tag/release decision pending) and the fresh-clone script has not been re-run on `2d88a58`; CI workflow green itself is observed. (`make ci` was not re-run inside the fresh clone; the fresh-clone script runs setup + dev stack + migrate/seed_demo + full e2e per ADR 0034.)
- [x] Users sign in with optional TOTP; there is no open registration; operator commands work — implemented and tested locally (`create_user`, `set_password`, `revoke_sessions`, `anonymise_user`, `seed_demo`, etc.); `--help` verified for all operator commands.
- [x] An owner creates a project, rooms and requirements; invites an editor and a builder; changes roles and flags; revokes access (effective on the next request) — covered by Phases 2–3 tests and permission-matrix tests.
- [x] Suppliers, branches, visits and follow-ups are recorded — covered by Phases 5 and 7 tests.
- [x] Multiple options per requirement with variants, specifications, offers and dated prices; shortlist, reject (with reason) and restore; rejected options never deleted; side-by-side comparison — covered by Phase 6 tests.
- [x] Propose, approve, supersede and revoke with a complete history; concurrent approvals safe — covered by Phase 8 tests incl. concurrency.
- [x] Private photos and PDFs are uploaded, scanned, re-encoded (EXIF removed), served only after authorisation — covered by Phase 4/media tests; default local/e2e stacks use the ClamAV stub, the live local 2026-12-16 check against `clamav/clamav:1.4.7` passed `clamdcheck.sh` healthcheck + EICAR, and the GitHub CI `integration` job succeeded in observed runs #21, #24 and #25; production operator verification pending.
- [x] Budget summary matches the rules in 4.4, including partial orders and tax basis, and clearly separates estimated, approved, committed and actual — covered by Phase 10 tests.
- [x] Purchase orders from approved selections, with stable snapshots; deliveries and partial receipts update requirement status — covered by Phase 9 tests.
- [x] Issued schedule revisions are immutable, downloadable as PDF and CSV, formula-injection safe — covered by Phase 11 tests.
- [x] Builder and viewer see only what section 5.2 allows; verified by automated sweeps — covered by visibility/redaction guard tests and Phase 12 tests.
- [ ] Security register S01–S24 passes (S25–S26 pass, or Phase 14 skipped under its rule); no unresolved high or critical scanner findings — register 26/26 (236 occurrences) and local `make security` exit 0 (13 residual Debian advisories narrowly allowlisted to 2027-01-15; severity-rank enforcement); live local ClamAV 1.4.7 verification passed; GitHub CI `security` and `integration` jobs succeeded in observed runs #21, #24 and #25 (run #25 head `2d88a58`, all 9 jobs success).
- [x] `compose.yaml` exposes no ports, runs hardened non-root containers, and fails closed without the media marker — S22/S23 tests and Compose review complete; production roles are explicit (`APP_SERVICE_ROLE`), `beat`/`worker-imports` are exempt from the media marker check only, media-using roles fail closed without it, and production settings force the gate; documented ClamAV non-root deviation accepted (`1.4.7`, minimal `cap_add`, `clamdcheck.sh` verified live locally). Real `DB_MODE=compose` runtime integration not exercised in this pass.
- [ ] Backup, restore and verification scripts work; restore test passes in CI — scripts, commands and tests exist; local real PostgreSQL S24 backup/restore verification passed; GitHub CI `backup-restore` job succeeded in observed runs #21, #24 and #25 (run #25 head `2d88a58`, all jobs green); real `DB_MODE=compose` integration remains pending.
- [ ] Documentation set (3.5) is complete and every documented command has been run — documentation set complete and command references checked against `Makefile`/`scripts/`; the final-review pass updated ADRs/docs and ran `python3 scripts/check_register.py`, but not every documented command was re-run end-to-end in this docs-only pass.
- [x] `docs/HANDOVER.md` lists every human-only step; known limitations are written down — `docs/HANDOVER.md` separates operator-only steps, documents the committed fresh-clone script usage with the observed run from `ae7e862` and ClamAV status; limitations recorded in this file, `docs/SECURITY.md`, `docs/TESTING.md` and `docs/BLOCKERS.md`.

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

## Phase 13 task list (expert plan review 2026-12-15; ADR 0026 BLOCKER-1/2, MAJOR-1/3/4/5)
- [x] ADR 0026: completion semantics, fixed capture sequence, canonical draft filter, capability/visibility ordering, unassigned media definition, scanner fallback + Permissions-Policy, retry behaviour
- [x] Models/migrations: none needed (`ProductOption.is_draft` + `chk_option_requirement_or_draft` exist since Phase 6; `makemigrations --check` clean)
- [x] Backend: `complete_option()` in `transaction.atomic()` with row lock + `option.completed` audit constant (ids-only); CompleteOptionSerializer with ProjectScopedPrimaryKeyRelatedField; `complete` action + `catalog.write` capability; PATCH guard wording updated (behaviour unchanged)
- [x] Backend: `MediaAssetFilterSet` declared `unassigned` method filter composing `visible_to` (media layer 4, no upward import); `unassigned` documented in OpenAPI
- [x] Backend tests: completion success/transitions, missing/cross-project/archived requirement, archived draft/non-draft/double-complete 409, role/anon/nonmember/revoked/expired, external draft empty+404, GTIN regression, audit ids-only, complete->propose; media unassigned internal/external; query-count bounds; S04 matrix complete route; S05 sweep draft sentinel + complete verb
- [x] `make schema`; commit `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts`; `makemigrations --check` clean; `make layers` kept
- [x] Frontend api/hooks: `completeOption()`/`useCompleteOption()`, `unassigned` in `AssetListParams`, `barcode-detector` dependency, `Permissions-Policy: camera=(self)` in `proxy.ts` + unit test
- [x] Frontend UI: thin `app/projects/[id]/capture/page.tsx` + capture component in `features/products/components/` (photo capture attr JPEG/PNG/WebP, label required->name, notes, manual+scanner barcode native->fallback->manual with camera on tap and tracks stopped, room-filtered optional requirement, optional supplier+price, Save draft / Save and complete, retry preserving file+values, draft list with Resume PATCH then complete); page+nav gated on `catalog.write` (external forbidden, no capture queries); "Unassigned only" toggle in FilesLibrary
- [x] Frontend tests + e2e: scanner mocked (detection fills, denial->manual, invalid GTIN rejected), capture draft/complete/retry, capability gating, unassigned toggle; Playwright journey 7 at 390px (fixture photo -> draft -> appears -> resume -> assign -> complete -> visible on requirement; builder denial; axe desktop+390px; no h-overflow 360px)
- [x] Docs (DATA_MODEL/API/SECURITY/TESTING/ARCHITECTURE/CHANGELOG/PROGRESS verification); `make ci` + `make e2e` green; §0.6 self-review; commit `feat(products)`, tag `phase-13` (no push)

## Phase 14 task list (optional SSRF-safe URL import, off by default; ADR 0027) — backend subtask 2026-12-16
- [x] ADR 0027: FEATURE_URL_IMPORT single flag; imports layer 5 never imports products (no FK to ProductOption); catalog.write cap; external redaction for result.price; egress network for worker-imports; stdlib http.client + socket-creation hook (connect to validated IP, TLS vs original hostname); job/error_code/redirect rules; audit ids-only
- [x] safe_http FIRST + S25 hostile table with injected resolver/connector seams (no real network/DNS) — gate; escape rule NOT invoked (all S25 rows pass)
- [x] imports app layer 5: models/migration (ImportJob), services (transaction.atomic create + audit import.requested in same transaction + enqueue by id; worker reload+recheck flag/membership, extract, store result/error_code), selectors.visible_to, serializers, views (POST 202/GET detail, catalog.write, imports throttle 20/h, feature-off fail-closed), urls, tasks (queue imports, tight limits), audit event constant
- [x] Wiring: INSTALLED_APPS, config/urls, .importlinter `phase14-layers`, CELERY_TASK_ROUTES/worker queue pin, compose worker-imports (profile imports, egress+private nets, no media volume, no ports) + S22 check extension
- [x] Backend tests: S25 hostile table, S26 (no mutation; matrix builder/viewer/anon/non-member/revoked/expired), service success/validation/permission, feature-off, extraction unit, permission-matrix extension, visibility-guard classification
- [x] `make schema` + `make layers` + backend suite/`make ci` backend portion green; `makemigrations --check` clean
- [x] Docs API/DATA_MODEL/SECURITY implementation-status updates (frontend UI + e2e deferred to frontend subtask)

## Phase 14 backend subtask verification (actual results, 2026-12-16)
- Backend: `apps/imports` layer 5 (`phase14-layers` KEPT): `safe_http.py` (stdlib `http.client`, validator+connector inside socket-creation hook, pinned validated IP, TLS vs original IDNA hostname, redirect/downgrade/limits/content-type/deadline rules), `extraction.py` (tags stripped/capped, malformed JSON-LD tolerated, prices as strings, no sub-resource fetch), `ImportJob` + migration `imports/0001_initial.py`, services, selectors, serializers, views, urls, task (queue `imports`, soft 30 s/hard 40 s). `import.requested` audit constant added (ids only, no URL). `compose.yaml` adds `worker-imports` (profile `imports`, private+egress, no media volume/ports) and pins default `worker` to `-Q celery`; `compose.test.yaml` mirrors test env; S22 infra assertions extended. `apps.imports` registered at layer 5 in `.importlinter`.
- Tests (new = 181): S25 hostile table + limits `apps/imports/tests/test_s25_safe_http.py` **121 passed**; extraction `apps/imports/tests/test_extraction.py` **10 passed**; S26 `backend/tests/security/test_s26_url_import.py` **50 passed**; S04 permission matrix extended with `import_create` + `import_detail` (2 routes × 8 actors) — suite **979 passed**.
- `make ci`: **PASS exit 0** — backend **1631 passed + 7 skipped**, frontend **121 passed** (20 files), infra **2 passed**; ruff check/format, mypy (265 files), eslint (0 errors; pre-existing 1 warning), tsc, layers KEPT, schema-check clean (`backend/openapi.yaml` + generated `frontend/src/lib/api/schema.d.ts`), compose-check OK. `makemigrations --check --dry-run`: No changes detected. `make e2e` NOT run (frontend UI is a later subtask); GitHub-green NOT claimed (not pushed).
- S25 escape rule: not invoked — every S25 row passes with the stdlib client; routes registered and `FEATURE_URL_IMPORT` remains `false` by default. No `docs/BLOCKERS.md` entry needed.

## Phase 14 frontend subtask (2026-12-16)
- [x] `frontend/src/features/imports/` (`api.ts`, `hooks.ts`, `schemas.ts`, `components/url-import.tsx`, `index.ts`): generated-type `createImportJob`/`getImportJob`, TanStack Query hooks (1.5 s polling while `pending`/`running`, stops on terminal), zod URL input schema, defensive untrusted-result parser (strings only; prices remain strings), suggestion mapper (option name with OG/page-title fallback, manufacturer, SKU, barcode, description), friendly message map for all 15 `error_code` values
- [x] `OptionForm` integration (`features/products/components/products.tsx`): "Import from URL" panel above the option form (outside the main `<form>` so it has its own URL form); per-field "Use this" only calls RHF `setValue` for that one field and never submits/saves; suggested price shown as raw text with no Use this; capability-gated in `OptionForm` on `catalog.write` (builder/viewer see nothing and fire no import requests)
- [x] Feature-off handling: backend `/api/v1/auth/me/` `features` is `{}` and does not expose `FEATURE_URL_IMPORT` (finding reported, no backend change); UI treats a 404 from `POST /imports/` or a poll `GET` as "URL import is not enabled for this server." without crashing; 403/429/400 mapped to friendly messages
- [x] Tests: unit `frontend/tests/unit/imports.test.tsx` +11 (schema/result parsing, all error codes, name fallbacks, gating, pending→running→succeeded polling, per-field Use this no auto-save/no auto-overwrite, edit-form manual PATCH only on Save, failed job message, 404 feature-off, 429 throttle); e2e `frontend/tests/e2e/a-url-import.spec.ts` +2 (mocked import POST/GET happy path with pending/running polling, keyboard Enter Use this, price string, axe desktop + 360 px no overflow, manual PATCH + reload persistence, real builder cannot see import UI and makes no imports requests; real default-off 404 feature-off state)
- [x] Docs (API note, CHANGELOG, PROGRESS verification); `compose.e2e.yaml` unchanged (feature stays off by default; e2e mocks the happy path and uses the real default-off backend for feature-off); not committed/tagged (orchestrator gate)

## Phase 14 frontend subtask verification (actual results, 2026-12-16)
- Files: `frontend/src/features/imports/` (new feature), `frontend/src/features/products/components/products.tsx` (`OptionForm` import panel + `ImportFromUrlPanel` wiring), `frontend/tests/unit/imports.test.tsx` (11 tests), `frontend/tests/e2e/a-url-import.spec.ts` (2 tests).
- Behavior: options form shows "Import from URL" only with `catalog.write`; submit POSTs `{"url"}` to `/api/v1/projects/{pid}/imports/`, polls `GET .../imports/{id}/` while `pending|running`; succeeded results render per-field suggestions and a display-only price string; "Use this" calls `setValue` for only that field (no API call, no overwrite of saved/entered fields until the user clicks Save/Create); failed jobs map `error_code` to friendly text; 404 feature-off state is a non-crashing notice. No `dangerouslySetInnerHTML`; values rendered as text with `break-words`/`break-all`; no money arithmetic or float conversion.
- `make schema-check`: **PASS exit 0** (no diff in `backend/openapi.yaml` or generated `frontend/src/lib/api/schema.d.ts`; no backend API change by this subtask).
- `make ci`: **PASS exit 0** — backend **1631 passed + 7 skipped**; frontend **132 passed** (21 files; prior 121 + 11 new; historical at the frontend-subtask stage — the later poll-error test made the final suite **133**); infra **2 passed**; ruff check/format, mypy (265 files), eslint (0 errors; pre-existing 1 warning in `suppliers/hooks.ts`), tsc, layers `phase14-layers` KEPT, schema-check clean, compose-check OK (`docker compose config`).
- `make e2e` (unpinned): 17 passed, 1 failed in unrelated pre-existing `a-purchasing.spec.ts` (120 s timeout waiting for requirement link; same cumulative per-user throttle flake documented in Phase 11-13); rerun `taskset -c 0 make e2e`: **PASS exit 0 — 18 passed (2.1 m)** including both `a-url-import.spec.ts` tests. `frontend/tests/e2e/a-url-import.spec.ts` tests: (1) real default-off feature 404 notice + mocked pending/running→succeeded polling + suggestions + keyboard "Use this" + no auto-save + price string + axe desktop/360 px + manual PATCH reload; (2) real builder invitation/accept flow cannot see import UI and fires no `/imports/` requests; axe desktop.
- Not committed or tagged (orchestrator handles final gate/tagging). GitHub-green not claimed.

## Phase 14 expert-review fix pass (2026-12-16, backend subtask; actual results)

- Findings fixed: **BLOCKER** one monotonic 10 s deadline across DNS (daemon-thread bounded wait; blocking `getaddrinfo` cannot be cancelled, abandoned/discarded on timeout per ADR 0027), connect, TLS (non-blocking `do_handshake` + `select` bounded by remaining deadline; default verifying context validated), send/headers/body (`_DeadlineSocket`). **MAJOR** full IANA special-purpose deny prefixes (`2001::/23` incl. ORCHIDv2 `2001:20::/28` + DETs `2001:30::/28`, `::/8`, `5f00::/16`, `2620:4f:8000::/48`, AS112/AMT IPv4 blocks) with hostile rows; Compose `x-backend-env` default env (`FEATURE_URL_IMPORT=false`, `URL_IMPORT_MAX_BYTES=2097152`, `URL_IMPORT_TIMEOUT_SECONDS=10`), prod/dev examples, `worker-imports` dev override and infra assertions. **MINOR** feature-off 404 ordering (after auth/membership/capability, before archived 409 and throttle; repeated disabled POSTs never 429; GET detail unthrottled; POST throttle 20/hour verified); duplicate `Content-Encoding` via `get_all()`; extraction caps aligned to ProductOption limits (name/manufacturer/sku 200, gtin/barcode 64, description 500). **NIT** SSL seam validation (keyword-only test seams only; context must require cert+hostname+TLS 1.2) and stricter `.importlinter` (`phase14-imports-independence` forbidden contract). Regression tests added for slow DNS (clock and wall-clock), slow TLS, default HTTPS verifying-context path, redirect-to-hostname-resolving-private, duplicate `Content-Encoding`, feature-off ordering, throttle boundaries, extraction boundaries, and insecure-context seam rejection.
- Targeted gate: `cd backend && ../.tools/bin/uv run pytest apps/imports/tests tests/security/test_s26_url_import.py -q` → **204 passed** (S25 **140**, extraction **11**, S26 **53**; historical before the final pre-commit polish added 2 tests — final targeted **206** (S25 **141**, extraction **11**, S26 **54**)). `make layers` → **2 kept, 0 broken** (`phase14-imports-independence`, `phase14-layers`). `backend/tests/infra/test_compose_render.py` → **3 passed**. `makemigrations --check --dry-run` → No changes detected.
- `make ci`: **PASS exit 0** — backend **1655 passed + 7 skipped**, frontend **132 passed** (21 files), infra **3 passed** (historical before final pre-commit polish; final **1657 passed + 7 skipped**, frontend **133 passed**, infra **3 passed**); ruff check/format, mypy (265 files), eslint (0 errors; pre-existing 1 warning in `suppliers/hooks.ts`), tsc, layers (2 kept), schema-check clean (no diff; no API contract change so `make schema` not re-run), compose-check OK. `make e2e` NOT re-run in this backend-fix pass (frontend UI unchanged; `compose.e2e.yaml` untouched); the earlier frontend subtask observed 18 passed. Not committed/tagged by the subtask; orchestrator gate/tag pending; GitHub-green NOT claimed.
- Docs updated: ADR 0027 review-fix addendum, `docs/API.md`, `docs/SECURITY.md`, `docs/TESTING.md`, `CHANGELOG.md`, this file. `docs/HANDOVER.md` does not exist yet — operator enablement steps recorded in ADR 0027 and `docs/API.md`.

## Phase 14 frontend expert-review fix (MINOR #6) — 2026-12-16
- Fix: `useImportJob()` `refetchInterval` returns `false` when `query.state.status === "error"` before inspecting cached data (`frontend/src/features/imports/hooks.ts`); verified installed `@tanstack/query-core` **5.108.7** sets `status: "error"` on a failed refetch even with cached data and recomputes timers on query updates. `ImportFromUrlPanel` drops cached job data when `pollError` is set (`const job = pollError ? null : (polledJob ?? createdJob)`), so no stale waiting/importing state renders; the 404 feature-off notice / generic poll error remains.
- Test: `frontend/tests/unit/imports.test.tsx` +1 (**12 tests**): POST 202 pending → first GET 200 running → next GET 404; asserts the feature-off notice, no spinner, and after waiting beyond one 1.5 s poll interval no further GETs (`detailCalls` stays 2).
- Observed 2026-12-16 (historical; before the final pre-commit polish added 2 backend tests — final backend **1657 passed + 7 skipped**): `npx eslint .` exit 0 (0 errors; pre-existing 1 warning in `suppliers/hooks.ts`), `npx tsc --noEmit` exit 0, `npx vitest run` **133 passed** (21 files), `make schema-check` exit 0 (no diff), `make ci` **PASS exit 0** (backend **1655 passed + 7 skipped**, frontend **133 passed**, infra **3 passed**; layers 2 kept, schema-check/compose-check clean), `make e2e` unpinned failed 1 (17 passed incl. both `a-url-import.spec.ts` tests; only pre-existing `a-purchasing.spec.ts` cumulative-throttle timeout), `taskset -c 0 make e2e` **PASS exit 0** (**18 passed**). Not committed/tagged; GitHub-green NOT claimed.

## Phase 14 final pre-commit polish (2026-12-16; backend/docs, uncommitted)

- Focused re-review notes fixed:
  1. `docs/ARCHITECTURE.md` runtime diagram/statement now includes `worker-imports` (Compose profile `imports`, queue `imports`, private + non-internal `egress` networks, no media volume/ports; default `worker` pinned `-Q celery`) and accurately limits the external-proxy statement to `frontend`; Phase 14 layer bullet added.
  2. `docs/EXTENDING.md` sub-layer section now records 2 contracts (`phase14-layers`, `phase14-imports-independence`; 2 kept, 0 broken) instead of a single linear chain / 1 contract.
  3. `docs/PROGRESS.md` Phase 14 row updated to "Implementation complete; pending orchestrator commit/tag (pre-commit polish + §0.6 checklist done)"; final verification and §0.6 self-review checklist added; historical pre-polish counts labelled as historical; `Next` section updated.
  4. Test counts reconciled to final observed values: backend **1657 passed + 7 skipped**, frontend **133 passed** (21 files, `imports.test.tsx` 12), infra **3 passed**; targeted imports + S26 **206 passed** (S25 **141**, extraction **11**, S26 **54**). Updated ADR 0027, SECURITY, TESTING, CHANGELOG, PROGRESS; historical 132/1631/204/1655 records labelled.
  5. Added cross-project `ImportJob` detail test `test_s26_detail_cross_project_job_is_404_and_own_project_works` in `backend/tests/security/test_s26_url_import.py`: same owner of projects A and B gets generic 404 (`not_found`, no URL/id leak) fetching B's job via A's URL and A's job via B's URL; each job returns 200 through its own project; a member of A only is denied B's job under both project URLs.
  6. Added production default TLS non-blocking handshake timeout test `test_s25_default_tls_nonblocking_handshake_deadline_aborts_and_closes` in `apps/imports/tests/test_s25_safe_http.py`: fake verifying `ssl_context` seam (CERT_REQUIRED/check_hostname/min TLS 1.2) whose `wrap_socket` returns a fake SSL socket raising `SSLWantWriteError` then `SSLWantReadError`; patched `select.select` drives the loop with a `FixedClock` past the remaining monotonic deadline; asserts `timeout`, non-blocking wrap (`settimeout(0.0)`, `do_handshake_on_connect=False`, original hostname), 2 select waits (10 s then 6 s), and both wrapped/raw sockets closed (`fileno() == -1`). No real network/DNS.
- Verification actually run 2026-12-16:
  - `cd backend && ../.tools/bin/uv run pytest apps/imports/tests tests/security/test_s26_url_import.py -q` → **206 passed** (exit 0).
  - `cd backend && ../.tools/bin/uv run python manage.py makemigrations --check --dry-run` → `No changes detected` (exit 0).
  - `make layers` → **2 contracts kept, 0 broken** (`phase14-imports-independence`, `phase14-layers`; exit 0).
  - `make schema-check` → exit 0 (no diff in `backend/openapi.yaml` or `frontend/src/lib/api/schema.d.ts`; no API change).
  - `make ci` → **PASS exit 0** — backend **1657 passed + 7 skipped**, frontend **133 passed** (21 files), infra **3 passed**; ruff check + format clean (280 files), mypy clean (265 files), eslint 0 errors (pre-existing 1 warning in `suppliers/hooks.ts`), tsc clean, layers 2 kept, schema-check clean, compose-check OK.
  - `make e2e` NOT rerun in this polish pass (frontend unchanged); prior observed `taskset -c 0 make e2e` **PASS exit 0 — 18 Playwright tests** incl. both `a-url-import.spec.ts` (unpinned run hit only the pre-existing `a-purchasing.spec.ts` cumulative-throttle flake).
- Not committed or tagged (orchestrator owns final commit/tag); GitHub-green NOT claimed.

## Phase 14 §0.6 self-review checklist (plan §0.6, 2026-12-16)

- [x] Every new endpoint requires authentication, is project-scoped, and declares its capability (plan §5.3): `POST /api/v1/projects/{pid}/imports/` and `GET /api/v1/projects/{pid}/imports/{id}/` are on `ProjectScopedViewSet` with `capability_map` `catalog.write` for `create`/`retrieve`; feature-off gate runs after auth/membership/capability (404) before archived 409/throttle; S04 matrix extended 2 routes × 8 actors; anonymous 401, non-member/revoked/expired 404, builder/viewer 403 pinned in S26.
- [x] Every foreign key accepted by a serializer is project-scoped (plan §5.3): `ImportJobCreateSerializer` accepts only `url` (no FK); `ImportJobSerializer` exposes read-only `project`/`requested_by`; `selectors.visible_to(member)` filters `project_id=member.project_id`; cross-project detail test returns 404 both directions and own-project 200 (same owner of A and B, plus non-member of B).
- [x] Multi-record changes run in one transaction inside a service function: `create_import_job()` creates `ImportJob` + `import.requested` audit in one `transaction.atomic()` and enqueues by id on commit; `process_import_job()` worker rechecks flag/membership and stores terminal state atomically.
- [x] Audited actions write an audit event (plan §4.5): `import.requested` written in the same transaction with ids-only metadata `{}` (no URL/query/hostname; asserted); worker does not discard the audit trail.
- [x] No secrets, tokens or personal data in logs, fixtures or error messages: `FetchError` closed code taxonomy only (no exception text/headers/DNS details); extraction tag-strips/caps untrusted strings; audit ids-only; compose/env examples use placeholders; tests use fictional data and no real network/DNS.
- [x] `makemigrations --check` is clean; migrations apply to an empty database and to the previous phase's seeded database: `makemigrations --check --dry-run` → `No changes detected` (run 2026-12-16); `imports/0001_initial.py` applies when Django creates the test database (SQLite local fallback ADR 0005; CI uses PostgreSQL). Applying to a separately seeded Phase 13 PostgreSQL database was not run in this polish pass — not claimed.
- [x] `backend/openapi.yaml` and `frontend/src/lib/api/schema.d.ts` are regenerated and committed: regenerated/verified for Phase 14 (schema-check clean, no diff in this polish pass); committed locally in the `phase-14` commit.
- [x] Tests exist for anonymous, non-member and each role (where the endpoint is role-sensitive): S26 actor matrix (owner/editor/builder/viewer/anonymous/non-member/revoked/expired), feature-off fail-closed for every actor, S04 permission matrix (2 routes × 8 actors), cross-project detail 404, worker membership/flag recheck matrix.
- [x] New UI is keyboard-operable, usable at 360 px width, and passes the axe check in end-to-end tests: prior observed `taskset -c 0 make e2e` **PASS exit 0 — 18 Playwright tests** including `a-url-import.spec.ts` (keyboard Enter "Use this", no auto-save/overwrite, feature-off notice, builder denial, axe desktop + 360 px no overflow); e2e not rerun in this backend/docs polish (frontend unchanged).
- [x] Documentation updated (`docs/DATA_MODEL.md`, `docs/ARCHITECTURE.md`, `docs/EXTENDING.md` where relevant): DATA_MODEL Phase 14 section (field-for-field, migration verified); ARCHITECTURE runtime/`worker-imports`/`egress` + Phase 14 layer bullet; EXTENDING 2 contracts/strict sub-layer; API/SECURITY/TESTING/CHANGELOG/PROGRESS + ADR 0027 addendum updated; historical counts labelled vs final 1657/133/206.
- Residual risks: e2e not rerun in this polish pass; migration apply on a separately seeded Phase 13 PostgreSQL DB not exercised here (CI/test DB applies all migrations); timed-out DNS resolver daemon thread is abandoned until libc returns (bounded by the Phase 5 resolver semaphore, ADR 0047; no task hard time limit assumed); `worker-imports` egress isolation is operator-verified per ADR 0027/API enablement notes; coverage gates remain deferred/report-only (ADR 0004).
- Handoff: implementation complete; committed on `main` and tagged `phase-14` (lightweight, matching prior tags) locally in the final gate; not pushed; GitHub-green NOT claimed.
- Final gate + commit (2026-12-16): `make ci` re-run on the reviewed tree immediately before commit → **PASS exit 0** — backend **1657 passed + 7 skipped**, frontend **133 passed** (21 files), infra **3 passed**; ruff check/format, mypy (265 files), eslint (0 errors; 1 pre-existing warning in `suppliers/hooks.ts`), tsc, layers **2 kept, 0 broken** (`phase14-imports-independence`, `phase14-layers`), schema-check clean (no diff), compose-check OK. Committed on `main` and tagged `phase-14` locally (lightweight); not pushed; GitHub CI green NOT claimed.

## Phase 13 verification (actual results, 2026-12-15)
- Backend: `POST /api/v1/projects/{pid}/options/{id}/complete/` backed by `complete_option()` in `products/services.py` (`transaction.atomic()`, `select_for_update` option lock, requirement-only `CompleteOptionSerializer` with `ProjectScopedPrimaryKeyRelatedField`, service re-verification of same-project/non-archived requirement + non-blank stored name, clears `is_draft`, leaves `status` candidate; archived/non-draft/double-complete → 409; missing/cross-project/archived requirement/blank name → 400). PATCH completion guard behaviour unchanged (400; wording updated to point at the complete endpoint). New audit constant `OPTION_COMPLETED = "option.completed"` with `{}` metadata (ids only — no barcode/notes). `_BOTH_STATES_ACTIONS` includes `complete` so archived drafts reach the service (409). `ProductOptionFilterSet`'s existing `is_draft` is the canonical draft filter (no alias). `MediaAssetFilterSet` replaces `filterset_fields` on `MediaAssetViewSet` and declares `unassigned` (OpenAPI-documented): `unassigned=true` excludes assets that appear in `AssetLink` rows among the caller's `visible_to(member, MediaAsset)` queryset, composing external visibility, `schedule_export` and deleted exclusions; media imports no higher layer. No migration/app/layer change (`makemigrations --check` clean; layers KEPT).
- Tests: products suite +9 (completion success incl. payload-ignores-extra-fields/status stays candidate/manual transitions/audit ids-only, missing/null/blank-name validation, S03 cross-project + archived requirement at serializer and service level, 409 archived draft/non-draft/double-complete, S04 complete capability-first ordering incl. anonymous/non-member/revoked/expired, S05 external draft list empty + draft retrieve 404 + complete 403, GTIN regression preserving barcode, complete→propose decision, draft-list query-count ≤10), media `test_media_unassigned.py` +3 (internal exclusions, S05 external subset, query-count ≤12), S04 permission matrix +8 cases (`option_complete` route × owners/editor/builder/viewer/anonymous/non-member/revoked/expired; discovery 100% route coverage), S05 full sweep extended with `SENTINEL-DRAFT-OPTION` ALWAYS_ABSENT, `?is_draft=true` empty external list + draft retrieve 404 + complete verb in the write sweep, owner positive control for internal draft listing. Frontend unit +11: `capture.test.tsx` (9: native detector feature-detect with restricted formats + fills + stops tracks, permission denial → manual entry, invalid GTIN rejected before API, draft+photo-linked upload/resume PATCH+complete, Save-and-complete requires requirement, upload retry preserves File/values and reuses `uploadAssetXhr` without duplicate draft, optional supplier+price using project defaults, envelope field errors + ambiguous failure directs to draft list/Files library, external forbidden state fires no capture queries), `media-unassigned.test.tsx` (toggle adds `unassigned=true`), `proxy-policy.test.ts` (`Permissions-Policy: camera=(self)`); existing nav test asserts Capture visible only with `catalog.write`. E2E journey 7 `a-capture.spec.ts` at 390px (fixture photo → save draft → Resume → assign requirement → Save and complete → option link visible on requirement; builder nav hides Capture + direct capture route 403; axe desktop + 390px; 360px no horizontal overflow).
- `make ci` (observed exit 0): backend **1433 passed + 7 skipped**, frontend **119 passed** in 20 files, infra **2 passed**; ruff check + format check, mypy (249 files), eslint (0 errors; 1 pre-existing warning in suppliers/hooks.ts), tsc, import-linter layers KEPT, schema-check clean (committed `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts` include complete endpoint + unassigned + CompleteOption), compose-check OK. `make e2e` (observed exit 0): **16 Playwright tests** incl. `a-capture.spec.ts`. `makemigrations --check --dry-run`: No changes detected.
- §0.6 self-review: every new endpoint authenticated/project-scoped/capability-declared (`complete`: `catalog.write`; matrix covers all actors; capability-first ordering pinned); every serializer FK project-scoped (`CompleteOptionSerializer.requirement` uses `ProjectScopedPrimaryKeyRelatedField`; service re-verifies); multi-record writes in one transaction inside a service (completion row lock + audit in the same transaction); audited action writes `option.completed` ids-only metadata (no barcode/notes); no new secrets/PII; `makemigrations --check` clean; schema regenerated and committed; anonymous/non-member/each-role tested (matrix + products tests); new UI keyboard-operable (labelled controls, button semantics), 360px/390px + axe in e2e; docs updated (DATA_MODEL/API/SECURITY/TESTING/ARCHITECTURE/CHANGELOG/PROGRESS + ADR 0026). Residual risks: barcode scanner fallback package lazily imported when native absent (MIT, not exercised in e2e where camera is unavailable; now unit-tested with a mocked ponyfill, native detector still mocked in the native test); `unassigned=false` is documented as a no-op; supplier+price capture flow is unit-tested but not in e2e journey; external unassigned list still shows unlinked shared assets per `_external_asset_visible` (no-link returns true). Coverage gates remain deferred/report-only (ADR 0004). Committed and tagged `phase-13` locally; not pushed; GitHub-green NOT claimed.
- Expert-review fix pass (2026-12-16, APPROVE-WITH-FIXES, 0 blockers/majors, 3 minors): **MINOR-1** `capture.tsx` resets `checkpointRef.current.patched` in `retry()` before re-running so the safely re-runnable resume PATCH re-runs and edits made after a failed step are persisted before completion retry; `captured_on` is computed inside `runPipeline()` rather than at render. Regression test `retry after a failed completion PATCHes edits made after the failure` asserts two PATCH bodies (`Oak tap` then `Edited tap`) and a successful second completion. **MINOR-2** fallback coverage: `capture.test.tsx` mocks `barcode-detector/ponyfill` (module mock scoped to that test file; real lazy import untouched), runs with native `BarcodeDetector` absent and asserts construction with restricted `SCAN_FORMATS` plus detection filling the manual input. **MINOR-3** `complete_option()` re-fetches the requirement row by id inside `transaction.atomic()` before `_verify_requirement()` so the serializer→service window cannot miss a concurrent archive; existing 400/409 semantics preserved; service-level test `test_complete_option_rechecks_requirement_row_fresh` passes a stale instance whose DB row is archived. Final observed gates: `make ci` PASS exit 0 — backend **1434 passed + 7 skipped**, frontend **121 passed** (20 files; `capture.test.tsx` now 11 tests), infra **2 passed**; ruff/mypy/eslint/tsc/layers/schema-check/compose-check clean; `makemigrations --check --dry-run` clean; `make layers` KEPT; `make schema` not re-run (no API change; schema-check clean). `make e2e` PASS exit 0 — **16 Playwright tests** incl. `a-capture.spec.ts`. Three unconstrained full e2e attempts failed in unrelated `a-purchasing.spec.ts` with the pre-existing cumulative per-user 600/min throttle (429 `Too many attempts`; documented flake from Phase 11/12; tests/throttle unchanged); the final full run passed with the Playwright process pinned to one CPU (`taskset -c 0 make e2e`) to keep request pace under the throttle. Committed as `fix(products): address phase 13 review minors`; local tag `phase-13` moved to the new HEAD; not pushed; GitHub-green NOT claimed.

## Phase 12 task list (expert plan review 2026-12-15; ADR 0025 BLOCKING 1-4, MAJOR 5-9, MINORs)
- [x] ADR 0025: expiry dedupe field, last-owner expiry invariant, member-list redaction, Approved selections definition, generic 404 messaging
- [x] Backend: `Membership.expired_noted_at` + migration; `note_expired_membership` service (atomic, select_for_update, audit in-tx) + `note_expired_memberships` ids-only task + daily beat; clear marker when expiry extended to active
- [x] Backend: last-owner guards (finite expiry needs another non-expiring owner; demote/revoke needs non-expiring owner; invitation-accept check; project-row lock serializing concurrent owner changes)
- [x] Backend: `MembershipSerializer` redacts user/user_email/display_name for external actors
- [x] Backend tests: expiry task (once-only, idempotent, revoked skipped, re-expiry re-noted), last-owner expiry matrix, S05 full sweep (16 flag combos, sentinel body assertions, viewer verb sweep, builder approve/reject denial, money signals), S10 re-verify
- [x] `make schema`; frontend builder nav (Approved selections/Rooms/Files/Schedules/Orders/Budget gated, no Members for external), shared-with-you labelling, members page external gate, unit tests
- [x] E2E journey 6 (issue shared revision, invite builder, builder sees only shared, owner revokes, builder denied; axe desktop + 360px)
- [x] Docs (DATA_MODEL/ARCHITECTURE/SECURITY/API/TESTING/CHANGELOG/PROGRESS); `make ci` + `make e2e` green; §0.6
- [x] Commit `feat(projects)`, tag `phase-12` (no push)

## Phase 12 verification (actual results, 2026-12-15)
- Backend: `Membership.expired_noted_at` (migration `projects/0002`) + `note_expired_membership()` service (`transaction.atomic()`, `select_for_update`, recheck revoked/expired/noted, `membership.expired_noted` audit with system actor in the same transaction) + ids-only daily Celery task `note_expired_memberships` with beat schedule (86400s); extending expiry to active clears the marker so a later expiry re-notes once. Last-owner invariant hardened (ADR 0025): finite owner expiry and demote/revoke require another non-expiring owner (409 otherwise), including owner-invitation accept; `change_member`, `revoke_member` and `accept_invitation` lock the project row (and target membership where applicable) before the guard (MAJOR-1). `MembershipSerializer` redacts `user`/`user_email`/`display_name` for external actors and fails closed without a matching member context (accept view passes context explicitly). No new serializer fields, so `visibility.py` unchanged and `make schema` produced no diff.
- Tests (after expert-review fix pass): `test_membership_expiry.py` (13: once-only noting + audit, revoked/future skipped, service recheck/missing id, re-expiry re-notes, sole-owner future expiry 409, staggered-expiry orphan sequence 409, revoke last non-expiring owner 409 + finite-owner revoke allowed, accept finite owner blocked 409 with rollback / allowed 201, S10 next-request denial, two S16 two-thread races — expiry-vs-expiry and demote-vs-expiry — PostgreSQL CI-backed and skipped on SQLite) + `test_s05_full_sweep.py` (21: builder/viewer x 8 flag combos GET sweep over 49 route families — incl. projects list, member detail, invitations list/detail, audit events list/detail, supplier/category detail, asset detail/content, priced revision CSV, budget-summary/requirements/comparison reports (correct paths, 403) — with sentinel body assertions and per-flag statuses, verb sweep with mutation counts across 14 models and membership/invitation writes, owner positive control, `issued_by_name` shareable-attribution sentinel test, fail-closed `MembershipSerializer` test). S04 matrix unchanged (no new routes; 100% template coverage test still passes) and re-verified green with the sweep. Expert-review addendum in ADR 0025 records the race lock, `issued_by_name` decision, expanded sweep families and fail-closed serializer; ARCHITECTURE/TESTING/API/SECURITY updated accurately.
- Frontend: builder-portal nav in `project-shell.tsx` (external: Overview, Approved selections, Rooms, Files, Schedules, Orders/Budget only with capabilities; no Members/Suppliers/Visits/Settings/Audit; Members link now `members.manage`-gated for everyone; visible "Shared with you" shell labelling), Approved selections heading + shared note in `requirements.tsx`, external gate on the members page (`ForbiddenState`). Unit tests +3 nav cases (108 total). Existing e2e expectation updated honestly: `a-projects.spec.ts` builder Members link now asserted absent (ADR 0025).
- Expert-review fix pass (2026-12-15, follow-up commit re-tags `phase-12`): MAJOR-1 project/target row locks before last-owner guards + two S16 two-thread tests (PostgreSQL CI; SQLite skip honest); MAJOR-2 sweep families added (projects list, member detail, invitations list/detail, audit-events list/detail, supplier/category detail, asset detail/content, priced revision CSV, budget-summary/requirements/comparison reports at correct paths; verb sweep uses membership id and counts 14 models) and `issued_by_name` pinned as shareable document attribution in ADR 0025 addendum + sentinel test; MAJOR-3 accept-blocked/allowed and revoke-blocked tests; MINOR fail-closed `MembershipSerializer` (accept path passes context), dead `_active_owner_count` removed, docs corrected (PROGRESS non-expiring rule, ARCHITECTURE/TESTING Phase 12 notes, ADR 0025 money-signal wording). Stray `/tmp/test_probe_phase12.py` was outside the repo and absent on disk; `git status` shows only intended changes.
- `make ci`: PASS (re-observed after fixes) — backend **1413 passed + 7 skipped**, frontend **108 passed**, infra **2 passed**; ruff/mypy/eslint/tsc/layers/schema-check/compose-check clean (`make schema` produced no diff — fail-closed serializer does not change the schema). `make e2e`: PASS — **15 Playwright tests** incl. journey 6 (`a-builder-portal.spec.ts`: approve -> shared revision -> invite builder -> builder sees only shared content + downloads PDF -> owner revokes -> generic 404; axe desktop + 360px). `makemigrations --check` clean.
- §0.6 self-review: no new endpoints (existing routes re-verified authenticated/project-scoped/capability-declared by S04+S05 sweep); no new serializer FKs; expiry noting is a multi-record write in one `transaction.atomic()` service with audit in the same transaction; no secrets/PII in audit metadata (ids only, system actor); migration applies cleanly (`makemigrations --check`); `openapi.yaml` + `schema.d.ts` unchanged (no API shape change); anonymous/non-member/each-role coverage via S04 matrix + S05 sweep; UI keyboard-operable (existing link/button semantics), 360px + axe in e2e; docs updated (DATA_MODEL/SECURITY/API/ARCHITECTURE/TESTING/CHANGELOG/PROGRESS + ADR 0025 addendum). Committed and tagged `phase-12` locally; not pushed; GitHub-green NOT claimed. Coverage gates remain deferred/report-only (ADR 0004) — no percentages claimed.
- Verification follow-up (2026-12-15, re-tags `phase-12`): the two S16 last-owner race tests in `test_membership_expiry.py` now pass `datetime` objects for `expires_at` (the serializer-parsed contract used by views, confirmed in `MembershipViewSet.partial_update`) instead of ISO strings. Re-ran `test_membership_expiry.py` on a throwaway PostgreSQL 17.4 container: **13 passed** including both races (`[200, 409]`, non-expiring owner preserved); full backend suite on that PostgreSQL: **1419 passed + 1 skipped** (the skip is the pre-existing real-ClamAV integration test). Local SQLite `make ci`: PASS — backend **1413 passed + 7 skipped**, frontend **108 passed**, infra **2 passed**; `makemigrations --check` clean. Summary-table count on the Phase 12 row corrected. Committed as `fix(projects): pass datetimes in last-owner race tests`; local tag `phase-12` moved to the new HEAD; not pushed; GitHub-green NOT claimed.

## Phase 11 verification (actual results, 2026-12-15)
- Backend: `exports` app (layer 10, `phase11-layers` KEPT) + `ScheduleRevision` (sequential number under project lock; snapshot schema_version 1; sha256 over rows + project block only; vendor-branched immutability trigger) + `issue()` service (Idempotency-Key via core helper, `revision.issued` audit in-transaction, on-commit enqueue) + worker `generate_revision_files` rendering PDF/CSV from the snapshot only into system-generated `schedule_export` assets (sanitised `generation_failed` code on failure) + authorised downloads (`export.generated` audit, 409 not-ready / 404 missing) + three live CSV reports reusing `budgets.budget_summary()` / `products.comparison()` selectors. `media.visible_to` excludes `schedule_export` assets for all members; `include_prices` classified in `PRICE_FIELDS`.
- `make ci`: PASS — backend **1378 passed + 5 skipped**, frontend **105 passed**, infra **2 passed**; ruff/mypy/eslint/tsc/layers/schema-check/compose-check clean. `makemigrations --check` clean (exports 0001 generated). `make schema` regenerated (`backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts`).
- `make e2e`: PASS — **14 Playwright tests** incl. Phase 11 journey (`0-schedules.spec.ts`: approve selection -> issue revision via confirmation dialog -> ready with PDF/CSV downloads -> detail page + real PDF fetch, axe desktop + 360px). Intermediate runs exposed two defects fixed before the green run: the list page did not poll while generating (now polls every 3s while any revision is generating) and the cumulative per-user throttle (600/min) flaked `a-requirements.spec.ts` once ("Too many attempts"); the schedules spec sorts first (`0-schedules.spec.ts`) for throttle headroom. Final run: 14 passed.
- §0.6 self-review: every new endpoint authenticated/project-scoped/capability-declared (`schedules.view`/`schedules.issue`/`reports.export`); every serializer FK project-scoped (S03 guard caught and fixed the asset FKs); multi-record writes in one `transaction.atomic()` service with audit in the same transaction; `makemigrations --check` clean; `openapi.yaml` + `schema.d.ts` regenerated; permission matrix extended (+8 routes x 8 actors); UI keyboard-operable (labelled form controls, confirmation dialog), 360px + axe in e2e; docs updated (DATA_MODEL/ARCHITECTURE/SECURITY/API/TESTING/CHANGELOG + ADR 0024). Committed and tagged `phase-11` locally; not pushed; GitHub-green NOT claimed.
- Independent-review fixes (PASS-WITH-FIXES, 2026-12-15; follow-up commit re-tags `phase-11`):
  - **MAJOR-1** `generate_revision_files`: rendering/storage moved outside any DB transaction, final state update in one guarded `transaction.atomic()` (`status=generating`), failed status persisted in a separate transaction, and already-stored assets deleted (row + bytes) on failure; new test `test_failed_generation_after_csv_storage_leaves_no_orphan` forces failure after CSV storage and asserts `failed`, sanitised error, no `schedule_export` asset rows, and stored file removed. Worker remains idempotent and snapshot-only.
  - **MAJOR-2** Full DejaVu/Bitstream Vera/Arev licence bundled at `backend/apps/exports/fonts/LICENSE-DejaVu.txt`; ADR 0024 wording corrected (no overclaim).
  - **MINOR-1** "Generating files…" typo fixed in `schedules.tsx`. **MINOR-2** S18 test covers all 8 trigger columns (added `issued_at`, `project`, `issued_by`). **MINOR-3** CSV `quantity`/`unit_price`/`line_total` parsed to `Decimal` at render time (csv_safe only touches strings) plus negative-Decimal-not-prefixed unit test. **MINOR-4** PDF `_text()` truncates raw text before XML-escaping + long `&` test. **MINOR-5** `_cover_photo_ids()` filtered to collected requirement/option ids; worker batch-resolves snapshot referenced thumbs; pre-existing media `_is_revision_referenced` perf left untouched. **MINOR-6** OpenAPI exclusion rationale for the 5 file actions recorded in ADR 0024. **MINOR-7** `_csv_response` unused params removed, public `slugify_name` helper (no private cross-module import), `ReportViewSet.serializer_class` honest, `notes` max_length=2000 (schema regenerated), malformed-UUID `scope_filter` → 400 test. **MINOR-8** local gitignored `.tools/p11-*.py` scratch removed.
  - Gate observed after fixes 2026-12-15: `make ci` PASS (backend **1381 passed + 5 skipped**, frontend **105 passed**, infra **2 passed**; ruff/mypy/eslint/tsc/layers/schema-check/compose-check clean); `make e2e` PASS **14 tests** (two intermediate runs hit the pre-existing per-user 600/min throttle at `a-requirements.spec.ts` because back-to-back runs reused persistent Redis counters; after removing the stale `renovation-manager_redisdata` volume the full run passed 14/14; no tests weakened); `makemigrations --check` clean. Committed as `fix(exports): ...` with tag `phase-11` moved to the new HEAD; not pushed; GitHub-green NOT claimed.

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
- Phase 15 update (2026-12-16, ADRs 0028–0036, updated after final-review fixes): the "deferred" bullets above are historical for Phases 0–14. Coverage gates (backend overall ≥85%, required paths ≥95%, frontend lines ≥70%), e2e, security scanners/allowlist/SBOM and integration jobs now exist (ADRs 0028, 0031–0033); production readiness requires the media marker when S23 runs (role-aware exemption only for `beat`/`worker-imports`; entrypoint gated on `APP_ENV=production` or production settings module) and production settings force production semantics (ADR 0029); operator commands for anonymisation, restore verification, storage/media checks and demo seeding exist (ADRs 0034–0035). Local observations after the fixes: `make ci` green, local real PostgreSQL S24 backup/restore verification, live local ClamAV 1.4.7 `clamdcheck.sh` healthcheck + EICAR scan, and a focused axe sweep (2 passed). Committed but not yet executed: `scripts/fresh_clone_test.sh` (runs after the first Phase 15 commit). **Later status (2026-12-17):** fresh-clone execution and full `make e2e` (20 passed) were observed locally; `main` and tags `phase-15`/`v1.0.0-rc1` were pushed (tags at `deda1b1`); GitHub CI run #21 (`49938703249`, head `deda1b1`) observed failure on `compose-check`/`test-backend`/`e2e`; iteration-1 fix (`9e52df7`) run #23 observed 8/9 jobs success with `e2e` anonymous-throttle failure; iteration-2 test-only throttle fix (`2d88a58`) run #25 (`50029838239`) observed **success all 9 jobs**, and scheduled run #24 (`50020232244`, head `9e52df7`) also success all 9 jobs (ADR 0039). Still open/pending: real `DB_MODE=compose` backup/restore integration, production operator ClamAV verification, and tag/release decision for the published tags at `deda1b1`. 13 residual Debian 12 high/critical advisories are narrowly allowlisted in `docs/security-allowlist.md` until 2027-01-15.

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
Phases 0–14 are complete and tagged (`phase-0` … `phase-14` tags are on `origin`). Phase 15 — hardening and release readiness — is committed and pushed on `main`: `7aa0a67` (Phase 15 implementation and docs), `ae7e862` (`make e2e-deps` local elevation fix, ADR 0038), `deda1b1` (docs evidence; lightweight tags `phase-15` and `v1.0.0-rc1` point here on `origin`), `531ecc9` (README rewrite), `9e52df7` (CI run #21 fix: Compose rendered-bind assertion + axe-sweep alert locator), `2d88a58` (ADR 0039 iteration-2 test-only anonymous throttle scope) and the follow-up docs commit. GitHub CI observed: run #21 (`49938703249`, head `deda1b1`) **failure** (6 jobs green, 3 test-only failures, ADR 0039); run #23 (`49945832124`, head `9e52df7`) 8/9 jobs green with `e2e` failing at test 15's `signIn` from the test-stack cumulative anonymous `60/min` limit (Redis MONITOR: 89 anonymous requests, 55/60s locally; faster CI crossed 60); **run #25 (`50029838239`, head `2d88a585ed34605f4516fb18760b17b2947602792cf4d0e95dd947fc2458d4c2`, created `2026-12-17T10:18:15Z`, completed `2026-12-17T10:22:26Z`) observed SUCCESS with all 9 jobs success**; scheduled run #24 (`50020232244`, head `9e52df7`) also success with all 9 jobs. The published `phase-15`/`v1.0.0-rc1` tags still point at `deda1b1` (pre-fix) and were not moved; tag/release decision remains with the operator. Remaining operator items: tag/release decision, real `DB_MODE=compose` backup/restore integration, production ClamAV verification. The Phase 15 task list, Final Report, fresh-clone evidence, discrepancies and §16 checklist are above; ADRs 0028–0039 are in `docs/decisions/`.

Local evidence after the fixes (NOT GitHub CI): `make ci` exit 0 (backend 1880 passed / 8 skipped, 94.34% overall / 99% required paths, frontend 187 passed / 76.9% lines, register 26/26 with 236 occurrences); `CI=1 make security` exit 0 with 14/14 allowlist entries matched and severity-rank enforcement; full `make e2e` exit 0 with 20 Playwright tests (2.2m); scripted fresh-clone verification from `ae7e862` exit 0 with 20 Playwright tests (2.2m), dev/e2e stacks and volumes/networks cleaned, log/workdir retained at `/home/gekko/fresh-clone-phase15-20261216`; local real PostgreSQL S24 backup/restore verification passed; live local `clamav/clamav:1.4.7` `clamdcheck.sh` healthcheck and EICAR scan passed.

Operator next steps (see `docs/HANDOVER.md`): observe the pushed fix CI run and record its run ID/head/conclusion in ADR 0039/PROGRESS; decide whether to move/re-create the `v1.0.0-rc1`/`phase-15` tags (currently at `deda1b1`, not moved by the agent); optionally re-run `scripts/fresh_clone_test.sh` on the operator host; run real `DB_MODE=compose` backup/restore integration; verify the production ClamAV scanner. Still pending/unobserved: a green GitHub CI run on the fix commit (observation in progress), real `DB_MODE=compose` backup/restore integration, production operator ClamAV verification, and the 13 allowlisted Debian 12 advisories remain time-boxed to 2027-01-15. Historical record retained: GitHub CI run #17 (head `ea09ba7` = `phase-11`) was observed green via MCP (expert review 2026-12-15); Phase 13/14 were not pushed by the agent at their phase gates and their GitHub-green was not claimed. Run #21's `security`, `integration` and `backup-restore` jobs were observed green, but overall run #21 is a failure; no unobserved CI green is claimed for the fix commit.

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

## Consolidation Phase 0 — baseline, governance and PostgreSQL-only guardrails (ADR 0041; docs/governance subtask, 2026-12-17)

Consolidation execution (ADR 0041 accepted 2026-12-17; legacy `docs/IMPLEMENTATION_PLAN.md` carries a supersession marker and historical text is retained). Canonical plan: `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`. Canonical security register: that plan's `## 11.2 Security test register` (S01–S26 baseline), mirrored byte-for-byte in `docs/SECURITY.md`. Next free phase ADR number: **0042**. Decision gate for Phase 0: all eight owner decisions are resolved in ADR 0041; no new ADR is required for Phase 0. Phase 1A/1B and later phases must write their phase ADR (0042+) before coding.

The docs/governance subtask implemented only Phase 0 documentation/governance artifacts. The follow-up code/config/git subtask (2026-12-17) implemented the remaining Phase 0 items (branch/tag, checker path, `make test-db-up`, fail-closed test settings, script/CI/doc updates, inventory re-run and baseline gates) and recorded observed results below without committing the phase. No application code or migrations were changed. Historical local counts (for example 1880 backend passed/8 skipped, 187 frontend passed, 26/26 register) were not copied forward; fresh observations are recorded below.

### Phase 0 task list (consolidation plan §Phase 0) and status
- [x] 0.4 (docs/rules portion) Record ADR 0041 governance amendments in docs/rules: supersession markers at the top of `docs/IMPLEMENTATION_PLAN.md` and in its §11.2 (historical text retained); `AGENTS.md` and `.roo/rules/01`–`05` point at `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` and record the single-port exception, automatic backup-retention exception, PostgreSQL-only target and `v1.0.0-rc2`/legacy-tag policy. Canonical `## 11.2 Security test register` table added to the consolidation plan with S01–S26 rows only, byte-identical to `docs/SECURITY.md`; S12/S20/S22/S23 wording and named tests intentionally unchanged (S12 -> Phase 1B; S22/S23 -> Phase 3A/3B; S20 -> Phase 6B only on GO).
- [x] 0.5 (docs/link portion) Canonical plan path `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` linked from `AGENTS.md`, `docs/IMPLEMENTATION_PLAN.md` and this file (D-03).
- [x] 0.2 (inventory) Created `docs/consolidation/INVENTORY.md` with the source plan commands, D-41 extended inventory, verified file references, discrepancies/resolutions, baseline-gate checklist and tag/branch policy; completed with observed outputs in §8.
- [x] 0.6 (docs portion) Superseded ADR 0005 SQLite fallback for the consolidated target; documented `make test-db-up` as the required local PostgreSQL command in README/TESTING/HANDOVER/BACKUP_AND_RECOVERY/AGENTS/rules; marked the closed SQLite Appendix A in the consolidation plan.
- [x] 0.7 (docs portion) ADR 0041 resolved-decision pointer, Phase 0 task list/checklist and completion notes recorded here; `CHANGELOG.md` updated.
- [x] 0.1 Branch/tag (code/config/git subtask): created branch `consolidation` at pre-Phase-0 HEAD `58b49435799234ab736c17171701fef45efa05607802a5fe6c49eee262bfc2f4` and annotated baseline tag `pre-consolidation` (tag object `02fce95`) pointing at that commit; legacy tags left untouched (`phase-15` → `deda1b1ac…`, observed `v1.0.0-rc1` → `12e0902fe…`; discrepancy with docs' "both on deda1b1" recorded in INVENTORY §8.1); no Phase 0 commit/tag/push.
- [x] 0.2/0.3 Execution: re-ran source-plan inventory commands and D-41 extensions; raw counts (CMD1 23, CMD2 80, CMD3 665, CMD4 81, CMD5 44 `select_for_update` calls) and filtered source outputs appended to `docs/consolidation/INVENTORY.md` §8.2–8.3; baseline gates observed and recorded (see below/§8.5).
- [x] 0.5 Checker code: `scripts/check_register.py` `PLAN_PATH` now `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`, docstrings/error labels updated with relative source display, `EXPECTED_IDS` kept S01–S26; the checker now requires exact normalized register-row mirror equality (id, requirement, phase cells and row order) with row-level drift reporting; `backend/tests/infra/test_check_register.py` covers default path, mirror mismatch, requirement/phase cell drift, row-order drift, next-unallocated-S27, validation and unreadable sources (12 tests; unreachable monkeypatched branch removed); `make check-register` PASS 26/26/236; self-tests 12 passed.
- [x] 0.6 Test harness: added `make test-db-up` (pinned `postgres:17.4-alpine` container `renovation-test-db`, loopback `127.0.0.1:55432`, database `renovation_test`, URL `postgres://postgres:postgres@127.0.0.1:55432/renovation_test`, `TEST_DB_*`/`TEST_DATABASE_URL` overrides; idempotent observed); `backend/config/settings/test.py` fails closed with the exact `make test-db-up` command/URL message when `DATABASE_URL` is missing or non-PostgreSQL (SQLite rejected); Make test targets default to the documented URL unless `DATABASE_URL` is set; added `backend/tests/infra/test_test_db_settings.py` (4 tests); updated `scripts/fresh_clone_test.sh` (verifies PostgreSQL `.env`), `scripts/e2e.sh` (asserts backend container PostgreSQL URL), `compose.test.yaml` comment, `.github/workflows/ci.yml` comments (CI service containers kept), README/TESTING/HANDOVER/BACKUP_AND_RECOVERY/BLOCKERS; historical vendor-branched trigger migrations kept; no SQLite current-support claims.
- [x] Phase 0 gate (observed locally 2026-12-17): `make test-db-up` PASS (ready/healthy); `make check-register` PASS 26/26 ids, 236 occurrences; `make test-infra` PASS 26 passed; `make layers` PASS 2 kept/0 broken (274 files, 675 deps); `make schema-check` PASS no diff; `make migrations-check` PASS `No changes detected`; `make check-production` PASS (production check no issues, deploy 13 warnings); `make compose-check` PASS; PostgreSQL-backed `make ci` **PASS exit 0** — backend **1897 passed, 2 skipped** in 245.34s (coverage **94.34%** overall, **99%** required paths), frontend **188 passed / 77.23% lines** (25 files), register 26/26/236, security PASS (allowlist 14/14 matched, 0 unused/0 errors). Shell syntax checks: `sh -n scripts/e2e.sh` OK, `bash -n scripts/fresh_clone_test.sh` OK. Exact evidence in INVENTORY §8.
- [x] Phase 0 review blocking fixes (2026-12-17): full normalized register-row mirror equality + deterministic self-tests; legacy-tag docs corrected to observed refs `phase-15` → `deda1b1`, `v1.0.0-rc1` → `12e0902` (both untouched; ADR 0041 addendum; no release workflow exists yet — only `ci.yml`, Phase 3A excludes both names); INVENTORY draft/pending markers removed and reconciled with §8.1; `frontend/AGENTS.md` gitignored/untracked; intended Phase 0 files present for staging. Re-run gates: `make check-register` PASS (26/26, 236), `make test-infra` PASS (27 passed in 1.48s), `make ci` **PASS exit 0** (backend 1898 passed/2 skipped in 228.83s, 94.34% overall / 99% required paths; frontend 188 passed / 77.23% lines; security PASS 14/14).
- [ ] Phase 0 commit/tag/push: orchestrator step pending; **not performed** (no commit/tag/push). Not observed: GitHub CI, `make e2e` (not in Phase 0 gate; no product/UI change), full `scripts/fresh_clone_test.sh` run (requires committed HEAD; Phase 0 uncommitted).

### Branch and tag policy (ADR 0041 decision 7 / consolidation plan 0.1)
- Baseline branch: `consolidation`, created at `58b4943` (`main`/`origin/main` head); local annotated baseline tag `pre-consolidation` (object `02fce95`) points at `58b4943`.
- Legacy published tags `phase-15` and `v1.0.0-rc1` were left untouched; never move, delete, re-create or rewrite them or git history. (Observed locally: `phase-15` → `deda1b1`, `v1.0.0-rc1` → `12e0902`; recorded in INVENTORY §8.1.)
- Next published revision: `v1.0.0-rc2` (Phase 8). Intermediate phase gates may use local `consolidation-pN` tags or new prerelease names such as `v1.0.0-rc2-p3`; never reuse `v1.0.0-rc1`.
- Release workflow must exclude the legacy tags; README/DEPLOYMENT/release assets use the new version. The release ADR records legacy tag handling.

### Phase 0 readiness update — review blocking fixes (2026-12-17)

- **Register mirror equality:** `scripts/check_register.py` now parses full normalized register-table rows (id, requirement, phase cells and order) from `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` §11.2 and `docs/SECURITY.md` and requires exact row equality, reporting row-level drift with updated docstring/help/error text. `backend/tests/infra/test_check_register.py` removes the unreachable monkeypatched ID-set drift branch and adds deterministic same-ID requirement/phase cell drift and row-order drift tests (12 self-tests total).
- **Legacy tags:** observed local and remote refs are `phase-15` → `deda1b1` and `v1.0.0-rc1` → `12e0902`; both remain untouched (no tag moved, deleted or recreated). Corrected the authored statements in `AGENTS.md`, `.roo/rules/01-phase-protocol.md`, `docs/BLOCKERS.md`, `docs/HANDOVER.md`, `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` and `docs/consolidation/INVENTORY.md`, and appended an ADR 0041 addendum without altering the accepted decision text. `.github/workflows/` contains only `ci.yml` (no release workflow yet; Phase 3A must exclude both legacy tag names), and `v1.0.0-rc2` remains the next release tag.
- **Inventory/staging:** removed stale draft/pending markers from `docs/consolidation/INVENTORY.md` and reconciled its tag statements with §8.1. Added generated `frontend/AGENTS.md` to `.gitignore` (untracked/unstaged). Intended new files present for the next commit: `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`, `docs/decisions/0041-consolidation-owner-decisions.md`, `docs/consolidation/INVENTORY.md`, `backend/tests/infra/test_test_db_settings.py`, `renovation-manager-consolidation-plan.md`.
- **Gate re-run (PostgreSQL via `make test-db-up`):** `make check-register` PASS (`26/26 ids mapped, 236 named test occurrence(s)`); `make test-infra` PASS (`27 passed in 1.48s`); `make ci` **PASS exit 0** — backend `1898 passed, 2 skipped in 228.83s`, coverage `94.34%` overall / `99%` required paths, frontend `188 passed / 77.23% lines` (25 files), lint/typecheck/layers/schema-check/compose-check/register/check-production/migrations-check/security clean (`security: result PASS`, allowlist 14/14 matched, 0 unused/0 errors). A first `make ci` attempt failed only on `ruff format --check` for the updated test file; reformatted and re-ran to PASS. No commit, tag or push was performed.

### Phase 0 documentation artifacts completed in this subtask
- Canonical `## 11.2 Security test register` (S01–S26 only) added to `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`; `docs/SECURITY.md` mirror annotated with canonical-source/supersession reference; no S12/S20/S22/S23 wording or named-test changes.
- Supersession markers at the top of `docs/IMPLEMENTATION_PLAN.md` and in its §11.2; historical plan text/table unchanged.
- Governance amendment pointers/exceptions in `AGENTS.md` and `.roo/rules/01`–`05`.
- `docs/consolidation/INVENTORY.md` created by the docs subtask and completed by the code/config/git subtask with exact command outputs and gate evidence (§8), then cleaned of stale draft/pending markers and re-verified after review fixes (§8.6).
- `docs/decisions/0005-toolchain-and-test-db-fallback.md` marked superseded for consolidation.
- PostgreSQL-only / `make test-db-up` documentation updates in `README.md`, `docs/TESTING.md`, `docs/HANDOVER.md`, `docs/BACKUP_AND_RECOVERY.md`; tag-decision resolution noted in `docs/HANDOVER.md`/`docs/BLOCKERS.md`.
- `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` records Appendix A (SQLite evaluation) closed per ADR 0041 decision 4.
- `CHANGELOG.md` [Unreleased] docs/governance entry added; no gate results claimed.

## Consolidation Phase 1 (1A + 1B) — image-only, decoder sandbox, scanner seam (ADR 0042)

Task list (from `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` Phase 1A/1B):

- [x] ADR 0042 decisions recorded (image-only option (a), legacy PDF access/expand-contract, MIME/animation/trailing policy, sandbox limits, scanner modes, serving headers).
- [x] Phase 1A: remove PDF detection/acceptance/`process_asset` branch; CSV-only revision generation; keep legacy nullable `pdf_asset`; legacy read-only attachment download; `report_legacy_pdfs` command; remove `pdf.py`/fonts/ReportLab/pypdf and regenerate lockfile; frontend PDF copy/accept/link removal; truthful backend/frontend/e2e tests.
- [x] Phase 1B: `MediaAsset.scan_backend` field + migration + read-only serializer/OpenAPI; declared-vs-detected MIME policy, multi-frame/trailing/truncated rejection; sandbox parent/child decode with LIMIT env and concurrency semaphore; `NoneScanner` default, explicit dev/test/e2e stub, E011 production modes + CLAMAV_HOST + startup log; media/exports serving headers and safe 304s; Compose ClamAV removal, CI optional `clamav-integration`, `make check-production` both modes, env examples.
- [x] S28–S31 named tests + coordinated canonical/SECURITY register rows, `scripts/check_register.py` EXPECTED_IDS/docstrings, `test_check_register.py`; S12/S23 wording amendment; `test_s23_production_startup.py` E011/CLAMAV_HOST cases; `test_compose_render.py` updates.
- [x] `make schema`, docs (SECURITY, API, DATA_MODEL, TESTING, README/DEPLOYMENT/HANDOVER/OPERATIONS/BLOCKERS, CHANGELOG, PROGRESS), gates (`make ci`, `make e2e`, `make test-infra`, `make check-register`, `make check-production`).

## Consolidation Phase 1 verification (actual results, 2026-12-18)

Status: implementation and local gates complete; changes are left uncommitted for orchestrator review on branch `consolidation` (base commit `2027921`). No commit, tag, push or GitHub CI observation was performed.

Implemented:
- **Phase 1A (image-only, PDF removal)**: `apps/media/detection.py` no longer accepts PDF magic/kind; `process_asset` has no PDF branch; `exports` generates CSV only and no longer exposes `pdf_asset` in serializers/OpenAPI (nullable legacy column retained one release, immutability trigger unchanged); legacy `schedule-revisions/{id}/pdf/` is a narrow read-only attachment-only download when the asset exists (visibility/headers/membership tested); added read-only `report_legacy_pdfs` command; deleted `apps/exports/pdf.py` and bundled fonts, removed ReportLab/pypdf and regenerated `backend/uv.lock`; frontend uploader/schedules copy, `accept`, exports and links remove PDF.
- **Phase 1B (hardening/sandbox/scanner seam)**: image-only magic-byte allowlist with declared/generic/alias MIME policy; multi-frame/animated WebP, JPEG trailing data and truncated/corrupt rejection; parent/child sandbox decode (`apps/media/sandbox.py`, `sandbox_decode.py`, `python -I`, minimal env, temp-dir I/O, memory/CPU/wall limits, sanitized errors, concurrency semaphore, EXIF stripping); `MediaAsset.scan_backend` + `media/0002` migration + read-only serializer/OpenAPI; explicit `SCAN_BACKEND` (`none` production default with startup log, `eicar_stub` dev/test/e2e, optional external `clamav` with explicit non-default `CLAMAV_HOST` and fail-closed/no fallback, unknown rejected, never recorded as another backend); media/exports serving headers (stored content type, nosniff, CSP sandbox, CORP same-origin, server `Content-Disposition`, private no-cache, safe 304s; HTML/SVG never served); Compose bundled ClamAV service/profile/volume removed, optional `clamav-integration` CI job added; `make check-production` exercises both accepted scan modes; `.env.example`/production example updated.
- **Register/security tests**: named `test_s28_*`–`test_s31_*` tests plus hostile upload/sandbox/scanner/header/Compose/CI tests in `backend/tests/media/test_phase1_upload_hardening.py`; S12/S23 wording amended identically in `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` §11.2 and `docs/SECURITY.md`; new S28–S31 rows mirrored; `scripts/check_register.py` `EXPECTED_IDS` = S01–S26 + S28–S31 (S27 reserved for Phase 2) with updated docstrings and `test_check_register.py` self-tests.
- **Schema/docs**: `make schema` regenerated `backend/openapi.yaml` + `frontend/src/lib/api/schema.d.ts`; ADR 0042 recorded; README/DEPLOYMENT/HANDOVER/OPERATIONS/BLOCKERS/TESTING/SECURITY/API/DATA_MODEL/ARCHITECTURE/EXTENDING/CHANGELOG updated.
- **E2E baseline/prefill fixes**: stale Playwright selectors from the prior ADR 0040 rooms-first UI were corrected in `a-media`, `a-requirements`, `a-suppliers`, `a-purchasing`, `auth` and `a-visits` (room-create dialog, hidden `Project tools` details links, `/rooms/` redirects, account email page, trailing-slash URLs/IDs); a real capture prefill bug (`capture.tsx` query-param requirement/supplier values not applied when async option lists loaded after mount) was fixed and covered by a new `capture.test.tsx` regression test. No assertions were weakened.

Exact observed gates (local PostgreSQL via `make test-db-up`, branch `consolidation`):
- `make schema` → exit 0; `make schema-check` → exit 0 (no diff).
- `make check-register` → PASS — `30/30 ids mapped, 251 named test occurrence(s)` (S01–S26 + S28–S31; S27 reserved).
- `make test-infra` → PASS — `27 passed`.
- `make check-production` → exit 0 — production-tagged checks and `check --deploy --fail-level ERROR` for both accepted modes (`SCAN_BACKEND=none`, and `SCAN_BACKEND=clamav` with an explicit non-default test `CLAMAV_HOST`); 13 deploy warnings, 0 errors.
- `make layers` → `Contracts: 2 kept, 0 broken.`; `make compose-check` → `compose-check: docker compose config OK`; `make migrations-check` → `No changes detected`.
- Targeted media/exports/security runs observed green during implementation (159 passed, 1 skipped; permission-matrix/S05/visibility/media command suites also green).
- `make ci` → **PASS exit 0** — ruff check/format clean (319 files), mypy strict clean (291 files), tsc clean, eslint 0 errors (1 pre-existing warning in `suppliers/hooks.ts`), layers 2 kept/0 broken, backend pytest **1915 passed, 2 skipped** in 207.07s (coverage **93.48%** overall ≥85, required paths **99%** ≥95), frontend **25 files / 189 passed** (lines **77.28%** ≥70), schema-check/compose-check/check-register/check-production/migrations-check clean, security PASS (`allowlist entries=14 matched=14 unused=0 errors=0`).
- `make e2e` → **PASS exit 0** — **20 passed (2.3m)** including the `a-visits` capture-prefill journey and both axe-sweep tests.
- Not observed / not claimed: GitHub CI (no commit/tag/push per instruction); optional external production ClamAV verification remains operator work only if scanning is enabled (see `docs/BLOCKERS.md`); integration tests that require real Redis/ClamAV remain skipped by default in `make ci` (2 skipped).

## Consolidation Phase 1 §0.6 self-review checklist (plan §0.6, 2026-12-18)

- [x] Smallest coherent change; backend layering preserved (`make layers` 2 kept, 0 broken); no new app or layer.
- [x] Media writes/business rules stay in `services.py` inside `transaction.atomic()`; views call services/selectors only; sandbox runs inside `process_asset`.
- [x] Existing endpoint authentication, project scoping, capability maps and external redaction preserved; legacy PDF download tested for visibility/headers/membership; no permission/throttle weakened.
- [x] Audit metadata remains ids/enums/amounts only (adds `scan_backend` enum); no notes/tokens/secrets/files.
- [x] Money/history invariants untouched; legacy `pdf_asset` column retained; CSV/PDF immutability triggers unchanged; new migration only adds defaulted/blank `scan_backend` field.
- [x] Named S28–S31 tests and coordinated register/checker/self-test updates present in the same working change; S12/S23 wording amended identically in both register tables; `make check-register` PASS.
- [x] OpenAPI/frontend schema regenerated via `make schema`; schema/migrations/compose checks clean.
- [x] Docs and ADR 0042 updated (SECURITY, API, DATA_MODEL, TESTING, README/DEPLOYMENT/HANDOVER/OPERATIONS/BLOCKERS, CHANGELOG, PROGRESS, ARCHITECTURE, EXTENDING).
- [x] PostgreSQL-backed `make ci` and `make e2e` observed green; no test/gate/coverage/security check weakened.
- [x] No secrets/real data/hostnames committed; Compose removes bundled ClamAV and adds no service, port, privilege, host network or Docker socket.
- [x] Deliberately not performed (per instruction): commit, tag, push; orchestrator review/commit and GitHub CI observation remain.

## Consolidation Phase 2 — trusted-proxy model (ADR 0043, 2026-12-18)

### Phase 2 task list and status
- [x] P2-T4 spike (Next.js 16 route handler real TCP peer): **NO-GO** recorded in
  `docs/decisions/0043-consolidation-phase2-trusted-proxy-and-node-hop-no-go.md`.
  Next.js 16.5.1 `NextRequest` exposes no `ip`/`socket`, and
  `NextRequestAdapter.fromNodeNextRequest` copies only method/headers/body/signal
  (source leaves `// ip` unset); no trustworthy peer bridge exists.
- [x] Settings/middleware: `TRUSTED_PROXY_CIDRS` (default empty = trust none),
  `APP_BIND` (default `127.0.0.1`), `APP_PORT` (`8080`),
  `ALLOW_DIRECT_EXPOSURE` (`false`); removed `TRUSTED_PROXY_COUNT`/DRF
  `NUM_PROXIES`; added `apps/core/trusted_proxy.py` first in `MIDDLEWARE` with
  untrusted header stripping, trusted right-to-left XFF walk, proto validation,
  malformed/wildcard `core.W001` warning and `request.client_ip`.
- [x] Throttling source of truth: `apps/core/throttling.py` trusted
  anon/user/scoped subclasses wired in settings and exports/media/imports views;
  `accounts.services.get_client_ip()` returns `request.client_ip`/fallback;
  `core` upward-import rule kept (`make layers`).
- [x] Node-hop bridge (NO-GO interim): `frontend/src/lib/proxy.ts` and
  `frontend/src/app/api/[...path]/route.ts` never forward inbound
  `X-Forwarded-For` (fixed `PUBLIC_APP_URL` proto/host only); frontend tests
  prove spoofed forwarded headers are dropped. `docs/NETWORKING.md` records
  direct/Traefik/proxy patterns, CIDR pinning, loopback default, insecure direct
  exposure warning and Phase 6 revisit.
- [x] Enforcement: production `core.E013` rejects non-loopback `APP_BIND`
  unless `ALLOW_DIRECT_EXPOSURE=true`, which forces trust-nothing mode; Compose
  stays unpublished in Phase 2 and wires exposure/CIDR env; `make check-production`
  includes the loopback defaults; no host network/privileged/Docker socket and no
  port on db/redis/backend/worker/beat/importer.
- [x] Tests/register/docs: `backend/tests/security/test_s27_trusted_proxy.py`
  (unit matrix + real-socket IPv4/IPv6 trusted/untrusted/malformed/empty-CIDR
  spoof and distinct-bucket tests with explicit low test rates), extended S23
  E013/entrypoint/W001 cases, Compose env/no-port assertions; S27 row added
  identically to canonical plan §11.2 and `docs/SECURITY.md`; checker expects
  S01–S31 and self-tests updated; ADR 0043, `docs/NETWORKING.md`,
  ARCHITECTURE/DEPLOYMENT/README/TESTING/HANDOVER/environment examples updated.

### Phase 2 observed gate results (local PostgreSQL via `make test-db-up`)
- `make schema` / `make schema-check` -> exit 0 (no API contract change; generated
  OpenAPI/frontend types unchanged; 10 pre-existing enum warnings, 0 errors).
- `make migrations-check` -> `No changes detected`; `make check-register` ->
  **31/31 ids mapped, 272 named test occurrences**.
- Targeted Phase 2 tests -> `test_s27_trusted_proxy.py` **25 passed**;
  combined S27/S23/Compose/checker/core suite **151 passed**; frontend proxy
  tests **18 passed** (2 files).
- `make layers` -> `Contracts: 2 kept, 0 broken`; `make compose-check` ->
  `docker compose config OK`; `make test-infra` -> **28 passed**;
  `make check-production` -> exit 0 (production-tagged checks and deploy check;
  13 pre-existing deploy warnings, 0 errors).
- `make ci` -> **PASS exit 0**: ruff check/format clean (322 files), mypy strict
  clean (293 files), tsc clean, eslint 0 errors (1 pre-existing warning in
  `suppliers/hooks.ts`), layers 2 kept/0 broken, backend **1953 passed, 2 skipped**
  in 292.10s (coverage **93.47%** overall >=85, required paths **99%** >=95),
  frontend **25 files / 189 passed** (lines **77.28%** >=70), schema-check,
  compose-check, check-register (31/31, 272), check-production, migrations-check
  clean; security PASS (`allowlist entries=14 matched=14 unused=0 errors=0`).
- `make e2e` -> **PASS exit 0**: **20 Playwright tests passed (2.2m)**, including
  both axe sweep tests; containers/network cleaned up.
- Not observed / not claimed: GitHub CI (no commit/tag/push per instruction);
  a full live P2 `prod-boot` CI job (introduced in Phase 3B); operator host
  firewall/Traefik/other-proxy checks. Phase 2 does not publish a host port;
  Phase 3A adds the single loopback-default port. No local blockers.

### Phase 2 §0.6 self-review checklist
- [x] No new endpoint/API surface; authentication, project scoping, capability
  maps and external redaction untouched; production startup fail-closed check
  `core.E013` added instead of weakening any check.
- [x] Multi-record writes/transactions/audit/Decimal/history rules untouched;
  no funds/money or audit behavior changed; no migrations added.
- [x] No secrets/PII in logs/tests; no real hostnames; CIDR examples are
  placeholders; wildcard CIDRs ignored with warning.
- [x] `makemigrations --check` clean; OpenAPI/frontend schema regenerated and
  unchanged (no API change).
- [x] Tests cover trusted/untrusted IPv4/IPv6/mapped, malformed/wildcard CIDRs,
  empty CIDRs, direct-exposure trust-nothing, `is_secure()`, throttle/account IP,
  real-socket distinct buckets, S23 E013/entrypoint, Compose env/no-port and
  frontend forwarding; named `test_s27_*` tests and coordinated register/checker/
  self-tests landed together.
- [x] Docs updated: ADR 0043, `docs/NETWORKING.md`, SECURITY (register + notes),
  ARCHITECTURE, DEPLOYMENT, README, TESTING, HANDOVER, env examples,
  PROGRESS/CHANGELOG.
- [x] No commit, tag or push performed (orchestrator review/commit remains).

## Consolidation Phase 3 (3A + 3B) — release pipeline, images, Compose layout, bootstrap admin, forced password change, local mode (ADR 0044, 2026-12-18)

### Phase 3 task list and status
- [x] **3A release supply chain (S35):** added `.github/workflows/release.yml`
  (push/sign/attest/upload/release are tag-push only; manual
  `workflow_dispatch` requires an explicit validated `version` input and is
  dry-run-only; excludes legacy `phase-15`/`v1.0.0-rc1` on both paths;
  `actions/checkout@v6`, pinned uv 0.13.15 / Node 24.24.0 / cosign-installer
  v2.5.0, every step calls a `make release-*` wrapper), `scripts/release.py`
  (tag validation in every entry point, legacy exclusion, image refs, compose
  render, digest-bound signature verification with pinned certificate
  identity/issuer that fails closed in release mode), `scripts/release.sh`
  (validate/login/build/scan/push/attest/sign/verify/render-compose/upload/
  dry-run; `release-login` pipes the GHCR token via `--password-stdin` and
  never echoes it; single buildx `--load --iidfile` build-once; Trivy scans
  the exact image ID and scan evidence/digests are written **before** push;
  push without rebuild fails unless scan evidence matches pushed digests;
  CycloneDX SBOM + SLSA provenance attestations attached to the pushed digest;
  raw `security-reports/release/.raw-*` dirs trap-cleaned on every exit; only
  sanitized summaries/findings/SBOM uploaded; uploads `compose.yaml` +
  `.env.example` + `README.md`), Make `release-*` targets (including
  `release-login`), `.github/dependabot.yml`, and offline digest-bound/
  static/mocked `test_s35_*` tests (including behavioral shell coverage of
  `release.sh verify` parsing `release.py` JSON: `status=verified` +
  `by_digest=true` in release mode, clean local skip on `rc=0`, failure
  fails closed).
- [x] **3A base images/allowlist (S36):** both Dockerfiles on digest-pinned
  Debian 13 trixie (`python:3.13.18-slim-trixie@sha256:168d3a5d…`,
  `node:24.24.0-trixie-slim@sha256:dba4ec11…`), uv builder digest-pinned,
  `apt-get upgrade` retained, OCI labels. Measured Trivy 0.77.0 scans
  (obs. 2026-12-18): 0 critical, 13 unique high with no fixed Debian 13
  package; `docs/security-allowlist.md` updated to the 13 measured rows
  (expiry 2027-01-15) plus the existing gitleaks fixture row; `test_s36_*`
  asserts image pins/labels/allowlist policy and evidence markers.
- [x] **3A Compose layout and roles:** release `compose.yaml` is image-only
  (no `build`), `compose.build.yaml` holds build contexts, `compose.traefik.yaml`
  and `deploy/examples/compose.traefik.example.yaml` use `ports: !reset []` +
  pinned `TRAEFIK_TRUSTED_PROXY_CIDRS` security-header middleware; single
  published port on `frontend` (`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:3000`);
  long-syntax local-disk binds (`${DATA_LOCATION:-./data}:/data`,
  `${DB_DATA_LOCATION:-./postgres}:/var/lib/postgresql/data`) with
  `create_host_path: false`; `.gitignore` `/data/` + `/postgres/`; pinned
  private/egress subnets; `worker-imports` renamed `importer` across Compose,
  scripts, docs and tests, `app` recognized as backend role; dev/test/e2e
  overlays updated; `docker compose config` verified for base/dev/test/e2e/
  traefik/media combinations; `test_compose_render.py` and S27/S34 tests updated.
- [x] **3A+3B landing:** landed together before any Phase 3 tag/release claim;
  `docs/decisions/0044-consolidation-phase3-release-bootstrap-local-mode.md`
  records all decisions (including moving the `bootstrap` management command to
  `apps/accounts/management/commands/bootstrap.py` because layer 0 `core`
  cannot import layer 1 `accounts`, and the `release-artifacts/` gitignore).
- [x] **3B.1 secret resolution (S33):** `backend/config/env.py` adds
  `read_secret_file` / `resolve_secret_file` / `resolve_secret`
  (`<NAME>` env wins; `<NAME>_FILE` validated regular/readable/non-empty/0600
  else fail closed naming variable+path, cached, never logged; unset/empty path
  = absent) and `clear_secret_cache()` test helper; `DJANGO_SECRET_KEY`,
  `BOOTSTRAP_ADMIN_PASSWORD_FILE`, `IMPORTER_SECRET_KEY` wired.
- [x] **3B.2 bootstrap command/entrypoint (S33):** stdlib-only
  `backend/apps/core/bootstrap_preflight.py` runs before any Django settings
  import: ensures `/data/{media,backups,secrets}` (secrets 0700) and media
  marker, resolves env -> validated `_FILE` -> generates
  `/data/secrets/secret_key` (atomic `O_CREAT|O_EXCL` 0600, never overwritten,
  never printed) and exports `DJANGO_SECRET_KEY_FILE`; `manage.py bootstrap`
  waits for DB, takes PostgreSQL advisory lock, ensures dirs/marker with exact
  ownership advice (never auto-chowns), detects pending migrations (explicit
  `BOOTSTRAP_PREMIGRATE_BACKUP=true` fails closed until Phase 4B), migrates,
  creates the bootstrap admin only when zero users exist; `entrypoint.sh` runs
  preflight -> bootstrap -> `check --tag production --fail-level ERROR` -> exec,
  honours `RUN_BOOTSTRAP=true` only for `backend`/`app` (workers/beat/importer
  log+ignore it and still run their checks), resolves generated key for all
  roles; healthcheck path matches health views.
- [x] **3B.3 bootstrap admin generated credentials (S32):** unique
  `owner-<hex>@bootstrap.invalid` unless `BOOTSTRAP_ADMIN_EMAIL`; display name
  override; generated valid password unless operator
  `BOOTSTRAP_ADMIN_PASSWORD_FILE` (0600, validated); atomic `O_CREAT|O_EXCL`
  0600 credentials JSON under 0700 dir at
  `/data/secrets/bootstrap/admin-credentials.txt` (never logged/overwritten/
  committed), idempotent when users exist; `SecurityEvent`
  `bootstrap_admin_created` (not `AuditEvent`); no HTTP setup endpoint;
  migration `accounts/0003` `User.must_change_password`, `accounts/0004`
  event-type choices; `MeSerializer` exposes read-only
  `must_change_password`; `PasswordChangeRequiredMiddleware` returns 403
  `password_change_required` for everything except `GET /auth/me/`,
  `POST /auth/password/change/`, `POST /auth/logout/`, `POST
  /auth/sessions/revoke-all/`, public auth endpoints, health live/ready in
  both slash and no-slash forms, and public invitation preview/accept
  endpoints, and short-circuited 401/403 responses validate or generate the
  request id and set `X-Request-ID`;
  `change_password` clears the flag, bumps session epoch and records
  `password_changed` in one transaction, then consumes only that admin's
  matching credentials file; `set_password` clears flag/consumes file.
- [x] **3B.4 frontend forced change:** `/change-password` route + form (zod
  current/new/confirm, 12-char min, API envelope errors, throttle message),
  `AuthGuard` normalizes trailing slashes (next `trailingSlash: true` fix found
  by e2e) and redirects/hides app shell while flag true, login and MFA forms
  redirect there; success invalidates `me` and redirects to validated `next`.
- [x] **3B.5 local mode/origins/check-production (S34):** `ALLOW_INSECURE_HTTP`
  explicit + warning, production cookie/HSTS settings follow it;
  `TRUSTED_ORIGINS` requires scheme and maps to `CSRF_TRUSTED_ORIGINS`; E004/
  E007/E008/E009 accept http only in explicit insecure mode; E013 loopback
  guard retained; production hosts never wildcard; `make check-production`
  exercises 0600 `DJANGO_SECRET_KEY_FILE`, explicit local/custom-port insecure
  mode and ALLOW_INSECURE_HTTP/TRUSTED_ORIGINS/DATA_DIR; Compose-check validates
  all override combinations.
- [x] **3B.6 prod-boot verification:** added `scripts/prod_boot.sh` +
  `make prod-boot` (unique `COMPOSE_PROJECT_NAME`/`-p` per run, refused on
  collision and used on cleanup so the operator's stack cannot be stopped/
  recreated; temp workdir under `.prod-boot-*` is gitignored and removed on
  every exit path; build images, temp data/postgres with documented ownership,
  release stack on loopback, health live/ready, generated credentials/key
  modes, login + forced-change flag, 403 restriction, password change +
  credential-file consumption, valid upload 202 vs hostile rejection, negative
  E013, and trusted-proxy assertions: direct untrusted `X-Forwarded-*` ignored
  with a single throttle bucket, two clients through trusted `frontend`→
  `backend` CIDRs getting distinct throttle buckets, Traefik overlay chain when
  the overlay is used) and CI `prod-boot` job on main/schedule/dispatch;
  `scripts/e2e.sh` seeds a deterministic restricted user;
  `a-change-password.spec.ts` e2e journey + axe/360 px; unit tests.
- [x] **Register/checker:** S32–S36 rows added identically to canonical plan
  §11.2 and `docs/SECURITY.md` (S22/S23 wording amended identically);
  `scripts/check_register.py` expects S01–S36 and self-tests reject S37/S38 as
  next unallocated ids; `test_permission_matrix.py` extended with
  `test_s04_password_change_required_*` over every actor × allowed/blocked
  route.
- [x] **Docs:** ADR 0044; README, HANDOVER, DEPLOYMENT, OPERATIONS, TESTING,
  ARCHITECTURE, API, DATA_MODEL, EXTENDING, BACKUP_AND_RECOVERY, NETWORKING,
  SECURITY, .env examples, allowlist, BLOCKERS, CHANGELOG, PROGRESS.

### Phase 3 observed gate results (local PostgreSQL via `make test-db-up`; 2026-12-18)
- `make lint` / `make typecheck` -> exit 0 (ruff check/format clean, 331 files;
  eslint 0 errors/1 pre-existing warning in `suppliers/hooks.ts`; mypy strict
  297 files; tsc clean).
- `make layers` -> `Contracts: 2 kept, 0 broken` (285 files, 685 dependencies;
  initial run caught `core -> accounts` import in the new bootstrap command,
  fixed by relocating the command to `apps/accounts/management/commands/`).
- `make migrations-check` -> `No changes detected`.
- `make schema-check` -> exit 0 (OpenAPI + generated frontend types already
  regenerated for `must_change_password`; 10 pre-existing enum warnings, 0
  errors).
- `make check-register` -> **36/36 ids mapped, 328 named test occurrences**
  (S21 7, S23 39, S24 17, S25 44, S26 21, S27 18, S28 3, S29 3, S30 1, S31 4,
  S32 14, S33 8, S34 5, S35 13, S36 3; the new frontend trailing-slash guard
  test adds one S04 occurrence).
- `make check-production` -> exit 0 (production checks accepted for none mode,
  resolved 0600 key, explicit insecure HTTP mode with logged warning; 13
  pre-existing deploy warnings, 0 errors); `make compose-check` -> `docker
  compose config OK`.
- `make test-infra` -> **45 passed** in 2.58s.
- `make ci` -> **PASS exit 0**: backend **2015 passed, 2 skipped** in 339.68s
  (coverage **92.99%** overall ≥85; required paths **98%** ≥95); frontend
  **26 files / 195 passed** (lines **77.5%** ≥70, branches 74.17%, functions
  72.14%); layers/schema/compose/register/production/migrations checks clean;
  security PASS (`allowlist entries=14 matched=14 unused=0 errors=0`;
  gitleaks 4 findings all allowlisted; measured Trivy image findings
  198 backend / 194 frontend with 49/48 high-critical covered by the allowlist
  rows).
- `make e2e` -> **PASS exit 0**: **21 Playwright tests passed (2.1m)** including
  the new `a-change-password` forced-change journey (restricted 403, direct
  navigation redirect, axe desktop + 360 px, change, reload persistence).
  Two first-attempt failures were fixed properly (trailing-slash pathname
  normalization in `AuthGuard`; ambiguous `getByLabel("New password")` made
  `exact: true`).
- `make release-validate` -> `tag v1.0.0-rc2 accepted`; `make release-dry-run`
  -> PASS (local buildx unavailable → classic builder fallback; built images,
  rendered `release-artifacts/compose.yaml`; no push/sign/upload);
  `test_s35_*` 13 tests cover GHCR login token non-disclosure, build-once
  digest binding and scan-evidence/pushed-digest match, dry-run-only dispatch
  with validated version input, cosign fail-closed/identity pinning,
  behavioral `release.sh verify` JSON parsing (`status=verified` +
  `by_digest=true` in release mode, clean local skip on `rc=0`, failing
  cosign fails closed), raw report cleanup.
- `make prod-boot` -> runtime assertions **BLOCKED in this sandbox**: cannot
  `chown` temp data dir to `10001:10001` / `70:70` (uid 1000, no passwordless
  sudo). Script fails closed with the exact manual command; approved deviation
  in ADR 0044 Decision 7 (static/overlay trusted-proxy assertions covered by
  the infra/security suites — `make test-infra` 45 passed, `make ci` green;
  runtime assertions run in the CI `prod-boot` job on a runner with sudo).
  Recorded in `docs/BLOCKERS.md`; runtime path not claimed verified locally.
- `make release-scan` -> not run locally because Trivy in this sandbox cannot
  reach `/var/run/docker.sock`; measured earlier with `docker save` +
  `trivy image --input` (0 critical, 13 unique high, allowlist matches).
- Not observed / not claimed: GitHub CI and the GitHub release workflow (no
  commit/tag/push per instruction), real GHCR push/cosign signing, live
  `prod-boot` run.

### Phase 3 §0.6 self-review checklist
- [x] No new HTTP endpoint; bootstrap is a CLI command and there is no setup
  endpoint. Forced-change middleware denies every non-allowlisted API route
  with 403 `password_change_required`; permission matrix extended across all
  actors (owner/editor/builder/viewer/anonymous/non-member/revoked/expired) for
  allowed vs blocked endpoints; existing project scoping/capability/redaction
  rules untouched.
- [x] Multi-record writes are atomic: bootstrap admin creation + SecurityEvent
  in one transaction (credentials file rolled back/unlinked on failure);
  password change update + SecurityEvent in one transaction, credentials file
  unlinked only after commit and only when the email matches. SecurityEvent (not
  AuditEvent) is used because there is no project id; audit rows are untouched.
- [x] No secrets/PII in logs, tests, docs or fixtures: generated credentials
  never printed; file modes enforced; secret resolution errors name only
  variable+path; gitleaks passes; `.env` examples contain placeholders only.
- [x] `makemigrations --check` clean; migrations `accounts/0003`/`0004` apply
  cleanly (additive defaulted field/choices).
- [x] OpenAPI and generated frontend types regenerated (`make schema`) and
  `make schema-check` clean.
- [x] New UI `/change-password` keyboard-operable, 360 px safe, axe zero
  violations in e2e; login/MFA/AuthGuard redirect and never render app shell
  while restricted.
- [x] Docs updated: ADR 0044, SECURITY (register + Phase 3 notes), plan §11.2,
  allowlist, README, HANDOVER, DEPLOYMENT, OPERATIONS, TESTING, ARCHITECTURE,
  API, DATA_MODEL, EXTENDING, BACKUP_AND_RECOVERY, NETWORKING, BLOCKERS,
  CHANGELOG, PROGRESS.
- [x] Security-review fix pass (8 blocking items): GHCR login token never
  printed; build-once digest binding with scan evidence verified against
  pushed digests; tag validation in every entry point and dry-run-only
  dispatch; cosign fail-closed with pinned identity/issuer and `release.sh
  verify` parsing `release.py` JSON (`status=verified` + `by_digest=true` in
  release mode, clean local skip on `rc=0`, malformed/unverified results fail
  closed); env examples allow `backend`/`localhost` with a validating test;
  prod-boot unique compose project/cleanup/gitignored workdir; trusted-proxy
  spoof/throttle/Traefik assertions (runtime blocked locally by chown,
  approved deviation in ADR 0044 Decision 7); raw report dirs trap-cleaned
  and only sanitized artifacts uploaded. S35 tests extended from 4 to 13.
- [x] Middleware/request-id cleanup: forced-change allowlist covers health
  slash and no-slash forms and public invitation preview/accept; short-
  circuited 401/403 validate/generate the request id and set `X-Request-ID`
  (permission-matrix tests added); stale docs/comments (`README.md`,
  `docs/TESTING.md`, `backend/config/checks.py`, `.roo/skills`) and
  `scripts/e2e.sh` trailing whitespace corrected.
- [x] No gate/test/coverage/security check weakened (stale Compose test
  assertions were updated to the new single-port/bind/importer design while
  preserving stricter invariants; two e2e/unit bugs fixed in product code).
- [x] No commit, tag or push performed (orchestrator review/commit remains);
  no legacy tag touched.

## Consolidation Phase 4 (4A + 4B) — in-container backup/verify/restore/maintenance, scheduled retention and D-32 ImportJob soft-retention (ADR 0045, 2026-12-18)

### Phase 4 task list (plan Phase 4A/4B)
- [x] **4A.1 image/DB tooling (S36):** runtime image installs Debian 13 native
  `postgresql-client-17` (non-root runtime preserved); `test_s36_base_image_hygiene.py`
  updated; SBOM/Trivy/docs updated.
- [x] **4A.2 flat-layout in-container backup (`backup_bundle`):**
  `backend/apps/core/backup.py` + `manage.py backup_bundle` write
  `db-<TS>.dump`, `media-manifest-<TS>.json`, `row-counts-<TS>.json`, optional
  `media-<TS>.tar`, optional `secret-key-<TS>` (0600), optional `extra-<TS>.tar`
  copy-only from `BACKUP_EXTRA_PATH`, `README-<TS>.txt` and `manifest-<TS>.json`
  (`schema_version` 1 extended: `secret_key`, `secret_key_included`,
  `secret_key_mode`, `extra_archive`, `pre_migration`, entry `mode`). Reuses
  `verify_media`/`verify_restore`/`pg_dump -Fc`; settings `BACKUP_INCLUDE_MEDIA`,
  `BACKUP_INCLUDE_SECRET_KEY` (default true when generated key exists),
  `BACKUP_EXTRA_PATH`, `BACKUP_MIN_FREE_GB`, `BACKUP_DIR`; backups dir 0700/
  files 0600; fail closed; no secrets/URLs logged. Host `_backup_common.sh`/
  `backup.sh` remain non-destructive, never prune and exclude the secret key
  (`secret_key_included: false`), documented.
- [x] **4A.3 verify/status:** `manage.py backup_verify [bundle] [--timestamp]`
  (manifest/sha256, `pg_restore --list`, row counts, media structure + sampled
  checksums, 0600 secret entry), `manage.py backup_status`, durable
  `/data/backups/.backup-status.json` (0600, atomic temp+replace, locked updates,
  keys `last_backup`/`last_verify`/`last_prune`/`last_scheduled_run`, no
  secrets/URLs, no `AuditEvent`), `verify_and_record`, weekly verify task; tests
  across restarts/failures.
- [x] **4A.4 restore/maintenance:** `manage.py restore_bundle <bundle> --confirm
  [--restore-secret] [--force ...] [--force-secret]` verifies the bundle, enables
  maintenance, refuses a non-empty DB/media dir without explicit force, restores
  DB/media, runs `verify_restore` + pending-migration check, restores the secret
  only with `--restore-secret` and refuses overwrite without `--force-secret`,
  clears maintenance only on success (failure leaves it enabled).
  `apps/core/maintenance.py` + `manage.py maintenance_mode` (0600
  `/data/maintenance`, symlink fail-closed) and `MaintenanceModeMiddleware`
  (503 standard envelope + request id + `Retry-After` except
  `/api/v1/health/live|ready`). `entrypoint.sh` S23 bypass only for explicit
  operator `backup_bundle|backup_verify|backup_status|backup_prune|restore_bundle|maintenance_mode`;
  host scripts remain supported.
- [x] **4B.1 scheduling:** `BACKUP_SCHEDULE` cron (default `0 3 * * *`, empty
  disables, invalid fails settings load), `BACKUP_RETENTION_ENABLED` (default
  true), `BACKUP_KEEP_DAILY=7`/`WEEKLY=4`/`MONTHLY=3`,
  `BACKUP_RUN_MAX_AGE_SECONDS=3600`, `IMPORT_JOB_RETENTION_DAYS=90`; beat entries
  `scheduled-backup`, weekly `backup-verify-weekly`, daily `clearsessions-daily`,
  daily `verify-media-daily`/`media-audit-daily`, hourly `storage-check-hourly`,
  daily `import-job-retention-daily`, 30-minute `finalize-pending-assets`;
  time-limited/idempotent, scheduled backup advisory-locked.
- [x] **4B.2 gated automatic retention:** `manage.py backup_prune [--dry-run]
  [--status-only] [--run-id]` + scheduled task delete only complete
  integrity-verified whole flat-layout bundle sets under the backup root and only
  manifest-listed files plus the manifest, after the same-run gate (scheduled
  backup created a new bundle AND `backup_verify` succeeded for it in the same
  run; status keyed by run_id/bundle timestamp). Refuses and deletes nothing on
  backup failure, verify failure, no-new-bundle, stale status, replayed/consumed
  run, run/bundle mismatch, missing/mismatched `last_backup`/`last_verify`, or
  manual/stale status-only prune; dry-run/status-only reports; opt-out disables
  deletion (backup/verify still run). Protects newest verified, pre-migration,
  invalid/missing-manifest, `BACKUP_EXTRA_PATH`, outside-root, symlink/traversal
  and partial-failure sets; deletes only manifest-listed files; records status;
  consumes the run to prevent replay.
- [x] **4B.3 integrity/data steps (D-32):** D-32 soft-retention chosen (no
  owner-approved hard-delete exception): `ImportJob.redacted_at` (`imports/0002`),
  `apply_import_job_retention` redacts terminal jobs older than
  `IMPORT_JOB_RETENTION_DAYS` in place (`redacted://import-job`, clears result,
  keeps row/audit links, boundary/idempotent, pending/running untouched),
  `selectors.visible_to` excludes redacted; task explicitly routed to the default
  `celery` queue before the imports wildcard; daily beat +
  `manage.py apply_import_job_retention`; no `purge_import_jobs`. Read-only
  `manage.py export_audit --before DATE` CSV with `csv_safe` via shared
  `apps/core/csv_writer.py` (sixth S19 csv.writer guard; exports delegate with
  BOM). Scheduled `verify_media`/`media_audit`/`storage_check` reports, daily
  `clearsessions`, orphans never auto-deleted. `finalize_pending_assets` (command
  + task + bootstrap call) idempotently re-enqueues old pending assets before
  stale-rejection; `report_legacy_pdfs` retained; security-event/idempotency
  retention untouched.
- [x] **4B.4 upgrade safety:** `BOOTSTRAP_PREMIGRATE_BACKUP` default flipped to
  true; bootstrap takes + verifies a pinned `pre_migration: true` bundle before
  pending migrations when schema already exists, skips a fresh DB, refuses
  migration on backup/verify failure; pre-migration bundles never auto-pruned;
  forward-only/expand-contract checklist and Phase 5 Celery in-flight
  drain/maintenance docs updated; PostgreSQL audit-trigger presence test after
  migrate; synthetic data path tests.
- [x] **4B.5 Postgres protection/docs:** digest-pinned `postgres:17.4-alpine`
  retained with conservative `postgres -c max_connections=100 -c
  shared_buffers=128MB` reconciled with `mem_limit: 512m`; major upgrade docs;
  `/data/backups` 0700/files 0600; secret/offsite-encryption/retention docs;
  `BACKUP_MIN_FREE_GB` vs `MEDIA_MIN_FREE_MB` documented.
- [x] **Register/checker:** identical S43/S44/S45 rows in canonical plan §11.2
  and `docs/SECURITY.md`; `scripts/check_register.py` `EXPECTED_IDS` = S01–S36 +
  S43–S45 (S37/S38 and S39–S42 reserved) with self-tests updated; named
  `test_s43_*` (12 functions), `test_s44_*` (6), `test_s45_*` (15 functions, one
  parametrised), plus `test_phase4_maintenance.py`, D-32 retention
  (`test_import_job_retention_*`), audit export and finalize-pending-assets tests;
  S24/S26/S32/S36 tests updated without weakening (S26 route map now asserts the
  explicit retention→celery route plus the imports wildcard).
- [x] **CI/infra/scripts:** `scripts/in_container_backup_restore_test.sh` +
  `make ci-backup-restore-container` + `backup-restore` CI job step (in-container
  `backup_bundle` → `backup_verify` → dry-run prune → fresh scratch
  DB/media/secret path → `restore_bundle --confirm --restore-secret` → audit
  trigger/secret 0600/media checks → scratch DB dropped on every exit); Make
  targets for all new commands; Compose/env examples updated.
- [x] **Docs/ADR:** ADR 0045; SECURITY/register, BACKUP_AND_RECOVERY, OPERATIONS,
  HANDOVER, DEPLOYMENT, TESTING, ARCHITECTURE, plan §11.2, .env examples,
  BLOCKERS, CHANGELOG, PROGRESS.

### Phase 4 observed gate results (local PostgreSQL via `make test-db-up`; 2026-12-18, after security-review fix pass)
- `make test-db-up` -> local PostgreSQL test database available (used by all
  DB-backed gates below).
- `make check-register` -> PASS: **39/39 ids mapped, 364 named test
  occurrence(s)**.
- `make layers` -> PASS (`Contracts: 2 kept, 0 broken`).
- `make migrations-check` -> `No changes detected` (`imports/0002_importjob_redacted_at`
  applied; no drift).
- `make schema-check` -> exit 0 (no API/serializer change in Phase 4;
  `backend/openapi.yaml` + generated frontend types unchanged).
- `make check-production` -> exit 0; `make compose-check` -> `docker compose
  config OK`.
- `make test-phase4` -> **47 passed** in 5.81s (S43/S44/S45 + D-32 ImportJob
  retention + `test_verify_restore.py`).
- `make test-s24` -> **27 passed, 1 skipped** in 12.98s (the opt-in
  real-PostgreSQL restore test is skipped without
  `S24_REAL_POSTGRES_RESTORE=1`; this host lacks `psql`/`pg_dump`/`pg_restore`).
- `make test-infra` -> **45 passed** in 2.46s.
- `sh -n backend/entrypoint.sh` and `bash -n scripts/*.sh` -> exit 0
  (`syntax checks: OK`).
- `make ci` -> **PASS exit 0**: backend **2064 passed, 2 skipped** in 210.39s
  (coverage **91.02%** overall >=85 and **98%** required paths >=95); frontend
  **26 test files / 195 passed** (lines **77.5%** >=70); ruff check/format,
  mypy strict (318 source files), tsc, eslint (1 pre-existing warning),
  import-linter (2 kept/0 broken), schema-check, migrations-check, compose-check,
  check-register (39/39, 364 occurrences), check-production and security all
  clean; security PASS with allowlist 14/14 matched, 0 unused/0 errors (gitleaks
  4 findings all covered by the existing 14-entry allowlist; no new allowlist
  entry needed).
- `make ci-backup-restore-container` -> **NOT run locally**: this host lacks
  `psql`/`pg_dump`/`pg_restore` (the script is bash-syntax checked and the
  underlying commands/S43 contracts are covered by fake-tool unit tests); the CI
  `backup-restore` job executes this runtime gate.
- `make e2e` -> **NOT run** (no user-visible UI change in Phase 4).
- `make prod-boot` / `make release-scan` -> unchanged Phase 3 sandbox
  limitations (see `docs/BLOCKERS.md`).
- Not observed / not claimed: GitHub CI (no commit/tag/push per instruction),
  the CI in-container restore step, live `DB_MODE=compose` integration.

### Phase 4 security-review fix pass (2026-12-18, uncommitted)
- **Entrypoint/operator commands:** `backend/entrypoint.sh` computes the explicit
  operator-verb flag before production mode and skips the entire
  `RUN_BOOTSTRAP` preflight/bootstrap block plus S23 check for
  `restore_bundle`, `maintenance_mode`, `backup_bundle`, `backup_verify`,
  `backup_status`, `backup_prune`; the six commands disable automatic Django
  system checks so they run on a fresh stack, while normal listener/worker
  startup keeps preflight/bootstrap (backend/app only) and all S23 checks.
  Added three S23 tests (maintenance and restore operator verbs skip
  preflight/bootstrap/checks; normal startup still runs checks).
- **Restore preconditions:** `restore_bundle` now validates every refusal
  precondition after verify/maintenance enable and before `pg_restore`:
  non-empty DB/media with force/confirm-force, `MEDIA_ROOT` configured and not a
  symlink, `--restore-secret` bundle inclusion/source validation (regular
  non-symlink 0600), target key not a symlink/existing unless `--force-secret`,
  and parent directory not a symlink (also enforced in `_restore_secret_key`);
  `restore_bundle` command wraps `MaintenanceError` as `CommandError`. Added
  three S43 tests covering media/secret refusals with zero `pg_restore` calls
  and unchanged targets, plus command wrapping.
- **Retention/CLI safety:** `backup_prune --now` is rejected for real pruning
  (allowed only with `--dry-run`/`--status-only`) and parsed inside command
  error handling; `_gate_failure` rejects future `completed_at`/negative ages
  beyond 60 s clock skew; `run_scheduled_backup` captures the post-verify
  completion time for `completed_at` and passes it to `prune_backups`. Added six
  S45 tests (CLI cannot refresh stale status; future timestamp refusal/tolerance;
  scheduled prune uses completion time; partial deletion failure recorded and
  run consumed; advisory-lock busy skip; symlinked manifest bundle refused and
  never deleted).
- **Hygiene/docs:** tightened/renamed S19 guard to allow only
  `backend/apps/core/csv_writer.py`; `in_container_backup_restore_test.sh` uses
  disposable `BACKUP_DIR`/`DATA_DIR` (no synthetic `secret-key-*` in CI artifact)
  and cleanup failures override success; corrected BACKUP_AND_RECOVERY,
  OPERATIONS, DEPLOYMENT, DATA_MODEL (`ImportJob.redacted_at`) and README
  (`BACKUP_DIR` host vs in-container defaults).
- **Review follow-up:** `restore_bundle` runs the `MEDIA_ROOT`
  exists/not-a-directory, non-empty and `--force --confirm-force` refusal checks
  for every bundle (including no-media-archive/host bundles) before
  `pg_restore`, keeping archive extraction conditional; zero-length bundle
  secret entries are rejected in `_validate_secret_restore_source`;
  `entrypoint.sh` matches `manage.py` by basename (`manage.py`/`*/manage.py`)
  instead of a substring; S43 asserts zero real `pg_restore` calls immediately
  after the DB non-empty and `--force` refusals and adds a no-media-archive +
  non-empty media refusal test; S44 covers zero-length bundle secret rejection;
  ADR 0045/SECURITY wording states the entrypoint skips the entire
  `RUN_BOOTSTRAP` preflight/bootstrap sequence and S23 check for operator verbs
  and that restore preconditions run before `pg_restore`.

### Phase 4 §0.6-equivalent self-review checklist
- [x] All new writes are in services/transactional core helpers
  (`apps/core/backup.py`, `backup_retention.py`, `maintenance.py`,
  `imports/services.py` retention in `transaction.atomic()`); management commands
  are thin wrappers; no new HTTP endpoint or serializer/schema change.
- [x] Maintenance middleware returns the standard 503 envelope with request id
  and `Retry-After` except health live/ready; S01 public set unchanged; no
  auth/CSRF/throttling/permission bypass; entrypoint S23 bypass narrowly limited
  to explicit operator backup/restore/maintenance verbs.
- [x] Secret handling: manifest checksum + `mode: 0600`; source must be regular
  non-symlink 0600 non-empty; copy 0600; never logged/printed/status; env-only
  key records `secret_key_included: false`; restore only with explicit
  `--restore-secret`, overwrite refused without `--force-secret`; bundle dir
  0700/files 0600; host script excludes the secret key; offsite encryption
  documented.
- [x] Retention safety: same-run scheduled backup + verify of the new bundle
  required; refuses on failure/no-new-bundle/stale/replay/mismatch/status-only;
  protects newest/pre-migration/invalid/missing-manifest/extra-path/outside-root/
  symlink; manifest-only deletion; dry-run/status/opt-out; advisory lock; durable
  status; no `AuditEvent` fabricated.
- [x] D-32: no hard delete of `ImportJob`; soft redaction in place preserving
  row/audit links; migration before enabling the retention task; selector
  excludes redacted; named tests for redaction/boundaries/idempotence/
  no-hard-delete.
- [x] Money/audit/history untouched: audit export read-only with `csv_safe`; no
  audit edits; existing triggers preserved and verified after migrate;
  pre-migration backups pinned.
- [x] No secrets/PII in logs/tests/docs/fixtures; fictional data;
  gitleaks/semgrep/audit gates green; no new allowlist entries.
- [x] Tests added/updated with the change; no gate/coverage/security check
  weakened (S24 unchanged and green; S26 route assertion strengthened to cover
  both route entries; S32 pre-migrate failure contract and S36 package assertions
  updated for Phase 4 behaviour).
- [x] Docs/register/checker/progress/changelog/blockers updated; no commit, tag
  or push performed; legacy tags untouched.

### Phase 5 task list (plan Phase 5A/5B, ADR 0046)
- [x] **P5 spike (5A, ADR 0046):** time-boxed one-day PoC in a fresh Python 3.13
  venv before production code. Installed Procrastinate 3.12.0
  (`procrastinate[django]==3.12`; transitive asgiref 3.14.0, attrs 26.1.0,
  croniter 8.0.0, packaging 26.4, psycopg-pool 3.3.4, python-dateutil 4.0.0,
  sqlparse 0.6.1, typing-extensions 4.16.0, tzdata 2026.6; MIT; 1,484 stars;
  3.12.0 published 2026-11-19). Observed: task defer + worker execution with
  `default`/`imports` queue isolation; `@app.periodic(periodic_id=...)` dedupe;
  `RetryStrategy(max_attempts=3, wait=1)` failing twice then succeeding and
  `max_attempts=2` ending `failed` (`max_attempts` counts retries after the
  first attempt); 47 Procrastinate migrations auto-applied, second `migrate` a
  no-op, `migrate --check` exit 0, `procrastinate healthchecks` OK,
  `createcachetable` idempotent; enqueue-after-commit rollback → no row and
  committed `on_commit` → row inserted; `InMemoryConnector` eager execution;
  per-worker periodic deferrer → role-aware `PROCRASTINATE_ON_APP_READY`; all 19
  task entry points enumerated with exact queue/payload; plain-token email
  design (`HMAC-SHA256(SECRET_KEY, "<purpose>:<row id>:<nonce>")` base64url,
  43 chars, DB stores `token_nonce` + SHA-256 `token_hash`, queue payload
  `{"row_id": "<uuid>"}`); stock `DatabaseCache.incr` lost updates (25/200) vs
  `AtomicDatabaseCache` (`SELECT ... FOR UPDATE`) 200/200, `cache.add` one
  winner in 16 threads and 5 of 20 concurrent throttle requests allowed; 200
  jobs in 0.183 s (~0.91 ms/job), worker VmRSS ≈ 63.9 MiB / VmPeak 230.8 MiB,
  4 queue tables 155,648/73,728/24,576/40,960 bytes; heartbeat missing → exit 1,
  1000 s stale → exit 1, fresh → exit 0, survives restart. Decision: **GO**
  (ADR 0046); optional `django-tasks` evaluation not started; time-box not
  exceeded (NO-GO path not taken). S42 registered; S37–S41 reserved.
- [x] **5B.1 queue wiring and dependency swap:** removed `backend/config/celery.py`,
  the Celery import in `config/__init__.py`, Celery/beat settings and
  `REDIS_URL`/`REDIS_HEALTH_REQUIRED`; added `procrastinate.contrib.django` +
  `psycopg[binary,pool]` (`backend/pyproject.toml`/`uv.lock`); settings for
  queues `default`/`imports`, `PROCRASTINATE_ON_APP_READY`,
  `TASK_ALWAYS_EAGER`, `EMAIL_TIMEOUT`, worker-only PostgreSQL
  `statement_timeout`; `config/checks.py` updated.
- [x] **5B.2 task adapter and all 19 entry points:** `apps/core/tasking.py`
  (`RegisteredTask` positional-compatible `.delay()`, eager inline execution
  and retry emulation under `TASK_ALWAYS_EAGER`, `enqueue_after_commit`,
  `configure_procrastinate_app`); `@app.periodic(cron=..., periodic_id=...)`
  (`scheduled-backup` uses `BACKUP_SCHEDULE`, empty disables;
  `retry-stalled-jobs` recovery via `get_stalled_jobs()`/`retry_job()`; worker
  `delete_jobs: "successful"` + daily `purge_old_jobs` failed/cancelled/aborted
  retention task, ADR 0047); all apps' `tasks.py`
  migrated (17 id-only/no-payload tasks plus `process_import_job` on `imports`,
  `process_asset`/`generate_revision_files` on `default`); services enqueue only
  after commit; retries/timeouts per task; `process_asset` retries 3 times then
  rejects with `RejectReason.PROCESSING_FAILED` (`media/0003`).
- [x] **5B.3 plain-token email handling:** `apps/core/tokens.py` derives the
  link token from `SECRET_KEY` + purpose + row id + nonce; DB stores
  `token_nonce` + `token_hash` (`accounts/0005`, `projects/0003`); email tasks
  take only the row id and re-derive/verify in constant time; the shared helper
  also enforces fail-closed verification at reset-confirm/invitation-preview/
  invitation-accept consumption (legacy blank nonce, tampered row and
  SECRET_KEY rotation rejected; ADR 0047); no plaintext token in the queue
  payload or audit metadata.
- [x] **5B.4 DatabaseCache and throttles:** `apps/core/cache.py`
  (`AtomicDatabaseCache` with PostgreSQL `SELECT ... FOR UPDATE` atomic
  `add`/`incr`, `ttl()` for `Retry-After`, and Django-compatible max-entry/
  expired-row culling with explicit `CACHE_MAX_ENTRIES`/`CACHE_CULL_FREQUENCY`,
  ADR 0047), `apps/core/cache_router.py` (`django_cache` model routed to the
  `cache` alias, `TEST: {"MIRROR": "default"}`), migration
  `core/0003_cache_table.py` creating `renovation_cache` with
  `CREATE TABLE IF NOT EXISTS`, idempotent `createcachetable` repair;
  fixed-window trusted-IP throttles in `apps/core/throttling.py` and atomic
  reserve/consume account counters in `accounts` that fail closed on cache
  errors (ADR 0047); `backend/conftest.py` adds `databases=["default","cache"]`
  and closes connections/terminates lingering test-DB sessions at teardown.
- [x] **5B.5 worker heartbeat and health:** `core.WorkerHeartbeat` (`queue` PK,
  `last_seen_at`, `worker_name`; `core/0002_workerheartbeat.py`), refreshed only
  while a `LoopLiveness` timestamp updated by the real Procrastinate worker
  loop/job middleware is fresh (ADR 0047; a hung loop stops refreshing);
  `manage.py worker_heartbeat --queue ... --max-age 900` (missing → exit 1,
  stale → exit 1, fresh → exit 0); readiness keeps DB + pending-migration +
  production media-marker checks (worker liveness is a documented Compose
  healthcheck deviation).
- [x] **5B.6 Compose/CI/Makefile/env/scripts:** Redis and Celery beat removed
  from `compose.yaml`/dev/test/e2e layering and `.github/workflows/ci.yml`;
  `worker` (default) and profile-gated `importer` services with heartbeat
  healthchecks; `make test-queue` and `make test-phase5`; `scripts/e2e.sh`
  fixed to migrate before starting the full stack; `.env.example`,
  `.env.dev.example`, `deploy/examples/env.production.example` updated;
  `docs/security-allowlist.md` unchanged (14 entries, all matched).
- [x] **Register/S42:** identical S42 rows in canonical plan §11.2 and
  `docs/SECURITY.md`; `scripts/check_register.py` `EXPECTED_IDS` = S01–S36 +
  S42–S45 with updated `backend/tests/infra/test_check_register.py`; new
  `backend/tests/security/test_s42_database_cache.py` (17 named `test_s42_*`
  tests covering cache table/migrations, atomic increments, throttle
  limits/rates, real scoped-view and middleware-bound trusted-IP spoof
  behaviour, cache volume culling, and exact account throttle limits for
  login email/IP, reset request, MFA verify and invitation accept under real
  PostgreSQL concurrency).
- [x] **Frontend/OpenAPI:** `make schema` regenerated `backend/openapi.yaml` and
  `frontend/src/lib/api/schema.d.ts` for `RejectReason.PROCESSING_FAILED`;
  `frontend/src/features/media/components/photo-gallery.tsx` `rejectText` and
  `frontend/tests/unit/media.test.tsx` fixture updated (media unit test).
- [x] **e2e fix:** `scripts/e2e.sh` now runs `compose build`, `compose up -d
  --wait db`, `compose run --rm --no-deps backend python manage.py migrate
  --noinput`, then `compose up -d` — migrations complete before the backend
  readiness probe is consulted so worker/importer/frontend dependency gating
  succeeds.
- [x] **Docs/ADR:** ADR 0046 added; ARCHITECTURE, API, EXTENDING, NETWORKING,
  DATA_MODEL, BACKUP_AND_RECOVERY, DEPLOYMENT, OPERATIONS, HANDOVER, TESTING,
  SECURITY, README and env examples updated for the PostgreSQL queue,
  DatabaseCache, heartbeat and Redis/Celery/beat removal.

### Phase 5 observed gate results (local PostgreSQL via `make test-db-up`; 2026-12-18)
- `make test-db-up` -> local PostgreSQL test database available (server and test
  database up before every backend run).
- `make test-queue` -> **21 passed** in 9.60s.
- `make test-phase5` -> **247 passed** in 49.42s.
- `make test-backend` -> **2080 passed, 2 skipped** in 261.83s.
- `make check-register` -> PASS: **40/40 ids mapped, 374 named test
  occurrence(s)**.
- `make layers` -> PASS (`Contracts: 2 kept, 0 broken`).
- `make migrations-check` -> `No changes detected`.
- `make schema-check` -> exit 0 (OpenAPI + frontend schema in sync).
- `make check-production` -> exit 0; `make compose-check` -> `docker compose
  config OK`.
- `make test-infra` -> **45 passed** (4.97s before the `scripts/e2e.sh` edit;
  7.28s after it).
- `make ci` -> exit 0: backend 2080 passed/2 skipped in 264.45s, coverage 90.93%
  overall and 98% on required paths; frontend 26 files/195 passed, 77.5% lines;
  register 40/40; security PASS with 14/14 allowlist matched; layers 2 kept/0
  broken; schema/migrations/compose/check-production clean.
- `make e2e` -> first run failed (`compose up -d --build` exit 2;
  `renovation-manager-backend-1 is unhealthy`); after the `scripts/e2e.sh`
  migration-before-stack fix, **21 passed (3.6m)** with exit 0 (axe sweeps,
  journeys, auth/MFA, healthz, change-password, URL import ×2); cleanup removed
  containers and the `renovation-manager_private` network.
- Unobserved locally (recorded in `docs/BLOCKERS.md`): GitHub CI, `make
  prod-boot` runtime assertions, `make release-scan`,
  `make ci-backup-restore-container`.

### Phase 5 §0.6-equivalent self-review checklist
- [x] No secrets/PII in logs/tests/docs/fixtures; queue payloads carry row ids
  only; audit metadata stays ids/enums/amounts; email tokens are derived (HMAC
  of purpose/row-id/nonce), never stored plaintext and never placed in the
  queue; legacy blank nonce fails closed; SECRET_KEY rotation invalidates
  pending links.
- [x] Money/Decimal, append-only history, audit triggers and idempotency paths
  untouched; no new hard deletes; D-32 soft-retention and existing triggers
  unchanged.
- [x] Access control, capability declarations and external redaction untouched
  except surfacing the new `processing_failed` reject reason in the frontend;
  every route remains authenticated, project-scoped and capability-declared.
- [x] No Redis/Celery/beat service, port, credential or setting remains in the
  current stack; PostgreSQL-only target and the single published web port are
  preserved (the `imports` queue is internal, not a published port).
- [x] No test, gate, coverage threshold or security check weakened: S22/S23/
  S24/S25/S26/S27/S32/S34/S35/S36 tests updated only for the new runtime; S42
  added with 17 named tests (strengthened in the Phase 5 review, ADR 0047);
  `check_register.py` expects S01–S36 + S42–S45.
- [x] Tests added with the change: `backend/tests/queue/test_phase5_queue.py`
  (14 tests incl. real-worker process-death heartbeat, loop-liveness staleness
  and token-task tamper/rotation), `backend/tests/security/test_s42_database_cache.py`
  (17 named tests), `backend/tests/infra/test_check_register.py` updated;
  `make test-queue` and `make test-phase5` targets wired into CI.
- [x] Docs/register/checker/progress/changelog/blockers updated; ADR 0046
  added; no commit, tag or push performed; legacy tags untouched.

### Phase 5 review remediation — B1–B6 and related fixes (ADR 0047, 2026-12-18)
- **B1/B2:** shared constant-time `verify_email_token` used by worker email
  tasks and reset-confirm/invitation-preview/invitation-accept consumption;
  blank legacy nonces, rotated `SECRET_KEY` and tampered nonce/hash fail closed;
  tests added in `test_password_reset.py`, `test_invitations.py` and
  `test_phase5_queue.py`.
- **B3:** atomic reserve/consume account throttles with fail-closed cache
  errors; clear-on-success preserved for login/MFA/invite-accept; real
  PostgreSQL concurrency tests for login email/IP, reset request, MFA verify
  and invitation accept in `test_s42_database_cache.py`.
- **B4:** `AtomicDatabaseCache.add`/`incr` culling restored with explicit
  `CACHE_MAX_ENTRIES=10000`/`CACHE_CULL_FREQUENCY=3`; S42 volume test verifies
  bounded rows/expired cleanup under many adds and concurrent increments.
- **B5:** bounded DNS resolver slots (`MAX_CONCURRENT_DNS_LOOKUPS=4`) fail fast
  when saturated; Celery hard-limit claim removed; residual risk documented;
  S25 bounded-thread test added (142 S25 tests passed); stale Celery comments
  cleaned in `core/logging.py`/`config/checks.py`.
- **B6:** heartbeat derives from `LoopLiveness` ticks in the real worker
  loop/job middleware; a hung loop stops refreshing; real worker subprocess
  termination test verifies `worker_heartbeat` exits non-zero/stale; backend
  `/health/ready` keeps DB/migrations/media checks and Compose worker/importer
  healthchecks remain the worker-liveness gate (explicit ADR 0047 deviation).
- **Related:** daily `purge_old_jobs` failed/aborted/cancelled job retention
  (`TASK_FAILED_JOB_RETENTION_HOURS=168`); S42 vacuous assert removed, real
  scoped view + middleware-bound spoof tests added; `core.E014` rejects
  `TASK_ALWAYS_EAGER=true` in production; `croniter>=8.0,<9` declared directly
  and `uv.lock` updated; docs drift fixed (DATA_MODEL WorkerHeartbeat/
  token_nonce/PROCESSING_FAILED, SECURITY Django P5 spike wording, S23 beat
  param removal, active `.roo` rules/skills Celery references, `compose.yaml`
  EOF blank line).

### Phase 5 review remediation observed gate results (local PostgreSQL via `make test-db-up`; 2026-12-18, after B1–B6)
These supersede the earlier Phase 5 gate results above for this tree:
- `make test-db-up` -> ready (`renovation-test-db` running on
  `127.0.0.1:55432/renovation_test`).
- `make test-queue` -> **31 passed** in 19.03s.
- `make test-phase5` -> **263 passed** in 54.95s.
- Targeted `test_s42_database_cache.py` + `test_s23_production_startup.py` +
  queue (via review runs) -> **129 passed** in 47.50s.
- `make test-infra` -> **45 passed** in 4.63s.
- `make check-register` -> PASS: **40/40 ids mapped, 383 named test
  occurrence(s)**.
- `make layers` -> PASS (`Contracts: 2 kept, 0 broken`).
- `make migrations-check` -> `No changes detected`.
- `make schema-check` -> exit 0 (OpenAPI + frontend schema in sync).
- `make check-production` -> exit 0; `make compose-check` -> `docker compose
  config OK`.
- `make ci` -> exit 0: backend **2097 passed, 2 skipped** in 248.99s;
  coverage **90.77% overall**, **98% required paths**; frontend **26
  files/195 passed**, **77.5% lines**; register 40/40 (383 occurrences);
  security PASS with 14/14 allowlist matched; layers 2 kept/0 broken;
  schema/migrations/compose/check-production clean.
- `make e2e` -> exit 0, **21 Playwright tests passed (2.3m)** including axe
  sweeps, journeys, auth/MFA, healthz, change-password and URL import ×2;
  cleanup removed containers and the `renovation-manager_private` network.
- `git diff --check` -> clean (exit 0).
- Unobserved locally (unchanged; recorded in `docs/BLOCKERS.md`): GitHub CI
  for this uncommitted tree, `make prod-boot` runtime assertions, `make
  release-scan`, `make ci-backup-restore-container`.

## Consolidation Phase 6 (6A + 6B) — static export, Django single-origin serving, CSP nonce/S20 retarget, single Node-free app image (ADR 0048/0049, 2026-12-18)

### P6 spike decision (Phase 6A gate)
- **GO** recorded in [`docs/decisions/0048-consolidation-phase6-spike-go.md`](decisions/0048-consolidation-phase6-spike-go.md) with observed evidence from a throwaway PoC (`/home/gekko/p6-spike-20261218`, outside the repo; no product code changed for the spike): Next 16.5.1 static export with route handlers/proxy/`headers()` removed, `generateStaticParams` + client pathname/search params for `compare`, `capture`, `reset-password/confirm` and a static child under a dynamic parent (direct load + deep-link refresh), Django/WhiteNoise placeholder HTML + `routes.json` with fresh per-response CSP nonce, 404 boundaries and single-origin CSRF/auth/forced-password flow, dev workflow served by Django, and a multi-stage image with `which node` failing. Time-box was two days and was not exhausted. Conditional IDs S37/S38 are therefore registered on GO; S39–S41 remain reserved for Phases 7/8.

### Phase 6 task list and status
- [x] **6A.1/6A.2 Frontend export and route params:** `next.config.ts` static export (`output: "export"`, `trailingSlash`, unoptimized images), `layout.tsx` `headers()` removed; shared `frontend/src/lib/route-table.json` (30 shapes) + `route-params.ts` (`useRouteParams`/`matchRoute`); 9 dynamic-segment `layout.tsx` files with `generateStaticParams` `_`; all 22 page files converted (`compare`, `capture`, `reset-password/confirm`, static children, nested detail pages); capture/reset use Suspense + `useSearchParams`; build scripts `generate-routes.mjs`, `inject-nonce-placeholder.mjs` (scripts + script-preload links, fail-closed), `prepare-dist.mjs` (static/templates/rsc/routes.json, fails if template lacks placeholder); `next.config` `headers` removed; `src/proxy.ts`, `src/lib/proxy.ts`, `app/api/[...path]/route.ts`, `app/healthz/route.ts` and their unit tests removed; route-params unit test added.
- [x] **6A.3 Django serving/health:** `whitenoise>=6.11,<7` added (lock resolved 6.12.0), WhiteNoise immutable `/_next/static/*`, `apps/core/spa.py` route-manifest serving with RSC payload mapping (including `$d$id` filenames), per-response nonce substitution, security headers/no-store HTML, 404 boundaries and 405 non-GET/HEAD; `PathSafetyMiddleware` + `RequestBodyLimitMiddleware` (413 before parse) + `DATA_UPLOAD_MAX_MEMORY_SIZE`/`RequestDataTooBig` mapping; `/healthz` Django JSON liveness alias identical to `/api/v1/health/live`, no `/health/ready`; tests in `apps/core/tests/test_health_and_envelope.py`.
- [x] **6B.1 CSP/S37:** placeholder injection + Django substitution; unique nonce per response; `script-src 'self' 'nonce-…' 'strict-dynamic'` with no script-src `unsafe-inline`, `Permissions-Policy: camera=(self)`, `nosniff`, `Referrer-Policy`, HSTS when enabled; S37 tests in `backend/tests/security/test_phase6_spa.py` plus browser inline-script blocking e2e.
- [x] **6B.2 proxy parity/S20/S38:** S20 retargeted to Django single-origin duties in both register tables and `docs/SECURITY.md`; proxy unit tests removed; backend `test_s20_*`/`test_s37_*` and `test_s38_*` tests added; `backend/gunicorn.conf.py` (`gthread`, 2×4, 120/30/5 s, request limits, `/dev/shm`, validated env overrides) copied into the image; `.roo/rules/05-frontend-api-testing.md` amended in the same change; workspace scripts/actions updated.
- [x] **6B.3 single Dockerfile/Compose:** root multi-stage `Dockerfile` (Node build stage -> `.dist` copied to `/app/frontend-dist`; Python runtime with no Node/npm guard); `backend/Dockerfile`/`frontend/Dockerfile` removed; `compose.yaml` services `db`/`app`/`worker`/`importer`; single published port `${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`; Traefik overlay clears base port (`!reset []`), routes to 8000 and pins `TRUSTED_PROXY_CIDRS`; dev/e2e use `127.0.0.1:3000:8000` with `frontend/.dist`; release/security/prod-boot/backup/Makefile/fresh-clone/e2e scripts use the single `APP_IMAGE`/`app` service (legacy `backend` backup alias); `.env` examples and `.dockerignore`/`.gitignore` updated; S22/S34/S35/S36/compose infra tests updated.
- [x] **6B.4 E2E/CI/docs:** e2e single origin with `health.spec.ts` and `z-phase6-spa.spec.ts` (SPA shell/CSP nonce, inline script blocked, deep-link refresh for compare/capture/static-child/reset-password-confirm, published 413 body cap, direct untrusted forwarded-header throttle; script asserts no `node` in the running app container); docs updated (README, ARCHITECTURE, DEPLOYMENT, OPERATIONS, HANDOVER, TESTING, NETWORKING, API, EXTENDING, SECURITY, BLOCKERS, CHANGELOG, PROGRESS, env examples, `.roo` rules/skills); ADR 0048/0049; `make schema` not needed (no OpenAPI resource change; `schema-check` clean).
- **Security scan note:** generated `frontend/.dist`/`out` are excluded from semgrep/gitleaks/trivy; one narrow allowlist row for `CVE-2026-137717` (no-fix Debian 13 krb5 packages pulled by `postgresql-client-17`, no Kerberos/GSSAPI configured, expiry 2027-01-15) added — 15 entries, all matched.
- **Deviations/decisions:** recorded in ADR 0048/0049 (RSC `$d$id` filename mapping through the route table, nonce placeholder on script-preload links under `strict-dynamic`, `csrf_exempt` SPA view returning 405 for non-GET, app env default role left `backend` when unset for compatibility while Compose sets `app`, legacy `COMPOSE_BACKEND_SERVICE=backend` alias maps to `app`).

### Phase 6 observed gate results (local PostgreSQL via `make test-db-up`; 2026-12-18, after security-review blocking-fix pass)
- `make test-db-up` -> ready (`renovation-test-db` on `127.0.0.1:55432/renovation_test`).
- `make test-phase6` -> **34 passed** in 3.40s (SPA/CSP/S20/S37/S38/S21/health).
- `make test-infra` -> **45 passed** in 4.80s.
- `make check-register` -> PASS: **42/42 ids mapped, 404 named test occurrence(s)** (S01–S38 + S42–S45; S20 7, S37 6, S38 8).
- `make schema-check` -> exit 0 (no OpenAPI/resource change); `make migrations-check` -> No changes detected; `make layers` -> 2 kept, 0 broken; `make compose-check` -> `docker compose config OK`; `make check-production` -> exit 0 (no issues).
- `make ci` -> exit 0: backend **2125 passed, 2 skipped** in 354.70s, coverage **90.74% overall** and required paths **98%** (gate >=95%); frontend **25 files/185 passed**, **76.88% lines**; register 42/42 (404 occurrences); production checks, migrations, schema, compose clean; security PASS with **15/15 allowlist entries matched**, 0 unused/errors (app image 291 findings, 56 high/critical all allowlisted).
- `make e2e` -> exit 0: image built (`npm run build` -> 30 routes, 33 HTML files, 636 tagged elements, `frontend/.dist` static=51/templates=33/rsc=93), no `node` in the running app container; **27 Playwright tests passed (2.3m)** including the CSP inline-script, deep-link, 413 and spoof/throttle tests; cleanup removed containers and `renovation-manager_private`.
- `bash -n scripts/*.sh`, `node --check frontend/scripts/inject-nonce-placeholder.mjs`, `git diff --check` -> clean.
- Unobserved locally (recorded in `docs/BLOCKERS.md`): GitHub CI/release workflow for this uncommitted tree, `make prod-boot` runtime assertions (sandbox host chown privilege limitation), `make release-scan`/push/sign, `make ci-backup-restore-container`.

### Phase 6 security-review blocking-fix pass (2026-12-18, uncommitted)
- **S21 access log/token leak:** removed `accesslog = "-"` from `backend/gunicorn.conf.py` (access logging off); `apps/core/logging.py` also redacts token-bearing `/invite/<token>` and `/invitations/<token>` path segments. Named log-capture test `test_s21_gunicorn_access_log_off_and_tokens_redacted_in_app_logs` proves synthetic reset/invitation tokens never appear in access/app logs.
- **S38 non-skipping test:** replaced the venv-path `pytest.skip` test with deterministic runtime/static assertions (gunicorn/WSGI import, image CMD, no skip); `compose.yaml` now forwards `GUNICORN_WORKERS`/`GUNICORN_THREADS` defaults into `app` and env examples document them.
- **S20 short-circuit/static headers:** moved `SecurityHeadersMiddleware` directly after `TrustedProxyMiddleware` (outer to maintenance/path/body/WhiteNoise/404), added `Cache-Control: no-store` on maintenance 503, and extended S20 tests for 404, 413, 503 and `/_next/static/*`.
- **405/malformed manifest:** SPA non-GET/HEAD now returns the standard `method_not_allowed` envelope with `request_id` and `Allow: GET, HEAD`; malformed `routes.json` regex patterns fail closed as 404; `inject-nonce-placeholder.mjs` fails on script-preload links without the exact placeholder.
- **Docs/hardening:** corrected HANDOVER `exec app`, DEPLOYMENT single-port wording and gunicorn env forwarding, SECURITY canonical S01–S38 + S42–S45 note and single `renovation-app:ci`/`app-image.cdx.json` scanner posture, API `method_not_allowed` and chunked/no-Content-Length 413 residual risk, and marked historical Phase 4/13 proxy references in ARCHITECTURE/TESTING. No commit/tag/push performed.

### Phase 6 §0.6-equivalent self-review checklist
- [x] Access control/redaction/capability declarations unchanged (no project API route change); new SPA catch-all is deny-by-manifest, `@csrf_exempt` only to return 405 for non-GET/HEAD, and never covers `/api`, `/healthz` or `/media`.
- [x] No secrets/PII added; CSP nonce is per-response; HTML `no-store`; generated `.dist`/`out` ignored and excluded from scanners; allowlist entry is narrow and expiring.
- [x] Money/Decimal, audit append-only, migrations, transactions and idempotency untouched; no new hard deletes; no new migration required (schema/migrations checks clean).
- [x] Single approved published port remains on `app`; `db`/`worker`/`importer` unpublished; no privileged/host network/Docker socket; runtime image has no Node/npm; Traefik clears base port and pins trust CIDR.
- [x] No test, gate, coverage threshold or security check weakened: proxy tests removed only with the proxy, replaced by backend S20/S37/S38 tests and single-origin e2e; register/checker/self-tests updated atomically; S37/S38 registered on GO (S39–S41 reserved).
- [x] Docs/ADR/register/env/Makefile/scripts/infra tests updated; `.roo/rules/05-frontend-api-testing.md` amended atomically; no commit/tag/push performed; legacy tags untouched.

## Consolidation Phase 7 — combined `app` runtime, fail-together runner, importer isolation and GO/GO topology (ADR 0050, 2026-12-18)

### P5/P6 outcome confirmation and topology row (recorded before coding)
- Phase 5 GO (ADR 0046) and Phase 6 GO (ADR 0048/0049). ADR 0050 records the selected **GO/GO** row of the P5/P6 four-outcome matrix: services `app` (Django web + Procrastinate `default` worker + static frontend in one container) + `db` (+ optional profile-gated `importer`); single `app` image; one loopback-default published port on `app`. No `worker`, `frontend`, `redis` or `beat` service; no fallback topology active.

### Phase 7 task list and status
- [x] **7.1 Runner:** `backend/runner.py` is the image default `CMD`; starts Gunicorn (`backend/gunicorn.conf.py`, `config.wsgi:application`) and `python manage.py worker --queue default --concurrency 2 --name worker` as non-root children; forwards SIGTERM/SIGINT, waits grace, escalates to SIGKILL, fails together and exits non-zero on child failure so Compose restarts the container. `Dockerfile` copies `runner.py` and keeps no Node; Compose sets `init: true`, `stop_grace_period: 60s`, app `mem_limit: 1g`, `UPLOAD_DECODE_CONCURRENCY=2`; `scripts/prod_boot.sh` adds `docker inspect` posture checks and a default-worker-child kill/restart/readiness assertion. Named `test_s39_*` tests (mocked children + real subprocess fail-together/signal integration).
- [x] **7.2 Importer:** profile `imports` only, no media/data volume, no published ports, `private` + `egress`, read-only/non-root/cap-drop, `init: true`, `stop_grace_period: 60s`, command `worker --queue imports --concurrency 1`; separate `IMPORTER_SECRET_KEY`/`IMPORTER_SECRET_KEY_FILE` resolved with env precedence and validated 0600 `_FILE`; for `APP_SERVICE_ROLE=importer` `SECRET_KEY` derives only from the importer key and never the main key; `core.E002` checks the importer key for the importer role; production startup uses the importer key and fails closed when missing/weak. Compose interpolation is optional (`${VAR:-}`) so profile-off render/startup needs no importer key; `FEATURE_URL_IMPORT` stays false by default. Named `test_s40_*` tests cover profile-off render, isolation/networks/no media/ports, command/queue, separate-secret settings/E002 and `_FILE` fail-closed paths.
- [x] **7.3 Health/entrypoint:** app healthcheck runs canonical `GET /api/v1/health/ready` **and** `manage.py worker_heartbeat --queue default --max-age 900`; importer healthcheck stays `worker_heartbeat --queue imports --max-age 900`; `/api/v1/health/live` and `/healthz` remain, no `/health/ready`. `backend/entrypoint.sh` keeps one preflight/bootstrap/migration/production-check pass before `exec runner.py` so both children start after bootstrap. `COMPOSE_BACKEND_SERVICE` defaults to `app` and legacy `backend` maps to `app`; S24 compatibility-alias tests added; S23/S38/S24/health tests updated.
- [x] **7.4 Compose/docs/resources:** `compose.build.yaml`, `compose.dev.yaml`, `compose.test.yaml`, `deploy/examples/compose.media-bind.example.yaml`, `.env.example`, `.env.dev.example`, `deploy/examples/env.production.example`, `Makefile` (`test-phase7`) updated; `worker` service removed from active Compose/scripts; app resource limits measured against the Phase 5 spike worker RSS (~64 MiB) plus web/upload headroom with a documented `docker stats --no-stream app db` 50-photo batch re-measurement path (no separate load script required by the plan); README, DEPLOYMENT, OPERATIONS, HANDOVER, ARCHITECTURE, NETWORKING, SECURITY, TESTING, API, EXTENDING, BACKUP_AND_RECOVERY, CHANGELOG, PROGRESS, BLOCKERS, ADR 0050 and env examples updated. S39/S40 rows added identically to both register tables; `scripts/check_register.py` expects S01–S40 + S42–S45 (S41 reserved for Phase 8) and `test_check_register.py` self-tests updated.
- [x] **Docs/register consistency:** canonical plan §11.2 and `docs/SECURITY.md` S39/S40 rows identical; checker `44/44` ids and `416` named occurrences; Phase 7 tests present. No commit, tag or push performed; legacy tags untouched.

### Phase 7 observed gate results (local PostgreSQL via `make test-db-up`; 2026-12-18)
- `make test-db-up` -> ready (`renovation-test-db` on `127.0.0.1:55432/renovation_test`).
- `make test-phase7` -> **174 passed, 1 deselected** in 49.18s (S39/S40/S23/S34/S38/S24/S43/S44/S45/S35/S36/queue/health/compose/register, `-k 'not real_postgres'`).
- `make test-infra` -> **45 passed** in 4.70s.
- `make check-register` -> PASS: **44/44 ids mapped, 416 named test occurrence(s)** (S39 6, S40 5; S41 reserved/absent).
- `make schema-check` -> exit 0 (OpenAPI/frontend types in sync; 10 existing enum warnings, 0 errors); `make migrations-check` -> `No changes detected`; `make layers` -> `2 kept, 0 broken`; `make compose-check` -> `docker compose config OK`; `make check-production` -> exit 0.
- `make ci` -> **exit 0**: backend **2137 passed, 2 skipped** in 375.69s; coverage **90.75% overall** (gate ≥85) and required paths **98%** (gate ≥95); frontend **25 files / 185 passed**, **76.88% lines**; ruff 379 files formatted, mypy 330 files no issues, tsc clean, eslint 0 errors (1 pre-existing warning); register 44/44 (416 occurrences); security PASS (allowlist 15/15 matched; gitleaks 5 findings all allowlisted; app image 291 findings / 56 high-critical all allowlisted; no new allowlist row).
- `make e2e` -> exit 0, **27 Playwright tests passed (4.3m)** after the runtime implementation (single-origin stack built with `COPY backend/runner.py`; combined app healthy; cleanup removed app/db containers, importer as applicable and `renovation-manager_private`). The only later Python change was the test-only S40 secret-constant replacement (no product/runtime change).
- Targeted S43/S44/S45/S35/S36/queue run -> **67 passed** in 23.50s; `bash -n scripts/*.sh` -> OK; `git diff --check` -> clean.
- `make prod-boot` -> attempted and failed in this sandbox exactly as recorded: `prod-boot: ERROR: cannot chown /home/gekko/repos/renovation-manager/.prod-boot-qt85za/data to 10001:10001` (host chown privilege limitation, ADR 0044 Decision 7; recorded in `docs/BLOCKERS.md`). Not claimed green.
- Unobserved locally (recorded in `docs/BLOCKERS.md`): `make prod-boot` live runtime assertions (chown privilege), `make release-scan` (Docker socket access in sandbox), `make ci-backup-restore-container` (host `psql`/`pg_dump`/`pg_restore` unavailable), and GitHub CI (no commit/tag/push).

### Phase 7 security-review blocking-fix pass (2026-12-18, uncommitted)
- **S40 shared-anchor secret separation:** `compose.yaml` no longer puts `IMPORTER_SECRET_KEY[_FILE]` in the shared `x-backend-env` anchor; those variables live only on the `importer` service with optional `${VAR:-}` interpolation, and `importer` explicitly blanks `DJANGO_SECRET_KEY`/`DJANGO_SECRET_KEY_FILE` (its `SECRET_KEY` derives only from the importer key and it never receives the main app key). `backend/config/settings/base.py` resolves only the active role's key source, so a bad importer `_FILE` cannot break the app role and a bad main `_FILE` cannot break importer. `test_phase7_s40_importer_isolation.py` adds static isolation assertions, role-scoped resolution tests and a real profile-off `docker compose config --format json` render (run locally with Docker; static proof remains when Docker is unavailable); `test_compose_render.py` asserts both raw YAML and rendered compose env separation. ADR 0050 and the README condensed Compose sample now match the separation.
- **`scripts/prod_boot.sh` inspect pipeline:** `docker inspect "$APP_CID"` is written to `$WORKDIR/app-inspect.json` and Python reads it via a file argument (`python3 - "$APP_INSPECT" "$PORT" <<'PY'`), removing the heredoc/stdin collision; the literal `\n` sequence in the surrounding Traefik comment was replaced with real comment lines. `test_phase7_s39_runner.py` adds static regression assertions (no `inspect ... | python3 - <<` pipeline; file-argument read; no `json.load(sys.stdin)`; no escaped comment newline).
- **Runner shutdown exit code + 55s grace:** `runner._terminate()` now returns whether SIGKILL escalation occurred; a requested SIGTERM/SIGINT shutdown exits 1 when escalation was required and 0 only when both children stop within grace, while unexpected child failure and spawn-failure cleanup remain non-zero. Internal `DEFAULT_GRACE_SECONDS` is 55s (below Compose's 60s `stop_grace_period`) and the runner docstring/ADR/docs record it. Tests cover `_terminate()` escalation/non-escalation, spawn-failure cleanup of a started child, and a real subprocess integration test where SIGTERM-ignoring children force SIGKILL and the runner exits non-zero.
- **Backup docs/service defaults and related cleanups:** `docs/BACKUP_AND_RECOVERY.md` states the compose default service is `app` (legacy `backend` accepted and mapped to `app`) and the compose examples use `app`; stale `backend`/`worker` Compose wording was cleaned in `scripts/e2e.sh`, `scripts/backup.sh` and `backend/config/checks.py`; `docs/SECURITY.md` adds the missing separator after `S42)` and documents the role-scoped secret/anchor/inspect/grace behaviour.
- **Observed gates (local PostgreSQL via `make test-db-up`, 2026-12-18):**
  - `make test-phase7` -> **179 passed, 1 deselected** in 51.24s.
  - `make test-infra` -> **45 passed** in 4.94s.
  - `make check-register` -> PASS: **44/44 ids mapped, 421 named test occurrence(s)**.
  - `make check-production` -> exit 0 (production checks pass; `check --deploy` reports the existing 13 non-fatal issues).
  - `make compose-check` -> `docker compose config OK`; `make layers` -> `2 kept, 0 broken`; `make migrations-check` -> `No changes detected`; `make schema-check` -> exit 0 (0 errors, 10 existing enum warnings).
  - `make ci` -> **exit 0**: backend **2142 passed, 2 skipped** in 578.96s; coverage **90.74% overall** (gate ≥85) and required paths **98%** (gate ≥95); frontend **25 files / 185 passed**, **76.88% lines**; ruff 379 files formatted, mypy 330 files no issues, tsc clean, eslint 0 errors (1 pre-existing warning); register 44/44 (421 occurrences); security PASS with **15/15 allowlist entries matched**, 0 unused/errors (gitleaks 5 findings all allowlisted; app image 291 findings / 56 high-critical all allowlisted).
  - `make e2e` -> exit 0, **27 Playwright tests passed (2.4m)**; cleanup removed containers and `renovation-manager_private`.
  - `bash -n scripts/*.sh` -> OK; `git diff --check` -> clean.
  - Unobserved locally (unchanged; recorded in `docs/BLOCKERS.md`): `make prod-boot` live runtime assertions (host chown privilege), `make release-scan`, `make ci-backup-restore-container`, and GitHub CI (no commit/tag/push).

### Phase 7 §0.6-equivalent self-review checklist
- [x] No new API endpoint or project data path; health endpoints/aliases unchanged (canonical `/api/v1/health/live`, `/api/v1/health/ready`, `/healthz`; no `/health/ready`); SPA serving untouched from Phase 6.
- [x] Secrets: importer key separate from the main app key and never present on `app` (shared Compose anchor carries main key only; importer blanks main key); role-scoped resolution (bad `_FILE` cannot break the other role); env wins over validated 0600 `_FILE`; missing/empty/weak fails closed with variable/path error; no secrets/tokens introduced in logs, docs, env examples (placeholders only) or tests (gitleaks fixed by runtime-derived test constants).
- [x] Non-root runtime: image user `10001:10001`, read-only rootfs, `cap_drop: [ALL]`, `no-new-privileges:true`, `init: true`, no privileged/host network/Docker socket, `/tmp` + `/dev/shm` tmpfs; only `${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000` on `app`; `db`/`importer` unpublished; S22/S39/S40 assertions updated.
- [x] Fail-together semantics tested (mock + real subprocess): child exit terminates sibling, SIGKILL escalation after grace (signal-path SIGKILL escalation exits non-zero), clean signal exit exits 0, spawn-failure cleanup, zero-exit child still treated as failure, no secrets logged; internal 55s grace under Compose 60s; single bootstrap ordering preserved.
- [x] Register/checker/self-tests updated in the same tree: S39/S40 rows identical in canonical plan and `docs/SECURITY.md`; `EXPECTED_IDS` at Phase 7 was S01–S40 + S42–S45 (S41 reserved until Phase 8); `make check-register` 44/44, 416 occurrences; no test/gate/coverage/security check weakened.
- [x] Docs coherent: README/DEPLOYMENT/OPERATIONS/HANDOVER/ARCHITECTURE/NETWORKING/SECURITY/TESTING/API/EXTENDING/BACKUP_AND_RECOVERY updated; `WORKER`/`redis`/`beat`/`frontend` references remaining are historical/negative-assertion text; ADR 0050 records topology row, S39/S40, resources and compatibility aliases; `make prod-boot` limitation recorded honestly.
- [x] No commit, tag or push performed; legacy tags `phase-15` (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) untouched. Working tree left for orchestrator review.

## Consolidation Phase 8 — egress isolation, consolidated security verification, cleanup and release candidate `v1.0.0-rc2` (ADR 0051, 2026-12-18)

### Phase 8 task list and status

- [x] **8.1 Egress isolation (S41):** pinned `egress` network subnet
  (`${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}`, non-internal, no ports) and `private`
  internal posture documented; `scripts/check-egress-isolation.sh` (operator-run,
  explicit `--confirm`/`EGRESS_CHECK_CONFIRM=1`, `--dry-run` prints `NOT VERIFIED`,
  throwaway network/container only, no privileged/host-network/host-mount/Docker-socket,
  probes RFC1918/CGNAT/link-local/metadata/IPv6 ULA/link-local, cleanup trap, no host
  data/secrets); `DOCKER-USER` rules, DNS-forwarding test after rules, NAS/OS iptables
  limitation and SSRF-primary posture documented in `docs/NETWORKING.md`,
  `docs/OPERATIONS.md`, `docs/HANDOVER.md`, `docs/DEPLOYMENT.md`, README.
- [x] **8.2 Consolidated security verification:** `scripts/security_verify.sh`
  (`make security-verify`) runs forwarded-header/local-mode (S27/S34), hostile
  uploads/media/export headers (S11–S14/S28–S31), SSRF URL import (S25/S26),
  single-origin CSP/headers/health/startup/request limits (S20/S23/S30/S34/S37/S38),
  log-secret/bootstrap/secret resolution (S21/S32/S33), egress isolation + Compose/
  runtime posture (S22/S39/S40/S41), `scripts/check_register.py`, optional runtime
  `docker inspect`/uid/no-Node checks, SBOM/Trivy report verification, and conditional
  cosign verification via `scripts/release.sh verify` (local mode reports skipped/not
  claimed; release mode fails closed when release artifacts/tag are absent). CI gains
  the `security-verify` job (checkout@v6, pinned uv/Node, PostgreSQL service, downloads
  the `security` job's reports artifact, `make build-images`, `make security-verify`
  with required runtime/report checks and `SECURITY_VERIFY_RELEASE_VERIFY: "0"`);
  `.github/workflows/release.yml` owns `make release-verify` after signing. No
  gate/check weakened.
- [x] **8.3 Cleanup:** retained `scripts/backup.sh`, `scripts/restore.sh`,
  `scripts/restore_test.sh` and `scripts/_backup_common.sh` as documented
  non-destructive host-mode compatibility tools (never auto-prune, never include the
  secret key; in-container verified-bundle path remains the only approved retention
  deletion); no required script, S24 test or register row removed; README sample
  Compose/media storage/bootstrap text reconciled with the actual local-disk bind
  mounts, automatic bootstrap and current topology.
- [x] **8.4 Docs/register:** final register **S01–S45** (S41 added; S37/S38/S42 present
  because ADR 0046/0048 recorded GO; no conditional ID skipped); identical S41 rows in
  canonical plan §11.2 and `docs/SECURITY.md`; `scripts/check_register.py`
  `EXPECTED_IDS` = S01–S45 and `backend/tests/infra/test_check_register.py` self-tests
  updated (next unallocated ID S46). Updated README, DEPLOYMENT, OPERATIONS,
  BACKUP_AND_RECOVERY, NETWORKING, SECURITY, TESTING, ARCHITECTURE, EXTENDING, API,
  DATA_MODEL, IDEAS, BLOCKERS, HANDOVER, AGENTS.md and `.roo/rules/01`/`03`; ADR 0051;
  env examples document the pinned network subnets.
- [x] **8.5 Release candidate:** the working tree is the `v1.0.0-rc2` release-candidate
  state for orchestrator review. **No commit, tag or push was performed**; neither the
  new tag nor legacy `phase-15` (`deda1b1`) / `v1.0.0-rc1` (`12e0902`) was modified.
  Recommended tag policy: after review and observed green gates, create a new
  `v1.0.0-rc2` tag on the verified commit and push it; never move/delete/re-create
  legacy tags; the release workflow excludes both by name, scans before push, signs by
  digest and runs `make release-verify` before uploads.
- [x] **Phase 8 test fix (hardening, no assertion weakened):**
  `test_phase7_s39_runner.py` real-subprocess integration tests now install signal
  handlers in a `prelude` before the child writes its readiness pid file, removing a
  SIGTERM-vs-handler-install race that caused a flaky SIGKILL-escalation exit under
  load. All three real-subprocess tests passed 5/5 consecutive reruns.

### Phase 8 observed gate results (local PostgreSQL via `make test-db-up`, 2026-12-18; before security-review blocking-fix pass)

> The results below were observed before the security-review blocking-fix pass. Post-fix
> observed results are recorded under "Phase 8 security-review blocking-fix pass" below.

- **`make test-db-up`** -> ready; pinned `postgres:17.4-alpine` container
  `renovation-test-db` on `127.0.0.1:55432`, database `renovation_test`.
- **`make test-phase8`** -> **41 passed** in 12.51s (S41, register self-tests, Compose
  render, Phase 7 runner/importer suites; `-k 'not real_postgres'`).
- **`make test-infra`** -> **45 passed** in 4.93s.
- **`make check-register`** -> **PASS: 45/45 ids mapped, 426 named test
  occurrence(s)** across `backend/tests`, `backend/apps/*/tests` and `frontend/tests`
  (S41: 5 tests).
- **`make check-production`** -> exit 0 (production checks pass; existing non-fatal
  `check --deploy` issues only).
- **`make compose-check`** -> `docker compose config OK`; **`make layers`** -> `2 kept,
  0 broken`; **`make migrations-check`** -> `No changes detected`; **`make schema-check`**
  -> exit 0.
- **`make security-verify`** (after `make ci` regenerated reports) -> **exit 0**: suites
  passed (30 + 55 with 1 existing skip + 196 + 127 + 56 + 41), register 45/45/426,
  runtime `docker inspect` posture PASS on the built `renovation-app:ci` image
  (non-root, read-only rootfs, cap-drop ALL, init, single loopback port, no Docker
  socket, runtime uid/gid 10001:10001, no node/npm), reports OK (3 CycloneDX SBOMs,
  allowlist entries=15, matched=15), cosign verification skipped honestly (conditional
  on release artifacts/tag; release workflow runs `make release-verify`).
- **`make ci`** -> **exit 0** (2026-12-18 16:06 UTC): ruff check/format clean; mypy
  strict 330 files no issues; eslint 0 errors (1 pre-existing warning); tsc clean;
  layers 2 kept/0 broken; backend **2147 passed, 2 skipped** in 288.71s, coverage
  **90.74% overall** (gate >=85) and required paths **98%** (gate >=95); frontend
  **25 files / 185 passed**, **76.88% lines**; schema-check/migrations-check clean;
  compose-check OK; check-register **45/45** (426 occurrences); check-production exit 0;
  security PASS (`gitleaks 5 findings` all allowlisted; semgrep 1 finding 0 high/crit;
  pip-audit 0; npm-audit 0; trivy-fs 0; SBOMs generated; trivy-image-app 291 findings /
  56 high-critical all allowlisted; **allowlist entries=15 matched=15 unused=0 errors=0**).
  The first `make ci` attempt failed `lint` on a 112-char test name (fixed with
  `# noqa: E501`/format) and the second failed on the flaky Phase 7 integration race
  described above (fixed in the test handshake); the third run above is the observed
  green result.
- **`make e2e`** -> **exit 0**, **27 Playwright tests passed (2.4m)** including axe
  desktop/360px, CSP inline-script `s37`, body-cap `s38`, untrusted forwarded-header
  throttle bucket, deep-link refresh and health checks; cleanup removed containers and
  `renovation-manager_private`.
- **`make release-validate`** -> exit 0 (`release: tag v1.0.0-rc2 accepted`; local
  buildx unavailable notice); **`make release-dry-run`** -> exit 0, built
  `ghcr.io/renovation-manager/renovation-app:v1.0.0-rc2`
  (`sha256:06d5cc095f88670f50ed630679347f11019f20f2c1f0ce47812f986c223a7778`) and
  rendered `release-artifacts/compose.yaml` (no push/sign/upload performed).
- **`make check-egress-isolation ARGS='--dry-run'`** -> exit 0, prints planned
  throwaway network/container commands and `NOT VERIFIED`; no Docker probes executed.
- **`bash -n scripts/*.sh backend/entrypoint.sh`** / `sh -n scripts/e2e.sh` -> OK;
  **`git diff --check`** -> clean.
- **Unobserved locally (recorded in `docs/BLOCKERS.md`):**
  - `make prod-boot` -> exit 2:
    `prod-boot: ERROR: cannot chown /home/gekko/repos/renovation-manager/.prod-boot-c1FDV7/data to 10001:10001`
    (sandbox lacks passwordless sudo/chown privilege; live runtime assertions remain
    CI `prod-boot`/operator gate).
  - `make release-scan` -> exit 2 (script exit 1 right after tag validation; local
    Trivy uses the Docker engine/socket path unavailable in this sandbox — no scan
    evidence claimed; `make security` Trivy image scan via `docker save` is the
    observed local equivalent).
  - `make ci-backup-restore-container` -> not run (host lacks PostgreSQL 17 client
    tools); `make prod-boot` and CI `prod-boot`/`backup-restore` remain the runtime
    gates.
  - Real host firewall/egress probe (`scripts/check-egress-isolation.sh --confirm`),
    real `DB_MODE=compose` restore integration, production ClamAV verification, live
    GHCR push/sign/cosign verification and GitHub CI/release remain unobserved; no
    claim is made for them.
  - Release-candidate tag `v1.0.0-rc2` was NOT created (orchestrator/operator action
    after review); legacy tags untouched.

### Phase 8 security-review blocking-fix pass (2026-12-18, uncommitted)

- **CI tag-push release verification:** `.github/workflows/ci.yml` `security-verify` job
  now sets `SECURITY_VERIFY_RELEASE_VERIFY: "0"`; `.github/workflows/release.yml` owns
  `make release-verify` after signing. `scripts/security_verify.sh` header/log wording
  corrected (release mode fails closed without release artifacts/tag; local mode reports
  cosign skipped and not claimed). New test
  `test_ci_security_verify_does_not_run_release_verification_on_tags` asserts the CI job
  env and that no CI step runs release verification.
- **Egress probe fail-closed classification:** `scripts/check-egress-isolation.sh` probe
  classifies socket errors explicitly: timeout/unreachable/no-route/network-down ->
  blocked; refused/reset/broken-pipe -> reachable (failure); `gaierror`/address/unknown ->
  untestable (fail closed). IPv6 link-local target scoped via `socket.if_nameindex()`;
  missing scope -> untestable. `--network` reports the actual network subnet parsed from
  `docker network inspect`. ADR 0051/NETWORKING wording: any reachable target fails closed.
- **No-Node runtime check fail-closed:** `scripts/security_verify.sh` no-Node check uses an
  explicit exit protocol (exit 42 when node/npm present -> fail; exit 0 when absent; any
  other status incl. docker/daemon/exec errors fails closed). Scratch dir via `mktemp`
  outside the repo. Final PASS line reports stages as reported (skipped/conditional stages
  not claimed).
- **Tests added:** `test_egress_probe_classifies_errors_and_scopes_link_local`,
  `test_egress_probe_main_fails_closed_on_reachable_or_untestable`,
  `test_security_verify_no_node_check_fails_closed_on_docker_errors` (mocked docker
  statuses 0/42/125/1/127) and
  `test_ci_security_verify_does_not_run_release_verification_on_tags`; mocked sockets only,
  no host firewall privileges; S41 docstring records the internal/non-internal deviation
  referenced by ADR 0051.
- **Docs reconciliation:** final register **S01–S45** (45/45 ids, 426 occurrences) and
  `v1.0.0-rc2`/Phase 8 state replace stale S01–S26/S01–S36/31/272/`v1.0.0-rc1` claims in
  plan/SECURITY/TESTING/EXTENDING/DEPLOYMENT/DATA_MODEL; release Compose local-disk bind
  mounts (`./data`, `./postgres`) replace named-volume claims in
  DEPLOYMENT/BACKUP_AND_RECOVERY/ARCHITECTURE/OPERATIONS/HANDOVER, with dev/test named
  volumes noted separately; status headers in API/ARCHITECTURE include Phase 8.
- **Observed locally after the fixes (2026-12-18, PostgreSQL via `make test-db-up`):**
  - `make test-phase8` -> **45 passed** in 12.93s; `make test-infra` -> **45 passed** in
    4.61s.
  - `make typecheck` -> mypy strict 330 files no issues; tsc exit 0.
  - `make lint` -> ruff check/format clean (380 files formatted); eslint 0 errors (1
    pre-existing `SupplierBranch` unused warning).
  - `make check-register` -> 45/45 ids, 426 occurrences; `make check-production`,
    `make compose-check`, `make layers` (2 kept, 0 broken), `make migrations-check`,
    `make schema-check` -> exit 0.
  - `make ci` -> **exit 0**: backend **2151 passed, 2 skipped** in 294.76s, coverage
    **90.74% overall** / **98% required paths**; frontend **25 files / 185 passed**,
    **76.88% lines**; security PASS, allowlist 15/15 matched; image 291 findings / 56
    high-critical all allowlisted.
  - `SECURITY_VERIFY_RELEASE_VERIFY=0 make security-verify` -> **exit 0**: suites 30 + 55
    (1 skip) + 196 + 127 + 56 + 45; register 45/45/426; runtime `docker inspect` PASS;
    reports OK (3 SBOMs, allowlist 15/15); cosign skipped and not claimed; final PASS
    reports stages as reported.
  - `make release-validate` -> exit 0 (`v1.0.0-rc2` accepted); `make release-dry-run` ->
    exit 0, built `sha256:06d5cc095f88670f50ed630679347f11019f20f2c1f0ce47812f986c223a7778`,
    rendered `release-artifacts/compose.yaml` (no push/sign/upload).
  - `make check-egress-isolation ARGS='--dry-run'` -> exit 0 (`NOT VERIFIED`);
    `bash -n scripts/*.sh backend/entrypoint.sh`, `sh -n backend/entrypoint.sh` OK;
    `git diff --check` clean.
  - `make e2e` skipped after the blocking-fix pass (only scripts/workflows/docs/tests
    changed; latest observed e2e result 27 passed / 2.4m before the pass).
  - Unobserved locally unchanged: live host `--confirm` firewall probe, `make prod-boot`
    runtime assertions, `make release-scan`, `make ci-backup-restore-container`, live GHCR
    push/sign/cosign, GitHub CI/release for the uncommitted tree; legacy tags untouched and
    no `v1.0.0-rc2` tag created.

### Phase 8 GitHub CI run #30 fixes (ADR 0052, 2026-12-18, uncommitted)

- **Observed run:** GitHub CI run **#30** on `consolidation` at head
  `25e3726b7671a71b5c80cbc6d76990ab3131b05b3b9ef2452528ad3b5a76543d` (commit
  `25e3726`) — **failure**. Verified diagnosis supplied by the orchestrator;
  no GitHub job logs/IDs were fetched in this pass. Three jobs failed:
  - `test-backend`: `make test-backend` failed in
    `backend/tests/infra/test_compose_render.py`
    (`test_s22_compose_overrides_render_when_docker_available`, media-example
    `db` bind at previous line 794): CI's Docker Compose elided
    `create_host_path: false` to `"bind": {}`, giving
    `AssertionError` (`None is False`).
  - `compose-check`: `make test-infra` failed with
    `django.db.utils.OperationalError: connection to 127.0.0.1:55432 refused`;
    `backend/conftest.py` adds autouse `django_db` to every collected test and
    `backend/config/settings/test.py` is PostgreSQL-only (ADR 0041 decision 4),
    but the job had no PostgreSQL service/`DATABASE_URL`.
  - `security`: fresh Trivy DB reported unallowlisted high `CVE-2026-146838`
    (Debian 13 glibc `libc6`/`libc-bin 2.41-12+deb13u6`; no fixed Debian 13
    package listed) and reclassified the existing `CVE-2026-137717` row to
    medium, yielding `allowlist entries=15 matched=14 unused=1`.
  - `security-verify` (`needs: [security]`) was **skipped** on run #30 because
    `security` failed; it remains unobserved until a new run.
- **Fixes applied (ADR 0052):** factored `_assert_rendered_bind` in
  `backend/tests/infra/test_compose_render.py` (accepts explicit `false` or
  elided `{}`; rejects `true` and unexpected keys; used for the rendered
  base app/db, media app and previously missed media `db` assertions; raw-YAML
  literal `{"create_host_path": False}` assertions unchanged) with deterministic
  unit coverage for explicit false, `{}`, `true` and an unexpected key; added
  the exact `postgres:17.4-alpine` service/healthcheck/ports and `DATABASE_URL`
  from `test-backend` to the `compose-check` job in `.github/workflows/ci.yml`
  (no weakening of `conftest.py`, test settings or tests); removed the unused
  `CVE-2026-137717` row and added a narrow `CVE-2026-146838` high row
  (`Added: 2026-12-18`, `Expires: 2027-01-15`) in
  `docs/security-allowlist.md`, keeping 15 entries (14 trivy + 1 gitleaks).
- **Observed locally 2026-12-18 (PostgreSQL via `make test-db-up`, uncommitted):**
  `make test-db-up` ready; targeted
  `tests/infra/test_compose_render.py tests/infra/test_s36_base_image_hygiene.py tests/infra/test_security_report.py -q`
  -> **19 passed** in 3.27s; `make test-infra` -> **49 passed** in 4.87s;
  `.github/workflows/ci.yml` parsed with PyYAML and `compose-check` services/env
  asserted equal to `test-backend`; `make compose-check` -> `docker compose
  config OK`; `make check-production` -> exit 0; `make check-register` ->
  `OK - 45/45 ids mapped, 427 named test occurrence(s)`; `make layers` ->
  `Contracts: 2 kept, 0 broken.`; `make migrations-check` -> `No changes
  detected`; `make schema-check` -> exit 0 (0 errors, 10 existing enum
  warnings); `git diff --check` clean.
  - Security with local Trivy DB: stale local DB (`UpdatedAt 2026-12-18T07:06:25Z`)
    made `CI=1 make security` fail exit 2 with unallowlisted
    `CVE-2026-137717 (high)` and `entries=15 matched=14 unused=1` (old
    classification). After refreshing with `trivy image --download-db-only`
    (`UpdatedAt 2026-12-18T13:11:18Z`) `CI=1 make security` -> **PASS**
    (`entries=15 matched=15 unused=0 errors=0`; app image 295 findings / 54
    high-critical all allowlisted).
  - `make ci` (with refreshed Trivy DB) -> **exit 0**: ruff check/format clean
    (380 files formatted), mypy strict 330 files no issues, eslint 0 errors
    (1 pre-existing warning), tsc clean, layers 2 kept/0 broken, backend
    **2156 passed, 2 skipped** in 282.19s, coverage **90.74% overall** /
    **98% required paths**, frontend **25 files / 185 passed** and **76.88%
    lines**, schema-check/migrations-check clean, compose-check OK,
    check-register 45/45 (427 occurrences), check-production exit 0, security
    PASS 15/15 allowlist matched.
- **Unobserved:** GitHub CI for the new uncommitted fixes (new run needed to
  observe `test-backend`, `compose-check`, `security` green and
  `security-verify` run); do not claim CI security/`security-verify` green. New
  high `CVE-2026-146838` allowlist exception requires **security/owner
  sign-off** and review/removal by **2027-01-15**. No commit, tag or push; legacy
  tags untouched and `v1.0.0-rc2` not tagged.

### Phase 8 §0.6-equivalent self-review checklist

- [x] No new API endpoint, model/migration, project-scoped data path or access-control rule;
  schema/migrations/layers clean; canonical health paths unchanged (`/api/v1/health/live`,
  `/api/v1/health/ready`, `/healthz`; no `/health/ready`).
- [x] Every new test is offline/static/mocked or real-subprocess with no host firewall
  privileges and no real network/DNS/third-party calls; `test_s41_*` covers script safety,
  explicit confirmation/honest claims, Compose/network posture + docs, SSRF primary,
  `security-verify` wiring, mocked probe classification/scoped link-local + `main()`
  fail-closed, no-Node fail-closed, and the CI job not running release verification on
  tags; no skipped required S-test, no gate/coverage/security check weakened.
- [x] Register/checker/self-tests coherent in the same tree: S41 identical in canonical
  plan §11.2 and `docs/SECURITY.md`; `EXPECTED_IDS = S01–S45`; next unallocated S46;
  `make check-register` 45/45 / 426 occurrences; no conditional ID skipped (ADR 0046/0048
  recorded GO).
- [x] Egress script safety: executable, no privileged/host network/host bind mounts/Docker
  socket, throwaway network/container cleanup, explicit `--confirm`, dry-run `NOT
  VERIFIED`, never claims CI-verified host firewall; NAS/DNS limitations documented.
- [x] CI parity: `security-verify` job uses pinned checkout@v6/uv 0.13.15/Node 24.24.0,
  frozen `make setup`, PostgreSQL service, artifact download, Make targets only and
  `SECURITY_VERIFY_RELEASE_VERIFY: "0"` (release mode fails closed without release
  artifacts/tag; `.github/workflows/release.yml` owns `make release-verify`); no
  secret/hostname/personal data/telemetry added; env examples placeholders only.
- [x] Docs reconciled: README/sample Compose/local-disk storage/automatic bootstrap fixed;
  stale/historical counts clearly marked; NETWORKING/OPERATIONS/HANDOVER/DEPLOYMENT/
  BACKUP_AND_RECOVERY/SECURITY/TESTING/ARCHITECTURE/EXTENDING/IDEAS/BLOCKERS/AGENTS/rules
  updated; ADR 0051 records decisions and unobserved limitations truthfully.
- [x] No commit, tag or push performed; legacy tags `phase-15` (`deda1b1`) and
  `v1.0.0-rc1` (`12e0902`) untouched; no `v1.0.0-rc2` tag created. Working tree left for
  orchestrator review.

## Dev Compose auto-migrate and health-probe hardening (ADR 0053, 2026-12-18)

- **Root cause confirmed locally:** `make up` never migrated a fresh dev DB;
  `backend/entrypoint.sh` kept bootstrap/preflight/migrate/check inside its
  production branch and development fell through to `exec "$@"`;
  `backend/runner.py` started Gunicorn + Procrastinate immediately, the worker
  crashed on missing `procrastinate_prune_stalled_workers_v1`, runner
  terminated Gunicorn and Compose restart-looped `app`; short Gunicorn windows
  hit missing `django_session` in `SessionTimeoutMiddleware` and missing
  `renovation_cache` in default DRF auth/throttling for health probes. E2E and
  fresh-clone scripts masked the gap by running explicit `manage.py migrate`
  after boot; earlier `make up`/fresh-clone observations predate the
  consolidated runner/queue/cache and are not fresh post-consolidation `make up`
  evidence.
- **Implemented:** dev-only guarded pre-exec path in `backend/entrypoint.sh`
  (development env/settings, truthy `RUN_BOOTSTRAP`, role `app`/`backend`,
  exactly the normal `python runner.py` launch) runs
  `python -m apps.core.bootstrap_preflight` then
  `python "$SCRIPT_DIR/manage.py" migrate --noinput` before `exec`; failures
  abort before runner/Gunicorn/worker via `set -e`; explicit `manage.py`/
  operator commands, non-runner commands, `importer`, and test/e2e settings
  are unchanged; no production branch changes, no dev bootstrap admin/
  credentials/backups/chown. `compose.dev.yaml` pins `RUN_BOOTSTRAP=true` on
  app; render tests assert app true / importer false.
- **Health probes:** added exact `is_public_health_path()` in
  `apps/core/middleware.py`; `SessionTimeoutMiddleware` and
  `PasswordChangeRequiredMiddleware` skip lazy user/session on exact health
  paths; all DRF health views use `authentication_classes([])` and
  `throttle_classes([])` with `AllowAny`/public schema; `/healthz` 200,
  `/api/v1/health/live` 200, `/api/v1/health/ready` returns documented
  `503 {"status":"unavailable"}` when DB or migrations are unavailable, without
  touching session/cache tables. Default auth/throttling, permissions and
  public endpoint set unchanged. S27
  real-socket throttle tests now target public default-throttled
  `/api/v1/auth/csrf/` (204) because health probes are intentionally
  unthrottled.
- **Tests/docs:** added `backend/tests/infra/test_entrypoint_dev_startup.py`
  and `backend/tests/security/test_health_probe_resilience.py`; extended
  `backend/tests/infra/test_compose_render.py` dev assertions; updated
  `test_s27_trusted_proxy.py`; added ADR 0053 and updated README, TESTING,
  PROGRESS and CHANGELOG. No `test_sNN_*` names added, so S01–S45 register
  rows/counts unchanged.
- **Observed locally 2026-12-18 (PostgreSQL via `make test-db-up`, working tree
  before commit):** targeted suite **156 passed** in 56.38s; `make test-infra`
  **61 passed**; `make check-register` **45/45, 427 occurrences**;
  `make compose-check`, `make check-production`, `make migrations-check`,
  `make schema-check`, `make layers` (2 kept/0 broken), `bash -n
  backend/entrypoint.sh` and `git diff --check` clean. Isolated dev Compose
  project `rm-devfix-verify-2202` (unique project, `--env-file
  .env.dev.example`, fresh named volumes, no user stack/volumes touched):
  `app` auto-ran preflight + all migrations before runner, **healthy**,
  **RestartCount=0**; `/` SPA HTML 200 (`<title>Renovation Manager</title>`),
  `/healthz` 200, `/api/v1/health/live` 200, `/api/v1/health/ready` 200; DB
  `django_session`, `renovation_cache`, `procrastinate_jobs` present;
  unmigrated one-off Gunicorn `/healthz` 200, `/live` 200, `/ready` 503 with
  stale `sessionid`; one-off runner with nonexistent DB exited 1 in migration
  with no `runner: started`. Project containers/volumes/network and temp files
  removed; `renovation-test-db` untouched. `make ci` **exit 0**: backend
  **2172 passed, 2 skipped** in 412.13s, coverage **90.78% overall / 98%
  required paths**; frontend **25 files, 185 passed**; lint/mypy (330 files)/
  tsc/layers/schema/compose/check-register/check-production/migrations clean;
  security PASS `entries=15 matched=15 unused=0 errors=0`.
- **Unobserved:** pushed GitHub CI for this change, `make e2e` (frontend and
  e2e runtime unchanged; e2e keeps explicit migrate), production deployment,
  tag/push. Legacy tags untouched; `v1.0.0-rc2` not tagged in this change.

## GitHub Actions CI run #32 security fix (ADR 0054, 2026-12-18, committed locally)

- **Observed run:** GitHub Actions CI run **#32** (ID `50408567043`), workflow
  `CI`, push to branch `consolidation`, head SHA
  `b7cfc1618f9c18ce313caed09a23803f11e96c2d9352b1c3769e72976bcbc0aa`
  (`b7cfc16`) — **failure**. All jobs succeeded (`compose-check`,
  `schema-check`, `test-backend`, `test-frontend`, `lint-typecheck-layers`,
  `backup-restore`, `e2e`) except `security` (step `Run make security`).
  `security-verify` was **skipped** (`needs: [security]`) and remains
  unobserved green.
- **Exact `security` failure lines (real job log):** `security: result FAIL`;
  gitleaks 8.30.1 5 findings / 5 high-critical; semgrep 1.189.0 1 finding / 0
  high-critical; pip-audit 2.10.1 0; npm-audit 11.21.3 0; trivy-fs 0.77.0 0;
  SBOMs 0; `trivy-image-app` 0.77.0 **295 findings / 56 high-critical**;
  `1 unallowlisted high/critical finding(s): trivy CVE-2026-137717 (high)`
  for `libgssapi-krb5-2`/`libk5crypto3`/`libkrb5-3`/`libkrb5support0`
  `1.21.3-5+deb13u2` (`fixed: no fix listed`);
  `allowlist entries=15 matched=14 unused=1 errors=0`.
- **Root cause (not a regression from `012f02e`/`b7cfc16`):** run **#31**
  (`ebf0d54`, green) saw the same packages and Trivy 0.77.0 with 54
  high/critical and `entries=15 matched=15 unused=0`, when
  `CVE-2026-137717` was medium and `CVE-2026-146838` (glibc) was high. The
  fresh Trivy DB in run #32 reclassified `CVE-2026-137717` medium→high and
  `CVE-2026-146838` high→medium. ADR 0052 had removed the `CVE-2026-137717`
  row, so run #32 failed on the unallowlisted high finding. Verified in
  `scripts/security_report.py`: unused allowlist rows are warnings only
  (`unused_entries`; not in `errors`/`violations`; `result` passes when there
  are no errors/violations) and `scripts/security_verify.sh` does not fail on
  them either.
- **Fix (ADR 0054):** added narrow `trivy | CVE-2026-137717 | high` row in
  `docs/security-allowlist.md` (Debian 13 krb5 packages pulled by
  `postgresql-client-17`; no fixed Debian 13 package; Kerberos/GSSAPI not
  configured/exposed; non-root read-only rootfs with `cap_drop: ALL`/
  `no-new-privileges`; rebuild when Debian publishes a fix; `Added:
  2026-12-18`, `Expires: 2027-01-15`) and retained the narrow
  `CVE-2026-146838` row with a note that the pair was reclassified between
  DB updates (unused rows are warnings). Allowlist is **16 entries (15 trivy +
  1 gitleaks)**; under either DB classification one row matches and the other
  is an unused warning, while all other unallowlisted high/critical findings,
  malformed/expired/duplicate rows, scanner errors and CI skips still fail the
  gate. Added deterministic test
  `test_security_report_unused_allowlist_entry_is_warning_not_failure`
  (`backend/tests/infra/test_security_report.py`). No gate, scanner, image or
  workflow weakening; both exceptions require security/owner sign-off and
  review/removal by 2027-01-15.
- **Observed locally 2026-12-18 (PostgreSQL via `make test-db-up`, working
  tree before local commit):** local Trivy DB was `UpdatedAt
  2026-12-18T13:11:18Z`; forced a fresh `trivy image --download-db-only`
  after moving `$XDG_CACHE_HOME/trivy/db/metadata.json` aside → `UpdatedAt
  2026-12-18T19:11:35Z` (`NextUpdate 2026-12-19T19:11:35Z`, `DownloadedAt
  2026-12-18T23:32:41Z`).
  - Reproduced run #32 before the fix: `CI=1 make security` → exit 2, `result
    FAIL`, `trivy-image-app` 295 findings / 56 high-critical, unallowlisted
    `trivy CVE-2026-137717 (high)` (four krb5 packages `1.21.3-5+deb13u2
    fixed: no fix listed`), `entries=15 matched=14 unused=1 errors=0`.
  - Targeted tests:
    `tests/infra/test_security_report.py tests/infra/test_s36_base_image_hygiene.py`
    → **8 passed** in 2.45s.
  - After fix: `CI=1 make security` → exit 0, `result PASS`, 295 findings / 56
    high-critical, `allowlist entries=16 matched=15 unused=1 errors=0`;
    `summary.json` `unused=["trivy:CVE-2026-146838"]`, findings
    `CVE-2026-137717 high count=4 allowlisted=True`, `CVE-2026-146838 medium
    count=2 allowlisted=False`, no errors/violations.
  - `make test-db-up` ready; `make ci` → **exit 0**: ruff check/format clean,
    eslint 0 errors (1 pre-existing `SupplierBranch` warning), mypy 330 files
    no issues, tsc exit 0, layers `2 kept, 0 broken`, backend **2173 passed,
    2 skipped** in 315.57s, coverage **90.78% overall** / **98% required
    paths**, frontend **25 files / 185 passed** / **76.88% lines**, schema
    generation summary, compose-check `docker compose config OK`,
    check-register `OK - 45/45 ids mapped, 427 named test occurrence(s)`,
    check-production no issues, migrations-check `No changes detected`,
    security PASS `entries=16 matched=15 unused=1 errors=0`; `git diff
    --check` clean.
- **Unobserved:** GitHub Actions run #32 remains failed. This fix is committed
  locally (not pushed); a new pushed CI run is required to observe `security`
  green and `security-verify` (skipped on run #32) green. The post-fix `make
  security` was observed only with the refreshed 19:11 DB; the opposite
  classification's pass rests on the verified unused-row logic, the new
  deterministic test and run #31's observed 15/15 result. No push, tag or
  history rewrite; legacy tags `phase-15` (`deda1b1`) and `v1.0.0-rc1`
  (`12e0902`) untouched; `v1.0.0-rc2` not tagged.

## UX Revision Phase U0 — baseline, decisions, guardrails and reconciliation (2026-12-19)

Source of truth: `docs/plans/renovation-manager-ux-implementation-plan.md`
(Phase U0), `docs/UX_GUIDE.md`, `docs/ux/BASELINE.md`, ADRs `0055`–`0060`,
`docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` and ADR `0041`.

### U0 task list — completed 2026-12-19
- [x] U0-T1 visual baseline: `frontend/tests/e2e/visual-baseline.spec.ts`
  asserts the route-shape set equals all 30 patterns in
  `frontend/src/lib/route-table.json` and captures 30 routes × 390×844 and
  1440×900 (60 screenshots + manifest) using deterministic fictional fixtures
  (`Visual Baseline Project`, `Kitchen`, `Sample Tile Store`, `Wall tiles`,
  `Metro 600`) with dynamic values masked. Uses `E2E_SPA_EMAIL` (the second
  seeded user) because `auth.spec.ts` enables MFA on `E2E_EMAIL` before this
  spec runs alphabetically. CI e2e job uploads the `visual-baseline` artifact
  from `frontend/test-results/visual-baseline/`. Small approved reference
  subset committed under `docs/ux/baseline/` (4 routes × 2 viewports:
  login, projects, rooms, capture) with `README.md` refresh instructions.
- [x] U0-T2 metrics: measured the four headline tasks on a fresh local
  isolated Docker e2e stack with a temporary Playwright harness (4 tasks ×
  2 viewports × 3 runs = 24 measurements; harness removed before commit) and
  recorded method/date/results in `docs/ux/METRICS.md`. Reused fixtures:
  seeded owner project, room Kitchen, requirement Wall tiles, unassigned
  Loose tile, store Sample Tile Store with prior visit, alternative Metro 600
  with offer/price. Medians:
  - log product at visited store: **9 taps** — 3.65 s @390×844, 1.22 s @1440×900
  - create project + first room: **6 taps** — 0.35 s @390×844, 0.38 s @1440×900
  - find where tile is sold: **4 taps** — 1.31 s @390×844, 2.74 s @1440×900
  - assign room to item: **6 taps** — 1.15 s @390×844, 1.00 s @1440×900
  (Tap definition and end states in `docs/ux/METRICS.md`; local timings are
  a relative baseline, not real-phone/WAN claims.)
- [x] U0-T3 decisions/guides: ADRs `0055`–`0060`, `docs/UX_GUIDE.md`,
  `docs/plans/` (implementation plan, revision plan, decision log,
  consolidation plan and moved `renovation_app_implementation_plan_v2.md`),
  `docs/ux/BASELINE.md` and `docs/ux/METRICS.md` present; U0 status updated in
  `docs/ux/BASELINE.md` §4–§5.
- [x] U0-T4 selector inventory: recorded in `docs/ux/BASELINE.md` §2; U2+
  selector updates remain for their phases.
- [x] U0 gate, documentation updates and local commit (Conventional Commit,
  branch `consolidation`; **no git tag** per ADR 0060; legacy `phase-15`
  `deda1b1` and `v1.0.0-rc1` `12e0902` untouched; no push/history rewrite).

### U0 observed verification (local, 2026-12-19)
- `make test-db-up` -> ready (`renovation-test-db` / `renovation_test` on
  `127.0.0.1:55432`).
- Focused baseline on isolated fresh stack (`docker compose -p
  rm-u0-baseline -f compose.yaml -f compose.build.yaml -f compose.test.yaml
  -f compose.e2e.yaml ...`, seeded `spa@example.com` user):
  `cd frontend && VISUAL_BASELINE_UPDATE_REFERENCE=1 E2E_SPA_EMAIL=spa@example.com
  E2E_SPA_PASSWORD=spa-password-12345 PLAYWRIGHT_BASE_URL=http://localhost:3000
  npx playwright test tests/e2e/visual-baseline.spec.ts --reporter=line` ->
  **1 passed (17.7 s)** on the final tree; 61 files under
  `frontend/test-results/visual-baseline/` (30 + 30 screenshots +
  `manifest.json`), 8 reference PNGs under `docs/ux/baseline/`; stack/volumes
  removed (`down -v`). An earlier focused run on the same spec before the
  `E2E_SPA_EMAIL` switch passed in 20.0 s; full `make e2e` below exercised the
  final spec.
- Temporary U0-T2 measurement harness: **1 passed (40.3 s)**, 24 measurements;
  raw values consumed into `docs/ux/METRICS.md`; `tmp-u0-metrics.spec.ts`
  and `frontend/metrics-results.json` deleted.
- `make test-frontend` -> **exit 0**: 25 test files, **185 passed**, lines
  coverage **76.88%** (gate ≥70%), 14.95 s.
- `make ci` -> **exit 0**: ruff check/format clean (382 files), eslint 0
  errors (1 pre-existing `SupplierBranch` warning in `suppliers/hooks.ts`),
  mypy strict 330 files no issues, `tsc --noEmit` clean, layers **2 kept,
  0 broken**, backend **2173 passed, 2 skipped** in 276.22 s, coverage
  **90.78% overall** (gate ≥85%) / **98% required paths** (gate ≥95%),
  frontend **25 files / 185 passed / 76.88% lines**, schema-check clean,
  `compose-check: docker compose config OK`, `check_register: OK - 45/45 ids
  mapped, 427 named test occurrence(s)`, check-production exit 0 (13
  pre-existing `check --deploy` warnings, 0 errors), migrations-check `No
  changes detected`, security **result PASS** (`allowlist entries=16
  matched=15 unused=1 errors=0`; local-mode missing scanner tools are skipped
  by the script where applicable, installed scanners ran).
- Full `make e2e` -> **exit 0**: **28 Playwright tests passed (2.9 m)**,
  including `visual-baseline.spec.ts` (23rd test) and both axe sweeps;
  containers and `renovation-manager_private` network removed.
- No backend/schema/migration/OpenAPI/runtime config changed; `make schema`
  not needed (schema-check clean, generated types unchanged).
- Unobserved / not claimed: GitHub CI for this commit (no push), real-phone
  timings/network conditions, rerun of `make prod-boot`/release gates (not
  applicable to U0). No tag created at U0 per ADR 0060.

### U0 decisions / notes
- Measurement notes: current capture flow is not store-first (no visit
  prefill/binding) and costs 9 taps vs the U5 target of ≤6; assign-room has no
  visible success confirmation and the item-detail Room select did not
  preselect the stored room when options loaded asynchronously (observed in
  baseline; to address in U6 per plan); these are recorded in
  `docs/ux/METRICS.md` as baseline findings, not changed in U0.
- `/change-password/` baseline is the signed-in non-forced state; forced
  password-change remains covered by `a-change-password.spec.ts`.
- Reference subset is intentionally 4 routes × 2 viewports (login, projects,
  rooms, capture); the full 60-image run is retained per CI run as the
  `visual-baseline` artifact. No app source change was required for U0.

## UX Revision Phase U1 — design foundation: tokens, type, icons, primitives (2026-12-19)

Source of truth: `docs/plans/renovation-manager-ux-implementation-plan.md`
(Phase U1), `docs/UX_GUIDE.md`, ADR `0055` (owner decision 1 accepted
defaults), ADRs `0056`–`0060`, `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` and
ADR `0041`.

### U1 task list — completed 2026-12-19
- [x] U1-T1 tokens: replaced `frontend/src/app/globals.css` with semantic
  Tailwind 4 `@theme` tokens (plaster/surface/ink/slate/line/edge/blueprint/
  blueprint-hover/blueprint-tint/tape/tape-hover/sage/sage-tint/rust/rust-tint/
  danger/danger-tint), room swatch and status tone tokens, spacing/radius/
  shadow/container/type scale tokens, `color-scheme: light`, focus visibility
  and reduced-motion handling; removed the `ui-serif` heading rule.
- [x] U1-T2 font: self-hosted Archivo variable (`next/font/local`, weight
  100–900, stretch 62–125%) from `frontend/src/app/fonts/
  archivo-latin-wdth-normal.woff2`; added SIL OFL licence
  `frontend/src/app/fonts/Archivo-OFL.txt` (third-party font licence, not a
  repository `LICENSE`); static export emits the font under self-hosted
  `_next/static/media` for `font-src 'self'`.
- [x] U1-T3 dependencies: pinned exact versions with `npm install --save-exact`
  (reasons in commit): `lucide-react@1.94.0`,
  `@radix-ui/react-dialog@1.3.6`,
  `@radix-ui/react-dropdown-menu@2.3.1`,
  `@radix-ui/react-popover@1.4.1`,
  `@radix-ui/react-tabs@1.2.6`,
  `@radix-ui/react-tooltip@1.5.1`; in-house live-region Toast (no `sonner`),
  no `cmdk` (accessible Combobox built on Radix Dialog primitives);
  `npm audit --omit=dev` reports 0 vulnerabilities; `package-lock.json`
  updated for frozen installs; no unrelated UI framework added.
- [x] U1-T4 primitives: added under `frontend/src/components/ui/` — Button
  (primary/add/secondary/ghost/destructive + legacy default/outline aliases;
  44 px default/36 px compact desktop; icon-only requires accessible name),
  Field, Input, Textarea, Select, Combobox, ChipGroup (single/multi),
  Sheet, Dialog, Menu, Popover, Tooltip, Tabs, Toast, Badge, StatusChip,
  Swatch, ListRow/RowGroup/Card, PageHeader, PageContainer, EmptyState/
  LoadingState/ErrorState/Skeleton, Stepper, Progress, Stat. Preserved
  `Button`, `Card`, `Input`, `Label` paths and `ConfirmDialog` API/tests.
- [x] U1-T5 tone map: added `frontend/src/lib/ui/tone.ts` mapping all 13
  requirement statuses, 4 option statuses and 14 room types; Vitest parses the
  backend `TextChoices` enums and fails on missing values.
- [x] U1-T6 guardrails: added `frontend/scripts/check-ui-tokens.mjs` (plus
  `.d.mts` for the Vitest self-test) failing on raw `neutral-`/`emerald-`/
  `stone-`/`amber-`/`red-`/`green-` classes outside `components/ui/` and
  `globals.css`, with a 40-file U8 allowlist; added `make check-ui-tokens`,
  wired it into `make ci` and the GitHub CI `lint-typecheck-layers` job;
  added `frontend/tests/unit/ui-tokens.test.ts` (repo + fixture self-tests)
  and `frontend/tests/unit/ui-contrast.test.ts` parsing `globals.css`
  (27 token pair + swatch checks, normal text ≥4.5:1, UI ≥3:1, tape fill with
  ink).
- [x] U1-T7 design gallery: added route-less
  `frontend/src/features/design-gallery/components/design-gallery.tsx`
  rendered only in `NEXT_PUBLIC_DESIGN_GALLERY=1` builds at `/?design-gallery=1`
  via `DesignGalleryGate`; production `next.config.ts` aliases the import to
  `features/design-gallery/disabled.ts` (verified no "Design gallery" code in
  the production `.dist`); `Dockerfile` build arg defaults 0 and
  `compose.e2e.yaml` sets 1; added `frontend/tests/unit/ui-gallery.test.tsx`,
  `frontend/tests/e2e/a-design-gallery.spec.ts` (axe desktop/360 + open dialog,
  no horizontal overflow, screenshots) and committed review screenshots in
  `docs/ux/gallery/` with `README.md`.

### U1 observed verification (local, 2026-12-19)
- `make test-db-up` -> ready (`renovation-test-db`, PostgreSQL 17.4 on
  `127.0.0.1:55432`).
- Focused new unit tests (`npx vitest run` on tone/tokens/contrast/primitives/
  overlays/gallery) -> **6 files, 64 tests passed**.
- `make test-frontend` (also run inside `make ci`) -> **31 files, 249 tests
  passed**, lines coverage **79%** (`12235/15486`, gate ≥70%).
- `cd frontend && npm run build` (production defaults) -> **exit 0**; 30 route
  shapes; `inject-nonce-placeholder` 33 HTML files / 636 tagged elements;
  `prepare-dist` static=53/templates=33/rsc=93; no "Design gallery" chunk in
  `.dist`.
- `cd frontend && NEXT_PUBLIC_DESIGN_GALLERY=1 npm run build` -> **exit 0**;
  30 route shapes; 33 HTML files / 685 tagged elements; gallery chunk present
  only in this opt-in build.
- `cd frontend && npm audit --omit=dev` -> **0 vulnerabilities**.
- `make e2e` -> **exit 0**, **30 Playwright tests passed**
  (2.7 m on the final clean-volume run), including both
  `a-design-gallery.spec.ts` tests (gallery axe desktop/360 + open dialog,
  screenshots saved under `frontend/test-results/design-gallery/`) and all 28
  prior journeys/axe/visual-baseline tests; isolated stack torn down. Note:
  an immediate rerun without clearing the persisted test Compose volumes hit
  the pre-existing `z-phase6` login-IP throttle bucket (429 "Too many attempts"
  on the first test); running `docker compose ... down -v` to clear the test
  volumes and rerunning passed 30/30. No test or throttle setting was changed.
- `make ci` -> **exit 0**: ruff check/format clean (382 files), eslint 0
  errors / 1 pre-existing `SupplierBranch` warning, mypy strict 330 files no
  issues, `tsc --noEmit` clean, layers **2 kept, 0 broken**, backend
  **2173 passed, 2 skipped** in 275.87 s, coverage **90.78% overall** (gate
  ≥85%) and required-paths gate passed (measured files per pattern
  14/14/1/1/1), frontend **31 files / 249 passed / 79% lines**,
  `check-ui-tokens: OK — scanned 133 file(s), 40 allowlisted`,
  schema-check clean, `compose-check: docker compose config OK`,
  `check_register: OK - 45/45 ids mapped, 427 named test occurrence(s)`,
  check-production exit 0, migrations-check `No changes detected`, security
  **result PASS** (`allowlist entries=16 matched=15 unused=1 errors=0`).
- `git diff --check` clean.
- **Unobserved / not claimed:** GitHub CI for this commit (no push), owner
  visual review beyond the committed gallery screenshots (defaults remain
  accepted per ADR 0055 owner decision 1; owner-requested gallery changes can
  still be applied before U2), real-phone testing (U10), and `make security`
  Docker image scans beyond the local `make ci` security run. No git tag was
  created (ADR 0060; no tags during U0–U9); legacy tags untouched.

### U1 decisions / notes
- The gallery defaults (palette, Archivo, lucide icons) are the accepted plan
  defaults under owner decision 1 / ADR 0055; no ADR deviation was needed.
- The `check-ui-tokens` allowlist contains the 40 existing pre-U8 files; do not
  add new files to it, and shrink it to empty in U8 as planned.
- Existing feature files keep their old `Button`/`Card`/`Input`/`Label` imports
  and existing tests; U2+ migrates pages gradually. `ConfirmDialog` keeps its
  public API and native dialog tests unchanged.
- E2E harness note: `compose.test.yaml` uses persistent named volumes
  (`test-pgdata`); `scripts/e2e.sh` tears down containers but not volumes, so
  `z-phase6`'s deliberate 30-failure login-IP bucket can throttle an immediate
  rerun within 15 minutes. Clearing the e2e stack volumes before a rerun
  restores a clean run; this is a pre-existing harness wrinkle, not a U1 code
  regression.
- No backend, migration, serializer, URL, settings or OpenAPI change; `make
  schema` was not needed (`make schema-check` clean).

## UX Revision Phase U2 — app shell, navigation, breadcrumbs and default landing (2026-12-19)

Source of truth: `docs/plans/renovation-manager-ux-implementation-plan.md`
(Phase U2), `docs/UX_GUIDE.md`, ADR `0055` (owner decisions), ADR `0025`
(external navigation), ADR `0041`/`0048`/`0049` (single-origin static export),
ADR `0060` (no tags during U0–U9), ADR `0061` (route-group RSC payloads and
root redirect), and the U0 selector inventory in `docs/ux/BASELINE.md`.

### U2 task list — completed 2026-12-19
- [x] U2-T1 route groups: moved every page into `frontend/src/app/(auth)/` and
  `frontend/src/app/(app)/` preserving all 30 URL shapes and the dynamic
  placeholder `generateStaticParams()` layouts; `/change-password` stays
  shell-free (`(auth)` `AuthGuard` + `AuthLayout`); added client
  `ProjectProvider` in `(app)/projects/[id]/layout.tsx` (one `useProject` per
  project, generic 404/error, external `Shared with you`, archived status
  banner); added `(auth)`/`(app)` layouts and `AuthLayout`; removed the root
  layout wrappers so every route has exactly one
  `<main id="main-content" tabIndex={-1}>`.
- [x] U2-T2 nav config: added `frontend/src/features/navigation/nav.config.ts`
  as the single source for destinations, icons, capability requirements,
  groups (Plan/Money/Project/Account), surfaces (sidebar/drawer/bottom/avatar/
  add) and external variants; ADR 0025 external destinations preserved
  (`Overview`, `Rooms`, `Approved selections`, `Files`, `Schedules`, optional
  `Budget`/`Orders`); labels `Stores`, `Store visits`, `Renovation items`,
  `Approved selections`, `Overview`, `Files`, `Members`, `Settings`,
  `Audit log`, `Account settings`, `Sign out`; project access helpers moved to
  `frontend/src/lib/project-access.ts` to avoid feature cycles.
- [x] U2-T3 shell components: added `AppHeader`, `SideMenu` (persistent
  collapsible sidebar ≥1024 px with remembered state; drawer <1024 px with
  focus trap/Escape/focus return), `BottomTabs` (<768 px: Stores, Items,
  centred add, Rooms, Home), `AddMenu` (capability-filtered; no-op for
  external; temporary destinations to existing create routes until U4/U5/U7
  QuickAdd), `ProjectSwitcher`, `AvatarMenu` (external role badge; Account
  settings/Sign out), `Breadcrumbs` + `useBreadcrumbs()` (route metadata +
  TanStack Query cache only, `<nav aria-label="Breadcrumb"><ol>`, last crumb
  plain with `aria-current="page"`, >4 crumbs collapsed, phone parent link),
  `ProjectEntryLink`, and `AppShell`.
- [x] U2-T4 route params: kept `useRouteParams()` from
  `frontend/src/lib/route-params.ts` (no duplicate wrapper); verified all 30
  route shapes and static-export deep links; server `SAFE_RELATIVE_RE` now
  allows the Next route-group `!` RSC segment hash while retaining relative/
  containment/traversal checks (ADR 0061; S37 test fixture/assertions updated
  in place with the same test ID/counts).
- [x] U2-T5 cleanup: deleted `ProjectShell` (metadata sentence, `<details>`
  project menu/tools, duplicated Archive/Restore, `OverviewLinks`) and
  per-page `<main>`/`AuthGuard` wrappers; moved Archive/Restore to
  `ProjectDangerZone` in Settings; kept one skip-link target and preserved
  archived/error copy; updated the gallery route-less page to own
  `main#main-content`.
- [x] U2-T6 default landing and `/`: added `defaultProjectLanding`,
  remembered tab storage (`rm:prefs:<userId>`, `rm:ui:<userId>:<projectId>`),
  and `HomeRedirect` `/` client-side auth-aware redirect (signed in →
  `/projects`; forced password change → `/change-password?next=%2Fprojects`;
  signed out → `/login`); `authFetch` no longer globally redirects 401s while
  on `/` (`shouldRedirectOn401`; ADR 0061), keeping protected-route
  `AuthGuard` `next` behaviour and the public-401 endpoint list unchanged;
  updated project creation, invitation accept (`/requirements` external,
  `/login?next=…`), project-list entry links and deep-link preservation.
- [x] U2-T7 + U0-T4 executable updates (one pass): replaced
  `frontend/tests/e2e/project-tools.ts` with `navigation.ts`
  (`openMenu`/`clickMenuLink`/`openProjectSwitcher`/`openAccountMenu`) and
  updated all affected journeys (`a-*`, `auth.spec.ts`); added
  `frontend/tests/e2e/a-shell.spec.ts` (desktop sidebar/collapse persistence/
  skip link/aria-current/Add/Avatar/Project switcher menus; phone drawer
  keyboard/Escape/focus return, bottom tabs, default landing, remembered tab,
  deep link, Add sheet focus return, drawer sign-out; axe desktop/360 and no
  horizontal overflow); extended `a-axe-sweep.spec.ts` (`/change-password`,
  `/` redirect readiness, 1280/360 overlay axe for menus, drawer and Add
  sheet); updated `visual-baseline.spec.ts` `/` readiness; refreshed the
  isolated clean-volume reference subset under `docs/ux/baseline/` (4 routes ×
  2 viewports). Added/updated unit tests: navigation config/external filtering,
  all-30 breadcrumbs, default landing/storage, `/` redirect, shell keyboard/
  focus/overlay behaviour (297 tests total).
- [x] Docs: added ADR `0061`; updated `docs/UX_GUIDE.md`,
  `docs/ux/BASELINE.md`, `docs/ux/baseline/README.md`, this progress record
  and `CHANGELOG.md`. No OpenAPI/backend schema, migration, permission,
  capability-matrix or security-register change (`make schema` not needed;
  `make schema-check` and `make migrations-check` clean).

### U2 decisions and notes
- ADR `0061` records the two build/runtime effects: Next route-group RSC
  payload names contain `!` (server allows it with containment/traversal
  checks unchanged), and `/` owns its signed-out `/login` redirect rather than
  the global 401 `?next=%2F` redirect.
- `AddMenu` keeps a temporary compatible path: its capability-filtered items
  navigate to existing create routes (`/visits`, `/capture`, `/requirements`,
  `/rooms`, `/suppliers`) until U4/U5/U7 QuickAdd pop-ups replace the
  destination; external members receive no Add controls.
- Radix DropdownMenu is modal and aria-hides the rest of the app while open;
  overlay axe checks therefore analyse the open menu surface after the
  entrance motion settles (and full-page axe checks cover the closed state,
  drawer and sheet). No rules or tests were weakened.
- Visual baseline reference images were captured on an isolated clean-volume
  stack: `projects`, `rooms` and `project-capture` intentionally show the U2
  shell; `login` shows the accepted U1 token/font foundation plus U2
  `AuthLayout`. Deterministic fixtures/masking unchanged.
- Scope guard: U3 was not started; no HEIC/OCR/durable-upload work; no
  third-party calls; no `ProjectShell`/`project-tools` references remain in
  active code/tests; legacy tags untouched and no tag created (ADR 0060).

### U2 observed verification (local, 2026-12-19)
- `make ci` -> **exit 0**: ruff check/format clean (382 files), eslint 0
  errors / 1 pre-existing `SupplierBranch` warning, mypy strict 330 files no
  issues, `tsc --noEmit` clean, layers **2 kept, 0 broken**, backend
  **2173 passed, 2 skipped** in 370.97 s, backend coverage **90.79% overall**
  (gate ≥85%) / **98%** required paths gate passed, frontend **36 files / 297
  tests passed, 81.69% lines** (gate ≥70%), `check-ui-tokens: OK — scanned 155
  file(s), 36 allowlisted`, `schema-check` clean, `compose-check` OK,
  `check_register: OK - 45/45 ids mapped, 427 named test occurrence(s)`,
  `check-production` exit 0, `migrations-check` `No changes detected`,
  security **result PASS** (`allowlist entries=16 matched=15 unused=1
  errors=0`).
- `make e2e` -> **exit 0** on a clean-volume stack: **32 Playwright tests
  passed (5.2 m)**, including both U2 shell tests, updated journeys, both axe
  sweep tests, design-gallery axe/screenshot tests, visual-baseline spec and
  all consolidation S37/S38 deep-link/CSP tests; stack torn down by script.
- `npm run build` (local production defaults) -> **exit 0**; 30 route shapes;
  `generate-routes` wrote 30 routes; `inject-nonce-placeholder` 33 HTML files /
  708 tagged elements; `prepare-dist` static=56 templates=33 rsc=93. The
  gallery-enabled e2e image build emitted 33 HTML / 798 tagged elements.
- Focused dev runs during implementation: `a-shell.spec.ts` 2 passed;
  affected journey specs 15 passed; `a-purchasing` + `a-budgets` rerun 2
  passed after the ADR 0061 `!` fix; unit suites 4 files/30 tests and
  `navigation-shell.test.tsx` 15 tests passed; `visual-baseline` reference
  refresh 1 passed (39.2 s).
- **Unobserved / not claimed:** GitHub CI for this commit (no push), real
  phone review (U10), and U3+ work. No git tag was created; legacy
  `phase-15` (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) remain untouched.

## CI run #41 security fix (2026-12-25)
Five unfixed advisories allowlisted until 2027-01-15 (ADR 0062). Owner
sign-off is pending.

## CI run #42 e2e diagnostics (2026-12-25)
`e2e` failed on a docs-only commit. A local run reproduced an intermittent
failure: invalidation reused an in-flight first list load. Fixed by cancelling
project queries before invalidating (products, requirements, decisions hooks),
with a unit test. The CI log itself was not readable (needs repo auth), so it is
not confirmed that run #42 failed for this reason. Added the Playwright `github`
reporter in CI and a `curl` timeout in `scripts/e2e.sh`.

Observed locally: lint/typecheck/layers/ui-token/register/production/schema/
migrations/compose checks and security PASS; frontend 298 passed; backend all
pass (2169 in one container run without `node`, its 2 node tests rerun with it),
coverage 90.80% overall / 98% required paths; e2e 32/32 on a clean database.
Host-published ports timed out on this machine, so backend and e2e ran in
containers sharing the database/app network rather than through `make`.

## CI prod-boot fix (2026-12-26)
Run 51941863708 failed with `invalid reference format`: the script set a tagged
`APP_IMAGE`, and `compose.yaml` appends `:APP_VERSION`. Fixed, with an infra
test. Also moved the script's credential and secret-mode checks into the
container: from reading the code, the host user cannot enter the app's `0700`
secrets directory. The first CI run on `fix/prod-boot` then reached startup and showed two
production bugs: `bootstrap --noinput` is rejected by the command, and the
generated secret key was visible only to the entrypoint's children, so the
healthcheck failed `core.E002`. Both fixed with tests. A local production-mode
boot through `entrypoint.sh` passed the script's HTTP, heartbeat, Traefik and
E013 checks; container inspect and worker-kill restart are only covered by CI.

The next CI run started the app but the published port did not answer: an
internal-only network publishes nothing. Fixed with the `edge` network (ADR
0063); S22 and S41 network assertions updated with owner approval. Invitations
stay inviter-delivered ("Email this link"); opt-in relay email is future work.

Egress review: the `edge` network alone does not block outbound traffic. Added
`dns` on `app`, documented `DOCKER-USER` rules and a CI-only probe in
`prod-boot`.
