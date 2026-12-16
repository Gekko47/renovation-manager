# Phase 15 Plan Review — Hardening and Release Readiness

Reviewer: code-reviewer (expert review)  
Date: 2026-12-16  
Workspace: `/home/gekko/repos/renovation-manager`  
Scope: Phase 15 of [`docs/IMPLEMENTATION_PLAN.md`](../../docs/IMPLEMENTATION_PLAN.md:996), its referenced sections §0.3/§0.6/§11–§14/§16, and the actual repository state (files, tests, scripts, Compose, CI, settings, docs).

## 1. Verdict

**CONDITIONAL GO — the Phase 15 direction is right, but the plan is not ready to execute as-is. Release-blocking gaps exist across S23 production startup, S24 backup/restore, scanners, coverage gates, CI jobs, documentation and verification. Do not tag `v1.0.0-rc1` until items B1–B12 below are closed with observed evidence.**

The phase's high-level checklist in [`docs/IMPLEMENTATION_PLAN.md`](../../docs/IMPLEMENTATION_PLAN.md:996) is directionally correct and most earlier-phase deliverables are real; however, several Phase 15 items are currently **stubbed, partial or absent**, and some plan assumptions conflict with the repository's actual test/file locations. Starting implementation without the decisions in §8 will produce a green-looking release with hollow gates.

### Highest-priority findings

| Id | Severity | Finding | Evidence |
|---|---|---|---|
| B1 | Blocker | S23 is not enforced at process startup. Gunicorn does not run Django system checks; WSGI/Celery loaders run none; `/health/ready` only checks the media marker, not `SCAN_BACKEND`, `DEBUG`, secret or hosts. | [`backend/config/checks.py`](../../backend/config/checks.py:1), [`backend/config/wsgi.py`](../../backend/config/wsgi.py:1), [`backend/config/celery.py`](../../backend/config/celery.py:1), [`backend/Dockerfile`](../../backend/Dockerfile:21), [`backend/apps/core/views.py`](../../backend/apps/core/views.py:55) |
| B2 | Blocker | S24 is entirely absent: no `backup.sh`, `restore.sh`, `restore_test.sh`, no `verify_restore` command, no `test_s24_*`, no `verify_restore` CI job. | [`scripts/`](../../scripts) contains only [`e2e.sh`](../../scripts/e2e.sh) and [`preflight.sh`](../../scripts/preflight.sh); management commands found only in accounts/media; [`docs/PROGRESS.md`](../../docs/PROGRESS.md:334) |
| B3 | Blocker | Security scanners are stubs. `make security` runs only `pip-audit` and hides failure; CI `security` job only echoes; no gitleaks/semgrep/npm audit/trivy fs+image/SBOM; no `docs/security-allowlist.md`; no scan results in `docs/SECURITY.md`. | [`Makefile`](../../Makefile:73), [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml:104), [`docs/`](../../docs) listing |
| B4 | Blocker | `scripts/check_register.py` is missing and not wired into `make ci`; S24 has no named test; S20 has no test named `test_s20_…` (only a describe string); S23 named tests are partial. | [`Makefile`](../../Makefile:86), [`frontend/tests/unit/proxy.test.ts`](../../frontend/tests/unit/proxy.test.ts:13), [`backend/tests/security/test_phase4_media_security.py`](../../backend/tests/security/test_phase4_media_security.py:243) |
| B5 | Blocker | §13 coverage gates are not enforced: no `--cov`/`--cov-fail-under` in `make test-backend`, no per-path 95% check, no frontend coverage script/provider/thresholds. | [`Makefile`](../../Makefile:53), [`backend/pyproject.toml`](../../backend/pyproject.toml:78), [`frontend/vitest.config.ts`](../../frontend/vitest.config.ts:5), [`frontend/package.json`](../../frontend/package.json:8) |
| B6 | High | CI `e2e`, `security` and `integration` jobs are echo stubs; no coverage report in `test-backend`; no `manage.py check --deploy` step; no restore-test job. | [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml:62), [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml:100) |
| B7 | High | Required docs are missing or stale: `README.md` says Phase 0 only; no `DEPLOYMENT.md`, `BACKUP_AND_RECOVERY.md`, `OPERATIONS.md`, `HANDOVER.md`, `security-allowlist.md`; `TESTING.md` has no keyboard notes; `SECURITY.md` lacks scan results/data-protection defaults. | [`README.md`](../../README.md:7), [`docs/`](../../docs) listing, [`docs/TESTING.md`](../../docs/TESTING.md:1), [`docs/SECURITY.md`](../../docs/SECURITY.md:1) |
| B8 | High | Operator commands `seed_demo` and `anonymise_user` are missing; `verify_restore` missing; `seed_demo` is required by the fresh-clone test, S24 seeded restore and docs. | [`docs/IMPLEMENTATION_PLAN.md`](../../docs/IMPLEMENTATION_PLAN.md:572), [`docs/IMPLEMENTATION_PLAN.md`](../../docs/IMPLEMENTATION_PLAN.md:1002), command inventory in [`backend/apps`](../../backend/apps) |
| B9 | High | Query-count tests do not meet §15: fixtures are 3–25 rows, not 1,000; several list endpoints have no query-count test at all. | [`backend/apps/requirements/tests/test_requirements.py`](../../backend/apps/requirements/tests/test_requirements.py:345), [`backend/apps/suppliers/tests/test_suppliers.py`](../../backend/apps/suppliers/tests/test_suppliers.py:405), [`backend/apps/purchasing/tests/test_purchasing.py`](../../backend/apps/purchasing/tests/test_purchasing.py:776) |
| B10 | High | S22 final review is incomplete: worker/beat/worker-imports lack healthchecks; db/redis/clamav non-root posture is unaddressed; S22 test asserts only part of §12.1 and the Docker-render test only checks exit code. | [`compose.yaml`](../../compose.yaml:74), [`backend/tests/infra/test_compose_render.py`](../../backend/tests/infra/test_compose_render.py:21), [`backend/tests/infra/test_compose_render.py`](../../backend/tests/infra/test_compose_render.py:121) |
| B11 | High | `deploy/examples/env.production.example` uses a 50+ char secret placeholder not in `PLACEHOLDERS`; if production checks ever run, copying the example could pass the weak-secret check. | [`deploy/examples/env.production.example`](../../deploy/examples/env.production.example:4), [`backend/config/checks.py`](../../backend/config/checks.py:13) |
| B12 | High | Fresh-clone verification, axe sweep on every route, final report/tag `v1.0.0-rc1`, and observed CI-green evidence are not present/recorded; `docs/PROGRESS.md` says Phase 14 was not pushed and GitHub-green not claimed. | [`docs/PROGRESS.md`](../../docs/PROGRESS.md:334), [`frontend/src/app`](../../frontend/src/app) routes, [`frontend/tests/e2e`](../../frontend/tests/e2e) |
| B13 | Medium | `verify_media --write-manifest` omits asset path and writes the manifest inside `MEDIA_ROOT`; `storage_check` checks writability only (no marker/free space). | [`backend/apps/media/management/commands/verify_media.py`](../../backend/apps/media/management/commands/verify_media.py:16), [`backend/apps/media/management/commands/storage_check.py`](../../backend/apps/media/management/commands/storage_check.py:13) |
| B14 | Medium | `check_register.py` scope must account for real test locations: S25 lives in `backend/apps/imports/tests/`, not `backend/tests/security/`; S20 is in `frontend/tests/unit/`, not `frontend/tests/e2e/`; plan §11.2's stated locations do not match the tree. | [`backend/apps/imports/tests/test_s25_safe_http.py`](../../backend/apps/imports/tests/test_s25_safe_http.py:375), [`frontend/tests/unit/proxy.test.ts`](../../frontend/tests/unit/proxy.test.ts:13), [`docs/IMPLEMENTATION_PLAN.md`](../../docs/IMPLEMENTATION_PLAN.md:714) |

---

## 2. Requirement Map (§15/§16 and referenced sections)

| Requirement (plan ref) | Current repo state | Status | Required action / acceptance |
|---|---|---|---|
| Run every suite; `make ci` green + CI green (§15, §16) | `make ci` runs lint/types/layers/backend/frontend/schema/compose/infra; `make e2e` exists; CI real jobs 1–5 only; coverage/scanners/security/e2e/integration not real. | **Partial** | Enable real CI jobs (B6), run `make ci`, `make e2e`, `make security`, restore test, `makemigrations --check`, `make layers`, `check_register`, production check; observe CI green on the release commit. |
| Scanners: gitleaks, semgrep, pip-audit, npm audit, trivy fs+image, SBOM; high/critical fail or allowlist with reason+date; results in SECURITY (§12.4, §15) | Makefile `security` only pip-audit with `2>/dev/null \|\| echo skipped`; CI security echo; no allowlist file; no results section. | **Missing** | Implement `make security` (CI fails on missing tools, local skips with clear message only outside CI), CI job, `docs/security-allowlist.md`, scan results in `docs/SECURITY.md`; include SBOM artifact. |
| `scripts/check_register.py` in `make ci`; fail if S-id in §11.2 has no named test (S25/S26 exempt only if Phase 14 skipped under its rule) (§15, §11.2) | Script absent; Makefile has no target; S24 missing test; S20 lacks named test; S23 partial. | **Missing** | Add script and Make target, include in `make ci`/CI; fix S20 naming; add S24 named test; scan all test locations (see §3/§14). Since Phase 14 is done, require S25/S26. |
| Query-count tests on every list endpoint with 1,000 seeded rows (§15) | Only a subset of lists have bounds; fixtures 3–25 rows; several list routes untested (see §5). | **Partial / below requirement** | Add shared 1,000-row bulk fixture helper and coverage for every list endpoint; assert constant query count; keep tests in `make ci`. |
| Final Compose review against S22; production startup test for S23; fresh-clone `git clone → make setup → make up → seed_demo → e2e` (§15, §12.1, §16) | Compose base has no ports and app hardening anchor; `worker`/`beat`/`worker-imports` lack healthchecks; db/redis/clamav non-root not reviewed; S22 test partial; S23 not enforced at startup; `seed_demo` absent; no fresh-clone script/test. | **Partial for S22; Missing/partial for S23/fresh clone** | Update Compose/tests (B10), implement startup enforcement (B1), add `seed_demo`, fresh-clone script/run with observed result. |
| Backup scripts and S24 verified in CI (`restore_test.sh`, `verify_restore`; `backup.sh` never deletes; `restore.sh` empty-target only; `storage_check`, `media_audit`, `verify_media` work) (§15, §14.1) | All three scripts absent; `verify_restore` absent; `storage_check`/`verify_media` incomplete vs §14.1; no S24 test/CI job; `media_audit` exists. | **Missing** | Implement scripts/commands/tests; extend manifest path/size/sha256 and output; add CI restore job on real PostgreSQL with seeded data; named `test_s24_*`. |
| Complete `README.md`, `DEPLOYMENT.md`, `BACKUP_AND_RECOVERY.md`, `OPERATIONS.md`, `HANDOVER.md`, `EXTENDING.md`; verify every command (§15, §14.2) | `README.md` stale (Phase 0 only); four required docs absent; `EXTENDING.md` exists but verify/complete; `SECURITY.md` missing final scan results and data-protection defaults. | **Missing/stale** | Write/update docs, run every command, record evidence; no real hostnames/secrets; operator-only steps in HANDOVER. |
| Accessibility sweep with axe on every route; keyboard walkthrough notes in `docs/TESTING.md` (§15) | 14 e2e specs include axe checks, covering main journeys, but no systematic every-route sweep; `docs/TESTING.md` contains no keyboard notes. | **Partial** | Add route-enumerated axe sweep (desktop + 360/390 px) for every screen in `frontend/src/app`; add keyboard walkthrough notes; fix violations. |
| Write final report in `docs/PROGRESS.md` (built, deviations/ADRs, limitations, blockers, operator actions); tag `v1.0.0-rc1` (§15) | PROGRESS has Phase 14 done; no Phase 15 task list/report; tag does not exist; PROGRESS says tags not pushed and GitHub-green not claimed for Phase 13/14. | **Missing** | Add Phase 15 task list now, final report after gates, update CHANGELOG, reconcile CI evidence, decide `phase-15` vs `v1.0.0-rc1` tagging (ADR), tag release. |
| §16 Definition of done: all gates; no registration; owner/editor/builder flow; suppliers/visits; options/offers/prices; decisions/concurrency; media; budgets; purchasing; revisions; external sweeps; S01–S24 pass; hardened Compose/fail-closed; backup/restore; docs; HANDOVER; limitations | Core features and S01–S23 mostly implemented; S24 missing; S23 startup missing; S22 partial; docs/backup/handover missing; `anonymise_user`/`seed_demo` missing; real ClamAV never exercised (BLOCKERS). | **Partial** | Re-check every §16 box after workstream; resolve or document each limitation/blocker honestly; do not check boxes unverified. |
| §11.1 threat controls: secret leakage (gitleaks), data loss (backup/verify), container breakout (S22) | Secret leakage scanner missing; backup/restore missing; container checks partial; SSRF/history/media controls implemented. | **Partial** | Close gaps via B2/B3/B10; map results in SECURITY. |
| §12.1 Dockerfiles/Compose: multi-stage, pinned tags, non-root, no secrets, `.dockerignore`, shared hardening, healthchecks, `depends_on: service_healthy` | Dockerfiles multi-stage/pinned/non-root; per-context `.dockerignore` present; Compose no ports/app hardening; `worker`/`beat`/`worker-imports` missing healthchecks; db/redis/clamav user posture unaddressed. | **Partial** | Add/verify healthchecks and non-root review; record ADR where official images need capabilities; extend S22 tests. |
| §12.2 scripts and make targets: `backup.sh`, `restore.sh`, `restore_test.sh`; `security` skips locally never CI | Scripts absent; `security` target stub and swallows errors; `ci` recipe excludes security/check_register. | **Missing/partial** | Add scripts, Make targets; make `ci` include check_register/coverage; pure CI semantics for security. |
| §12.3 config/checks run at startup in production and `manage.py check --deploy` in CI | Checks exist E001–E011; not run at gunicorn/celery startup; `production.py` forces DEBUG False; CI has no deploy-check step; production example secret placeholder gap. | **Partial / broken at runtime** | Enforce startup check (B1), add CI prod check, fix placeholder, extend tests. |
| §12.4 CI jobs 1–8 | Jobs 1–5 implemented (`lint`, `test-backend`, `test-frontend`, `schema-check`, `compose-check`); job 2 missing coverage; jobs 6–8 echo stubs. | **Partial** | Make e2e/security/integration real; add restore/check_register/coverage; see B6. |
| §13 testing strategy/coverage gates | pytest/vitest/Playwright/axe/factories exist; coverage config partial; SQLite local fallback ADR 0005; 1000-row query tests missing. | **Partial** | Enforce backend 85/95 and frontend 70; add coverage reports in CI; don't lower gates. |
| §14.1 ops commands/logging | Structured JSON logs + redaction filter implemented/tests; `storage_check`, `media_audit`, `verify_media` exist but incomplete; `verify_restore` absent; operator commands missing `seed_demo`/`anonymise_user`. | **Partial** | Complete commands/manifest/verify_restore; add tests/docs. |
| §14.2 operator docs and data-protection defaults | Four docs missing; README stale; SECURITY lacks data-protection defaults and scan results; `HANDOVER.md` absent (explicitly noted in PROGRESS). | **Missing** | Write docs; include data-protection defaults in SECURITY; verify commands. |

---

## 3. Security Register S01–S26 Map

Canonical register: [`docs/IMPLEMENTATION_PLAN.md`](../../docs/IMPLEMENTATION_PLAN.md:712) §11.2 and [`docs/SECURITY.md`](../../docs/SECURITY.md:25). Named-test convention is `test_sNN_…` in backend tests or frontend tests (`docs/IMPLEMENTATION_PLAN.md:714`).

| S-id | Named test(s) today | Status / gap | Phase 15 action |
|---|---|---|---|
| S01 | [`test_auth_flow.py`](../../backend/apps/accounts/tests/test_auth_flow.py:39) (`test_s01_public_endpoint_set_exact`, anon 401) | Present | Keep; ensure public registry still exact after Phase 14. |
| S02 | Many app tests (`projects`, `products`, `suppliers`, `visits`, `purchasing`, `budgets`, `decisions`, `comments`, `exports`) + matrix | Present | Keep. |
| S03 | [`test_visibility_guard.py`](../../backend/tests/security/test_visibility_guard.py:64) + app tests | Present | Keep. |
| S04 | [`test_permission_matrix.py`](../../backend/tests/security/test_permission_matrix.py:3034) and discovery tests line 452/3049/3064 | Present (100% route template coverage claimed) | Re-run after Phase 15; ensure no new routes missed. |
| S05 | [`test_visibility_guard.py`](../../backend/tests/security/test_visibility_guard.py:48), [`test_s05_full_sweep.py`](../../backend/tests/security/test_s05_full_sweep.py:377), response/media/app tests | Present | Keep; re-run after any field/view changes. |
| S06 | [`test_auth_flow.py`](../../backend/apps/accounts/tests/test_auth_flow.py:209), [`test_invitations.py`](../../backend/apps/projects/tests/test_invitations.py:140) | Present | Keep. |
| S07 | [`test_auth_flow.py`](../../backend/apps/accounts/tests/test_auth_flow.py:291) | Present | Keep. |
| S08 | [`test_auth_flow.py`](../../backend/apps/accounts/tests/test_auth_flow.py:409) | **Partial** — named test covers login throttle parity; confirm/add named coverage for MFA/reset/invitation throttle as required by register wording | Audit and extend named tests if not already covered under non-`s08` tests. |
| S09 | [`test_invitations.py`](../../backend/apps/projects/tests/test_invitations.py:56) | Present | Keep. |
| S10 | [`test_projects.py`](../../backend/apps/projects/tests/test_projects.py:164), media test [`test_phase4_media_security.py`](../../backend/tests/security/test_phase4_media_security.py:175) | Present | Keep. |
| S11–S14 | [`test_media_pipeline.py`](../../backend/tests/media/test_media_pipeline.py:125) and [`test_phase4_media_security.py`](../../backend/tests/security/test_phase4_media_security.py:40) | Present | Keep; real-ClamAV integration remains a documented blocker ([`BLOCKERS.md`](../../docs/BLOCKERS.md:18)). |
| S15 | Many app security tests (e.g., [`test_products.py`](../../backend/apps/products/tests/test_products.py:538)) | Present | Keep. |
| S16 | [`test_decisions.py`](../../backend/apps/decisions/tests/test_decisions.py:783), [`test_purchasing.py`](../../backend/apps/purchasing/tests/test_purchasing.py:843), [`test_membership_expiry.py`](../../backend/apps/projects/tests/test_membership_expiry.py:308) | Present (PG-backed; SQLite skips honestly) | Keep; CI PostgreSQL must run them. |
| S17 | [`test_purchasing.py`](../../backend/apps/purchasing/tests/test_purchasing.py:303), [`test_exports.py`](../../backend/apps/exports/tests/test_exports.py:197) | Present | Keep. |
| S18 | [`test_projects.py`](../../backend/apps/projects/tests/test_projects.py:200), [`test_exports.py`](../../backend/apps/exports/tests/test_exports.py:216) | Present | Keep. |
| S19 | [`test_exports_security.py`](../../backend/apps/exports/tests/test_exports_security.py:210) | Present | Keep. |
| S20 | **No `test_s20_…` function/title.** Only `describe("S20 frontend proxy", …)` in [`proxy.test.ts`](../../frontend/tests/unit/proxy.test.ts:13) | **Naming gap** — `check_register.py` per convention will fail | Add explicitly named test (e.g. `it("test_s20_proxy_only_api_v1_and_strips_headers", …)` or equivalent) and include `frontend/tests/unit` in discovery. |
| S21 | [`test_logging_redaction.py`](../../backend/apps/core/tests/test_logging_redaction.py:8), [`test_auth_flow.py`](../../backend/apps/accounts/tests/test_auth_flow.py:423), [`test_password_reset.py`](../../backend/apps/accounts/tests/test_password_reset.py:160), media test line 206 | Present | Keep; scanner results (gitleaks) complement. |
| S22 | [`test_compose_render.py`](../../backend/tests/infra/test_compose_render.py:21) (`test_s22_compose_no_published_ports_and_hardened`), line 80 (`test_s22_compose_url_import_env_defaults_and_dev_override`), line 121 (`test_s22_compose_config_when_docker_available`) | **Partial** — assertions cover ports/privileged/host-net/socket/app cap_drop/read_only/no-new-privileges for some services; missing pids/mem/cpu/tmpfs/healthcheck/depends_on/worker-imports healthchecks; rendered JSON test only asserts exit 0; db/redis/clamav posture not reviewed | Extend tests to assert all §12.1 invariants and rendered JSON; fix Compose healthchecks/non-root review; record ADR for any deviation. |
| S23 | [`test_phase4_media_security.py`](../../backend/tests/security/test_phase4_media_security.py:243) (`test_s23_production_checks_refuse_stub_and_missing_marker`, line 254 health ready marker only); [`test_auth_flow.py`](../../backend/apps/accounts/tests/test_auth_flow.py:434) (`test_s23_settings_portion_and_prod_checks`) | **Partial** — valid-env assertions do not prove DEBUG/weak secret/`*` hosts fail; no startup-refusal test; no runtime enforcement (B1) | Add per-condition named tests + startup test; enforce checks at gunicorn/worker startup; CI production check; fix production example placeholder. |
| S24 | **None** | **Missing** | Implement `backup.sh`, `restore.sh`, `restore_test.sh`, `verify_restore`, `test_s24_*`, CI restore job; see §7. |
| S25 | [`test_s25_safe_http.py`](../../backend/apps/imports/tests/test_s25_safe_http.py:375) (141 tests) | Present — but located in `backend/apps/imports/tests/`, not `backend/tests/security/` | `check_register.py` must scan app test packages; no exemption needed because Phase 14 completed. |
| S26 | [`test_s26_url_import.py`](../../backend/tests/security/test_s26_url_import.py:103) (54 tests) | Present | Keep; no exemption needed. |

### `scripts/check_register.py` requirements

1. Parse S-ids from the canonical §11.2 table in [`docs/IMPLEMENTATION_PLAN.md`](../../docs/IMPLEMENTATION_PLAN.md:712) (or [`docs/SECURITY.md`](../../docs/SECURITY.md:25) with a consistency check against the plan). Fail if parsing yields an unexpected count (currently 26).
2. Discover test names across:
   - `backend/tests/**/*.py` (security, infra, media, apps? no — app tests follow below);
   - `backend/apps/*/tests/**/*.py` (because S02/S03/S05/S25 etc. live there);
   - `frontend/tests/**/*.{ts,tsx}` including unit and e2e (because S20 is a unit test);
   - exclude `.venv`, `node_modules`, caches, generated files.
3. Match `test_s(\d{2})_` in Python test function definitions and frontend test/describe titles (or require literal `test_sNN_` per §11.2); report every missing S-id with file-search diagnostics and exit non-zero.
4. Exemption for S25/S26 only if an explicit `--phase14-skipped` flag/condition is passed; **do not** pass it now because Phase 14 is implemented (ADR 0027).
5. Add `make check-register` (e.g., `python3 scripts/check_register.py`) and include it in `make ci`; call via CI (`make ci`/a make target, per ADR 0008).
6. Fix S20 test naming (and consider adding a test name for S23 startup/S24); ensure every S-id truly has a **named** test, not only a describe label.

---

## 4. Coverage Gates Review (§13)

Plan requirement: backend ≥85% overall and ≥95% for `services.py`, `selectors.py` and permission code; frontend ≥70%; do not lower a gate to pass ([`docs/IMPLEMENTATION_PLAN.md`](../../docs/IMPLEMENTATION_PLAN.md:805)).

Current state:
- [`backend/pyproject.toml`](../../backend/pyproject.toml:78) configures only `[tool.coverage.run]` (`source = ["apps", "config"]`, omitting migrations/tests) — no `fail_under`, no report thresholds.
- [`Makefile`](../../Makefile:53) runs `pytest -q`; no `--cov`, `--cov-report`, or fail-under.
- [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml:61) runs `make test-backend` and has a comment `# coverage gate deferred Phase 0 (ADR 0004)`.
- [`frontend/vitest.config.ts`](../../frontend/vitest.config.ts:5) has no `coverage` section; [`frontend/package.json`](../../frontend/package.json:35) has no coverage provider in devDependencies; `test-frontend` is `vitest run` with no `--coverage`.
- ADR 0004 ([`docs/decisions/0004-phase0-ci-gate-scoping.md`](../../docs/decisions/0004-phase0-ci-gate-scoping.md:3)) explicitly defers coverage; Phase 15 supersedes that deferral.

Required changes:
1. **Backend overall gate:** run `pytest` with `--cov=apps --cov=config --cov-report=term-missing --cov-report=xml` (or coverage config) and enforce `fail_under = 85` in `[tool.coverage.report]`/CLI. Ensure migrations/tests omitted as now.
2. **Per-path ≥95%:** coverage.py does not natively support per-pattern thresholds; enforce with a small script/Make target running `coverage report --include='*/services.py,*/selectors.py,*/permissions.py,*/capabilities.py,*/scoping.py' --fail-under=95` (define "permission code" explicitly; likely `projects/capabilities.py`, `projects/scoping.py`, `projects/checks.py`, and any `permissions.py`/auth permission helpers — record in ADR). Ensure the check fails if include patterns match no files.
3. **Frontend ≥70%:** add `@vitest/coverage-v8` (or chosen provider) in devDependencies, update `package-lock.json` via npm, configure `test.coverage` with thresholds (`lines`/statements/functions/branches as decided; at minimum lines ≥70) and run `vitest run --coverage` in `make test-frontend` (or a dedicated `coverage-frontend` target included in `ci`). New dependency needs a commit-message reason per §0.4 rule 6 and an ADR/report note.
4. **CI:** `test-backend` reports coverage; `test-frontend` runs coverage; no `ADR 0004` deferral comment; failures block the job.
5. **Baseline first:** measure actual coverage before setting enforcement; if below thresholds, add meaningful tests — never lower the gate or exclude production modules to pass.

Acceptance: `make ci` (and CI) fails if backend overall <85%, services/selectors/permission code <95%, or frontend <70%; observed percentages recorded in `docs/TESTING.md`/`docs/PROGRESS.md` (report-only until enforced, then enforced).

---

## 5. Query-Count / N+1 Review (§15)

Plan requirement: query-count tests on **every list endpoint** with **1,000 seeded rows** (no N+1) ([`docs/IMPLEMENTATION_PLAN.md`](../../docs/IMPLEMENTATION_PLAN.md:1001)).

Current named/counted bounds observed:
- [`test_requirements.py`](../../backend/apps/requirements/tests/test_requirements.py:345) — 5 rows, bound ≤12; dashboard bound at line 444.
- [`test_suppliers.py`](../../backend/apps/suppliers/tests/test_suppliers.py:405) — 25 rows, bound ≤10.
- [`test_products.py`](../../backend/apps/products/tests/test_products.py:746) — 10 rows; draft list line 1180 — 10 rows.
- [`test_purchasing.py`](../../backend/apps/purchasing/tests/test_purchasing.py:776) — 3 rows.
- [`test_budgets.py`](../../backend/apps/budgets/tests/test_budgets.py:876) and line 889 — 5 rows (summary, not list).
- [`test_visits.py`](../../backend/apps/visits/tests/test_visits.py:491) — 10 rows.
- [`test_comments.py`](../../backend/apps/comments/tests/test_comments.py:306) and [`test_decisions.py`](../../backend/apps/decisions/tests/test_decisions.py:668) / line 697 — small fixtures.
- [`test_media_unassigned.py`](../../backend/tests/media/test_media_unassigned.py:66) and media pipeline — small fixtures.

List endpoints inventory (from URL modules/viewsets) needing explicit 1,000-row coverage:
`GET /projects/` (Project list), members list, invitations list, audit-events list, categories list, rooms list, requirements list, assets list, suppliers list, branches list, options list (incl. filters/`is_draft`/`include_rejected`), offers list, prices list, visits list, visit actions list, decisions list, comments list, purchase-orders list, approved-items list, deliveries list, budget allocations list, schedule-revisions list, import-jobs list. Also verify group/aggregation endpoints (dashboard, budget summary, comparison, reports, timeline) are bounded; they are not "list" but must not N+1.

Risks / gaps:
- Existing fixtures are far below 1,000 rows; an N+1 that scales linearly with page rows (page size default 50/max 200) may still be masked by small fixtures if a serializer issues per-row queries; 1,000 seeded rows is required by plan.
- Several list endpoints have no query-count test at all (e.g., projects, members, invitations, audit events, categories, rooms, offers, prices, assets, deliveries, revisions, import jobs, visit actions).
- 1,000-row tests increase runtime; use `bulk_create`/minimal factories (not ORM service calls per row), share a helper (e.g., `backend/tests/helpers/query_count.py`), and keep them in normal `test-backend` (not skipped). Avoid sharing test DB state across tests; use `CaptureQueriesContext` and assert constant bounds.
- Include at least internal owner; optionally external visibility variants where visibility filtering could add N+1. Add a meta-test or registry mapping each list route to an existing query-count test to prevent drift.

Acceptance: every list endpoint has a query-count test seeded with 1,000 rows (or a documented, justified equivalent for non-DB list endpoints), asserts a constant bound independent of row count, passes in `make ci`, and runtime remains acceptable for CI timeout.

---

## 6. Compose S22 and Production Startup S23 Review

### S22 (`compose.yaml` vs §12.1)
Current positives: no `ports:` in base; `private` network internal; `worker-imports` profile `imports`, private+egress, no media volume, no ports; app hardening anchor (`read_only`, `cap_drop: ALL`, `no-new-privileges`, tmpfs `/tmp`, pids/mem/cpu, restart); backend/frontend healthchecks; clamav profile `scan`, private, read-only, healthcheck; base render test exists.

Gaps/findings:
1. **Healthchecks missing** for `worker`, `beat`, `worker-imports` ([`compose.yaml`](../../compose.yaml:74), lines 101–110, 87–99); §12.1 lists healthcheck as part of application-service hardening. Decide and implement a meaningful healthcheck (e.g., Celery `inspect ping`/process check; if a service cannot be healthchecked without a broker or side effects, record a reasoned ADR and make the S22 test assert the documented exception).
2. **db/redis/clamav non-root posture** ([`compose.yaml`](../../compose.yaml:30)): §12.1 says official postgres/redis/clamav images run non-root where the image supports it; if extra capabilities are needed, add only the proven minimum and record ADR. Currently db/redis have no `user:` and no capability/read-only review; clamav has `read_only`/cap_drop but no `user:`. Review and either harden or ADR.
3. **S22 test coverage is partial:** [`test_compose_render.py`](../../backend/tests/infra/test_compose_render.py:21) asserts ports/privileged/host-net/socket and app cap_drop/read_only/no-new-privileges for `frontend/backend/worker/beat`, plus worker-imports/clamav snippets, but does not assert `pids_limit`/`mem_limit`/`cpus`/`tmpfs`/`restart`/healthcheck/`depends_on` conditions, nor all app services uniformly. Extend.
4. **Docker-render test only checks exit code** ([`test_compose_render.py`](../../backend/tests/infra/test_compose_render.py:121)); assert the rendered JSON invariants (no published ports, hardened service fields, resolved env defaults) as well as exit 0.
5. Keep `compose.dev.yaml`/`compose.test.yaml`/`compose.e2e.yaml` localhost/loopback ports only; `compose.e2e.yaml` sets `private.internal: false` only for the test stack; ensure S22 test ensures base remains internal.

### S23 (production startup fail-closed)
Current checks in [`backend/config/checks.py`](../../backend/config/checks.py:16) cover `DEBUG`, `SECRET_KEY` length/placeholder, `ALLOWED_HOSTS`, `PUBLIC_APP_URL`, `DATABASE_URL`, `REDIS_URL`, CSRF/cookie secure flags, media marker and `SCAN_BACKEND`; registration is via Django system checks.

Critical gaps:
- **Checks are never run at startup.** [`backend/Dockerfile`](../../backend/Dockerfile:21) starts `gunicorn config.wsgi:application`; [`backend/config/wsgi.py`](../../backend/config/wsgi.py:1) calls `get_wsgi_application()` only; [`backend/config/celery.py`](../../backend/config/celery.py:1) loads Celery only; the docstring in [`config/checks.py`](../../backend/config/checks.py:1) explicitly notes gunicorn does not run Django checks. The same applies to worker/beat and `worker-imports`.
- **`/health/ready` is not a substitute:** [`backend/apps/core/views.py`](../../backend/apps/core/views.py:55) checks the media marker only when `APP_ENV=production`; `_ready_response` combines DB/Redis/marker, not `SCAN_BACKEND`, `DEBUG`, secret strength or allowed hosts. A misconfigured production backend can start and serve (with stub scanner or weak secret) and still report ready.
- **`DEBUG` check nuance:** [`backend/config/settings/production.py`](../../backend/config/settings/production.py:3) hard-codes `DEBUG = False`, so `production_checks` E001 is only reachable if someone uses `config.settings.base` with `APP_ENV=production`; tests should cover both settings module behavior and the check function.
- **Named S23 tests are partial:** [`test_phase4_media_security.py`](../../backend/tests/security/test_phase4_media_security.py:243) asserts E010/E011 only; [`test_auth_flow.py`](../../backend/apps/accounts/tests/test_auth_flow.py:434) asserts E007–E009 fire and E001–E006 do not fire for a valid config; neither asserts each S23 failure condition (`DEBUG`, missing/weak/placeholder secret, empty/`*` hosts, stub scanner, missing marker, missing DB/Redis URL) causes failure.
- **Production example placeholder gap:** [`deploy/examples/env.production.example`](../../deploy/examples/env.production.example:4) contains `replace-with-at-least-50-random-characters-value-here-0000`, which is ≥50 chars and not in `PLACEHOLDERS` ([`config/checks.py`](../../backend/config/checks.py:13)); add it to the rejected placeholders (or use a caught placeholder).
- **Conflicting claim:** [`docs/PROGRESS.md`](../../docs/PROGRESS.md:374) notes production startup does not run the capability-map system check and defers it to Phase 15. The startup mechanism should run the project's system checks (at least the `production` tag and capability-map check) so this is closed.

Required:
1. Choose and implement a fail-closed startup gate executed by backend, worker, beat (and worker-imports): e.g., a backend entrypoint invoked by Dockerfile/compose commands that runs `manage.py check --tag production` (and capability-map check) before `exec gunicorn/celery`, plus/or settings/WSGI/Celery startup guard. Ensure dev/test/e2e remain green and no secret values are printed.
2. Extend `production_checks` if needed so every S23 condition is covered and fails closed; add production-example placeholder to denied placeholders.
3. Add named `test_s23_*` tests for every condition and a startup-refusal test (subprocess/check command or equivalent) proving non-zero exit; keep healthy production config passing.
4. Run `manage.py check --deploy` (or the documented production check) in CI per §12.3 via a `make` target; record behavior if Django's deploy warnings need a defined `--fail-level`/tag.

Acceptance: production processes refuse to start under each S23-bad configuration; `/health/ready` remains consistent; tests are named `test_s23_*`; CI runs the check; ADR records mechanism/decisions.

---

## 7. Backup / Restore S24 and Operations Commands (§14.1)

Missing deliverables:
- `scripts/backup.sh`, `scripts/restore.sh`, `scripts/restore_test.sh` (only [`e2e.sh`](../../scripts/e2e.sh) and [`preflight.sh`](../../scripts/preflight.sh) exist).
- `manage.py verify_restore` (not in command inventory; [`docs/IMPLEMENTATION_PLAN.md`](../../docs/IMPLEMENTATION_PLAN.md:816)).
- Named `test_s24_*` (none).
- CI restore job (`restore_test.sh` + `verify_restore` on seeded data; §15, §16).
- `docs/BACKUP_AND_RECOVERY.md` and `docs/OPERATIONS.md` absent ([`docs/`](../../docs) listing).

Current command gaps:
- [`verify_media.py`](../../backend/apps/media/management/commands/verify_media.py:16) supports `--write-manifest`, but manifest entries contain only `{id, sha256, size_bytes}` (line 29), lacking asset path/storage key; it writes `media-manifest.json` into `MEDIA_ROOT` (lines 47–51), not to a caller-supplied backup directory. §14.1 requires path, size, sha256 for every ready asset. Add path/storage key (and consider display/thumbnail if restore validation requires them), optional output path, and tests.
- [`storage_check.py`](../../backend/apps/media/management/commands/storage_check.py:13) checks writability via probe only; §14.1 says marker, writability, free space. Add marker/free-space checks and clear failure exit.
- [`media_audit.py`](../../backend/apps/media/management/commands/media_audit.py:11) exists (report-only; verify it in Phase 15 tests/docs).
- [`init_media_marker.py`](../../backend/apps/media/management/commands/init_media_marker.py:10) exists.

Design/acceptance requirements:
1. **`backup.sh`:** `set -eu`, quote all paths, create `$BACKUP_DIR` if needed without deleting anything; `pg_dump -Fc` to `$BACKUP_DIR/db-<UTC timestamp>.dump`; produce media manifest via `manage.py verify_media --write-manifest` (path/size/sha256) and place it in `$BACKUP_DIR`; record row-count summary (format defined in ADR, see §8); print an explicit reminder that media bytes copy/offsite is the operator's job; never delete dump/manifest/media; fail non-zero on any step; no secrets printed.
2. **`restore.sh`:** restore a dump into a **named, empty** target database; detect non-empty target and refuse unless `--force`; safe apply (`pg_restore`); no assumptions about dropping a production database; clear error/usage; test behavior for non-empty/empty target.
3. **`restore_test.sh`:** create a uniquely named scratch database; restore the latest (or specified) dump; run `manage.py verify_restore` (migrations at head, row counts against recorded summary, every manifest file present with matching checksum when media directory supplied); always drop **only** the scratch database (trap; never the source/target production DB); pass on seeded data; fail non-zero on mismatch; no secrets in logs.
4. **`verify_restore`:** documented args (summary file, manifest file, optional media directory), checks migrations at head (`MigrationRecorder`), key row counts against recorded summary, manifest path existence + size/sha256 when media dir supplied; clear failures; unit/integration tests.
5. **CI:** add a restore job on real PostgreSQL (service) with seeded demo data (see `seed_demo` below) and a media fixture/manifest; run `backup.sh`/`restore_test.sh` (or script equivalents) and `verify_restore`; S24 named test in CI; local SQLite skip must be honest (ADR 0005) and not claim PG verification.
6. **Docs/tests:** verify every command in `BACKUP_AND_RECOVERY.md` and `OPERATIONS.md` actually works; include operator retention/RPO/RTO suggestions and key custody per §14.2.

---

## 8. Fresh Clone, Axe/Keyboard, Documentation, Scanners, Release Tag

### Fresh clone (§15)
Required sequence: `git clone` → `make setup` → `make up` → `seed_demo` → e2e. Currently impossible because `seed_demo` is absent ([`docs/IMPLEMENTATION_PLAN.md`](../../docs/IMPLEMENTATION_PLAN.md:572)) and `make up` is foreground ([`Makefile`](../../Makefile:32)). Define a script (e.g., `scripts/fresh_clone_test.sh`) or documented procedure/ADR that:
- clones the release commit into a temp directory (no `.tools`, no `.env`), runs `make setup` (uses `.env.example` placeholders; dev settings),
- starts a stack non-interactively (`docker compose ... up -d` or script equivalent), waits for health, runs `seed_demo` (must refuse outside development/test),
- runs e2e against the appropriate stack/base URL, cleans up without masking failures (follow [`scripts/e2e.sh`](../../scripts/e2e.sh:11) teardown pattern),
- records exact observed output in PROGRESS. Also verify `make setup`/`make up` behavior from a clean clone per ADR 0008.

### Accessibility sweep and keyboard (§15)
- Current e2e specs each use axe on main journey screens (e.g., [`a-projects.spec.ts`](../../frontend/tests/e2e/a-projects.spec.ts:17), auth, media, products, decisions, purchases, budgets, visits, schedules, builder portal, capture, url import), but there is no route-enumerated sweep for every screen. Routes from [`frontend/src/app`](../../frontend/src/app) include `/login`, `/mfa`, `/account`, `/reset-password`, `/reset-password/confirm`, `/invite/[token]`, `/projects`, `/projects/[id]`, `/settings`, `/members`, `/audit`, `/rooms`, `/rooms/[roomId]`, `/requirements`, `/requirements/[reqId]`, `/requirements/[reqId]/compare`, `/options/[optId]`, `/suppliers`, `/suppliers/[sid]`, `/visits`, `/visits/[vid]`, `/orders`, `/orders/[oid]`, `/budget`, `/schedules`, `/schedules/[revId]`, `/files`, `/capture`, `/healthz`.
- Add a sweep spec or table-driven route list that visits every authenticated route with seeded data at desktop and 360/390 px and runs `AxeBuilder` (plus no-horizontal-overflow assertions); fix any violations; ensure unauthorized/forbidden states are covered too.
- Add keyboard walkthrough notes to [`docs/TESTING.md`](../../docs/TESTING.md) (currently no `keyboard` content): tab order, focus visibility, dialog focus management/Escape, forms, error announcements, scanner/capture keyboard path, table/list navigation. Verify manually or via keyboard e2e assertions.

### Documentation completeness (§14.2, §15)
| Document | Current state | Required |
|---|---|---|
| [`README.md`](../../README.md) | Stale: line 7–8 says Phase 0 only; line 18 says scoped Phase 0 gate; no feature overview or current commands. | Full quick start for v1 rc: setup, dev stack, migrated/seed, tests, docs links, no stale phase claims; verify commands. |
| `docs/DEPLOYMENT.md` | Missing | Required env, first-run (`migrate`, `create_user`, `init_media_marker`), Traefik/media-bind examples, fail-closed behavior, health endpoints, update/rollback, network isolation checklist; no real values. |
| `docs/BACKUP_AND_RECOVERY.md` | Missing | What to back up, suggested targets/RPO/RTO/retention, restore order, restore test, key custody; marked suggestions for operator. |
| `docs/OPERATIONS.md` | Missing | Runbooks: create user, reset password, revoke sessions, stuck upload, restart workers, rotate secret, audit events, suspected leak; alerting signals; all commands verified. |
| `docs/HANDOVER.md` | Missing (explicitly noted in [`docs/PROGRESS.md`](../../docs/PROGRESS.md:112)) | Human-only steps: host/hostname, NAS mount, `init_media_marker`, proxy config, secrets, egress isolation, backup schedule/offsite/restore, retention, penetration test before public exposure, optional URL import enablement. |
| [`docs/EXTENDING.md`](../../docs/EXTENDING.md) | Exists; phase patterns documented; verify commands/accuracy. | Complete extension guide; verify documented commands. |
| [`docs/SECURITY.md`](../../docs/SECURITY.md) | Threats/register/phase notes exist; header says Phase 0 skeleton; no final scanner results; no data-protection defaults section. | Update header/final status, add scanner results (tool/version/date/commit/result + allowlist), add §14.2 data-protection defaults. |
| [`docs/TESTING.md`](../../docs/TESTING.md) | Exists; header says Phase 0 skeleton; final counts/keyboard/fresh-clone notes incomplete. | Update final counts/commands, keyboard walkthrough, axe sweep, fresh-clone, restore test/S24, coverage results. |
| `docs/security-allowlist.md` | Missing | Create with reason+date (and tool/severity/expiry) for every allowlisted high/critical finding; wire scanner gate to it. |
| `docs/CHANGELOG.md` | Unreleased only Phase 14; Phase 15 release notes missing. | Add Phase 15/release candidate entry after implementation. |
| [`docs/API.md`](../../docs/API.md), [`docs/ARCHITECTURE.md`](../../docs/ARCHITECTURE.md) | Content updated through Phase 14, but headers still say Phase 0 skeleton. | Update status headers/final notes. |
| [`docs/PROGRESS.md`](../../docs/PROGRESS.md) | No Phase 15 task list/final report; Phase 14 says tag not pushed/GitHub-green not claimed; line 374 defers production startup capability check. | Add Phase 15 task list, final report (built, deviations/ADRs, limitations, blockers, operator actions), reconcile observed CI evidence, update §0.6. |

### Scanners and CI jobs
- Make [`Makefile`](../../Makefile:73) `security` real: gitleaks, semgrep, `pip-audit`, `npm audit --omit=dev`, trivy fs + image scans, SBOM artifact. Local behavior: skip with a clear message when a tool is genuinely not installed and `CI` is unset; **never skip in CI** (missing tool = failure).
- High/critical findings fail unless listed with reason+date in `docs/security-allowlist.md`; implement the gate in CI (tool configs/central wrapper) and document scanning commands/results.
- Replace echo stubs in [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml:100) with real `e2e`, `security`, `integration` jobs per §12.4; add restore test job, coverage report, `check_register`, `manage.py check --deploy`; preserve CI parity rules (pinned uv 0.13.15/Node 24.11.0, frozen installs, checkout@v6, timeouts). Note: `integration` real ClamAV/Redis/Celery remains a blocker ([`docs/BLOCKERS.md`](../../docs/BLOCKERS.md:18)); run it in CI or record an ADR/BLOCKERS resolution/limitation; `safety`/SBOM artifacts stored.
- `make ci` recipe ([`Makefile`](../../Makefile:86)) must include `check-register`/coverage via test targets and the appropriate `security` handling; document what CI runs vs local.

### Final report and tag
- Final report must cover what was built, deviations/ADRs, known limitations (e.g., real-ClamAV if unresolved, SQLite local fallback, any accepted v1 limits from IDEAS), blockers, operator actions.
- Tag decision: §15 gate says tag `phase-N`; Phase 15 explicitly says tag `v1.0.0-rc1` ([`docs/IMPLEMENTATION_PLAN.md`](../../docs/IMPLEMENTATION_PLAN.md:1006)). Record whether both tags are created (recommended: tag the release commit `v1.0.0-rc1`; optionally `phase-15`), and tag only after all gates pass.
- **Evidence rule:** [`docs/PROGRESS.md`](../../docs/PROGRESS.md:334) currently says Phase 14 tag not pushed and GitHub-green not claimed, whereas the task context says a previous CI run was observed green. Do not rely on memory: record the observed GitHub run id/head SHA/conclusion in PROGRESS for the release commit (and reconcile the earlier Phase 13/14 note); if push/credentials are unavailable, record as blocker/operator action and do not claim §16 "CI workflow green" until observed.

---

## 9. Documentation vs Repository State Discrepancies

1. [`README.md`](../../README.md:7) says "Phase 0 (foundation) only" and line 18 describes a "scoped Phase 0 gate" — false for the current tree (Phases 1–14 exist; `make ci` includes many more targets).
2. [`docs/SECURITY.md`](../../docs/SECURITY.md:3), [`docs/TESTING.md`](../../docs/TESTING.md:3), [`docs/API.md`](../../docs/API.md:3), [`docs/ARCHITECTURE.md`](../../docs/ARCHITECTURE.md:3), [`docs/EXTENDING.md`](../../docs/EXTENDING.md:3) still carry "Phase 0 skeleton" headers despite later-phase content.
3. [`docs/PROGRESS.md`](../../docs/PROGRESS.md:334) says Phase 14 was not pushed and GitHub-green not claimed; task context states previous CI run was observed green. No run id/head SHA/conclusion is recorded in PROGRESS for that observation; reconcile with evidence.
4. [`docs/PROGRESS.md`](../../docs/PROGRESS.md:374) defers production startup check of capability-map to Phase 15; the current production startup enforces none of the Django checks (B1).
5. [`docs/PROGRESS.md`](../../docs/PROGRESS.md:112) states `docs/HANDOVER.md` does not exist; required Phase 15 docs are absent.
6. [`docs/TESTING.md`](../../docs/TESTING.md) has no keyboard walkthrough notes and no freshness run for Phase 14/15 counts; header count date is stale.
7. [`docs/SECURITY.md`](../../docs/SECURITY.md:25) register S24 exists, but there is no implementing script/command/test; S20 named test convention differs from actual test; S25 test location differs from §11.2 stated locations; `scripts/check_register.py` absent.
8. [`docs/BLOCKERS.md`](../../docs/BLOCKERS.md:18) real-ClamAV blocker remains and integration CI job is an echo stub; §16/§12.4 require integration coverage or explicit resolution/limitation.
9. `anonymise_user` and `seed_demo` are specified in the plan ([`docs/IMPLEMENTATION_PLAN.md`](../../docs/IMPLEMENTATION_PLAN.md:572); ADR 0007 line 208 notes planned command) but not present in the backend command inventory; `verify_restore` also absent.
10. [`docs/decision`](../decisions) numbering ends at 0027; Phase 15 decisions/ADRs (0028+) still to be written; `CHANGELOG.md` Unreleased has no Phase 15 entry.

---

## 10. Ordered Implementation Work Breakdown

Ordering: decisions first (blocking interfaces), then parallel backend/infra/frontend tracks, then verification/release. Each task should have a named owner/mode and be committed with tests; run `make ci` before finishing any task (AGENTS.md).

### Workstream 0 — Decisions, task list, ADRs (first; blocking)
| Id | Task | Files | Acceptance |
|---|---|---|---|
| 15.0 | Write Phase 15 task list into PROGRESS; write ADRs for decisions below (0028+) | [`docs/PROGRESS.md`](../../docs/PROGRESS.md), `docs/decisions/0028-…md` … `0034-…md` | Decisions recorded (context/decision/consequence); no implementation starts on ambiguous interfaces. |
| 15.0a | ADR: coverage gate mechanism/permission-code paths/frontend provider | `docs/decisions/0028-coverage-gates.md` | Defines backend 85/95 implementation, permission-code file set, frontend 70 config/dependency. |
| 15.0b | ADR: S23 production startup enforcement and deploy check | `docs/decisions/0029-production-startup-checks.md` | Entry mechanism for gunicorn/worker/beat; check tags; `manage.py check --deploy` CI semantics; test strategy. |
| 15.0c | ADR: backup manifest / row-count summary / `verify_restore` CLI / scratch DB | `docs/decisions/0030-backup-restore-contract.md` | Exact manifest schema (path/size/sha256), summary format, command arguments, scratch DB naming/cleanup, CI PostgreSQL model. |
| 15.0d | ADR: register checker discovery/naming/S20/S25-S26 exemption | `docs/decisions/0031-register-checker.md` | Discovery scope, how frontend tests are named/scanned, plan §11.2 vs actual locations resolution, exemption flag unused. |
| 15.0e | ADR: CI/security scanners/allowlist/SBOM tool versions and local-skip semantics | `docs/decisions/0032-security-ci-gates.md` | Tool list/pins, fail conditions, allowlist enforcement, SBOM artifact, `make security` / `make ci` semantics. |
| 15.0f | ADR: S22 Compose exceptions (worker healthchecks, official-image users) | `docs/decisions/0033-compose-hardening.md` (if any deviation/decision) | All §12.1 invariants covered or reasoned exception documented. |
| 15.0g | ADR: fresh-clone sequence / release tag policy (`phase-15` vs `v1.0.0-rc1`, push/evidence) | `docs/decisions/0034-release-verification.md` | Non-interactive fresh-clone procedure, exact tag(s), CI observation requirement. |

### Workstream A — Backend security, commands and register (can start after 15.0)
| Id | Task | Files (primary) | Acceptance |
|---|---|---|---|
| 15.1 | **S23 startup enforcement** | [`backend/config/checks.py`](../../backend/config/checks.py), [`backend/config/wsgi.py`](../../backend/config/wsgi.py), [`backend/config/celery.py`](../../backend/config/celery.py), [`backend/Dockerfile`](../../backend/Dockerfile), [`compose.yaml`](../../compose.yaml), entrypoint script if chosen | Production gunicorn/worker/beat/worker-imports fail closed for DEBUG, weak/placeholder secret, `*`/empty hosts, non-https URL, missing DB/Redis, missing marker, stub scanner; add `env.production.example` placeholder to denied set; dev/test/e2e unaffected; capability-map check runs. |
| 15.2 | **S23 tests** | [`backend/tests/security/test_phase4_media_security.py`](../../backend/tests/security/test_phase4_media_security.py) or new `backend/tests/security/test_s23_production_startup.py`, [`backend/apps/accounts/tests/test_auth_flow.py`](../../backend/apps/accounts/tests/test_auth_flow.py) | Named `test_s23_*` for every failure condition + startup refusal test + healthy production config; test production example placeholder rejected. |
| 15.3 | **Register checker + naming fixes** | `scripts/check_register.py`, [`Makefile`](../../Makefile), [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml), [`frontend/tests/unit/proxy.test.ts`](../../frontend/tests/unit/proxy.test.ts), maybe S20 test name | Script parses §11.2, scans all test locations (backend apps/tests + frontend tests), fails on S24/S20 unless fixed; `make check-register` in `ci`; all 26 S-ids named; S25/S26 required. |
| 15.4 | **Operator commands** | `backend/apps/accounts/management/commands/seed_demo.py`, `anonymise_user.py`; [`backend/apps/media/management/commands/storage_check.py`](../../backend/apps/media/management/commands/storage_check.py), [`verify_media.py`](../../backend/apps/media/management/commands/verify_media.py); new `verify_restore.py` | `seed_demo` refuses outside `APP_ENV` development/test and creates obviously fictional data needed by fresh-clone/S24; `anonymise_user` matches ADR 0007/§4.1; `storage_check` checks marker/writability/free space; `verify_media --write-manifest` emits path+size+sha256 to requested/output location (per ADR); `verify_restore` verifies migrations at head, summary row counts, manifest checksums when media dir supplied; tests for each. |
| 15.5 | **S24 scripts + CI** (with infra; interface from 15.0c/15.4) | `scripts/backup.sh`, `scripts/restore.sh`, `scripts/restore_test.sh`, `backend/tests/infra/test_s24_restore.py` (or security), [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml), [`Makefile`](../../Makefile) | `backup.sh` never deletes and produces dump+manifest+summary; `restore.sh` refuses non-empty unless `--force`; `restore_test.sh` creates/restores scratch DB, runs `verify_restore`, drops only scratch; named `test_s24_*` (CI PostgreSQL-backed) passes; CI job runs on seeded data with media fixture; scripts shell-safety reviewed. |

### Workstream B — Infra, Compose, scanners and CI
| Id | Task | Files (primary) | Acceptance |
|---|---|---|---|
| 15.6 | **Final Compose S22 review/hardening** | [`compose.yaml`](../../compose.yaml), [`compose.dev.yaml`](../../compose.dev.yaml), [`compose.test.yaml`](../../compose.test.yaml), [`compose.e2e.yaml`](../../compose.e2e.yaml), [`backend/tests/infra/test_compose_render.py`](../../backend/tests/infra/test_compose_render.py) | Add/justify healthchecks for worker/beat/worker-imports; review db/redis/clamav non-root per §12.1/ADR; extend S22 tests to assert all hardening fields (pids/mem/cpu/tmpfs/restart/healthcheck/depends_on), rendered JSON invariants, no ports/privileged/host-net/socket; base render passes. |
| 15.7 | **Scanners, allowlist, SBOM, CI security job** | [`Makefile`](../../Makefile) `security`, new `scripts/security.sh`/configs if needed, `docs/security-allowlist.md`, [`docs/SECURITY.md`](../../docs/SECURITY.md), [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml) | gitleaks, semgrep, pip-audit, npm audit --omit=dev, trivy fs+image, SBOM artifact; high/critical fail unless allowlisted with reason+date; local skip only when not CI; CI job real; results written in SECURITY; no secrets/logs with secrets. |
| 15.8 | **CI full gate wiring** | [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml), [`Makefile`](../../Makefile) (`ci`, new targets), `backend/config/settings/production.py`/`checks.py` | Real e2e job (Compose test stack/Playwright), real integration job (ClamAV/Redis/Celery or documented blocker), restore job (S24), coverage reports, `manage.py check --deploy` (or prod tag) step, check-register in CI; CI only calls `make` targets; pinned/frozen/checkout@v6 preserved; output observed green later. |
| 15.9 | **Fresh-clone test** | `scripts/fresh_clone_test.sh` (if chosen) / docs; [`Makefile`](../../Makefile) if needed | Scripted/observed `git clone → make setup → make up → seed_demo → e2e` on clean clone; teardown failure not masked; exact result recorded. |

### Workstream C — Backend tests and coverage
| Id | Task | Files (primary) | Acceptance |
|---|---|---|---|
| 15.10 | **Query-count tests @1,000 rows for every list endpoint** (parallel per app) | New/updated tests in `backend/apps/*/tests/` and shared helper under `backend/tests/` (e.g., `query_count.py`); list inventory in §5 | Each list route has a test seeded with 1,000 rows via `bulk_create`, constant query bound, no N+1; includes related-object serialization; meta-check/registry if useful; passes in `make ci`; no runtime/gate weakening. |
| 15.11 | **Backend coverage gates** | [`backend/pyproject.toml`](../../backend/pyproject.toml), [`Makefile`](../../Makefile), new coverage check script/Make target if needed, tests as needed | Overall ≥85%; services/selectors/permission code ≥95%; enforced in `make ci`/CI; no gate lowered/exclusions to hide production code; observed percentages recorded. |

### Workstream D — Frontend (parallel after 15.0a)
| Id | Task | Files (primary) | Acceptance |
|---|---|---|---|
| 15.12 | **Frontend coverage gate** | [`frontend/package.json`](../../frontend/package.json), `package-lock.json`, [`frontend/vitest.config.ts`](../../frontend/vitest.config.ts), [`Makefile`](../../Makefile) | Provider dependency added with reason; coverage config thresholds ≥70%; `make test-frontend`/`ci` enforces; existing tests still pass; observed percentage recorded. |
| 15.13 | **Axe sweep every route + keyboard notes/tests** | `frontend/tests/e2e/` new route sweep spec; [`docs/TESTING.md`](../../docs/TESTING.md); fixes in `frontend/src` as found | Enumerated every route in `frontend/src/app` visited at desktop + 360/390 px with axe zero violations + no horizontal overflow; forbidden/error states covered; keyboard walkthrough notes in TESTING; e2e green (handle documented cumulative throttle flake honestly, no test weakening). |
| 15.14 | **S20 explicit named test** (coordinate with 15.3) | [`frontend/tests/unit/proxy.test.ts`](../../frontend/tests/unit/proxy.test.ts) | Test named `test_s20_…` (or agreed naming) present and passing; check_register sees it. |

### Workstream E — Documentation and release
| Id | Task | Files (primary) | Acceptance |
|---|---|---|---|
| 15.15 | **Docs set** (draft parallel; finalize after commands/gates) | [`README.md`](../../README.md), `docs/DEPLOYMENT.md`, `docs/BACKUP_AND_RECOVERY.md`, `docs/OPERATIONS.md`, `docs/HANDOVER.md`, [`docs/EXTENDING.md`](../../docs/EXTENDING.md), [`docs/SECURITY.md`](../../docs/SECURITY.md), [`docs/TESTING.md`](../../docs/TESTING.md), [`docs/API.md`](../../docs/API.md), [`docs/ARCHITECTURE.md`](../../docs/ARCHITECTURE.md), [`CHANGELOG.md`](../../CHANGELOG.md), [`docs/PROGRESS.md`](../../docs/PROGRESS.md), `docs/security-allowlist.md` | All required documents exist and are accurate; every documented command executed and result recorded; no real values/secrets/hostnames; operator-only steps in HANDOVER; data-protection defaults in SECURITY; final counts/keyboard/fresh-clone/restore evidence in TESTING/PROGRESS; CHANGELOG Phase 15 entry. |
| 15.16 | **Final verification + release report + tags** | [`docs/PROGRESS.md`](../../docs/PROGRESS.md), [`docs/IMPLEMENTATION_PLAN.md`](../../docs/IMPLEMENTATION_PLAN.md) §16 checklist, git tags | Run every suite/gate (`make ci`, `make e2e`, `make security`, restore test, fresh clone, migrations/layers/schema/check_register); observe CI green on release commit and record run id/head; §16 checklist complete; final report with built/deviations/limitations/blockers/operator actions; commit + tag `v1.0.0-rc1` (and `phase-15` if ADR 0034 says so). |

### Parallelisation / dependency summary
- **Can run in parallel after ADRs:** 15.1/15.2 (S23), 15.4 commands (backend), 15.6 Compose review (infra; coordinate S23/healthcheck), 15.10 query-count per app (multiple backend agents), 15.12/15.13 frontend coverage/axe, 15.15 docs drafting, 15.7 scanner setup.
- **Dependencies:** 15.3 depends on naming decisions and S20/S24 fixes; 15.5 depends on `verify_restore`/`verify_media` manifest contract and `seed_demo`; 15.8 depends on 15.3/15.5/15.7/15.11/15.12; 15.15 final pass depends on actual commands/gates from 15.1–15.13; 15.16 depends on everything and on push/CI observation.
- **Suggested delegation:** backend agents for S23 + commands (15.1–15.4), per-app query-count batches (15.10) and coverage (15.11); infra/devops agent for Compose/CI/scanners/backup scripts/fresh-clone (15.5–15.9); frontend agent for coverage/axe/S20 (15.12–15.14); security auditor to review S23/S22/scanners/register/S24; documentation agent for 15.15; release/QA for 15.16.

---

## 11. Decisions / ADRs Needed (summary)

1. **Coverage gates (ADR 0028):** backend overall 85% + per-path 95% enforcement strategy (`coverage report --include` or equivalent), definition of "permission code" paths, frontend 70% provider/thresholds and dependency, how `make ci` invokes them.
2. **S23 startup enforcement (ADR 0029):** gunicorn/celery/beat/worker-imports fail-closed entrypoint or WSGI/Celery startup guard; `manage.py check --tag production` vs `check --deploy` warnings/fail-level; influence on Compose commands and tests; production example placeholder handling.
3. **Backup/restore contract (ADR 0030):** manifest schema/path output from `verify_media --write-manifest`; row-count summary format; `verify_restore` arguments/exit codes; scratch DB naming/cleanup and guarantee never to drop non-scratch DB; CI PostgreSQL/media fixture model; `backup.sh` never-delete semantics/temp file policy.
4. **Register checker (ADR 0031):** canonical S-id source, discovery roots (must include `backend/apps/*/tests` and `frontend/tests/unit`), naming convention for frontend tests/S20, S25/S26 exemption flag unused now, `make ci` wiring.
5. **Security CI/scanners/allowlist (ADR 0032):** tool list/pins/installation, SBOM format and artifact, high/critical failure + allowlist enforcement mechanism, local skip rules (never in CI), `make security`/`make ci` semantics.
6. **S22 Compose final decisions (ADR 0033 if deviations):** worker/beat/worker-imports healthcheck method; non-root/capability handling for official postgres/redis/clamav images; any exception with rationale.
7. **Fresh-clone/release/tag (ADR 0034):** non-interactive fresh-clone sequence (`make up` foreground vs detached; e2e stack/base URL), cleanup; tag policy (`v1.0.0-rc1` and/or `phase-15`), push/CI observation evidence requirement and handling when credentials are unavailable.
8. **Operator commands (ADR 0007 addendum or new ADR):** `seed_demo` data scope/idempotency/refusal outside development/test; `anonymise_user` exact field/cascade/session/audit semantics per §4.1.
9. **Query-count test strategy (ADR if test conventions change):** shared bulk fixture/helper and runtime strategy for 1,000-row tests; whether a meta-test enforces list-route coverage; avoiding false positives/no weakening.

---

## 12. Review Conclusion and Release Gate

The Phase 15 plan is **implementable after the decisions and reordering above**. The repository is in good shape for Phases 0–14, but a release candidate cannot be shipped while:

- production can start with a stub scanner/weak secret/unchecked media marker (S23),
- backups cannot be restored/verified (S24 and `verify_restore` absent),
- security scanners/allowlists/SBOM are not run/fail-gated,
- coverage gates and 1,000-row query-count tests are not enforced,
- CI e2e/security/integration jobs are echo stubs,
- required operator/HANDOVER/BACKUP/DEPLOYMENT/OPERATIONS docs and fresh-clone/axe/keyboard verification are missing or stale.

Proceed with workstream 0 (ADRs/task list), then execute workstreams A–D in parallel with E drafting, and close workstream E only after observed evidence. Do not weaken tests/gates or claim unobserved CI-green evidence.
