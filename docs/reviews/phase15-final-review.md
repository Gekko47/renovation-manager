# Phase 15 Final Independent Code Review

Reviewer: code-reviewer (expert review)  
Date: 2026-12-16  
Workspace: `/home/gekko/repos/renovation-manager`  
Scope: Phase 15 of [`docs/IMPLEMENTATION_PLAN.md`](../IMPLEMENTATION_PLAN.md:996), §0.3/§0.6/§11–§16, ADRs 0028–0036, the full working-tree diff vs `HEAD` (`6b579a8`), all new/changed scripts, Compose/CI/settings/tests/docs, and cheap non-mutating verification checks. Review only; only this file was written.

## 1. Verdict

**BLOCKED — release-blocking defects must be fixed and re-verified before the Phase 15 commit/tag (`phase-15`, `v1.0.0-rc1`).**

The broad Phase 15 work is substantive and much of it is genuinely implemented: the register checker passes 26/26, coverage gates are wired without production-code exclusions, 1,000-row query-count suites exist and assert non-vacuous counts, S22 Compose assertions are strengthened, S23/S24 tests are real and currently pass offline, and the scanner/allowlist pipeline has clear fail-closed CI semantics. However, the production S23 startup gate is **broken for services without a media volume** and **fails open when production settings are used without `APP_ENV=production`**. Those are release-blocking security/deployment defects. The fresh-clone deliverable/script and several documentation claims are also inconsistent or unverified.

### Highest-priority findings

| Id | Severity | Finding | Primary evidence |
|---|---|---|---|
| B1 | **Critical (blocking)** | Production `beat` and `worker-imports` cannot start under the S23 entrypoint: they inherit `MEDIA_ROOT=/data/media` and `APP_ENV=production`, run `manage.py check --tag production`, but have no media volume/marker/writable `/data/media`; E010/E012 fail before `exec`. `beat` is in the default production stack. | [`compose.yaml`](../../compose.yaml:14), [`compose.yaml`](../../compose.yaml:124), [`compose.yaml`](../../compose.yaml:145), [`backend/entrypoint.sh`](../../backend/entrypoint.sh:10), [`backend/config/checks.py`](../../backend/config/checks.py:92), [`backend/Dockerfile`](../../backend/Dockerfile:24) |
| B2 | **Critical (blocking)** | S23 fails open with production settings if `APP_ENV` is unset/`development`: `production.py` does not set/require `APP_ENV`; `production_checks()` returns `[]`; `entrypoint.sh` skips the check. Empirically confirmed: `DJANGO_SETTINGS_MODULE=config.settings.production` + `APP_ENV` unset + short secret/wildcard hosts/empty DB+Redis/stub scanner/no marker exited 0 with “System check identified no issues”. Readiness marker check and email backend also use the wrong `APP_ENV`. | [`backend/config/settings/production.py`](../../backend/config/settings/production.py:1), [`backend/config/settings/base.py`](../../backend/config/settings/base.py:12), [`backend/config/checks.py`](../../backend/config/checks.py:49), [`backend/entrypoint.sh`](../../backend/entrypoint.sh:10), [`backend/apps/core/views.py`](../../backend/apps/core/views.py:56) |
| B3 | **High (blocking for release gate/docs)** | Fresh-clone deliverable is contradictory: executable `scripts/fresh_clone_test.sh` exists untracked, while PROGRESS/TESTING/HANDOVER state no script is committed and describe a manual procedure; ADR 0034 requires a script or documented equivalent. No fresh-clone result is recorded. The script also invokes `make e2e` without `e2e-deps`/Playwright browser assurance and clones `HEAD` (currently Phase 14 until Phase 15 is committed). | [`scripts/fresh_clone_test.sh`](../../scripts/fresh_clone_test.sh:1), [`docs/PROGRESS.md`](../PROGRESS.md:48), [`docs/PROGRESS.md`](../PROGRESS.md:70), [`docs/PROGRESS.md`](../PROGRESS.md:91), [`docs/TESTING.md`](../TESTING.md:181), [`docs/HANDOVER.md`](../HANDOVER.md:240), [`docs/decisions/0034-phase15-release-and-fresh-clone.md`](../decisions/0034-phase15-release-and-fresh-clone.md:19) |
| B4 | **High (blocking for real-ClamAV gate)** | CI `integration` job can pass green without real ClamAV: `test_s12_clamav_integration_eicar` skips on `ScannerUnavailable` unconditionally; CI relies on the same test. The `clamdscan --ping 127.0.0.1:3310` healthcheck in both Compose and CI is unverified against `clamav/clamav:1.4.2` and is likely not valid `clamdscan` CLI syntax. Docs claim an unhealthy service “does not produce a false pass”. | [`backend/tests/security/test_phase4_media_security.py`](../../backend/tests/security/test_phase4_media_security.py:264), [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml:175), [`.github/workflows/ci.yml`](../../.github/workflows/ci.yml:195), [`compose.yaml`](../../compose.yaml:198), [`docs/SECURITY.md`](../SECURITY.md:282) |
| B5 | **High (required docs/ops fix)** | Documented direct backup/restore commands omit the Python/Django environment: `scripts/backup.sh`/`restore.sh`/`restore_test.sh` default `PYTHON_BIN=python3` and run `backend/manage.py` on the host. Host examples do not set `PYTHON_BIN`/`MANAGE_CMD`/`DJANGO_SETTINGS_MODULE`/`APP_ENV`; Compose mode still executes `manage.py` on the host, while HANDOVER host prerequisites omit Python/uv/backend `.venv`. Following the docs on a Docker-only host fails. | [`scripts/_backup_common.sh`](../../scripts/_backup_common.sh:15), [`scripts/_backup_common.sh`](../../scripts/_backup_common.sh:89), [`docs/BACKUP_AND_RECOVERY.md`](../BACKUP_AND_RECOVERY.md:149), [`docs/BACKUP_AND_RECOVERY.md`](../BACKUP_AND_RECOVERY.md:296), [`docs/HANDOVER.md`](../HANDOVER.md:136) |

## 2. Detailed findings and required fixes

### B1 — Production `beat` and `worker-imports` fail the S23 startup gate (blocking)

- All four backend services inherit `x-backend-env`: `APP_ENV` defaults to `production` and `MEDIA_ROOT=/data/media` ([`compose.yaml`](../../compose.yaml:14)).
- The backend image entrypoint runs `manage.py check --tag production --fail-level ERROR` whenever `APP_ENV=production` ([`backend/entrypoint.sh`](../../backend/entrypoint.sh:10)), and `production_checks` raises E010 when `/data/media/.renovation-media-ok` is absent and E012 when the marker/root is not writable ([`backend/config/checks.py`](../../backend/config/checks.py:92)).
- Only `backend` and `worker` mount the named `media` volume ([`compose.yaml`](../../compose.yaml:90), [`compose.yaml`](../../compose.yaml:109)). `worker-imports` has **no** media volume by design ([`compose.yaml`](../../compose.yaml:124)), and `beat` has **no** media volume ([`compose.yaml`](../../compose.yaml:145)). The image only creates an empty `/data/media` directory ([`backend/Dockerfile`](../../backend/Dockerfile:24)), and because `read_only: true` makes that path non-writable, both E010 and E012 fail.
- Impact: `docker compose --profile scan up -d --build` includes `beat`, which exits before starting its schedule; `beat` healthcheck (`test -f /tmp/celerybeat-schedule`) can never pass. Enabling the `imports` profile makes `worker-imports` fail the same way. This was not caught by dev/e2e (they override `APP_ENV=development`/`test`) or by S23 tests (they use one temporary marker path and do not exercise per-service Compose process start).
- Required fix (choose one and record it in ADR 0029/0033):
  1. Pass a service role/env (for example `STARTUP_ROLE=api|worker|beat|imports`) through Compose and make `production_checks` require the media marker/writability only for media-using roles (`backend`, `worker`), while still running every other production check for `beat`/`worker-imports`; or
  2. Mount the media volume for `beat`/`worker-imports` and accept/justify the least-privilege change (not preferred for `worker-imports`, which deliberately has no media volume).
  Add a test that exercises the entrypoint/check with each production service's effective env and volume/marker assumptions, and ensure the S22 test asserts the role wiring. Update the §16 “fails closed” claim only after this passes.

### B2 — S23 fail-open when production settings are used without `APP_ENV=production` (blocking)

- [`backend/config/settings/production.py`](../../backend/config/settings/production.py:1) imports `base` but never sets or validates `APP_ENV`. The base default is `development` ([`backend/config/settings/base.py`](../../backend/config/settings/base.py:12)).
- `production_checks()` immediately returns `[]` unless `settings.APP_ENV == "production"` ([`backend/config/checks.py`](../../backend/config/checks.py:49)), and the entrypoint only invokes checks when the environment variable `APP_ENV=production` ([`backend/entrypoint.sh`](../../backend/entrypoint.sh:10)). Thus a process launched with `DJANGO_SETTINGS_MODULE=config.settings.production` and no/other `APP_ENV` bypasses the entire S23 gate.
- Observed evidence (cheap command, run from `backend/`):
  - Environment: `DJANGO_SETTINGS_MODULE=config.settings.production`, `APP_ENV` unset, short secret, `DJANGO_ALLOWED_HOSTS=*`, `PUBLIC_APP_URL=http://x`, empty `DATABASE_URL`/`REDIS_URL`, `SCAN_BACKEND=eicar_stub`, missing media marker.
  - Result: `System check identified no issues (0 silenced).`, exit `0`.
- The same wrong `APP_ENV` also disables the production media-marker readiness probe ([`backend/apps/core/views.py`](../../backend/apps/core/views.py:56)) and selects the development console email backend in base settings ([`backend/config/settings/base.py`](../../backend/config/settings/base.py:151)).
- Required fix:
  - In `config/settings/production.py`, force `APP_ENV = "production"` or raise `ImproperlyConfigured` unless the environment explicitly selects production (recompute/force production email behavior if base already evaluated `APP_ENV`); and
  - In `backend/entrypoint.sh`, gate on `APP_ENV=production` **or** `DJANGO_SETTINGS_MODULE=config.settings.production` (so production settings cannot start unchecked).
  - Add named `test_s23_*` coverage for production settings with `APP_ENV` unset and `APP_ENV=development`, asserting entrypoint refusal and non-empty checks; update ADR 0029 and docs.

### B3 — Fresh-clone script/docs contradiction and unexecuted gate (blocking for release gate)

- [`scripts/fresh_clone_test.sh`](../../scripts/fresh_clone_test.sh:1) is present (mode 755) and implements clone → setup → detached dev stack → migrate/seed → teardown → e2e with cleanup traps. It is untracked in the working tree.
- The documentation says the opposite:
  - [`docs/PROGRESS.md`](../PROGRESS.md:48) says “no committed `scripts/fresh_clone_test.sh` exists (ADR 0034 chose a manual, documented procedure)”;
  - [`docs/PROGRESS.md`](../PROGRESS.md:70) and [`docs/PROGRESS.md`](../PROGRESS.md:91) repeat the manual-procedure claim;
  - [`docs/TESTING.md`](../TESTING.md:181) says “no `scripts/fresh_clone_test.sh` is committed in this tree”;
  - [`docs/HANDOVER.md`](../HANDOVER.md:240) and [`docs/HANDOVER.md`](../HANDOVER.md:258) repeat it;
  - [`docs/decisions/0034-phase15-release-and-fresh-clone.md`](../decisions/0034-phase15-release-and-fresh-clone.md:19) says to add the script or a documented equivalent.
- The script’s `make e2e` step ([`scripts/fresh_clone_test.sh`](../../scripts/fresh_clone_test.sh:518)) does not run `make e2e-deps` or otherwise guarantee Playwright Chromium/OS dependencies; [`scripts/e2e.sh`](../../scripts/e2e.sh:41) calls `npx playwright install chromium >/dev/null 2>&1 || true`, which can hide that failure and fail later. Also the default source is the current repo and it clones committed `HEAD` only, so running it before committing Phase 15 verifies Phase 14, not this tree.
- Required fix: decide and align the release artifact: either (a) commit the script, document it in TESTING/HANDOVER/README/ADR 0034, wire an explicit target or documented invocation, and execute/record it after the release commit (plus Playwright browser prerequisite), or (b) remove the untracked script and keep the manual procedure with no contradictory claims. Do not tag the release with the fresh-clone gate unobserved and the docs contradicting the tree.

### B4 — CI integration / real-ClamAV gate can silently pass and healthcheck is unverified (required before claiming S23/integration green)

- [`backend/tests/security/test_phase4_media_security.py`](../../backend/tests/security/test_phase4_media_security.py:264) catches `ScannerUnavailable` and executes `pytest.skip(...)` regardless of CI. The CI `integration` job sets `SCAN_BACKEND=clamav` and expects this test to verify real ClamAV ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml:182)); a running container whose daemon is not ready or misconfigured yields a green job with a skipped test.
- The comment in the workflow says an unhealthy service “does not produce a false pass” ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml:195)), and [`docs/SECURITY.md`](../SECURITY.md:282) describes the integration job similarly. That is inaccurate while the test skips in CI.
- The healthcheck `clamdscan --ping 127.0.0.1:3310 || exit 1` is used in both [`compose.yaml`](../../compose.yaml:198) and [`backup-restore`/`integration` workflow] ([`.github/workflows/ci.yml`](../../.github/workflows/ci.yml:175)); it has never been run against `clamav/clamav:1.4.2` locally ([`docs/BLOCKERS.md`](../BLOCKERS.md:18)). `clamdscan --ping` argument syntax must be verified against the pinned image (or replaced with a proven healthcheck). A broken healthcheck could prevent the service becoming healthy or leave the test skipping.
- Required fix: in CI (or whenever `SCAN_BACKEND=clamav` / `CI=true`), treat `ScannerUnavailable` as a **failure**, not a skip; verify the ClamAV healthcheck against the pinned image (or use a known-good `clamdcheck`/socket probe); observe and record the integration job result before claiming real ClamAV. Keep local skip only outside CI.

### B5 — Backup/restore docs commands do not work as written on a Docker-only host (required docs/ops fix)

- `scripts/_backup_common.sh` defaults `PYTHON_BIN=python3` and `manage_exec` runs `"$PYTHON_BIN" "$ROOT_DIR/backend/manage.py"` ([`scripts/_backup_common.sh`](../../scripts/_backup_common.sh:15), [`scripts/_backup_common.sh`](../../scripts/_backup_common.sh:89)). The backend `manage.py` requires the backend virtualenv dependencies (Django etc.).
- The host-side examples in [`docs/BACKUP_AND_RECOVERY.md`](../BACKUP_AND_RECOVERY.md:149) and [`docs/BACKUP_AND_RECOVERY.md`](../BACKUP_AND_RECOVERY.md:296) set only `DB_MODE`, `DATABASE_URL`, `MEDIA_DIR`, `BACKUP_DIR`; they do not set `PYTHON_BIN`, `MANAGE_CMD`, `APP_ENV`, or `DJANGO_SETTINGS_MODULE`. On a machine without Django in system Python 3, `verify_media`/`verify_restore` fail after `pg_dump` (partial bundle left because backup never deletes).
- Compose-mode docs say database commands run in the `db` service (so no host PostgreSQL client), but `manage_exec` still runs host `backend/manage.py`. HANDOVER host prerequisites list Docker/git/shell but not Python/uv/Node/backend `.venv`; `make backup` explicitly requires `backend/.venv` ([`Makefile`](../../Makefile:122)).
- Required fix: make `DB_MODE=compose` also run management commands in the backend container (e.g., set/use `MANAGE_CMD="docker compose ... exec -T backend python manage.py"` or an explicit helper), or document and verify the required host Python/venv plus `PYTHON_BIN`/`DJANGO_SETTINGS_MODULE`/`APP_ENV` in every direct-script example and HANDOVER prerequisite; add a documentation-verification check. Note the docs say commands were “verified” only by `--help` in the docs pass ([`docs/PROGRESS.md`](../PROGRESS.md:86)), not end-to-end.

### F6 — Allowlist gate ignores severity column (security hardening; fix before relying on it)

- [`scripts/security_report.py`](../../scripts/security_report.py:630) keys the allowlist only by `(tool, finding_id)` and accepts any matching entry without checking the entry’s `severity` against the finding’s severity. A `high` row can therefore allow a `critical` finding, contradicting the documented `Severity` contract ([`docs/security-allowlist.md`](../security-allowlist.md:51)).
- Fix: require `SEVERITY_RANK[entry["severity"]] >= SEVERITY_RANK[finding["severity"]]` (or exact match) and report severity mismatch as a gate error; add a unit test for high-vs-critical rejection. Also consider making unused allowlist entries a CI warning/fail if policy requires removal, or keep as documented warning.

### F7 — `check_register.py` can false-positive and false-negative (test-gate hardening)

- [`scripts/check_register.py`](../../scripts/check_register.py:128) and [`scripts/check_register.py`](../../scripts/check_register.py:155) print a read error and `return` instead of failing, so an unreadable test file can hide a missing S-id.
- [`scripts/check_register.py`](../../scripts/check_register.py:139) records any class name containing an `sNN` token anywhere under test roots (not only collected `test_*` classes/files), and Python function discovery does not require a `test_*.py` file. A helper class/function in a non-test or skipped file could satisfy an S-id without an executable named test.
- Current 26/26 mapping resolves to real tests (verified output), but tighten discovery: fail on read errors; restrict Python matching to test modules/classes collected by pytest/unittest (or require `def test_sNN_...`); ensure frontend tokens come from executable `it`/`test` titles (describe-only should not satisfy an id); add self-tests for false-positive/negative cases. Also S08 currently has only one named test covering login throttle parity; MFA/reset/invitation throttle tests exist under non-S08 names ([`backend/apps/accounts/tests/test_auth_flow.py`](../../backend/apps/accounts/tests/test_auth_flow.py:409) and related tests) — add explicit S08 coverage for the full register wording if the convention requires it.

### F8 — `seed_demo` unset-environment behavior contradicts ADR 0035

- ADR 0035 says `seed_demo` is allowed only when `APP_ENV` is exactly `development` or `test` and refuses production or **any other/unset** environment ([`docs/decisions/0035-phase15-operator-commands.md`](../decisions/0035-phase15-operator-commands.md:19)).
- `_seed_allowed` ([`backend/apps/dashboard/management/commands/seed_demo.py`](../../backend/apps/dashboard/management/commands/seed_demo.py:67)) treats an unset `APP_ENV` as allowed when settings default to `development`; tests only cover `override_settings(APP_ENV="")` or production module, not unset env with `config.settings.test`/base ([`backend/apps/dashboard/tests/test_commands.py`](../../backend/apps/dashboard/tests/test_commands.py:39)).
- Required fix: require an explicit `APP_ENV` environment value in `{development,test}` (update tests to set `monkeypatch.setenv`), or amend ADR 0035 and the security rationale if settings-derived `development` is intentionally allowed; add a test for unset env. Production refusal paths are otherwise present.

### F9 — Documentation/state inconsistencies beyond the fresh-clone contradiction

- [`docs/PROGRESS.md`](../PROGRESS.md:94) still claims stale code metadata (`OpenAPI VERSION 0.1.0`, Phase 5 description, old `core/views.py` docstring), but the tree has already updated [`backend/config/settings/base.py`](../../backend/config/settings/base.py:207) to `1.0.0-rc1`/full description and [`backend/apps/core/views.py`](../../backend/apps/core/views.py:1) to the new docstring. Remove stale discrepancies or reconcile after latest edits.
- Axe-sweep evidence is stated inconsistently: [`docs/PROGRESS.md`](../PROGRESS.md:46) says the full every-route axe sweep was “NOT observed”, while [`docs/TESTING.md`](../TESTING.md:278) says a focused Compose run of `a-axe-sweep.spec.ts` passed 2 tests covering public + all 23 authenticated project routes; clarify what was actually run (the spec file is the route sweep, while full `make e2e` was not re-run) and update §16/task status honestly.
- [`docs/PROGRESS.md`](../PROGRESS.md:117) marks the §16 box “`compose.yaml` … fails closed without the media marker” as `[x]`; this is false while B1 (service startup) and B2 (APP_ENV fail-open) exist. [`docs/PROGRESS.md`](../PROGRESS.md:111) marks private media “scanned” complete while real ClamAV is explicitly unverified (stub only); qualify it as stub-verified/real-ClamAV-unverified.
- ADR 0035 says `anonymise_user` “does not alter project, audit or other business rows” ([`docs/decisions/0035-phase15-operator-commands.md`](../decisions/0035-phase15-operator-commands.md:31)), but the implementation revokes memberships and pending invitations and writes audit events ([`backend/apps/projects/services.py`](../../backend/apps/projects/services.py:580), [`backend/apps/projects/services.py`](../../backend/apps/projects/services.py:626)); update the ADR wording or document the deliberate access cleanup. Also note the sole-owner membership is intentionally left active (tests assert), which is a documented design decision rather than an accidental leak; make it explicit in ADR/OPERATIONS.
- After fixing B1/B2/B4, update [`docs/SECURITY.md`](../SECURITY.md), [`CHANGELOG.md`](../../CHANGELOG.md), ADRs 0029/0033/0035/0036, `docs/DEPLOYMENT.md`, and `docs/PROGRESS.md` so claims match observed behavior.

### F10 — Repository hygiene / minor parity items

- [`backend/.dockerignore`](../../backend/.dockerignore:1) excludes `.venv`/caches but not `.env*` or tests/docs, whereas plan §12.1 requires per-context `.dockerignore` files to exclude `.env*`, `.git`, tests and docs. The Dockerfile only copies selected paths, but the build context can still send a backend `.env` (with real local secrets) to the daemon. Add `.env`, `.env.*`, tests/docs exclusions (keeping required runtime files).
- Untracked items: [`scripts/fresh_clone_test.sh`](../../scripts/fresh_clone_test.sh) must be intentionally included or removed (see B3); new migration [`backend/apps/accounts/migrations/0002_alter_securityevent_event_type.py`](../../backend/apps/accounts/migrations/0002_alter_securityevent_event_type.py) is required for anonymisation and is clean under `makemigrations --check`; `scripts/__pycache__`, `.env`, `.tools`, `security-reports/`, `backups/` are ignored. No root `LICENSE` file; script modes are correct (`entrypoint.sh` 755, `backup.sh`/`restore.sh`/`restore_test.sh`/`security.sh`/`fresh_clone_test.sh` 755; sourced `_backup_common.sh` 644; `check_register.py` 644 invoked via python3).
- Low: [`backend/pyproject.toml`](../../backend/pyproject.toml:4) still says “Phase 0 foundation” and version `0.1.0`; update package metadata if release-facing. [`backend/Dockerfile`](../../backend/Dockerfile:12) builds with `ghcr.io/astral-sh/uv:0.9.7` while Makefile/CI pin uv `0.13.15` — align or document the build-tool difference. [`backend/Dockerfile`](../../backend/Dockerfile:36) hardcodes `--workers 3` and ignores the documented `GUNICORN_WORKERS` env; make it use the env/entrypoint or remove the misleading setting.
- Low: `scripts/fresh_clone_test.sh` cleanup/quoting is mostly careful, but `scripts/e2e.sh` builds `COMPOSE` as an unquoted string (`COMPOSE="docker compose -f $ROOT/...`), so a clone/workdir path containing spaces breaks teardown; quote via an array or use `COMPOSE_PROJECT_NAME`/`--project-directory` consistently.

## 3. Confirmed strengths / things that look sound

- **Coverage gates:** [`backend/pyproject.toml`](../../backend/pyproject.toml:78) sets `fail_under = 85`, `Makefile` runs pytest coverage plus `coverage-backend-paths` with a required-pattern existence check; frontend config includes `src/**/*.{ts,tsx}` and excludes only generated schema/test files; no production modules excluded.
- **Query counts:** shared helper seeds `QUERY_ROW_COUNT = 1000` and asserts pagination envelope, page length/count, and bounded query counts; per-app tests cover the list/get endpoints (projects/members/invitations/audit/requirements/products/purchasing/budgets/comments/decisions/exports/suppliers/visits/dashboard/media) rather than being vacuous.
- **S22 Compose invariants:** raw YAML tests and Docker-rendered JSON tests assert no ports, no privileged/host-network/Docker socket, non-root app users, read-only root, `cap_drop: ALL`, `no-new-privileges`, limits, healthchecks, healthy dependencies, profiles, networks, worker-imports no media volume, and official-image posture. (The S23 runtime defect B1 is not an S22 static-shape failure.)
- **S24 scripts:** quoting, trap cleanup, scratch-name validation, source-DB protection, bundle checksum verification, safe tar validation/extraction, non-empty target refusal, and never-delete backup behavior are implemented and tested with realistic stubs; real PostgreSQL test exists under `S24_REAL_POSTGRES_RESTORE=1`.
- **Allowlist:** 14 entries match the documented 13 residual Debian advisories + one path-scoped gitleaks synthetic fixture; expiry/reason/date/schema checks and fail-closed CI skip/error semantics are present; no secret values are persisted/printed.
- **CI parity:** every job pins `actions/checkout@v6`, uv `0.13.15`, Node `24.24.0`, frozen installs via `make setup`, explicit timeouts, `permissions: contents: read`, no secrets, and steps call `make` targets only. Security job builds images before scans; backup-restore job has PostgreSQL 17.4, client tools, migrate, seed_demo, backup, restore-test, and S24 live test; integration job provisions Postgres/Redis/ClamAV.
- **Repo hygiene:** no root `LICENSE`; generated reports/tools/backups/coverage/env are gitignored; no real secrets/hostnames found in tracked/untracked source; migration check clean; `entrypoint.sh`/scripts executable modes correct.

## 4. Verification evidence (checks actually performed in this review)

Commands that do not alter the tree, run on the working tree:

- `python3 scripts/check_register.py` → exit 0: `26/26 ids mapped, 225 named test occurrence(s)`.
- `bash -n` on `scripts/*.sh` and `backend/entrypoint.sh` → no syntax errors.
- YAML parse of `compose.yaml`, `compose.dev.yaml`, `compose.test.yaml`, `compose.e2e.yaml`, `.github/workflows/ci.yml`, `scripts/security/semgrep-rules.yml` → all valid; `scripts/security/gitleaks.toml` is TOML (not YAML) and was inspected as TOML.
- `git diff --check` → exit 0 (no whitespace errors).
- `make -n check-production`, `make -n ci`, `make -n security` → inspected recipes; all targets resolve.
- `make check-production` → exit 0 (production-tagged check + `check --deploy`, warnings shown, no errors).
- `cd backend && uv run python manage.py makemigrations --check --dry-run` → `No changes detected` (exit 0).
- Targeted pytest: `tests/security/test_s23_production_startup.py tests/infra/test_compose_render.py` → **57 passed**; `tests/security/test_s24_backup_restore.py` → **24 passed, 1 skipped** (live PostgreSQL test skipped without `S24_REAL_POSTGRES_RESTORE=1`).
- S23 fail-open reproduction: production settings + `APP_ENV` unset + deliberately invalid secret/hosts/DB/Redis/scanner/marker → `manage.py check --tag production --fail-level ERROR` printed “System check identified no issues (0 silenced)” and exited 0.
- `git status --short --ignored` inspected: intended untracked source/docs/tests plus `scripts/fresh_clone_test.sh`; ignored `.env`, `.tools`, caches, coverage, security reports, backups; no accidental tracked/generated artifacts beyond expected font license.

**Not run in this review:** full `make ci`, full `make e2e`, `make security`/`make security-tools`, `make test-s24` live PostgreSQL, fresh-clone, Docker image builds, or real ClamAV. Findings above are based on file inspection plus the cheap checks listed; the existing docs already admit many full-gate items are unobserved on GitHub/CI.

## 5. Required fix order

1. **B1 + B2** (S23 production startup correctness/security) with tests and ADR updates.
2. **B4** (make real-ClamAV CI fail-closed and verify healthcheck) before relying on integration/§16 claims.
3. **B5** (backup/restore operator command contract) and align docs/HANDOVER.
4. **B3 + F9** (fresh-clone script/docs decision, stale/contradictory evidence and §16 boxes) before commit/tag.
5. **F6 + F7 + F8** (allowlist severity, register checker robustness, seed_demo env) and low-priority hygiene/parity items.
6. Re-run `make ci` and record honest local/CI evidence; only then commit and tag `phase-15` / `v1.0.0-rc1`.
