# Consolidation Inventory

Status: **complete — Phase 0 inventory with exact observed outputs recorded in §8 (2026-12-17)**.
This file is the `docs/consolidation/INVENTORY.md` artifact required by
`docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` Phase 0.2 and the source plan
`renovation-manager-consolidation-plan.md` P0-T2. The source-plan commands and
D-41 extensions were re-run in Phase 0 and the exact observed outputs and
baseline gate results are recorded in §8 without copying historical counts
forward.

Source of truth: `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` with
`docs/decisions/0041-consolidation-owner-decisions.md` (accepted 2026-12-17).
The historical `docs/IMPLEMENTATION_PLAN.md` carries a supersession marker and
its text/§11.2 table are retained unchanged for traceability.

## 1. Source-plan inventory commands (re-run 2026-12-17; outputs in §8.2)

These are the P0-T2 commands from `renovation-manager-consolidation-plan.md`,
executed from the repository root in Phase 0; exact observed outputs/results
are recorded in §8.2:

```sh
grep -rniE "reportlab|pypdf|application/pdf|is_pdf|\.pdf" backend/apps backend/config backend/pyproject.toml -l
grep -rniE "SCAN_BACKEND|clamav|pending_scan|eicar" backend frontend/src docs compose*.yaml .github -l
grep -rniE "REDIS|celery|shared_task|\.delay\(" backend compose*.yaml .github Makefile -l
grep -rniE "HTTP_X_FORWARDED|REMOTE_ADDR|NUM_PROXIES|TRUSTED_PROXY|get_client_ip|ScopedRateThrottle" backend --include=*.py
grep -rn "select_for_update" backend/apps --include=*.py | grep -v /tests/ | wc -l
```

Reviewed baseline answers re-confirmed against the workspace (see §8.2):

- PDF is accepted for five asset kinds (`technical_sheet`, `quotation`,
  `receipt`, `business_card`, `other`) and processed through the `is_pdf` branch
  in `process_asset`; revision PDFs come from `backend/apps/exports/pdf.py` via
  `ScheduleRevision.pdf_asset`.
- The schedule-revision immutability trigger covers `snapshot`,
  `snapshot_sha256`, `number`, `include_prices`, `issued_at`,
  `shared_with_external`, `project_id`, `issued_by_id` (not `pdf_asset_id`).
- `SECRET_KEY` feeds the identifier-hashing key (`hmac_hash`); `AuditEvent.project_id`
  is mandatory; there is no `clearsessions` job; sessions are database-backed.
- The `select_for_update` command observed **44** non-test call sites (§8.2),
  and test/coverage counts were re-derived by command (§8.4–8.5), not copied.

## 2. Extended inventory required by D-41

The Phase 0.2 re-run extended the commands above to cover these items; the
results are recorded in §8.3 (with targeted inspection where noted).

| Area | Paths / facts to inventory | Status (Phase 0) |
|---|---|---|
| Dynamic route pages | 22 page files use React `use(params)` (verified by search under `frontend/src/app`: members, budget, settings, `options/[optId]`, `schedules/[revId]`, schedules, `capture`, `visits/[vid]`, `rooms/[roomId]`, visits, audit, rooms, project overview, `orders/[oid]`, orders, files, suppliers, requirements, `suppliers/[sid]`, `invite/[token]`, `requirements/[reqId]/compare`, `requirements/[reqId]`). `capture/page.tsx` also unwraps `use(searchParams)`; `visits/page.tsx` and `reset-password/confirm/page.tsx` use `useSearchParams`. | Confirmed (§8.3) |
| Frontend config/proxy | `frontend/next.config.ts` (`output: "standalone"`, `headers()`), `frontend/src/proxy.ts` (CSP nonce + proxy duties), `frontend/src/lib/proxy.ts` (header allowlists/timeouts/traversal checks), `frontend/src/app/api/[...path]/route.ts` and `frontend/src/app/healthz/route.ts` route handlers | Confirmed (§8.3) |
| Exports/report code | `backend/apps/exports/reports.py`, `backend/config/__init__.py` (Celery import), backup/service defaults | Confirmed (§8.3) |
| Service/script defaults | `scripts/_backup_common.sh` `COMPOSE_BACKEND_SERVICE` default `backend`, `COMPOSE_DB_SERVICE` default `db`; `scripts/backup.sh`, `scripts/restore.sh`, `scripts/restore_test.sh` service-name/env docs; `scripts/e2e.sh`, `scripts/fresh_clone_test.sh` Compose invocations | Confirmed (§8.3) |
| ADRs | `docs/decisions/0040-rooms-first-workflow.md` exists; `docs/decisions/0041-consolidation-owner-decisions.md` accepted 2026-12-17; next free phase ADR number is **0042** (D-01 resolved) | Confirmed (§8.3) |
| Backup/S24 constraints | `docs/decisions/0030-phase15-backup-restore-s24.md`, `docs/BACKUP_AND_RECOVERY.md`, `scripts/backup.sh` (non-destructive; no secret key today), S24 tests | Confirmed (§8.3); code work starts Phase 4 under ADR 0041 decision 2 |
| Pinned Compose/role/startup tests | `backend/tests/infra/test_compose_render.py`, `backend/tests/security/test_s23_production_startup.py`, `backend/tests/security/test_s24_backup_restore.py`, `backend/tests/infra/test_check_register.py` | Confirmed / re-run (§8.5) |
| SQLite fallback | `backend/config/settings/test.py` now fails closed PostgreSQL-only with the exact `make test-db-up` message; `Makefile` has `test-db-up`; self-tested in `backend/tests/infra/test_test_db_settings.py` | Closed in Phase 0 (§4, §8.4) |
| Register checker | `scripts/check_register.py` now sets `PLAN_PATH = ROOT / "docs" / "CONSOLIDATION_IMPLEMENTATION_PLAN.md"`, `REGISTER_HEADING = "## 11.2 Security test register"`, `EXPECTED_IDS = S01..S26`; validates the full normalized mirror rows (id/requirement/phase/order) against `docs/SECURITY.md`; self-tests in `backend/tests/infra/test_check_register.py` | Repointed/enforced in Phase 0 (§8.3, §8.5) |
| CI jobs/workflows | `.github/workflows/ci.yml` has 9 jobs (`lint-typecheck-layers`, `test-backend`, `test-frontend`, `schema-check`, `compose-check`, `e2e`, `security`, `integration`, `backup-restore`); no release workflow exists yet (Phase 3A; must exclude `phase-15` and `v1.0.0-rc1` by name) | Confirmed (§8.3) |
| Compose/service topology | `compose.yaml` services `db`, `redis`, `backend`, `worker`, `worker-imports` (profile `imports`), `beat`, `frontend`, `clamav` (profile `scan`); no published ports in base; `private` internal. | Confirmed (§8.3) |

## 3. Discrepancies and resolutions (from the reviewed plan)

The source plan, legacy docs/rules and the reviewed code disagree in several
places. Full text and resolutions are in
`docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` ("Discrepancies" D-01–D-42 and the
"Conflicts/Risks" tables) and ADR 0041. Summary of the Phase 0-relevant items:

- **D-01 ADR numbering:** `0040` already exists; `0041` is the owner-decisions
  ADR; new phase ADRs start at **0042**. Never reuse/renumber 0040/0041.
- **D-02 Register IDs:** existing canonical register is S01–S26 and
  `scripts/check_register.py` enforces exactly S01–S26; the old `C01–C20`/
  `S1–S20` labels are not register IDs. ADR 0041 decision 6 approves expanding
  to S27–S45 phase by phase, with named tests, both register tables, checker
  `EXPECTED_IDS`/docstrings/errors and self-tests in the same commit. Phase 0
  adds only S01–S26 to the canonical plan table and does not reword
  S12/S20/S22/S23 or their tests.
- **D-03 Plan filename:** canonical path is
  `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`; `renovation-manager-consolidation-plan.md`
  remains the original source input.
- **D-05 Dynamic pages:** pages use `use(params)`/`use(searchParams)`, not
  `useParams()`; the `compare` route shape is included in the 22 pages.
- **D-06 Middleware path:** `backend/apps/core/middleware.py` exists; the
  trusted-proxy middleware must not collide (Phase 2).
- **D-08 Health paths:** canonical `/api/v1/health/live` and
  `/api/v1/health/ready`; `/healthz` alias added only when Django serves the SPA
  (Phase 6A.3); no `/health/ready` alias.
- **D-09/D-11/D-12–D-16:** scanner mode/field, backup status store, legacy PDF
  download/expand-contract, serving headers, MIME/animation policy and UI/test
  updates are resolved per phase; Phase 0 does not change them.
- **D-20/D-21/D-22/D-23:** env file split, base-image allowlist evidence,
  Compose `!reset` loader support, S22/port/bind-mount amendments are Phase 3+
  work; Phase 0 only records the rule/policy pointers.
- **D-24–D-28, D-30–D-40:** bootstrap/pre-migration ordering, importer secret,
  script service names, pinned tests, topology matrix, queue/cache, heartbeat,
  ImportJob retention, backup layout/retention, static export, WhiteNoise,
  Gunicorn and CI/egress limitations are scheduled in their later phases.
- **D-41:** inventory must include the extended areas in section 2 above.
- **D-42:** all owner decisions are resolved in ADR 0041; no open owner gate
  remains for Phase 0.

## 4. PostgreSQL-only baseline (ADR 0041 decision 4; Phase 0.6)

- Target is PostgreSQL only. ADR 0005's SQLite local test fallback is superseded
  for consolidation (ADR marked superseded in Phase 0).
- The documented local test-database command is **`make test-db-up`**.
- **Implemented in Phase 0 (observed in §8):**
  - `make test-db-up` starts/reuses pinned `postgres:17.4-alpine` container
    `renovation-test-db` on `127.0.0.1:55432`, database `renovation_test`, URL
    `postgres://postgres:postgres@127.0.0.1:55432/renovation_test`
    (`TEST_DB_*`/`TEST_DATABASE_URL` overrides documented in README/TESTING).
  - `backend/config/settings/test.py` fails closed with the exact
    `make test-db-up` command/URL message when `DATABASE_URL` is missing or not
    PostgreSQL (SQLite rejected; no silent SQLite fallback); self-tested by
    `backend/tests/infra/test_test_db_settings.py`.
  - Make test targets default to the documented test URL unless `DATABASE_URL`
    is already set; `scripts/fresh_clone_test.sh` verifies `make setup` creates a
    PostgreSQL `.env`; `scripts/e2e.sh` asserts the backend test container has a
    PostgreSQL `DATABASE_URL`; CI service containers, historical vendor-branched
    trigger migrations, README/TESTING/HANDOVER/BACKUP_AND_RECOVERY/BLOCKERS
    and compose.test comments were updated consistently.
- Base/development settings still contain the historical SQLite fallback
  (`backend/config/settings/base.py:78-92`); only `config.settings.test` is
  fail-closed in Phase 0 per the plan scope.

## 5. Baseline gate checklist (re-run and observed in Phase 0; review-fix re-run in §8.6)

Exact observed results are recorded in §8.6 (latest after review fixes) and
§8.5 (initial run), plus `docs/PROGRESS.md`. Historical local counts (for
example backend 1880 passed/8 skipped, frontend 187 passed, 26/26 register)
were not copied forward as a fresh observation.

| Command | Observed status (2026-12-17, latest review-fix re-run) |
|---|---|
| `make ci` (PostgreSQL-backed; local PostgreSQL via `make test-db-up`) | **PASS** exit 0 — backend 1898 passed/2 skipped, 94.34% overall, 99% required paths; frontend 188 passed/77.23% lines; lint/typecheck/layers/schema/compose/register/production/migrations/security clean |
| `make test-infra` | **PASS** — 27 passed in 1.48s |
| `make check-register` (S01–S26 only; checker path and full row-mirror equality) | **PASS** — 26/26 ids mapped, 236 named test occurrence(s) |
| `make schema-check` | **PASS** — exit 0, no diff (10 schema-generation warnings) |
| `make layers` | **PASS** — 2 contracts kept, 0 broken (274 files, 675 dependencies) |
| `make migrations-check` | **PASS** — `No changes detected` |
| `make check-production` | **PASS** — production check no issues; deploy check 13 warnings, exit 0 |

## 6. Branch and tag policy (ADR 0041 decision 7)

- Created branch `consolidation` from the current green `main` head with
  local/annotated baseline tag `pre-consolidation` (observed in §8.1).
- Never move, delete, re-create or rewrite the published legacy tags `phase-15`
  (`deda1b1`) and `v1.0.0-rc1` (`12e0902`; observed local and remote refs), or
  git history.
- Next published revision: `v1.0.0-rc2` (Phase 8). Intermediate phase gates may
  use local `consolidation-pN` tags or new prerelease names such as
  `v1.0.0-rc2-p3`; never reuse `v1.0.0-rc1`.
- Release workflow (Phase 3A) must exclude both legacy tag names `phase-15` and
  `v1.0.0-rc1`; release ADR records the legacy tag handling and
  README/DEPLOYMENT/release assets use the new version.

## 7. Governance artifacts completed in Phase 0

- Canonical `## 11.2 Security test register` (S01–S26 only) added to
  `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`, byte-identical to the
  `docs/SECURITY.md` register; `docs/SECURITY.md` annotated with canonical
  source/supersession reference.
- Supersession markers at the top of `docs/IMPLEMENTATION_PLAN.md` and in its
  §11.2; historical text retained.
- `AGENTS.md` and `.roo/rules/01`–`05` point at the consolidation plan and
  record the ADR 0041 amendments/exceptions.
- `docs/decisions/0005-toolchain-and-test-db-fallback.md` marked superseded for
  consolidation.
- `docs/TESTING.md`, `README.md`, `docs/HANDOVER.md` and
  `docs/BACKUP_AND_RECOVERY.md` updated with the PostgreSQL-only/`make test-db-up`
  documentation and the resolved legacy-tag policy.

## 8. Phase 0 code/config/git execution — exact observed outputs (2026-12-17)

Observed locally in `/home/gekko/repos/renovation-manager` on the
`consolidation` branch working tree (uncommitted Phase 0 changes; no Phase 0
commit/tag/push). Commands are recorded exactly as executed; filtered inventory
outputs add `--exclude-dir=.venv --exclude-dir=__pycache__ --exclude-dir=.mypy_cache
--exclude-dir=.pytest_cache --exclude-dir=.import_linter_cache --exclude-dir=.next
--exclude-dir=node_modules --exclude-dir=.ruff_cache --exclude='*.pyc'
--exclude='coverage.json' --exclude='.coverage' --exclude='coverage.xml'
--exclude='*.tsbuildinfo'` to hide generated/ignored artefacts; raw unfiltered
file counts are recorded alongside.

### 8.1 Git branch/tag setup (plan 0.1)

- Pre-Phase-0 HEAD: `58b49435799234ab736c17171701fef45efa05607802a5fe6c49eee262bfc2f4`
  (`58b4943 feat: streamline rooms-first renovation workflow`).
- `git switch -c consolidation` → `Switched to a new branch 'consolidation'`.
- `git tag -a pre-consolidation -m "Consolidation baseline before Phase 0 (ADR 0041 decision 7)" HEAD`
  → annotated tag object `02fce95`; `git rev-parse 'pre-consolidation^{commit}'`
  = `58b49435799234ab736c17171701fef45efa05607802a5fe6c49eee262bfc2f4`.
- Branch state after: `* consolidation 58b4943`, `main 58b4943 [origin/main]`.
- Legacy tags observed untouched (never moved/deleted/re-created):
  `phase-15` → `deda1b1ac2eb4b9941eb17216e8559017757e1ecb0c20eac052e33585800f82f`;
  `v1.0.0-rc1` → `12e0902fe1eef6b9cb6482e06aa5e63989a38b2a2c50c8682f692e078e87d03f`
  (observed local and on `origin`). The initial Phase 0 governance text
  incorrectly said both tags point at `deda1b1`; it is corrected to these
  observed refs across the authored docs and in an ADR 0041 addendum. Both tags
  remain untouched as required.
- No Phase 0 commit, phase tag or push was performed.

### 8.2 Source-plan inventory commands (plan 0.2; exact raw counts + filtered source output)

Raw unfiltered counts for the five source-plan commands:

```text
CMD1 files: 23
CMD2 files: 80
CMD3 files: 665
CMD4 line matches: 81
CMD5 count: 44
```

The unfiltered raw output includes gitignored `.venv`, `__pycache__`, `.mypy_cache`,
`.pytest_cache`, `.import_linter_cache`, `.ruff_cache`, `coverage.json`,
`coverage.xml`, `.coverage` and `*.pyc` entries. Filtered project-source outputs:

1. `grep -rniE "reportlab|pypdf|application/pdf|is_pdf|\.pdf" backend/apps backend/config backend/pyproject.toml -l <filter> | sort`
   → 9 files:
   `backend/apps/exports/pdf.py`,
   `backend/apps/exports/services.py`,
   `backend/apps/exports/tests/test_exports.py`,
   `backend/apps/exports/tests/test_exports_media.py`,
   `backend/apps/exports/views.py`,
   `backend/apps/media/detection.py`,
   `backend/apps/media/services.py`,
   `backend/apps/media/views.py`,
   `backend/pyproject.toml`.
2. `grep -rniE "SCAN_BACKEND|clamav|pending_scan|eicar" backend frontend/src docs compose*.yaml .github -l <filter> | sort`
   → 49 files observed:
   `backend/apps/dashboard/management/commands/seed_demo.py`,
   `backend/apps/media/migrations/0001_initial.py`,
   `backend/apps/media/models.py`, `backend/apps/media/scan.py`,
   `backend/apps/media/services.py`, `backend/apps/media/tasks.py`,
   `backend/apps/media/tests/helpers.py`, `backend/config/checks.py`,
   `backend/config/settings/base.py`, `backend/openapi.yaml`,
   `backend/tests/infra/test_compose_render.py`,
   `backend/tests/media/test_media_pipeline.py`,
   `backend/tests/security/test_phase4_media_security.py`,
   `backend/tests/security/test_s23_production_startup.py`,
   `backend/tests/test_core_coverage_services.py`,
   `compose.dev.yaml`, `compose.test.yaml`, `compose.yaml`,
   `docs/ARCHITECTURE.md`, `docs/BACKUP_AND_RECOVERY.md`, `docs/BLOCKERS.md`,
   `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`, `docs/consolidation/INVENTORY.md`,
   `docs/DATA_MODEL.md`, `docs/decisions/0017-phase4-media-decisions.md`,
   `docs/decisions/0027-phase14-url-import-decisions.md`,
   `docs/decisions/0029-phase15-production-startup-s23.md`,
   `docs/decisions/0032-phase15-security-ci-scanners.md`,
   `docs/decisions/0033-phase15-compose-s22-final.md`,
   `docs/decisions/0034-phase15-release-and-fresh-clone.md`,
   `docs/decisions/0036-phase15-security-remediation.md`,
   `docs/decisions/0041-consolidation-owner-decisions.md`,
   `docs/DEPLOYMENT.md`, `docs/EXTENDING.md`, `docs/HANDOVER.md`,
   `docs/IMPLEMENTATION_PLAN.md`, `docs/OPERATIONS.md`, `docs/PROGRESS.md`,
   `docs/reviews/phase15-final-review.md`, `docs/reviews/phase15-plan-review.md`,
   `docs/SECURITY.md`, `docs/TESTING.md`,
   `frontend/src/features/media/components/photo-gallery.tsx`,
   `frontend/src/features/media/hooks.ts`, `frontend/src/lib/api/schema.d.ts`,
   `.github/workflows/ci.yml`.
3. `grep -rniE "REDIS|celery|shared_task|\.delay\(" backend compose*.yaml .github Makefile -l <filter> | sort`
   → 34 files observed:
   `backend/apps/accounts/services.py`, `backend/apps/accounts/tasks.py`,
   `backend/apps/accounts/tests/test_auth_flow.py`,
   `backend/apps/core/logging.py`, `backend/apps/core/tasks.py`,
   `backend/apps/core/tests/test_health_and_envelope.py`,
   `backend/apps/core/views.py`,
   `backend/apps/dashboard/management/commands/seed_demo.py`,
   `backend/apps/exports/services.py`, `backend/apps/exports/tasks.py`,
   `backend/apps/imports/safe_http.py`, `backend/apps/imports/services.py`,
   `backend/apps/imports/tasks.py`, `backend/apps/imports/tests/test_s25_safe_http.py`,
   `backend/apps/media/services.py`, `backend/apps/media/tasks.py`,
   `backend/apps/projects/services.py`, `backend/apps/projects/tasks.py`,
   `backend/config/celery.py`, `backend/config/checks.py`,
   `backend/config/__init__.py`, `backend/config/settings/base.py`,
   `backend/config/settings/test.py`, `backend/pyproject.toml`,
   `backend/tests/infra/test_compose_render.py`,
   `backend/tests/security/test_phase4_media_security.py`,
   `backend/tests/security/test_s23_production_startup.py`,
   `backend/tests/security/test_s26_url_import.py`,
   `backend/tests/test_core_coverage_services.py`, `backend/uv.lock`,
   `compose.dev.yaml`, `compose.yaml`, `.github/workflows/ci.yml`, `Makefile`.
4. `grep -rniE "HTTP_X_FORWARDED|REMOTE_ADDR|NUM_PROXIES|TRUSTED_PROXY|get_client_ip|ScopedRateThrottle" backend --include=*.py <filter> | sort`
   → 37 line matches observed across
   `backend/apps/accounts/services.py` (lines 61-70/227/533/565),
   `backend/apps/exports/views.py` (14/75/156),
   `backend/apps/imports/views.py` (11/64),
   `backend/apps/media/views.py` (15/91),
   `backend/apps/projects/services.py` (488/492),
   `backend/config/settings/base.py` (23/203),
   `backend/config/settings/production.py` (9),
   `backend/tests/test_core_coverage_services.py` (560/575/583/640),
   `backend/tests/test_core_coverage_validation.py` (406-412/415/417/419).
5. `grep -rn "select_for_update" backend/apps --include=*.py | grep -v /tests/ | wc -l`
   → **44** (13 non-test source files observed:
   `accounts/management/commands/set_password.py`, `accounts/services.py`,
   `decisions/guards.py`, `decisions/services.py`, `exports/services.py`,
   `imports/services.py`, `media/services.py`, `products/services.py`,
   `projects/services.py`, `purchasing/services.py`,
   `requirements/services.py`, `suppliers/services.py`, `visits/services.py`).

### 8.3 Extended D-41 inventory outputs

- `grep -rlE "use\(params\)" frontend/src/app --include='*.tsx' | sort` → **22**
  pages: `invite/[token]`, `projects/[id]`, `projects/[id]/audit`,
  `projects/[id]/budget`, `projects/[id]/capture`, `projects/[id]/files`,
  `projects/[id]/members`, `projects/[id]/options/[optId]`,
  `projects/[id]/orders`, `projects/[id]/orders/[oid]`,
  `projects/[id]/requirements`, `projects/[id]/requirements/[reqId]`,
  `projects/[id]/requirements/[reqId]/compare`, `projects/[id]/rooms`,
  `projects/[id]/rooms/[roomId]`, `projects/[id]/schedules`,
  `projects/[id]/schedules/[revId]`, `projects/[id]/settings`,
  `projects/[id]/suppliers`, `projects/[id]/suppliers/[sid]`,
  `projects/[id]/visits`, `projects/[id]/visits/[vid]` (all under
  `frontend/src/app/.../page.tsx`).
- `grep -rnE "useSearchParams|searchParams" frontend/src/app --include='*.tsx'`
  → `capture/page.tsx` (11/14/17 uses `use(searchParams)`),
  `visits/page.tsx` (3/12/16/17), `reset-password/confirm/page.tsx` (4/29/30/42).
- Present: `frontend/next.config.ts`, `frontend/src/proxy.ts`,
  `frontend/src/lib/proxy.ts`, `frontend/src/app/api/[...path]/route.ts`,
  `frontend/src/app/healthz/route.ts`,
  `backend/apps/exports/reports.py`, `backend/config/__init__.py`.
- Service/script defaults: `scripts/_backup_common.sh:36`
  `COMPOSE_DB_SERVICE="${COMPOSE_DB_SERVICE:-db}"`, line 37
  `COMPOSE_BACKEND_SERVICE="${COMPOSE_BACKEND_SERVICE:-backend}"`; defaults also
  documented in `scripts/backup.sh`, `scripts/restore.sh`,
  `scripts/restore_test.sh`; S24 tests assert `COMPOSE_BACKEND_SERVICE` default
  `backend` and reject invalid values
  (`backend/tests/security/test_s24_backup_restore.py:1306-1307,1400,1418`).
- ADRs present: `docs/decisions/0040-rooms-first-workflow.md`,
  `docs/decisions/0041-consolidation-owner-decisions.md`.
- Settings check: `backend/config/settings/base.py:78-92` still contains the
  historical SQLite fallback for base/development settings;
  `backend/config/settings/test.py:9-22` is now fail-closed PostgreSQL-only and
  rejects missing/SQLite URLs with the exact `make test-db-up` message/URL.
- Register checker: `scripts/check_register.py` now sets
  `PLAN_PATH = ROOT / "docs" / "CONSOLIDATION_IMPLEMENTATION_PLAN.md"`,
  `SECURITY_PATH = ROOT / "docs" / "SECURITY.md"`,
  `REGISTER_HEADING = "## 11.2 Security test register"`,
  `EXPECTED_IDS = S01..S26`, parses the full normalized rows (id, requirement,
  phase, order) and reports row-level drift against the `docs/SECURITY.md`
  mirror; deterministic self-tests cover mirror mismatch, requirement/phase
  cell drift and row-order drift. `make check-register` → `26/26 ids mapped,
  236 named test occurrence(s)`.
- CI workflows: `.github/workflows/ci.yml` only (no `release.yml` yet); 9 job
  keys observed: `lint-typecheck-layers`, `test-backend`, `test-frontend`,
  `schema-check`, `compose-check`, `e2e`, `security`, `integration`,
  `backup-restore` (grep regex `[a-z-]+` omitted digit-containing `e2e`; full
  file read confirms 9).
- Compose topology observed: base services `db`, `redis`, `backend`, `worker`,
  `worker-imports` (profile `imports`), `beat`, `frontend`, `clamav` (profile
  `scan`); base has no `ports:`; dev override publishes loopback
  `5433/6379/8000/3000` plus `mailpit` `8025/1025`; e2e publishes loopback
  `127.0.0.1:3000:3000`; test override has backend/worker/worker-imports/beat
  `config.settings.test` + `eicar_stub` and comment confirming PostgreSQL
  `DATABASE_URL` inherited from `compose.yaml`.
- Backup/S24 constraints observed unchanged: `scripts/backup.sh:3,230-231`
  never deletes/rotates and prints no secrets; `docs/BACKUP_AND_RECOVERY.md:30`
  additive/non-destructive; S24 tests pinned in
  `backend/tests/security/test_s24_backup_restore.py` (17 named occurrences).

### 8.4 PostgreSQL test DB guard (plan 0.6; observed)

- First `make test-db-up`:
  `test-db-up: creating pinned PostgreSQL container renovation-test-db (postgres:17.4-alpine)`
  then `test-db-up: ready (DATABASE_URL=postgres://postgres:postgres@127.0.0.1:55432/renovation_test)`.
- Re-run idempotence:
  `test-db-up: container renovation-test-db already running` then
  `test-db-up: ready (DATABASE_URL=postgres://postgres:postgres@127.0.0.1:55432/renovation_test)`;
  `docker inspect` → `/renovation-test-db image=postgres:17.4-alpine status=running health=healthy`.
- Fail-closed, no `DATABASE_URL`:
  `django.core.exceptions.ImproperlyConfigured: config.settings.test requires PostgreSQL; the SQLite local test fallback is closed for consolidation (ADR 0041 decision 4). Run `make test-db-up` and export DATABASE_URL=postgres://postgres:postgres@127.0.0.1:55432/renovation_test (or point DATABASE_URL at your PostgreSQL test database).` (exit 1).
- Fail-closed, `DATABASE_URL=sqlite:///tmp/x.db`:
  `ImproperlyConfigured: config.settings.test requires PostgreSQL; DATABASE_URL must use the postgres:// or postgresql:// scheme (SQLite is not supported; ADR 0041 decision 4). Run `make test-db-up` and export DATABASE_URL=postgres://postgres:postgres@127.0.0.1:55432/renovation_test.` (exit 1).
- `cd backend && uv run pytest tests/infra/test_check_register.py -q` → **11 passed** initially; **12 passed** after the review-fix self-tests (§8.6).
- `sh -n scripts/e2e.sh` → OK; `bash -n scripts/fresh_clone_test.sh` → OK.

### 8.5 Phase 0 gate results (exact observed, 2026-12-17)

| Command | Observed result |
|---|---|
| `make test-db-up` | **PASS** — ready/healthy `renovation-test-db` (`postgres:17.4-alpine`, loopback 55432) |
| `make check-register` | **PASS** — `check_register: OK - 26/26 ids mapped, 236 named test occurrence(s) across:` … (S01–S26 only) |
| `make test-infra` | **PASS** — `26 passed in 1.67s` (includes 4 new `test_test_db_settings.py` guards + 11 `test_check_register.py` self-tests) |
| `make layers` | **PASS** — `Analyzed 274 files, 675 dependencies.` / `Contracts: 2 kept, 0 broken.` (Phase 14 independence + layers KEPT) |
| `make schema-check` | **PASS** — exit 0, OpenAPI/frontend schema no diff (10 drf-spectacular naming warnings) |
| `make migrations-check` | **PASS** — `No changes detected` |
| `make check-production` | **PASS** — production-tagged check `System check identified no issues (0 silenced).`; deploy check `System check identified 13 issues (0 silenced).` (warnings only), exit 0 |
| `make compose-check` | **PASS** — `compose-check: docker compose config OK` |
| `make ci` | **PASS** exit 0 — log `/tmp/phase0_make_ci.log`; lint (ruff check/format, eslint 0 errors 1 pre-existing warning), typecheck (`mypy apps config` 286 files no issues, `tsc --noEmit`), layers 2 kept, backend `1897 passed, 2 skipped in 245.34s` on PostgreSQL, coverage `94.34%` overall (required 85%) + `99%` required paths (required 95%; measured files `services.py` 14, `selectors.py` 14, capabilities/scoping/checks 1 each), frontend `Test Files 25 passed (25)` / `Tests 188 passed (188)` / coverage `77.23%` lines (required 70%), schema-check no diff, compose-check OK, register 26/26/236, check-production clean, migrations-check `No changes detected`, security `result PASS` (`gitleaks 4 findings/4 high-critical`, `semgrep 0`, `pip-audit 0`, `npm-audit 0`, `trivy-fs 0`, image backend 17 high/critical + frontend 10 high/critical all allowlisted, `allowlist entries=14 matched=14 unused=0 errors=0`) |

**Not observed / unverified in this subtask:** GitHub CI (no commit/push;
Phase 0 uncommitted), `make e2e` (not in the Phase 0 gate list; no product/UI
change; changed `scripts/e2e.sh` guard syntax-checked only), full
`scripts/fresh_clone_test.sh` run (clones committed HEAD and cannot include
uncommitted Phase 0 changes). No gate, test or security check was weakened.

### 8.6 Phase 0 review blocking fixes and gate re-run (2026-12-17, observed)

- Register checker: `scripts/check_register.py` now requires exact normalized
  row equality (id, requirement, phase cells and row order) between the
  canonical plan table and the `docs/SECURITY.md` mirror and reports row-level
  drift; docstring/help/error text updated. Self-tests in
  `backend/tests/infra/test_check_register.py` no longer monkeypatch an
  unreachable branch and add deterministic requirement/phase cell drift and
  row-order drift cases (12 tests total).
- Legacy-tag documentation corrected to the observed local and remote refs
  `phase-15` → `deda1b1`, `v1.0.0-rc1` → `12e0902` (both untouched) in
  `AGENTS.md`, `.roo/rules/01-phase-protocol.md`, `docs/BLOCKERS.md`,
  `docs/HANDOVER.md`, `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`,
  `docs/consolidation/INVENTORY.md`, with an ADR 0041 addendum retaining the
  accepted decision text. `.github/workflows/` contains only `ci.yml`; no
  release workflow exists yet (Phase 3A must exclude both legacy tag names).
  Next published revision remains `v1.0.0-rc2`.
- Stale status markers removed from this inventory and reconciled with §8.1;
  `frontend/AGENTS.md` (generated by `next dev`) added to `.gitignore` and left
  untracked/unstaged.
- Observed commands (working tree; no commit/tag/push):

| Command | Observed result |
|---|---|
| `make test-db-up` | **PASS** — `test-db-up: container renovation-test-db already running`; ready PostgreSQL URL on loopback 55432 |
| `make check-register` | **PASS** — `check_register: OK - 26/26 ids mapped, 236 named test occurrence(s) across:` |
| `make test-infra` | **PASS** — `27 passed in 1.48s` |
| `make ci` | **PASS** exit 0 — backend `1898 passed, 2 skipped in 228.83s` on PostgreSQL; coverage `94.34%` overall (required 85%) and `99%` required paths; frontend `Test Files 25 passed (25)` / `Tests 188 passed (188)` / `77.23%` lines; ruff/eslint/mypy/tsc/layers/schema-check/compose-check/register/check-production/migrations-check/security all clean (`security: result PASS`, allowlist `14/14` matched, `0` unused/errors) |

A first `make ci` attempt after the review edits failed only at
`ruff format --check` (`backend/tests/infra/test_check_register.py` would be
reformatted); the file was reformatted and the full `make ci` re-ran to PASS
exit 0. No test, gate or security check was weakened.
