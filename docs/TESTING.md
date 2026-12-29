# Testing

> Current status: v1.0.0-rc2 release-candidate tree plus Consolidation Phases 0–8 (ADRs 0041–0051, 2026-12-18; Phase 6 GO added S37/S38, retargeted S20 and removed the frontend proxy/Node runtime; Phase 7 GO/GO added the combined app runner and importer isolation, S39/S40; Phase 8 added S41 network-level egress isolation/operator script and consolidated `security-verify`, completing the S01–S45 register). The plan §13 strategy is implemented and
> coverage gates from ADR 0028 are enforced. The final Phase 15 test pyramid, commands,
> observed metrics, integration caveats, query-count convention, axe/keyboard coverage and
> fresh-clone instructions are below; later sections preserve the historical per-phase test
> additions and review evidence. See [`PROGRESS.md`](PROGRESS.md) for the release-candidate
> verification record.
>
> Consolidation Phase 0 (ADR 0041 decision 4, 2026-12-17): the consolidated target is PostgreSQL-only. Local backend tests use `make test-db-up`; the ADR 0005 SQLite fallback is superseded for consolidation. Historical observations below that mention the SQLite local fallback are retained as phase history only. Consolidation Phase 5 GO (ADR 0046, 2026-12-18) replaced Celery/Redis/beat with Procrastinate and PostgreSQL `AtomicDatabaseCache`; queue/cache/S42 tests run with `make test-queue` and `make test-phase5`. Consolidation Phase 6 GO (ADR 0048/0049, 2026-12-18) removed the Next.js proxy/route handlers and Node frontend runtime; `make test-phase6` covers single-origin SPA/CSP/S20 and S37/S38, and `make e2e` runs single-origin against `http://localhost:3000`.

# 13. Testing strategy

| Layer | Tooling | What it covers |
|---|---|---|
| Unit | pytest | models, constraints, services, money, workflows (table-driven), csv_safe |
| API | pytest + DRF test client | auth, permissions, validation, error envelope, pagination, idempotency |
| Security | pytest (`security` marker) | register S01–S49 (S46–S49 reading text from photos, S27 trusted proxy, S28–S31 Phase 1B, S32–S36 release/local mode, S37 CSP nonce, S38 request limits, S39 runner, S40 importer isolation, S41 egress isolation/operator script, S42 DatabaseCache/throttles, S43–S45 backup/restore/retention) |
| Integration | pytest (`integration` marker) + `tests/queue` | PostgreSQL triggers/locks, Procrastinate queue schema/isolation/retry/heartbeat, DatabaseCache atomic throttle concurrency, optional external ClamAV |
| Infra | pytest (`backend/tests/infra`) | `docker compose config --format json` assertions (S22), startup checks (S23) |
| Frontend unit | Vitest + Testing Library | forms, components, `lib/money.ts` formatting, capability gating |
| End to end | Playwright + axe | the seven journeys below, on desktop and 390 px mobile viewports |

Standards:

- Use real PostgreSQL in tests (no SQLite). Factories in `tests/factories.py` (factory-boy). Never use real personal data; `seed_demo` produces obviously fictional data.
- Every service function has tests for success, validation failure, permission failure and (where relevant) concurrency.
- Coverage gates: backend ≥ 85 % overall and ≥ 95 % for `services.py`, `selectors.py` and permission code; frontend ≥ 70 %. Do not lower a gate to pass.
- Playwright journeys: (1) sign in, create project, rooms, requirements; (2) add options, compare, reject and restore; (3) upload a photo and see it processed; (4) propose, approve, see budget change; (5) create, place and receive an order; (6) issue a revision, invite a builder, builder accepts and sees only shared content, owner revokes, builder is denied; (7) mobile draft capture. Journeys are added as their phase lands.

## Current test overview (v1.0.0-rc2 / Consolidation Phases 0–8, 2026-12-18)

### Test pyramid and tooling

| Layer | Tooling | What it covers |
|---|---|---|
| Backend unit/API | pytest + DRF test client (Django 5.2 + DRF 3.18.3) | models, constraints, services, money/tax (`core/money.py`), table-driven workflows, auth, permissions, validation, error envelope, pagination, idempotency, audit metadata, `csv_safe`, operator commands |
| Backend security | pytest (`backend/tests/security/`, app `tests/`) | S01–S49 named tests (49/49 mapped by `scripts/check_register.py`), permission matrix (every project route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired), visibility guard introspection, S05 full sweep, S20 single-origin request hardening, S23 startup/check tests, S24 backup/restore tests, S25 hostile address table, S27 trusted-proxy unit + real-socket IPv4/IPv6 spoof/bucket tests, S37 CSP nonce placeholder/substitution, S38 gunicorn/request limits, S39 fail-together runner, S40 importer isolation/secret, S41 egress isolation script/Compose/SSRF-primary tests, S42 DatabaseCache/throttle concurrency tests |
| Backend integration | pytest `-m integration` + PostgreSQL-only S16 tests + `tests/queue` | real PostgreSQL row locks/triggers, Procrastinate queue/isolation/retry/stalled-recovery/heartbeat/token payloads, DatabaseCache atomic increments/throttle limits, optional external ClamAV EICAR/INSTANCE test when a scanner is reachable (separate optional `clamav-integration` CI job; skips honestly locally) |
| Infra | pytest (`backend/tests/infra/test_compose_render.py`, `test_check_register.py`, `test_s35*`, `test_s36*`) | Compose YAML and rendered JSON hardening invariants (S22), profiles, single published `app` port, root multi-stage `Dockerfile` with absent runtime Node, combined runner/init/stop grace, no Redis/beat/worker service, app+worker heartbeat healthchecks, importer isolation defaults, register checker self-tests |
| Frontend unit/component | Vitest + Testing Library + `@vitest/coverage-v8` | forms/components, zod schemas, `lib/money.ts` strings, capability gating/no-fetch, confirm dialogs, imports/capture/media/schedules/purchasing/budgets/decisions/visits/suppliers/projects |
| End to end | Playwright + `@axe-core/playwright` | full Compose test/e2e stack journeys (auth, projects/invitations, rooms/requirements, media, products, decisions, budgets, purchasing, schedules, builder portal, capture, URL import) plus route-enumerated axe sweep at desktop and 360 px |

Standards from plan §13 remain in force: use real PostgreSQL in local tests, CI and production
(ADR 0041 decision 4; local tests start/documented with `make test-db-up`; ADR 0005 SQLite fallback
superseded for consolidation); tests use fictional data only (`seed_demo` uses `example.invalid` and
unusable demo passwords); every service has success/validation/permission tests and
concurrency coverage where relevant; never lower a coverage gate or weaken a test to pass;
CI calls `make` targets only with pinned uv 0.14.0 / Node 26.15.1 and frozen installs;
CI actions use `actions/checkout@v6` (SHA-256 repo, ADR 0013).

### Coverage gates (ADR 0028)

- **Backend overall ≥ 85 %** — enforced by `make test-backend` / `make coverage-backend`
  (`pytest --cov` over `apps` and `config`, `[tool.coverage.report] fail_under = 85`;
  migrations/tests omitted). CI uploads `backend/coverage.xml` and `coverage.json`.
- **Backend required paths ≥ 95 %** — `make coverage-backend-paths` runs
  `coverage report --fail-under=95` over `apps/*/services.py`, `apps/*/selectors.py`,
  `apps/*/permissions.py`, `apps/projects/capabilities.py`, `apps/projects/scoping.py`,
  `apps/projects/checks.py`, and fails if any required pattern matches no measured file.
- **Frontend ≥ 70 % lines** — `make test-frontend` runs `npm run test:coverage`
  (`vitest run --coverage` with `@vitest/coverage-v8`, v8 provider, lines threshold 70,
  includes `src/**/*.{ts,tsx}`, excludes only generated `src/lib/api/schema.d.ts` and test
  files; statements/functions/branches are also reported). CI uploads `frontend/coverage/`.
The Phase 15 observation below is historical and used the now-superseded SQLite local fallback; it is not a current baseline for the consolidated PostgreSQL-only target.

- **Observed locally on the Phase 15 tree after final-review and ADR 0037 fixes
  (2026-12-16):** backend **1880 passed, 8 skipped** (historical SQLite local fallback; PostgreSQL
  row-lock and real-ClamAV integration tests skip honestly in the default local run) with
  **94.34 % overall coverage** and **99 %** on the required
  `services.py`/`selectors.py`/permission paths; frontend **187 passed** with **76.9 %
  lines**; the then-current Phase 15 register check (historical; superseded by the
  S28–S31 and S27 additions and later phases — the register completes at S01–S45,
  45/45 ids and 426 named occurrences);
  `make ci` exit 0; full `make e2e` exit 0 with **20 Playwright tests passed** (2.4m,
  including both every-route axe sweep tests). Local real PostgreSQL S24 backup/restore
  verification and a live local `clamav/clamav:1.4.7` healthcheck/EICAR check were also
  observed. These are local observations, not GitHub CI evidence.

### Query-count tests at 1,000 rows

The shared helper `backend/tests/query_helpers.py` defines `QUERY_ROW_COUNT = 1000`,
`DEFAULT_PAGE_SIZE = 50`, `seed_rows()` (bulk-create with deterministic timestamps and
explicit `created_at`/`updated_at`), `assert_bounded_queries()`,
`assert_paginated_list_bounded()`, `assert_unpaginated_list_bounded()` and
`assert_get_bounded()`. Per-app `test_query_counts.py` files (budgets, comments, dashboard,
decisions, exports, products, projects, purchasing, requirements, suppliers, visits and
`backend/tests/media/test_query_counts.py`) seed 1,000 rows with `bulk_create` and assert
constant query bounds (envelope, page size/count, constant query count) for list endpoints,
so any N+1 regression blows the bound without scaling with collection size; related-object
and external-visibility variants are included where relevant. Keep these tests in the normal
backend suite and add/update them for every list endpoint.

### Trusted-proxy and real-socket tests (Consolidation Phase 2, ADR 0043)

`backend/tests/security/test_s27_trusted_proxy.py` covers the unit matrix and
real-socket integration tests over IPv4 `127.0.0.1` and IPv6 `::1` (trusted/
untrusted peer, IPv4-mapped IPv6, malformed/wildcard CIDRs, empty CIDRs, two
clients behind one trusted proxy getting distinct throttle buckets, malformed
XFF falling back to the real peer, and `is_secure()`/throttle source). Throttle
tests explicitly override test rates (`anon` 2/min in the test) so the
6000/min test default cannot make spoof assertions vacuous; production rates
remain pinned by `backend/tests/infra/test_throttle_settings.py`.
`test_s23_production_startup.py` covers `core.E013`/entrypoint non-loopback
refusal and `core.W001`; `test_compose_render.py` covers loopback defaults and
env wiring. Phase 6 removed the Next.js proxy/route handler and its tests; Django
is the single origin and the e2e `z-phase6-spa.spec.ts` proves direct untrusted
`X-Forwarded-*` headers share one throttle bucket (the pinned-hop distinct-bucket
logic remains covered by the S27 real-socket tests).

### Integration, PostgreSQL and optional ClamAV caveats

- For the consolidated target, local `make ci` requires PostgreSQL started with
  `make test-db-up` (ADR 0041 decision 4); the ADR 0005 SQLite fallback is superseded and
  `backend/config/settings/test.py` fails closed with the exact `make test-db-up`
  command/URL message when no PostgreSQL connection is configured (SQLite and other schemes
  are rejected). `make test-db-up` starts/reuses the pinned `postgres:17.12-alpine` container
  `renovation-test-db` on `127.0.0.1:55432` (database `renovation_test`); the documented URL
  is `postgres://postgres:postgres@127.0.0.1:55432/renovation_test`, and the Make test
  targets default to it unless `DATABASE_URL` is already set. CI's `test-backend` job runs
  against real PostgreSQL 17.12 (no Redis service since Phase 5 GO, ADR 0046);
  `make test-integration` runs the `integration`-marked optional ClamAV EICAR test plus
  `-k test_s16_` tests, and `make test-queue` runs the Procrastinate queue and S42
  DatabaseCache/throttle concurrency suites against real PostgreSQL. The default CI
  `integration` job (nightly, manual dispatch, and pushes to `main`) runs against
  PostgreSQL 17.12 with `SCAN_BACKEND=eicar_stub` and no ClamAV service; the separate optional
  `clamav-integration` job pins `clamav/clamav:1.4.7` (1.4.2 has no runnable Docker Hub
  tag), uses the image's official `clamdcheck.sh` healthcheck and sets `REQUIRE_CLAMAV=1`.
- **Optional ClamAV status (updated 2026-12-18, ADR 0042):** ClamAV is optional and not
  bundled; Compose ships no ClamAV service/profile/volume and no `clamdcheck.sh`.
  Production defaults to explicit `SCAN_BACKEND=none` with mandatory validation/sandbox
  decode. The pinned `clamav/clamav:1.4.7` image was verified live **locally** in Phase 15
  — `clamdcheck.sh` healthcheck passed and an EICAR scan returned the infected verdict.
  In the optional `clamav-integration` job (or when `REQUIRE_CLAMAV=1`, or `CI=true` with
  `SCAN_BACKEND=clamav`) the integration EICAR test **fails instead of skipping** on
  `ScannerUnavailable`, so an unhealthy/misconfigured scanner cannot produce a false pass;
  outside CI/required mode it still skips honestly when no scanner is reachable. The
  historical Phase 15 `integration` job (then bundled) succeeded in observed runs #21
  (head `deda1b1`), #24 and #25 (head `2d88a58`, all 9 jobs success, ADR 0039); production
  operator verification of any external daemon is still required (see
  [`BLOCKERS.md`](BLOCKERS.md) and [`HANDOVER.md`](HANDOVER.md)).
- **GitHub CI run #25 observed SUCCESS (all 9 jobs).** Run #21 (`49938703249`, head
  `deda1b1`) had 6/9 jobs succeed and 3 fail: `compose-check`/`test-backend` on the
  Compose rendered-bind assertion and `e2e` on the invalid-invite `role="alert"`
  strict-mode locator; fixed in `9e52df7` (ADR 0039). Run #23 (`49945832124`, head
  `9e52df7`) then had 8/9 jobs success, with `e2e` failing at test 15's `signIn` because
  the test-stack `anon` 60/min throttle accumulated 89 anonymous requests from fresh
  browser contexts (Redis MONITOR measured 55/60s locally; faster CI crossed 60); fixed
  test-only (`anon` 6000/min, production pinned) in `2d88a58`. **Run #25 (`50029838239`,
  head `2d88a585ed34605f4516fb18760b17b2947602792cf4d0e95dd947fc2458d4c2`, created
  `2026-12-17T10:18:15Z`, completed `2026-12-17T10:22:26Z`) observed success with all 9
  jobs success** (`lint-typecheck-layers`, `test-frontend`, `schema-check`, `compose-check`,
  `test-backend`, `security`, `integration`, `backup-restore`, `e2e`), and scheduled run
  #24 (`50020232244`, head `9e52df7`) also succeeded all 9 jobs. Local verification before
  push: `make ci` exit 0 (backend 1880 passed / 8 skipped, frontend 187, 94.34 %/99 %
  coverage, 76.9 % frontend lines, the then-current Phase 15 register check, security PASS
  14/14) and full `make e2e` **20 passed (2.2m)**. Published tags still point at `deda1b1`;
  scripted fresh-clone verification from `ae7e862` (20 passed, 2.2m) remains a local
  observation recorded in [`PROGRESS.md`](PROGRESS.md).
- S24 live PostgreSQL restore assertions require `S24_REAL_POSTGRES_RESTORE=1` (set by the
  CI `backup-restore` job; see [`BACKUP_AND_RECOVERY.md`](BACKUP_AND_RECOVERY.md)). Local
  real PostgreSQL S24 backup/restore verification was observed on 2026-12-16 and the CI
  `backup-restore` job succeeded in observed runs #21 (head `deda1b1`), #24 and #25.
- Local security scanning semantics: `make security` provisions nothing itself (run
  `make security-tools` once), skips genuinely missing scanners with an explicit message
  only outside CI, and treats missing tools/skips/errors/unallowlisted high or critical
  findings as fatal when `CI=true`. Image scans require `make build-images` first locally;
  CI builds images before `make security`. Observed locally: `CI=1 make security` exit 0
  with 14/14 allowlist entries matched; SBOMs in `security-reports/sbom/` (gitignored).
- Local toolchain note: Phase 15 historical local observations used Node 24.11.0/npm 11.6.1
  (per `docs/SECURITY.md`); CI pins Node 24.24.0 via `actions/setup-node`, matching the
  refreshed `node:24.24.0-bookworm-slim` base image. Keep parity when re-running release
  evidence.

### Accessibility sweep and keyboard coverage

The route-enumerated axe sweep lives in `frontend/tests/e2e/a-axe-sweep.spec.ts` and checks
every page under `frontend/src/app` at 1280×900 and 360×740, including public/error/invite
states and every authenticated project route, with zero axe violations and no horizontal
overflow; new pages must be added to its explicit route lists. Keyboard notes (skip link
and focus visibility, native form controls/error alerts, native `<dialog>` confirmation
focus trapping/Escape, DOM-ordered navigation, capture/scanner keyboard path) are in the
"Keyboard and axe accessibility walkthrough (Phase 15)" section below. Observed locally
(2026-12-16): full `make e2e` passed **20 Playwright tests** including both
`a-axe-sweep.spec.ts` tests (public routes + `/healthz`, and every authenticated project
route at desktop and 360 px) with zero axe violations and no horizontal overflow.
The e2e stack runs all journeys as one seeded owner; `config.settings.test` raises only
the generic authenticated DRF `user` rate to `6000/min` (ADR 0037) so the full suite and
axe sweep do not trip the production `600/min` limit. Production stays `600/min`; the
guard test is `backend/tests/infra/test_throttle_settings.py`.

### E2E stack and commands

`scripts/e2e.sh` builds the single root image and starts `docker compose -f compose.yaml
-f compose.build.yaml -f compose.test.yaml -f compose.e2e.yaml up -d --build` (the
single-origin Django `app` serving the exported static SPA on `127.0.0.1:3000`, with
test-settings `app`/`importer` (combined runner), explicit `SCAN_BACKEND=eicar_stub`, no bundled
ClamAV service, URL import off by default), checks `command -v node` is absent in the
running app container, waits for `http://localhost:3000/healthz`, migrates, seeds the e2e
operator user and a Phase 6 SPA user via `create_user --password-env` (falling back to
`set_password`), clears stale MFA devices for reruns, and runs `npx playwright test` with
`PLAYWRIGHT_BASE_URL=http://localhost:3000`. Cleanup always
attempts Compose teardown; a teardown failure overrides a successful test run and is never
masked. Every path is quoted through a `compose()` helper so workspace paths with spaces
work. The Playwright Chromium install is not masked: `if ! npx playwright install chromium`
prints a clear error telling you to run `make e2e-deps` and exits non-zero (no `|| true`);
CI (`make e2e-deps` before `make e2e`) and `scripts/fresh_clone_test.sh` install
browser/OS dependencies first. `make e2e-deps` always installs Chromium non-root
(fail-closed) and attempts OS-dependency elevation only when root, passwordless sudo (CI)
or an interactive sudo/su terminal is available; otherwise it prints the manual command
and Playwright still fails closed at launch if required shared libraries are missing
(ADR 0038).

Commands (from the repository root; CI uses the same Make targets):

```sh
make doctor                 # check resolved uv/node/npm
make setup                  # frozen uv sync + strict npm ci + .env from .env.dev.example if absent
make test-db-up             # start the local PostgreSQL test database (PostgreSQL-only target)
make preflight              # scripts/preflight.sh tool inventory (optional)
make lint                   # ruff check/format-check + eslint
make typecheck              # mypy strict + tsc --noEmit
make layers                 # import-linter contracts (2 kept, 0 broken)
make test-backend           # pytest + backend coverage gates (overall >=85%, paths >=95%)
make coverage-backend       # same coverage invocation and path gate
make coverage-backend-paths # coverage report --fail-under=95 over required paths
make test-frontend          # Vitest coverage with >=70% lines gate
make frontend-build         # Next static export + route manifest + nonce placeholders -> frontend/.dist
make test-phase6            # Phase 6 SPA/CSP/S20/S37/S38 single-origin tests
make test-infra             # S22 Compose YAML/rendered JSON tests
make test-integration       # integration-marked optional ClamAV + PostgreSQL S16 tests (skips if absent outside CI; default CI job uses SCAN_BACKEND=eicar_stub, optional clamav-integration job uses REQUIRE_CLAMAV=1)
make test-queue             # Phase 5 Procrastinate queue/isolation/retry/heartbeat + S42 DatabaseCache/throttle concurrency (real PostgreSQL)
make test-phase5            # targeted Phase 5 suites (queue, S42, S23/S26/S27/S45, password reset, invitations, health, throttle, Compose)
make test-s24               # S24 backup/restore/verify suite (live PG when enabled)
make migrations-check       # makemigrations --check --dry-run
make check-register         # S01–S49 named-test register check (49/49)
make security-verify        # consolidated security verification (Phase 8, ADR 0051)
make check-egress-isolation ARGS='--dry-run'   # operator egress script dry-run (S41)
make test-phase8            # Phase 8 targeted suites (S41/register/Compose)
make check-production       # production-tagged checks + check --deploy --fail-level ERROR
make schema-check           # OpenAPI + generated frontend types drift check
make compose-check          # docker compose config (or YAML fallback)
make security-tools         # one-time pinned scanner binary provisioning (SHA-256 verified)
make security               # scanners/SBOM/allowlist gate (CI=true never skips)
make build-images           # build the single renovation-app:ci image for scans
make e2e-deps               # install Playwright Chromium (non-root) + OS deps when elevation is available (ADR 0038; run before make e2e)
make e2e                    # Compose test/e2e stack + Playwright + axe sweep
make ci                     # lint, typecheck, layers, test-backend, test-frontend,
                            # schema-check, compose-check, check-register, check-production,
                            # migrations-check, security
```

Local targeted examples (from `backend/` with `uv`; use `../.tools/bin/uv` if relying on
the documented local `.tools/` provisioning):

```sh
cd backend && uv run pytest tests/security/test_permission_matrix.py -q
cd backend && uv run pytest tests/security/test_visibility_guard.py tests/security/test_s05_response_redaction.py -q
cd backend && uv run pytest apps/projects/tests apps/audit/tests -q
cd backend && uv run pytest -k "s01 or s02 or s03 or s04 or s05 or s06 or s09 or s10 or s18" -q
cd frontend && npx vitest run
cd frontend && npm run test:coverage
```

### Fresh-clone verification instructions and observed result

The repository commits `scripts/fresh_clone_test.sh` (ADRs 0034, 0038). **Consolidation note (Phase 0, ADR 0041 decision 4):** the consolidated target is PostgreSQL-only; `make test-db-up` starts the pinned local test database, test settings fail closed without PostgreSQL, and `scripts/fresh_clone_test.sh` verifies `make setup` created a PostgreSQL `DATABASE_URL` and its `scripts/e2e.sh` stack asserts the backend test container uses PostgreSQL. The observed results below are Phase 15 history where the superseded SQLite fallback applied.

**Observed result (2026-12-16): PASS, exit 0** from commit
`ae7e86205c1eedfb7872e002f21b223e4a3a81877145f14d01285da2b74cc5fb` (`ae7e862`, Phase 15
plus the ADR 0038 `e2e-deps` fix).

Exact command (run from the repository root, 2026-12-16 23:51:57Z → 23:57:13Z):

```sh
./scripts/fresh_clone_test.sh --source "$PWD" --ref HEAD \
  --workdir /home/gekko/fresh-clone-phase15-20261216 --keep-workdir
```

Observed phases:

1. Cloned committed `HEAD` (`ae7e862…`) into the empty workdir with no `.env`, `.tools`,
   `.venv` or `node_modules`; `make setup` copied `.env.example` → `.env`, ran frozen
   `uv sync` (90 packages; uv 0.13.15, Python 3.13.18) and `npm ci` (694 packages; Node
   v24.11.0/npm 11.6.1).
2. Dev stack (`compose.yaml` + `compose.dev.yaml`, project
   `renovation-fresh-clone-20261216235157-27144-dev`) started detached, all services
   healthy, `http://localhost:3000/healthz` passed at 23:52:36Z.
3. `manage.py migrate` applied all migrations (including
   `accounts.0002_alter_securityevent_event_type`) and `seed_demo` created fictional demo
   data (`project='DEMO: Fictional Renovation'`, `order=PO-0001`, `delivery=received`,
   `revision=1`).
4. Dev stack torn down (containers, volumes and network removed) at 23:52:46Z.
5. `make e2e-deps` exited 0: Chromium install succeeded non-root; the Playwright OS
   dependency dry-run was unavailable / reported optional packages missing and no
   non-interactive elevation was available, so the target printed the manual command
   (ADR 0038). Chromium still launched and passed the suite.
6. `make e2e` in the second isolated project
   (`renovation-fresh-clone-20261216235157-27144-e2e`) **passed 20 Playwright tests in
   2.2m** (all journeys, both every-route axe sweep tests, auth and healthz); teardown
   removed containers, network and volumes; script printed `fresh-clone verification
   PASSED` at 23:57:13Z and the cleanup trap reported `e2e stack inspected/torn down`.
7. Post-run cleanup verified: `docker compose ls -a` empty, `docker ps -a` empty, no
   `renovation*` volumes or networks, port 3000 free.

Evidence retained: workdir `/home/gekko/fresh-clone-phase15-20261216` (clone checkout +
`fresh_clone_test.log`, 1094 lines / 47,687 bytes); combined console transcript
`/home/gekko/fresh-clone-phase15-20261216-console.log`. The workdir is under `/home/gekko`
because this environment's Flatpak terminal delegates Docker through `host-spawn` and the
host daemon cannot read the sandbox-private `/tmp` (an earlier attempt with a `/tmp`
workdir failed at `--env-file` resolution before stack startup — environmental, not a
repository defect).

First attempt failure (honest record): the first run from commit `7aa0a67` passed phases
1–5 but failed phase 6/7 `make e2e-deps` with exit 2 and `Failed to install browsers /
Error: spawn su ENOENT`: Playwright `install --with-deps` unconditionally escalates via
`sudo`/`apt-get`, unavailable in the non-interactive sandbox terminal and requiring a
password on the host. Fixed in `ae7e862` (ADR 0038) by splitting the non-root,
fail-closed Chromium install from OS dependency installation attempted only when
elevation is available; the rerun from `ae7e862` passed.

To rerun on another host (port 3000 must be free; host prerequisites below):

```sh
scripts/fresh_clone_test.sh [--source PATH_OR_URL] [--ref REF] [--workdir DIR] [--keep-workdir]
scripts/fresh_clone_test.sh --help
```

Host prerequisites: `git`, `make`, `curl`, Docker Engine with Compose v2, `uv`, Node.js 26
with `npm` (or the documented host-provisioned `.tools/` toolchain, never copied into the
clone), local PostgreSQL via `make test-db-up` for backend tests (consolidated PostgreSQL-only
target, ADR 0041 decision 4), and port 3000 free. The script:

1. clones committed HEAD (or `--ref`) into an empty temporary directory with no `.tools`,
   `.env` or caches (fictional/placeholder configuration only), with `--workdir` refused if
   non-empty, inside/containing the source, or unsafe;
2. runs `make setup` and confirms `.env` was created from `.env.dev.example`;
3. starts the dev stack detached (`compose.yaml` + `compose.dev.yaml`) under an isolated
   Compose project name; the dev `app` startup now auto-runs preflight + migrations before
   the runner (ADR 0053), while the script still waits for `http://localhost:3000/healthz`
   and runs an idempotent `migrate` plus `manage.py seed_demo` through the app service
   (development/test only; fictional data);
4. tears the dev stack down (teardown failures are never masked), runs `make e2e-deps`
   (non-root Chromium plus OS dependencies when elevation is available, ADR 0038), then
   `make e2e` in a second isolated project so the e2e stack starts from a clean database;
5. always attempts teardown for both stacks and exits non-zero on any failure (teardown or
   browser-install failures override a successful test run), keeping an auto-created workdir
   on failure for diagnosis.

Record the exact commit, commands, outputs and date in `docs/PROGRESS.md` (never claim an
unobserved run). Any failed step fails the fresh-clone verification.

## Consolidation Phase 1 tests (ADR 0042)

- **Phase 1A:** PDF upload acceptance tests were replaced by rejection tests; exports tests cover CSV-only generation and the narrow read-only legacy PDF download (headers, visibility, 304, missing bytes); `report_legacy_pdfs` is read-only; frontend unit/e2e tests assert CSV downloads and no PDF link.
- **Phase 1B:** `backend/tests/media/test_phase1_upload_hardening.py` provides named `test_s28_*` (image-only magic allowlist, declared/detected mismatch, missing/generic MIME, animated WebP, JPEG trailing archive, truncated), `test_s29_*` (sandbox EXIF/GPS stripping, memory/CPU/wall limits via seams, timeout/nonzero/non-Linux guard, failure to `invalid_image`), `test_s30_*` (media/exports headers, CORP, content-disposition, safe 304s, HTML/SVG never served), and `test_s31_*` (`none` recorded/validated, ClamAV outage fail-closed/no fallback, unknown backend rejected, no bundled Compose ClamAV, optional `clamav-integration` job). Existing `test_s11_*`/`test_s12_*`/`test_s13_*` remain and now exercise the explicit stub mode. `test_s23_production_startup.py` covers both accepted production scan modes, E011 failures and the `make check-production` target; `test_compose_render.py` asserts the ClamAV service removal and CI job split.
- Local/e2e stacks explicitly set `SCAN_BACKEND=eicar_stub`; production defaults to `none`; the optional external ClamAV backend is proven by the separate `clamav-integration` CI job (not required for default production).

## Historical phase counts and additions (Phases 2–14; final Phase 15 summary above)

> Historical note: the Phase 13/4 bullets below name the pre-consolidation Next.js proxy pieces (`proxy-policy.test.ts`, `src/proxy.ts`, S20 proxy header/timeout tests). Consolidation Phase 6 (ADR 0048/0049) removed the proxy and those tests; Django single-origin serving and `Permissions-Policy` are covered by the S20/S37 `test_phase6_spa.py` suites above.

- Historical Phase 13 note: products backend suite +9 (completion success/payload-ignores-extra-fields/status-candidate/manual-transitions/audit ids-only, missing/null/blank-name validation, S03 cross-project + archived requirement via serializer and service, 409 archived draft/non-draft/double-complete, S04 complete capability-first ordering for anonymous/non-member/revoked/expired/builder/viewer/editor, S05 external draft list empty + retrieve 404 + complete 403, GTIN regression preserving barcode, complete→propose decision succeeds, draft-list query bound ≤10), media `test_media_unassigned.py` (3: internal filter composes deleted/schedule_export/link exclusions, S05 external visible subset, unassigned query bound ≤12), S04 permission matrix +8 (`option_complete` × all actors; 100% route template coverage), S05 full sweep extended (draft sentinel, `options/?is_draft=true`, draft detail 404, draft complete verb, owner positive control); frontend unit +11 (`capture.test.tsx` 9: mocked native detector restricted formats/detection fills/stops tracks, permission denial→manual, invalid GTIN rejected pre-API, draft+linked upload/resume PATCH+complete, Save-and-complete requires requirement, retry preserves File/values and reuses `uploadAssetXhr` without duplicate draft, optional supplier+price project defaults, envelope field errors + ambiguous failure directs to draft list/Files library, external forbidden state fires no capture queries; `media-unassigned.test.tsx` toggle; historical `proxy-policy.test.ts` camera=(self), removed in Phase 6) and nav Capture gating update; e2e journey 7 `a-capture.spec.ts` at 390px (fixture photo → draft → Resume → assign requirement → complete → visible on requirement; builder denial; axe desktop+390px; 360px no h-overflow). Observed 2026-12-15: `make ci` PASS (backend **1433 passed + 7 skipped**, frontend **119 passed** in 20 files, infra **2 passed**), `make e2e` PASS (**16 Playwright tests**), `makemigrations --check` clean, layers KEPT.

- Phase 10 adds: budgets backend suite (27 tests: §4.4 scenario table — estimate-only, approved-only, partial/full order, actual override, delivery charge, mixed tax bases, foreign currency, cancelled/archived requirements incl. delivered-then-archived, multi-selection, draft/cancelled orders ignored, unpriced-approved-no-estimate-fallback, null-estimate unpriced, no-room bucket, category/room independence, contingency, unallocated identity Σcat+unallocated=project forecast, planned=0 no allocation — plus allocation validation, S02/S03/S05/S15, audit-no-notes, currency lock, query-count bound ≤15), S04 matrix extension (+4 routes × 8 actors), visibility-guard classification, frontend budgets unit tests (6: schemas, gating incl. no-fetch without `budget.view`, warnings, read-only editor), e2e journey 4 second half (`a-budgets.spec.ts`: allocation → estimate → approve priced option → forecast change, builder with/without `can_view_budget`, axe desktop + 360px). Observed 2026-12-15: `make ci` PASS (backend 1281 passed + 5 skipped, frontend 101 passed, infra 2 passed), `make e2e` PASS (13 Playwright tests), `makemigrations --check` clean, layers `phase10-layers` KEPT. No commit/tag in the implementing subtask (orchestrator gate); GitHub-green NOT claimed.
- Phase 11 adds: exports backend suites (24 tests: issue/snapshot determinism, S17 idempotent issue, S18 trigger, S19 formula + csv.writer scan, S05 download matrix, S02 cross-project, reports, 429 throttle, purge-skip with a real snapshot, media-route exclusion, on_commit eager generation, PDF smoke via pypdf, CSV columns), S04 matrix extension (+8 routes x 8 actors), visibility-guard classification (`include_prices`), frontend schedules unit tests (4) + proxy timeout tests, e2e `0-schedules.spec.ts` (issue -> ready -> PDF download, axe desktop + 360px).
- Phase 9 adds: purchasing backend suite (workflow all-pairs PO 25 + delivery 9, money/tax table cases incl. half-up edge and foreign-currency exclusion, S02/S03/S05/S15/S16/S17, guards A9/A15, currency-lock activation, query-count bound incl. deliveries+lines, S05 approved-items redaction, empty-lines receive rejection), S04 matrix extension (+14 routes × 8 actors), core idempotency tests (replay/conflict/missing/per-user/purge), frontend purchasing unit tests (6: schemas, capability gating incl. external no-fetch, price-redacted rendering), e2e journey 5 (`a-purchasing.spec.ts`: create → place → schedule → partial receive → full receive, requirement progression visible, builder-with-orders.view read-only, builder-without denial, axe desktop + 360px). Observed 2026-12-15: `make ci` PASS (backend 1222 passed + 5 skipped, frontend 95 passed, infra 2 passed; ruff/mypy/eslint/tsc/layers/schema-check/compose-check clean); `make e2e` PASS (12 Playwright tests).

- Phase 2 baseline: `make ci` **PASS** — backend pytest **241 passed**; frontend vitest **36 passed** (8 files); infra **2 passed**; ruff, mypy (87 files), eslint, tsc, layers (1 kept), schema-check and compose-check all clean. `make e2e` **PASS** — **5 passed** (Phase 2 journey, auth journey, axe login, second-context denial, healthz).
- Phase 3 adds: 169-pair transition table test (independent literal oracle, F2), seeding/backfill migration test (F4), archive-guard registry, query-count bounds (requirements list + dashboard, F3), archived retrieve/restore regression tests (F1), restore archived-project guard (F5), category race 409 tests (F6), S03/S05/S15 Phase 3 security tests, extended S04 matrix (291 cases), frontend zod/money/capability tests, and e2e journey-1 with axe (desktop + 360px list/detail/room-detail) incl. archive→restore journeys. Test settings use the fast MD5 hasher (test-only; production hashers unchanged) so the enlarged matrix stays runnable.
- Historical Phase 4 note: media pipeline tests (upload/process/serve/share/link/purge/stale/quota, `backend/tests/media/`), S05/S10/S11–S15/S21/S23 security tests (`backend/tests/security/test_phase4_media_security.py`, real-ClamAV test `integration`-marked and skipped without a scanner), S04 matrix extension (10 asset routes × 8 actors = 80 cases), frontend media unit tests (6) + historical S20 proxy header/timeout tests (removed in Phase 6), e2e journey 3 (upload → processed on room/requirement/files + axe desktop/360px). Observed 2026-12-14: `make ci` PASS (backend 550 passed + 1 integration skipped of 551 collected, frontend 48 passed, infra 2 passed); `make e2e` PASS (7 Playwright tests). Real ClamAV was not available locally — unit/e2e used the stub; the integration test was skipped, not claimed.
- Phase 5 adds (frontend slice): suppliers unit tests (12: zod website/email/phone/name rules, `safeHttpUrl`, directory search/filter/archived rendering, `internal.view`/`catalog.write` gating incl. external-never-sees-data, create-form API-envelope error mapping, supplier/branch archive-restore confirmation) and e2e `a-suppliers.spec.ts` (create supplier + branch, edit both, archive/restore both, axe desktop + 360px on directory and detail); media `linkSchema`/`PhotoGallery`/`FilesLibrary` extended with the `supplier` target (media unit test updated). Observed 2026-12-14: `make ci` PASS (backend 659 passed + 1 skipped, frontend 60 passed in 11 files, infra 2 passed; lint/tsc/layers/schema-check/compose-check clean); `make e2e` PASS (8 Playwright tests).
- Phase 5 expert-review fix pass (2026-12-14): +2 backend tests (409 double-archive/restore-of-active over HTTP; service validation rejecting over-length phone/bad website/email instead of truncating), query-count bound ≤10 over a 25-row fixture (observed 9), external-member no-fetch assertions (no `/suppliers/` or `/assets/` GET) inside the existing suppliers unit tests (frontend count unchanged at 60), and e2e extended with a supplier photo upload (supplier media link) + second-context builder denial. Observed after fixes: `make ci` PASS (backend **661 passed + 1 skipped**, frontend 60 passed, infra 2 passed); `make e2e` PASS (8 Playwright tests).
- Phase 6 adds: products backend tests (54 in `apps/products/tests/test_products.py`: 16-pair workflow table with independent literal oracle, GTIN/specifications/dimensions/product_url/price validation, draft rules, comparison tax conversion both directions + round-once, unpriced/foreign-currency, currency lock, `option_counts` internal/external, query-count bounds incl. a 6-option comparison, S02/S03/S05/S15, audit assertions, media-hook visibility) and the S04 permission-matrix extension; expert-review regressions (external hidden-option offers/prices 404 oracle, draft-completion-via-PATCH rejection, comparison price-status neutrality without `prices.view`, external-with-`prices.view` price-create 403). Frontend: `products.test.tsx` (17 tests: GTIN/barcode incl. space rejection, specifications/dimensions/`.5` form, decimal-place caps amount ≤4dp/tax_rate ≤2dp, capability gating + price redaction, reject confirmation flow). E2E: `a-products.spec.ts` journey 2 (add options, offer + price, compare, reject, restore, axe desktop/360px). Observed 2026-12-14: `make ci` PASS (backend **851 passed + 1 skipped**, frontend **77 passed** in 12 files, infra 2 passed; lint/tsc/mypy/layers/schema-check/compose-check clean); `make e2e` PASS (**9 Playwright tests**).
- Phase 7 adds: visits backend tests (13 in `apps/visits/tests/test_visits.py`: CRUD + audit ids-only, filters, S02 cross-project, S03 FK/M2M/branch-mismatch/archived-parent rejection, S05 external 403 + no data, S15 inert payloads, completion rules incl. double-complete 409 and archived-visit immutability, double-archive/restore 409, service validation incl. future `visited_on` allowed, archived-project 409, media-hook fail-closed visibility, query-count bound ≤12 over 10 rows) and the S04 matrix extension (11 visit/action routes × 8 actors = 88 cases). Frontend: `visits.test.tsx` (6 tests: zod schemas, internal rendering, external forbidden state + no-fetch assertions, shortcut prefill submitted on create, detail linked names + complete action, edit preserves branch/links). E2E: `a-visits.spec.ts` (log visit from supplier-page shortcut with `?supplier=` prefill, link requirement+option, photo upload, add/complete action, archive/restore, builder denial, axe desktop + 360px). Observed 2026-12-14: `make ci` PASS (backend **952 passed + 1 skipped** of 953 collected, frontend **83 passed** in 13 files, infra 2 passed; lint/tsc/mypy/layers/schema-check/compose-check clean); `make e2e` PASS (**10 Playwright tests**).
- `makemigrations --check --dry-run`: clean.

## Running targeted suites (reference)

Use the current Make targets in the Phase 15 overview above for the release gate
(`make ci`, `make e2e`, `make test-backend`, `make test-frontend`, `make check-register`,
`make check-production`, `make test-s24`, `make security`). For focused investigation,
the following targeted commands are useful (from the repo root; `uv` may resolve from PATH
or the documented `.tools/bin/uv` provisioning per ADR 0008):

```bash
cd backend && uv run pytest tests/security/test_permission_matrix.py -q   # S04
cd backend && uv run pytest tests/security/test_visibility_guard.py tests/security/test_s05_response_redaction.py -q  # S03/S05
cd backend && uv run pytest apps/projects/tests apps/audit/tests -q      # services + security
cd backend && uv run pytest -k "s01 or s02 or s03 or s04 or s05 or s06 or s09 or s10 or s18" -q
cd backend && uv run pytest tests/security/test_s23_production_startup.py tests/security/test_s24_backup_restore.py -q
cd backend && uv run pytest tests/infra -q
cd frontend && npx vitest run
```

---

## Phase 8 additions (ADR 0021)

- Backend `apps/decisions/tests/test_decisions.py` + `apps/comments/tests/test_comments.py`: decision workflow all-pairs (independent oracle), system-transition tables for options and requirements (B2), propose/approve/decline/revoke success + validation (blocked statuses, duplicate 409, option draft/rejected/archived/wrong-requirement), supersede flow with original-approver audit metadata, multi-selection approve/revoke, editor-without-`can_approve` capability pin (M2), reject auto-decline + option/requirement archive guards + `allow_multiple_selections` immutability (B3/M6/M7), `decision_in_use` fake-guard stub (B4), S02/S03 cross-project, S05 external decisions/comments, S15 inert note/body/reason absent from audit, timeline kinds + query counts (timeline ≤4 selector queries), S16 concurrent approvals (`transaction=True`, barrier threads; same-decision race PostgreSQL/CI-backed, skipped only in historical SQLite runs).
- S04 permission matrix extended with 7 decision/comment routes × 8 actors (history route now owned by `RequirementTimelineViewSet`).
- Frontend `decisions.test.tsx` (6 tests: quantity-string zod validation, owner approve-via-confirm-dialog, external no-decisions-query gating, builder shared-only comment visibility options) and e2e `a-decisions.spec.ts` (journey 4 first half: propose → approve → approved visible; builder sees approved + shared comment only, no Decisions section; axe desktop + 360px).

## Phase 12 additions (ADR 0025)

- Backend `apps/projects/tests/test_membership_expiry.py`: expiry task once-only + idempotent + revoked/future skipped + re-expiry re-notes, last-owner expiry matrix (sole/staggered/demote/accept blocked/allowed/revoke blocked), S10 next-request denial, and two-thread S16 owner-change races (expiry-vs-expiry, demote-vs-expiry; `transaction=True` barrier threads, run on PostgreSQL in the consolidated target/CI instead of historical SQLite).
- Backend `backend/tests/security/test_s05_full_sweep.py`: builder/viewer x all 8 flag combinations GET sweep over the enumerated route families with sentinel response-body assertions, verb sweep with mutation counts across membership/invitation/catalog/orders/budget/media/revisions/audit, owner positive control, `issued_by_name` shareable-attribution sentinel test, and fail-closed `MembershipSerializer` test.
- Frontend nav unit tests (+3) and e2e journey 6 (`a-builder-portal.spec.ts`: shared revision + invite builder + shared-only view + PDF download + revoke denial; axe desktop + 360px).

## Phase 14 additions (ADR 0027)

- Backend `apps/imports/tests/test_s25_safe_http.py` (141 tests): hostile URL/address table incl. full IANA special-purpose IPv4/IPv6 deny prefixes (`2001::/23` ORCHIDv2/DETs, `5f00::/16`, `2620:4f:8000::/48`, AS112/AMT IPv4), validated-IP binding, IDNA hostname TLS verification, default verifying-context path, redirects/downgrade/body cap/content-type/duplicate `Content-Encoding` (`get_all()`), and one monotonic deadline across DNS (clock-advancing and wall-clock blocked resolver daemon bounded wait), connect, TLS handshake (including the production default path's non-blocking `do_handshake()` loop driven through `select` and deadline abort closing both sockets), headers and body; insecure `ssl_context` seam rejection.
- Backend `apps/imports/tests/test_extraction.py` (11 tests): untrusted title/OG/JSON-LD suggestions, tag stripping, prices remain strings, malformed input tolerance, extraction caps aligned with ProductOption API/frontend limits (name/manufacturer/sku 200, gtin/barcode 64, description 500).
- Backend `backend/tests/security/test_s26_url_import.py` (54 tests): suggestions-only (never creates/overwrites products), actor matrix redaction, worker rechecks/idempotency, feature-off ordering (repeated disabled POSTs always 404, archived project feature-off 404, anonymous 401, non-member/revoked/expired 404, builder/viewer 403), cross-project detail rejection (job of B via A URL 404, own project 200; non-member denied), POST throttle 20/hour and GET detail unthrottled.
- Infra `backend/tests/infra/test_compose_render.py`: URL-import Compose env defaults, `importer` profile/queue/networks/hardening (no ports, no media volume), dev override and env examples (expanded in Phase 5 for no Redis/beat and heartbeat healthchecks).
- Frontend `frontend/tests/unit/imports.test.tsx` (12 tests): schema/result parsing, all error codes, per-field suggestions, capability gating, pending→running→succeeded polling, per-field Use this without auto-save/overwrite, edit-form PATCH only on Save, failed job, POST 404 feature-off, 429 throttle, and a mid-flight poll error (200 running → 404 feature-off) stopping polling with no stale spinner after one interval.
- Observed 2026-12-16 (final pre-commit polish): targeted backend imports + S26 **206 passed** (S25 **141**, extraction **11**, S26 **54**); `make layers` **2 kept, 0 broken** (`phase14-imports-independence`, `phase14-layers`); infra **3 passed**; `makemigrations --check --dry-run` clean; `make schema-check` clean; `make ci` **PASS exit 0** (backend **1657 passed + 7 skipped**, frontend **133 passed** in 21 files, infra **3 passed**; lint/types/schema-check/compose-check clean). `make e2e` was not re-run in this backend/docs polish (frontend unchanged); the prior frontend subtask observed `taskset -c 0 make e2e` **PASS exit 0** (**18 passed**), after an unpinned run hit only the pre-existing `a-purchasing.spec.ts` cumulative-throttle timeout (17 passed incl. both `a-url-import.spec.ts`).

## Keyboard and axe accessibility walkthrough (Phase 15)

The route sweep in `frontend/tests/e2e/a-axe-sweep.spec.ts` uses the real Compose e2e stack with seeded fictional data only (an owner account plus one generated project, room, requirement, option, approved decision, supplier, visit, order, schedule revision and invitation; no real names, addresses or hostnames). It explicitly enumerates every page under `frontend/src/app`:

- Public pages: `/`, `/login`, `/mfa`, `/reset-password`, `/reset-password/confirm?token=…`, `/invite/[token]` (both the invalid/expired error state and a valid invitation), plus the `/healthz` JSON route.
- Authenticated pages: `/account`, `/projects`, `/projects/[id]`, `…/audit`, `…/budget`, `…/capture`, `…/files`, `…/members`, `…/options/[optId]`, `…/orders`, `…/orders/[oid]`, `…/requirements`, `…/requirements/[reqId]`, `…/requirements/[reqId]/compare`, `…/rooms`, `…/rooms/[roomId]`, `…/schedules`, `…/schedules/[revId]`, `…/settings`, `…/suppliers`, `…/suppliers/[sid]`, `…/visits`, `…/visits/[vid]`. New pages must be added to the explicit `PUBLIC_ROUTES` / `projectRoutes` lists in that spec.
- Every route is checked at desktop (1280×900) and 360×740 using `@axe-core/playwright` with zero axe violations (the same strict assertion used by the existing journey specs), and the document must have no horizontal overflow at either width. The sweep also covers the public invitation error state, the signed-out and signed-in invitation views, and the authenticated pages with their real loading/empty states using fictional data.

Keyboard walkthrough results and automated checks:

- **Skip link and focus visibility:** `frontend/src/app/layout.tsx` renders a visually hidden “Skip to main content” link as the first focusable element; it becomes visible on keyboard focus, has a visible focus ring, and targets `#main-content` (the wrapper with `tabIndex={-1}`). On every swept route the first `Tab` must focus this skip link with non-zero size and a visible focus indicator, and `Enter` must move to `#main-content`. Interactive controls use `focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-neutral-900` (plus `min-h-11` touch targets on primary controls and links), verified visually and by the same focus-ring assertion.
- **Forms:** Text inputs, selects, checkboxes and submit buttons are native controls in DOM order, so `Tab` / `Shift+Tab` reaches every field and `Enter` submits; validation errors render as text near fields and API/form errors render with `role="alert"` (announced by screen readers). The auth, reset-password, project, room, requirement, supplier, visit and purchasing journeys are exercised through these native controls in the existing Playwright specs; the route sweep verifies keyboard entry/focus, axe form rules and labels on every route containing them.
- **Dialogs, confirmations and modals:** Consequential actions use the native `<dialog>` in `ConfirmDialog` with `showModal()` (browser focus trapping), `aria-labelledby` / `aria-describedby` pointing at per-instance title/description IDs, `Escape` routed through `onCancel`, and Cancel/Confirm buttons reachable by keyboard. Existing journey specs use the confirm dialogs; the unit tests (`confirm-dialog.test.tsx`, `projects-management.test.tsx`, `rooms-categories-dashboard.test.tsx`) exercise confirm/cancel paths and ensure dialog IDs are unique on pages with multiple dialogs (members and invitations).
- **Menus/navigation:** The project navigation (`nav aria-label="Project"`) is a plain list of links in DOM order with visible focus rings; capability-gated links are omitted for roles without the capability (owner/editor/builder/viewer gating is covered by unit/e2e capability tests). The mobile 360px layout wraps navigation links instead of hiding keyboard reachable actions; the sweep confirms no horizontal overflow at 360px on every route.
- **Capture and scanner path:** Capture requires an explicit button activation to request camera permission; the file-input path (`setInputFiles` with a fictional fixture image) and manual GTIN/name entry are keyboard operable, and the route sweep covers `/projects/[id]/capture` at desktop and 360px. Error and permission-denial states are announced in the same alert/status regions as the forms.
- **Verification commands:** `make e2e` runs the full Playwright suite (including the sweep) against the test stack; a focused run is `cd frontend && PLAYWRIGHT_BASE_URL=http://localhost:3000 npx playwright test tests/e2e/a-axe-sweep.spec.ts`. The scan is deterministic fictional data and does not assert real ClamAV/network behaviour.
- **Observed (2026-12-16):** focused Compose e2e run of `a-axe-sweep.spec.ts` passed **2 Playwright tests** (public pages + `/healthz`; all 23 authenticated project routes + valid invitation signed-out/signed-in) at 1280×900 and 360×740 with zero axe violations, no horizontal overflow and the skip-link/focus assertions above.
- **CI locator fix (ADR 0039, 2026-12-17):** in GitHub CI run #21 the public sweep's invalid-invite readiness check hit a strict-mode violation because unfiltered `getByRole("alert")` matched both the page error alert and Next.js's empty `#__next-route-announcer__` alert; the locator now filters by the error message `Invitation link is invalid or expired.`. Local `make e2e` after the fix passed **20 Playwright tests (2.2m)** including both axe-sweep tests.

## Consolidation Phase 3 test additions

- `make test-db-up` starts the pinned PostgreSQL used by all backend tests.
- Phase 3A/3B suites: `backend/tests/security/test_s32_bootstrap_password_change.py`
  (bootstrap credentials, forced change, endpoint restriction, permission-matrix
  extension), `test_s33_secret_resolution.py` (env/_FILE fail-closed validation,
  preflight generation/0600/0700, backup semantics),
  `test_s34_local_mode_network.py` (loopback default, explicit insecure HTTP,
  TRUSTED_ORIGINS schemes, wildcard hosts), `test_s35_release_supply_chain.py`
  (static/mocked release workflow: GHCR login token non-disclosure, build-once
  digest binding and scan-evidence/pushed-digest match, Make wrappers/tag
  exclusions, dry-run-only dispatch with validated version input, cosign
  fail-closed/identity pinning, raw report cleanup),
  `test_s36_base_image_hygiene.py` (Debian 13 digest
  pins/OCI labels/allowlist scope), rewritten
  `backend/tests/infra/test_compose_render.py` (single port, bind mounts,
  `!reset`/`!override` loader, role rename) and extended S23 role/E004-E013
  entrypoint tests.
- Frontend: `frontend/tests/unit/change-password.test.tsx` and the Playwright
  `a-change-password.spec.ts` journey (forced redirect, blocked API, successful
  change, axe desktop + 360 px). The e2e script seeds a deterministic
  `change@example.com` user with `must_change_password=True` on every run.
- Gates: `make schema`/`schema-check`, `make migrations-check`,
  `make check-register` (S01–S36), `make check-production`, `make test-infra`,
  `make compose-check`, `make ci`, `make e2e`, `make prod-boot`, and the release
  dry-run/scan/push/sign checks (static/mocked tests run offline).


## Consolidation Phase 4 additions (ADR 0045)

- Phase 4A: `backend/tests/security/test_s43_backup_restore_container.py` (flat-layout
  `backup_bundle` with ready-media checksum sampling, manifest/sha256 + `pg_restore --list`
  verification failures, fresh-target `restore_bundle` with maintenance flag lifecycle and
  force/non-empty refusals, pre-migration backup tagging/verification and bootstrap
  ordering/failure refusal, CI/script static assertions, PostgreSQL audit append-only
  trigger presence, manual-bundle verification); `test_s44_backup_secret.py` (0600 secret
  inclusion/checksum, env-only `secret_key_included: false`, host-script non-destructive
  secret exclusion, explicit `--restore-secret` and overwrite refusal, insecure-mode/
  symlink/tamper rejection, 0700/0600 modes and durable status); maintenance/restore
  middleware/command tests in `test_phase4_maintenance.py`.
- Phase 4B: `test_s45_backup_retention.py` (same-run gate refusals for missing status,
  backup failure, verify failure, no-new-bundle, mismatched verify/backup status, stale and
  replayed/consumed run status, daily/weekly/monthly bucket deletion, newest/pre-migration/
  invalid/missing-manifest/extra-path/symlink/outside/traversal protections, dry-run and
  opt-out, scheduled-run orchestration/failure recording, latest-verify and periodic/task
  configuration); D-32 ImportJob soft-retention tests in
  `apps/imports/tests/test_retention.py` (redaction preserves rows/audit links, selector
  exclusion, boundary/idempotence/disabled setting, no hard delete/purge command);
  `apps/audit/tests/test_export_audit.py` (read-only CSV with `csv_safe`, date filter,
  overwrite refusal); `apps/media/tests/test_finalize_pending_assets.py` (old-only
  re-enqueue, idempotence, no row/status mutation).
- Targets: `make test-phase4` (targeted Phase 4 suites) and
  `make ci-backup-restore-container` (CI `backup-restore` job: in-container backup ->
  verify -> dry-run prune -> fresh scratch DB/media/secret restore -> audit triggers/secret
  opt-in, scratch DB dropped on exit). S24 scripts tests stay green and S44 pins host-mode
  secret exclusion. Register is S01–S36 plus S43–S45 (39 ids; S37/S38 and S39–S42 remain
  unallocated/reserved at that phase; Phase 5 GO later registers S42).
- Gates: `make check-register`, `make migrations-check`, `make schema-check`, `make
  compose-check`, `make check-production`, `make test-infra`, `make test-s24`,
  `make test-phase4`, PostgreSQL `make ci`; `make e2e` not required for user-visible
  changes (no UI change in Phase 4).

## Consolidation Phase 5 additions (ADR 0046, 2026-12-18)

- **Queue/task integration (`backend/tests/queue/test_phase5_queue.py`):** real
  PostgreSQL Procrastinate register/queue/retry matrix (all 20 entry points including
  `retry_stalled_jobs`, queue `default` vs `imports`, periodic registry keys),
  importer-role periodic registry clearing, idempotent `migrate`/`migrate --check`,
  enqueue-after-commit/rollback, eager inline execution/retry, real worker isolation
  (imports-only worker leaves `default` job `todo`), worker retry then success,
  terminal failure retained as `failed`, id-only token payloads (no plaintext),
  missing/stale/fresh heartbeat plus daemon loop, worker command queue/name wiring,
  and stalled `doing` job recovery via `retry-stalled-jobs`.
- **S42 cache/throttle (`backend/tests/security/test_s42_database_cache.py`):** settings/
  router (`cache` alias mirror, `AtomicDatabaseCache`, no Redis), cache table created
  by migration + idempotent `createcachetable`, TTL/add/non-integer handling, exact
  200/200 concurrent `incr`, single concurrent `add` winner, DRF throttle exact limit
  under concurrency (5 of 20), trusted-IP buckets/spoof/rate preservation, cache
  increment surviving business transaction rollback, accounts throttle concurrent
  increments, `Retry-After` from remaining TTL.
- **Other updated suites:** S23/S34/phase4 media security no longer require
  `REDIS_URL`; S23 asserts retired `core.E006`; S26/S45 task configuration assertions
  use Procrastinate strategies/periodic keys; media/upload tests use
  `processing_failed`; Compose render tests assert no redis/beat and heartbeat
  healthchecks; `backend/conftest.py` allows the `cache` DB alias on every test and
  cleans up lingering test-DB sessions.
- **Targets/gates:** `make test-queue`, `make test-phase5`, `make check-register`
  (S01–S36 + S42–S45 = 40/40), `make test-infra`, PostgreSQL `make ci`, `make e2e`
  (Phase 5 has a small frontend reject-text/type update), `make schema`/`schema-check`,
  `make compose-check`, `make check-production`, `make migrations-check`, `make layers`.

## Consolidation Phase 6 testing notes (ADR 0048/0049, 2026-12-18)

- **Added/updated tests:** `backend/tests/security/test_phase6_spa.py` (S37 unique
  nonce/CSP/headers, required route shapes and RSC `$d$id` payload, SPA boundaries/405
  `method_not_allowed` envelope with `Allow`, malformed manifest fail-closed 404, nonce
  injection/preload fail-closed and prepare-dist fail-closed, S20 body cap/traversal/
  request-id and security headers on 404/413/503/static);
  `backend/tests/security/test_phase6_s38_server_hardening.py` (gunicorn gthread/timeouts/
  limits/shm, env override validation, deterministic runtime/WSGI/image-CMD check,
  S21 access-log/redacted-app-log test, body/streaming settings, Compose worker statement
  timeout and `/dev/shm` tmpfs plus app gunicorn env forwarding, runtime no-Node assertions,
  413 envelope); `test_health_and_envelope.py`
  (`/healthz` alias and absent `/health/ready`); `frontend/tests/unit/route-params.test.ts`
  (all 30 route shapes, traversal rejection); `frontend/tests/e2e/health.spec.ts` and
  `z-phase6-spa.spec.ts`; removed `proxy.test.ts`, `proxy-policy.test.ts` and proxy parts
  of `client-and-routes.test.ts`; updated `test_compose_render.py`, S23/S24/S34/S35/S36 and
  `test_check_register.py`.
- **Targets:** `make frontend-build` (static export + routes + nonce placeholders +
  `.dist`), `make test-phase6` (Phase 6 backend tests + health), `make build-images`
  (single `renovation-app:ci`), `make e2e` (single origin, script asserts no `node` in the
  app container).
- **Observed locally (2026-12-18, security-review fix pass):** `make test-phase6` 34
  passed; `make test-infra` 45 passed; `make check-register` 42/42 ids / 404 occurrences;
  `make ci` exit 0 (backend 2125 passed / 2 skipped, 90.74% overall / 98% required paths;
  frontend 25 files/185 passed, 76.88% lines; schema/migrations/layers/compose/production
  checks clean; security PASS 15/15 allowlist); `make e2e` exit 0 with 27 Playwright tests
  passed (2.3m) including CSP inline-script blocking, deep-link refresh for compare/capture/
  static-child/reset-password-confirm, 413 body cap and untrusted forwarded-header
  throttling, with clean container/network teardown. `bash -n scripts/*.sh`,
  `node --check frontend/scripts/inject-nonce-placeholder.mjs` and `git diff --check` clean.
  Unobserved: GitHub CI/release jobs, `prod-boot` runtime, `release-scan`,
  `ci-backup-restore-container` (see `BLOCKERS.md`).

## Consolidation Phase 7 testing notes (ADR 0050, 2026-12-18)

- **S39/S40 added to register:** `backend/tests/security/test_phase7_s39_runner.py`
  (default Gunicorn/worker commands, Dockerfile/Compose non-root/read-only/cap-drop/init/
  single port, mocked fail-together/SIGKILL escalation/zero-exit handling/signal forwarding,
  and real subprocess failure + SIGTERM integration tests) and
  `test_phase7_s40_importer_isolation.py` (profile-off optional interpolation, queue/
  networks/no-media/no-ports/hardening, settings derived only from `IMPORTER_SECRET_KEY`,
  `core.E002` for missing/short/placeholder importer keys, `_FILE` 0600 precedence and
  fail-closed errors, role periodic clearing). Canonical/SECURITY register rows and
  `scripts/check_register.py` `EXPECTED_IDS` at Phase 7 were S01–S40 + S42–S45
  (S41 was reserved; Phase 8 registers S41 and completes S01–S45).
- **Updated suites:** Compose render tests expect `db`/`app`/`importer` (no `worker`),
  combined app healthcheck, app `1g` + init/stop grace, importer isolation; S23 role/importer
  secret tests; S24 compatibility alias test (`COMPOSE_BACKEND_SERVICE` default/app and
  legacy `backend` → `app`); S38 runtime CMD/runner assertions; S34/S35/S36/S43–S45/queue
  remain green.
- **Targets:** `make test-phase7` runs the Phase 7 suites (runner, importer, S23/S24/S34/
  S38/Compose/register/health) and excludes the opt-in live PostgreSQL S24 test only.
- **Gates:** PostgreSQL `make ci`, `make test-phase7`, `make test-infra`,
  `make compose-check`, `make check-register`, `make check-production`, `make layers`,
  `make migrations-check`, `make schema-check`, `make e2e`, and `make prod-boot` (runtime
  `docker inspect` + worker-child kill/restart assertions on a host with the documented
  chown privileges; local sandbox limitation recorded in `docs/BLOCKERS.md`).

## Consolidation Phase 8 testing notes (ADR 0051, S41, 2026-12-18)

- **S41 added to the final register:** `backend/tests/security/test_s41_egress_isolation.py`
  covers the operator egress script safety contract (executable, bash syntax, throwaway
  network create/remove + cleanup trap, read-only/non-root/cap-drop/no-new-privileges
  probe container, no privileged/host-network/host mounts/Docker socket, `DOCKER-USER`
  inspection), explicit operator confirmation and honest dry-run/claim wording (fake
  Docker never invoked), Compose egress/private posture (pinned non-wildcard subnet,
  non-internal egress with only `importer`, internal private network, single loopback
  app port, no db/importer ports, no `/data` on importer, docs coverage of
  `DOCKER-USER`/RFC1918/link-local/metadata/IPv6 ULA/DNS forwarding/NAS), SSRF-primary
  behaviour when egress is unavailable (injectable `safe_http` seams, no resolver/
  connector/socket calls on blocked inputs), and `security-verify` wiring in
  Makefile/CI. All tests are offline/static/mocked and need no host firewall
  privileges.
- **Final register/checker:** canonical `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`
  §11.2 and `docs/SECURITY.md` add identical S41 rows; `scripts/check_register.py`
  `EXPECTED_IDS` is the full **S01–S45**; `backend/tests/infra/test_check_register.py`
  self-tests pin the final set, S46 as the next unallocated ID, row drift/order/mirror
  mismatch and unreadable-source fail-closed handling.
- **Consolidated verification:** `scripts/security_verify.sh` (`make security-verify`)
  runs the cross-cutting security suites, `scripts/check_register.py`, static/Compose
  tests, optional runtime `docker inspect`/uid/no-Node checks (when Docker + built image
  exist; `SECURITY_VERIFY_RUNTIME=require` fails closed), SBOM/Trivy report verification
  (`security-reports/summary.json`; `SECURITY_VERIFY_REPORTS_REQUIRED=1` fails closed)
  and conditional cosign verification via `scripts/release.sh verify`. The
  `security-verify` CI job downloads the `security` job's reports artifact, builds the
  app image and runs the script with required runtime/report settings; cosign release
  verification remains conditional on tag/artifacts and runs in the release workflow.
- **Targets:** `make test-phase8` (S41 + register/Compose/Phase 7 suites),
  `make security-verify`, `make check-egress-isolation ARGS='--dry-run'`.
- **Gates:** PostgreSQL `make ci`, `make test-phase8`, `make security-verify`,
  `make check-register` (S01–S45), `make test-infra`, `make compose-check`,
  `make check-production`, `make layers`, `make migrations-check`, `make schema-check`,
  `make security`, `make e2e`, and `make release-validate`/`make release-dry-run` where
  feasible. Observed local results and unobserved host/CI items are recorded in
  `docs/PROGRESS.md` and `docs/BLOCKERS.md`.

## Dev Compose startup and health-probe regression coverage (ADR 0053, 2026-12-18)

The consolidated dev stack (`compose.yaml` + `compose.build.yaml` +
`compose.dev.yaml`, `make up`) previously started the combined runner against
an unmigrated fresh database because the bootstrap/migrate path was
production-only; `scripts/e2e.sh` and `scripts/fresh_clone_test.sh` masked this
by running explicit migrations after boot. ADR 0053 adds a guarded
development-only preflight + `manage.py migrate --noinput` before the runner
starts on normal `app`/`backend` launches; explicit `manage.py`/operator
commands, the `importer` role and test/e2e settings skip it, and failures abort
before Gunicorn/worker start. Public health probes (`/healthz`,
`/api/v1/health/live`, `/api/v1/health/ready` and slash variants) bypass
lazy-session/user and default DRF authentication/cache-throttling evaluation;
`/ready` returns the documented `503 {"status":"unavailable"}` envelope when
DB/migrations/media (production) are unavailable, while `/healthz` and `/live`
remain 200.

- `backend/tests/infra/test_entrypoint_dev_startup.py`: preflight→migrate order
  before the runner, operator/manage.py/non-runner/importer/test/
  `RUN_BOOTSTRAP=false` skips, failure abort before runner exec, production
  path unchanged and the static script guard.
- `backend/tests/security/test_health_probe_resilience.py`: exact health-path
  helper, empty DRF auth/throttle on all four health views, missing
  `django_session`/cache/`django_migrations` behavior with stale session cookie
  and no session/cache calls (`/healthz` 200, `/live` 200, `/ready` 503), and
  DB connection failure 503. No `test_sNN_*` names were added; the canonical
  S01–S45 register is unchanged.
- `backend/tests/infra/test_compose_render.py`: dev raw and rendered
  `APP_ENV`/settings/`RUN_BOOTSTRAP=true` assertions for `app`, with importer
  remaining `false`.
- `backend/tests/security/test_s27_trusted_proxy.py`: real-socket throttle
  bucket tests now hit the public default-throttled `/api/v1/auth/csrf/`
  endpoint (204) because health probes are intentionally unthrottled; trusted
  proxy client-IP, spoof resistance, 429 and bucket isolation assertions are
  unchanged.
- Observed locally 2026-12-18 (PostgreSQL via `make test-db-up`): targeted
  suite **156 passed**; `make test-infra` **61 passed**; `make check-register`
  **45/45, 427 occurrences**; `make compose-check`, `make check-production`,
  `make migrations-check`, `make schema-check` and `make layers` exit 0; the
  isolated fresh dev project `rm-devfix-verify-2202` auto-migrated and became
  healthy with `RestartCount=0`, with `/`, `/healthz`, `/api/v1/health/live`,
  `/api/v1/health/ready` all 200; unmigrated one-off `/ready` returned 503;
  migration failure exited 1 before runner; `make ci` exit 0 (backend **2172
  passed, 2 skipped**, 90.78% overall/98% required paths; frontend **25 files,
  185 passed**; security PASS 15/15).
