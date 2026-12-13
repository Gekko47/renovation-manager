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
| 2+ | Not started | — | Do not skip ahead. |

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
- Re-verified ADR 0012 against live GitHub MCP (PAT fixed): `list_commits`/`actions_list` succeed on private `Gekko47/renovation-manager`; run #4 id `49130380288` `conclusion: failure`, five real jobs failed at `Run actions/checkout@v4`, echo jobs succeeded; verbatim `fatal: couldn't find remote ref 6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d` exit 128. ADR 0012 kept as accurate. (`get_file_contents` still errors in MCP with a malformed-blob-SHA message; `list_commits`/`actions_*`/`get_job_logs` work. `gh` still absent; `git ls-remote` now works.)
- Root cause proven locally against the real remote: repo uses SHA-256 object format. SHA-1 `git init` fetch → `fatal: mismatched algorithms: client sha1; server sha256`; `--object-format=sha256` init → fetch-by-SHA succeeds. Upstream `actions/checkout` v6.0.3 includes "Fix checkout init for SHA-256 repositories" (PR #2439); v4/v5 do not.
- Fix (ADR 0013): all five real jobs `actions/checkout@v4` → `@v6`; no fetch-depth change, no test weakening. Bare `make ci` PASS (backend 70, frontend 14, infra 2). GitHub-green NOT claimed until the pushed run is observed via MCP Actions.

## GitHub CI run #4 observed failure (new MCP) — 2026-12-13
- Evidence access: newer official `github/github-mcp-server` v2.3.0 (native binary, checksum-verified) installed and wired into user MCP settings with `--toolsets=default,actions,users --read-only`, replacing the legacy `@modelcontextprotocol/server-github` (no Actions tools). Direct stdio probes proved `actions_list`/`actions_get`/`get_job_logs`; the running session may still expose the legacy server until the host reloads MCP servers.
- Observed run #4 (id `49130380288`, head `6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d`, `conclusion: failure`): the five real jobs (`lint-typecheck-layers`, `test-backend`, `test-frontend`, `schema-check`, `compose-check`) all failed at `Run actions/checkout@v4`; the three echo-only jobs (`e2e`, `security`, `integration`) succeeded. Verbatim: `git -c protocol.version=2 fetch --no-tags --prune --no-recurse-submodules --depth=1 origin +6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d:refs/remotes/origin/main` → `fatal: couldn't find remote ref 6b215d2382d97bcf68100612412862ca1c8b8a6b891b4f22ce2c3e619f0ae88d` → exit code 128 (checkout retried 3x per job).
- Pattern: runs #1–#3 (ids `49118477869`, `49121943913`, `49124424101`) fail identically at the same checkout step with `couldn't find remote ref <head-sha>`; remote `main` confirmed at the run #4 head SHA. ADR 0008/0009/0011 parity changes were therefore never exercised by GitHub CI reaching setup/test steps (ADR 0012).
- Decision: record only — no checkout fix claimed in ADR 0012. Phase 2 still blocked until a GitHub run is observed green. Next: smallest coherent checkout fix as a separate change, push from a credentialed context, observe the new run via the new MCP Actions tools.

## Next
Phase 2 — Projects, members, invitations, audit (plan section 15). Do not skip ahead. Blocked until a GitHub CI run is observed green (see run #4 observed failure, ADR 0012).
