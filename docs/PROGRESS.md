# Progress

Resume point: read this file + `AGENTS.md`, continue from first unfinished phase. Source of truth: `docs/IMPLEMENTATION_PLAN.md`.

## Tool versions (preflight, 2026-12-13)
- git 2.56.1; GNU Make 4.4.1; curl 8.23.0
- System python3 3.14.10 (not used for backend)
- uv 0.13.15 (standalone install to `~/.var/app/com.vscodium.codium/bin/uv`, copied to gitignored `.tools/bin/uv`)
- Python 3.13.18 via uv (`uv python install 3.13`)
- Node v24.11.0 + npm (tarball to gitignored `.tools/node/`)
- Docker (host, via `host-spawn` from Flatpak sandbox): Engine 29.1.3 (`/usr/bin/docker`), daemon active; Compose v5.8.1 installed user-level to `~/.docker/cli-plugins/` 2026-12-13 (was missing). Daemon socket permission denied for user `gekko` (not in `docker` group) — see BLOCKERS.md. Sandbox `docker` shim in gitignored `.tools/bin/` delegates to `host-spawn docker`.

## Phases
| Phase | Status | Date | Notes |
|---|---|---|---|
| 0 Foundation | Done (scoped gate); Docker verification PARTIAL | 2026-12-13 | See Docker verification below. Config render + `make ci` PASS with Docker test running; image build / `make up` / curl blocked by daemon socket permission (BLOCKERS.md). |
| 1+ | Not started | — | Do not skip ahead. |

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
- Docker daemon socket permission denied locally (BLOCKERS.md): `docker compose config` renders verified and `make ci` runs the Docker-render test, but image builds + `make up` + live curl through proxy remain unverified here; CI `compose-check` job builds both images. Host fix: add user to `docker` group (interactive sudo), re-login, re-run build/up/curl.
- Backend tests use SQLite locally when DATABASE_URL unset (ADR 0005); CI/Docker use PostgreSQL 17. Plan's "real PostgreSQL in tests" applies in CI.
- Coverage gates, e2e, security scanners, integration deferred (ADR 0004).
- shadcn/ui minimal init only (ADR 0006); nonce CSP deferred Phase 1; basic security headers only.
- ProjectOwnedModel/ArchivableModel deferred Phase 2 (ADR 0002); readiness = DB+Redis only (ADR 0003).

## Next
Phase 1 — Accounts and authentication (plan section 15). Do not start until Phase 0 commit/tag confirmed. Before relying on the dev stack, complete the deferred Docker build/up/curl verification from a shell with daemon access (BLOCKERS.md: add user to `docker` group, re-login, build, `make up`, curl frontend + proxied readiness, `make down`).
