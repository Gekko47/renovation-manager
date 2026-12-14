# Changelog

## [Unreleased]

### Added — Phase 3 Rooms, categories, requirements, dashboard (ADR 0016, 2026-12-14)
- Backend `requirements` app (layer 5): Category/Room/Requirement/RequirementStatusEvent, `workflow.py` (13-status manual transition table, `EXTERNAL_VISIBLE`, archive-guard registry), Appendix B seeding via project-created hook + backfill migration for pre-Phase-3 projects; project-scoped CRUD/archive/restore, transition with row lock + status event + audit (reason on event only), history; external visibility/redaction per §5.2.
- Backend `dashboard` app (layer 11, no models): status/room counts from `visible_to(member)` plus recent audit events only with `audit.view`.
- Frontend: dashboard on project overview, rooms list/detail, requirements list (filters/search/sort/pagination) + detail (transition from `allowed_transitions`, history), categories manager in settings; `lib/money.ts` display-only decimal formatting. Capability-gated UI (`catalog.write`, `internal.view`).
- Tests: 169-pair transitions, seeding/guards/query-count, S03/S05/S15, extended S04 permission matrix, frontend unit tests, e2e journey-1 + axe. Committed and tagged `phase-3` locally; push/GitHub observation pending operator.
- Independent review fixes F1–F8 (APPROVE-WITH-FIXES): archived retrieve/restore reachable for internal members (external still 404) with backend + e2e archive→restore regression tests; 169-pair test uses an independent literal oracle from plan §4.3; dashboard claim corrected to two grouped queries + query-count test; backfill migration test + safe no-op reverse; restore services honour archived-project guard; category rename/restore race → 409; speculative purchasing `apps.get_model` lookup removed (Phase 8 guard in IDEAS.md, ADR 0016 addendum); TESTING counts header fixed; 360px axe for requirement/room detail. Gate observed locally 2026-12-14: `make ci` PASS (backend 437, frontend 41, infra 2), `make e2e` PASS (6 tests). GitHub-green not claimed.

### Added — Phase 2 Projects, members, invitations, audit (ADR 0015, 2026-12-14)
- Backend `audit` app (layer 2): append-only `AuditEvent` log (`project_id` with no FK by design), `record()` service with recursive metadata guard, vendor-branched append-only trigger (PostgreSQL + SQLite).
- Backend `projects` app (layer 3): `Project`/`Membership`/`Invitation` with partial unique active membership and hashed invitation tokens; capability model (§5.1), external visibility/redaction (§5.2), `ProjectScopedViewSet` scoping, capability-map system check, hooks registry; project/member/invitation/audit endpoints plus public invitation preview/accept (CSRF + throttled, token shown once).
- Frontend projects slice (`features/projects/`): `/projects`, `/projects/[id]`, settings, members, audit, and `/invite/[token]` routes; capability-gated UI, confirm dialogs.
- Security tests S01–S05, S06 (accept), S09, S10, S18 and the permission matrix (every Phase 2 route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired).
- Gate observed locally 2026-12-14: `make ci` PASS (backend 241, frontend 36, infra 2), `make e2e` PASS (5 tests), `makemigrations --check` clean. GitHub-green not claimed until a pushed run is observed.

### Fixed — GitHub CI green observed: runs #6 and #7 success (2026-12-13)
- GitHub MCP `actions_list`: `total_count: 7`; latest run #7 id `49148566881`, head `b0ae9ca041005bbfe6a211eb9937098f05abd990e4b9afd7493ec6653f4c10cb`, `status: completed`, `conclusion: success`, created `2026-12-13T18:43:05Z`, updated `2026-12-13T18:44:40Z`; all 8 jobs `success` (`lint-typecheck-layers`, `test-backend`, `test-frontend`, `schema-check`, `compose-check`, `integration`, `e2e`, `security`). Run #6 id `49144728613`, head `347be856d179b0d6c88156910565286d28b5ef2486202fa317262e674ab6a105` (the `phase-1` tag target / ADR 0014 fix), also 8/8 `success`. Local HEAD matches run #7; `phase-1` matches run #6. Phase 2 unblocked.

### Fixed — GitHub CI run #5 failure: TOTP throttle consumed by recovery-code attempts (ADR 0014, 2026-12-13)
- Run #5 (`49142133841`, head `d1002de6acc8b8aaa5213558f06de844361ac5beeb2aa6a907b56d1dee76a959`, `conclusion: failure`) observed via GitHub MCP: checkout@v6 fix verified (all five real jobs checked out successfully); 7/8 jobs succeeded, only `test-backend` failed — `test_mfa_disable_and_regenerate_reject_recovery_codes` control step got `400 {"code":["Invalid code."]}` instead of `204` (`1 failed, 69 passed in 21.43s`).
- Root cause: recovery-code submissions reached django-otp `verify_token` and incremented its exponential throttle (1s backoff); on the faster runner the genuine-TOTP control landed inside the backoff window and was rejected unchecked. Fix: shape-guard TOTP input in `backend/apps/accounts/services.py` — only exactly-`digits` numeric codes reach `verify_token`; genuine 6-digit guesses remain throttled. No tests weakened. Bare `make ci` PASS (70/14/2); GitHub-green pending observed run #6.

### Fixed — GitHub CI checkout failure root cause: SHA-256 repo (ADR 0013, 2026-12-13)
- GitHub MCP access restored (PAT fixed): run #4 (`49130380288`) re-verified — five real jobs failed at `Run actions/checkout@v4` with `fatal: couldn't find remote ref 6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d` (exit 128); ADR 0012 confirmed accurate.
- Root cause: repository uses SHA-256 object format; checkout v4/v5 initialise SHA-1 repos (`fatal: mismatched algorithms: client sha1; server sha256` reproduced locally). Fix: `actions/checkout@v4` → `@v6` in all five real jobs (v6.0.3+ fixes SHA-256 init, PR #2439). No fetch-depth change, no tests weakened. Bare `make ci` PASS (70/14/2); GitHub-green pending observed run.

### Fixed — GitHub CI run #4 retry with MCP configured (ADR 0011, 2026-12-13)
- GitHub MCP tools are present (26) but the toolset has no Actions/workflow-runs tool and the configured PAT returns `Permission Denied: Resource not accessible by personal access token` for repo-scoped reads on this private repo (`list_commits`, `get_file_contents`); workspace `.roo/mcp.json` is empty. Run #4 logs still unobserved — no error lines fabricated.
- Faithful clean-clone simulation of `7e8e999` (PATH-only uv 0.13.15 + Node 24.11.0, `TZ=UTC`, real PG 17.4/Redis 7.4.2): every job green — setup, lint/typecheck/layers, backend 70, frontend 14, schema-check, compose-check/infra 2, both Docker builds `--no-cache`. Bare `make ci` PASS (70/14/2).
- Parity hardening: per-context `backend/.dockerignore` + `frontend/.dockerignore` (host `node_modules`/`.venv` no longer leak into CI Docker contexts) and `setup-node` pinned exact `24.11.0` in all five jobs. No tests weakened, no jobs removed. GitHub-green not claimed; push + observed run still required from the user.

### Fixed — GitHub CI run #4 diagnosis (ADR 0010, 2026-12-13)
- MCP Integration mode has no GitHub MCP tools (no `use_mcp_tool`/`access_mcp_resource` exposed); fallbacks exhausted once each — `gh` absent, unauthenticated API HTTP 404 on the private repo, `git ls-remote`/push dry-run `could not read Username`. Run #4 logs remain unobserved; no error lines fabricated.
- Clean-clone simulation of `6b215d2` clears the ADR 0009 changes: `uv lock --check`, frozen `make setup`, lint/typecheck/layers, frontend 14, schema-check and `makemigrations --check` all PASS; the one clone failure (`test_s22_compose_config_when_docker_available`, exit 127) is the host-spawn docker shim failing to chdir into the sandbox-private `/tmp` clone path. Bare `make ci` PASS (70/14/2) and both CI Docker builds PASS in the main repo; no containers left.
- No code/workflow change made without the real log. GitHub-green not claimed; Phase 2 remains blocked pending `gh run view 4 --log-failed` (or a `workflow_dispatch` re-run) on a credentialed machine.

### Fixed — GitHub CI run #3 diagnosis (ADR 0009, 2026-12-13)
- Run #3 (push of `efce7a5`) reported failed; logs inaccessible from sandbox (no `gh`/credentials). Faithful clean-clone simulation of every workflow job passes (setup, lint/typecheck/layers, PG-backed backend 70, frontend 14, schema-check, compose-check/infra 2, cold Docker builds) and all external pins verify — no deterministic defect reproduces; failure consistent with transient runner infrastructure / runner-only variance.
- Hardening: runner pinned `ubuntu-24.04`; PG/Redis health retries 10→20; per-job `timeout-minutes: 30`; `workflow_dispatch` trigger; `make setup` uses `uv sync --frozen` and strict `npm ci` (fallback removed). Verified: post-fix simulation PASS, bare `make ci` PASS (70/14/2). GitHub-green not claimed until a run is observed; recommendation is fix-CI-now before Phase 2 (see `docs/PROGRESS.md`).

### Fixed — GitHub CI parity (run #2 failure, ADR 0008, 2026-12-13)
- `.github/workflows/ci.yml`: every job now provisions uv (pinned `0.13.15`) and Node 24 before running the same `Makefile` entry points as local `make ci`. Previously `test-frontend` lacked `setup-uv` (`make setup` → nonexistent gitignored `.tools/bin/uv`, exit 127 — reproduced in a clean clone) and `test-backend` lacked `setup-node` (runner-default Node 22 vs `engines >=24`). PostgreSQL/Redis services declare `health-cmd`; workflow declares `permissions: contents: read`.
- `Makefile`: tool resolution no longer fabricates a `.tools/bin/uv` path — PATH first, then documented `.tools/` provisioning, otherwise parse-time error; new `make doctor` (prerequisite of `setup`) verifies uv/node/npm executables and versions.
- Verified locally: bare `make ci` exit 0 (backend 70, frontend 14, infra 2), PG-backed pytest 70 passed, clean-env `make ci` exit 0. Push pending user credentials (see `docs/PROGRESS.md`).

### Fixed — Phase 1 verification defects D1–D5 (2026-12-13)
- D1 (`scripts/e2e.sh`): teardown failure no longer masked — cleanup always attempts `docker compose down`, prints a loud error and exits non-zero if teardown fails, otherwise preserves the test run's exit status. (root cause was twofold: failure masked by `|| true`, and cleanup ran from `frontend/` where the relative compose paths do not exist, so `down` always failed) Verified with `make e2e` PASS + project-scoped `docker ps` empty afterwards.
- D2 (`SessionTimeoutMiddleware`): authenticated sessions missing `login_at`/`last_activity`/`session_epoch` markers are now reject-and-flushed (401 envelope) instead of silently initialised with fresh markers. Only the login service/MFA verify set markers; tests use the real login endpoint or `tests.helpers.force_login_with_markers`. Documented in ADR 0007 (Sessions).
- D3: forged-CSRF regression tests for authenticated POSTs (password change, logout, TOTP setup, revoke-all): missing/wrong token → 403 envelope with no state mutation; valid token still works. Enforcement via `SessionAuthentication401`.
- D4: S21 log-capture coverage extended to MFA verify and password-reset paths. Found and fixed a real leak in `apps.core.logging`: Celery task-trace string extras (`args`) interpolated the plain password-reset token into log messages; task-call extras are now scrubbed wholesale in the redaction filter/formatter.
- D5: explicit test that MFA disable/regenerate reject recovery codes (only a current TOTP code is accepted); rejected attempts do not consume the recovery code.

### Added — Phase 1 Accounts and authentication (ADR 0007)
- Backend `accounts` app (layer 1): custom email `User` (entire-email lower-casing, `can_create_projects`, `session_epoch`, `anonymised_at`), `SecurityEvent`, hashed `PasswordResetToken`; session idle/absolute/epoch middleware; explicit CSRF on public POSTs; generic login errors; TOTP MFA lifecycle + recovery codes (django-otp); cache throttling with HMAC keys; password change/reset with email task + operator fallback; purge task/beat; `create_user`/`set_password`/`revoke_sessions` commands; production checks E007-E009. Deps: `django-otp`.
- Frontend: typed `openapi-fetch` client (CSRF header, envelope errors, 401 redirect), login/MFA/account/reset pages, auth guard, nonce CSP via Next 16 proxy, `trailingSlash` fix for the Next/Django redirect loop. Deps: `openapi-fetch`, `@tanstack/react-query`, `react-hook-form`, `zod`, `@hookform/resolvers`, `qrcode.react`, `@axe-core/playwright` (dev).
- Real `make e2e` (test compose stack + Playwright journey + axe) via `scripts/e2e.sh` and `compose.e2e.yaml`.


### Fixed — Phase 0 Docker verification retry (2026-12-13, PASS)
- `compose.dev.yaml`: dev-only `networks.private.internal: false` so published localhost ports actually bind (base `compose.yaml` stays `internal: true`, no published ports); db host port `127.0.0.1:5433` (host PostgreSQL occupies 5432 on the dev host; container-internal 5432 unchanged); frontend builds the new `dev` target and runs as host uid 1000 so bind-mounted source is writable.
- `frontend/Dockerfile`: new `dev` stage with full `node_modules` so `next dev` exists in dev (production standalone runtime unchanged).
- `compose.yaml`: beat schedule moved to `--schedule=/tmp/celerybeat-schedule` (tmpfs; read-only rootfs caused `PermissionError` crash-loop).
- `backend/Dockerfile`: `HOME=/tmp` so the gunicorn control socket no longer fails on `/home/app`.
- Verification result: daemon access via gitignored `.tools/bin/docker` shim (`host-spawn sg docker`; host `/etc/group` now lists `gekko` in `docker`, session predates it) — `docker info` exit 0 (29.1.3); compose config renders (base no ports, dev localhost-only); build exit 0; all six services up/healthy with clean logs; curl frontend `/healthz`, backend `/api/v1/health/ready` direct and through the frontend proxy all HTTP 200 `{"status":"ok"}`; bare `make ci` PASS (backend 37, frontend 7, infra 2); `make down` clean, no containers left. See `docs/BLOCKERS.md` (resolved) and `docs/PROGRESS.md`.

### Fixed — Phase 0 Docker verification (2026-12-13, PARTIAL)
- `.env.example`: added `POSTGRES_USER`/`POSTGRES_PASSWORD`/`POSTGRES_DB` placeholders required by `compose.yaml` (base `docker compose config` failed exit 1 without them; passes exit 0 after).
- `compose.dev.yaml`: preserve image `/app/.venv` for backend/worker/beat via anonymous volumes so the `./backend:/app` bind-mount does not shadow it with the host venv (whose interpreter symlink target is absent in-container).
- Docker verification result: host Docker 29.1.3 + Compose v5.8.1 (user-level plugin) render base/dev config PASS (base publishes no ports); bare `make ci` PASS with backend 37 passed / 0 skipped (S22 Docker-render test now runs). Image build / `make up` / live curl remain blocked by daemon socket permission (`permission denied ... /var/run/docker.sock`, user not in `docker` group) — see `docs/BLOCKERS.md`.

### Added — Phase 0 Foundation
- Repository layout, `AGENTS.md`, README, `.env.example`, tailored `.gitignore`, `.dockerignore`, `.editorconfig`.
- Docs skeleton (architecture, data model, security, API, testing, extending, progress) and ADRs 0001–0006.
- Backend: Django 5.2 project, base/development/test/production settings, typed env loader, scoped production startup checks, Celery wiring with trivial health task, `core` app (UUID/timestamp bases only), `quantize_money`/`convert`, `csv_safe`, pagination, error envelope, request-ID middleware, JSON logging with redaction, health endpoints (DB+Redis readiness), DRF default-deny defaults with throttle scopes, import-linter core-only contract.
- Frontend: Next.js 16 + TypeScript strict + Tailwind v4 + shadcn/ui minimal init, ESLint/Prettier, Vitest, Playwright config, API proxy route handler with unit tests, `/healthz`, OpenAPI type generation, placeholder home shell.
- Docker: backend/frontend Dockerfiles, base/dev/test Compose (db, redis, backend, worker, beat, frontend; base publishes no host ports), Traefik and media-bind example overrides.
- `Makefile` (scoped Phase 0 `ci`), CI workflow, `scripts/preflight.sh`.
- Tests: money, csv_safe, error envelope, health, log redaction (S21 basic), frontend proxy (S20), Compose render (S22).
