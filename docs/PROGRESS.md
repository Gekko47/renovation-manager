# Progress

Resume point: read this file + `AGENTS.md`, continue from first unfinished phase. Source of truth: `docs/IMPLEMENTATION_PLAN.md`.

## Tool versions (preflight, 2026-12-13)
- git 2.56.1; GNU Make 4.4.1; curl 8.23.0
- System python3 3.14.10 (not used for backend)
- uv 0.13.15 (standalone install to `~/.var/app/com.vscodium.codium/bin/uv`, copied to gitignored `.tools/bin/uv`)
- Python 3.13.18 via uv (`uv python install 3.13`)
- Node v24.11.0 + npm (tarball to gitignored `.tools/node/`)
- Docker: MISSING (binary absent, no daemon) — see BLOCKERS.md. Compose written-not-executed locally; CI executes.

## Phases
| Phase | Status | Date | Notes |
|---|---|---|---|
| 0 Foundation | Done (scoped gate) | 2026-12-13 | See verification below. Docker stack NOT executed locally. |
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
- Docker unavailable locally (BLOCKERS.md): image builds + `make up` unverified here; CI `compose-check` job builds both images.
- Backend tests use SQLite locally when DATABASE_URL unset (ADR 0005); CI/Docker use PostgreSQL 17. Plan's "real PostgreSQL in tests" applies in CI.
- Coverage gates, e2e, security scanners, integration deferred (ADR 0004).
- shadcn/ui minimal init only (ADR 0006); nonce CSP deferred Phase 1; basic security headers only.
- ProjectOwnedModel/ArchivableModel deferred Phase 2 (ADR 0002); readiness = DB+Redis only (ADR 0003).

## Next
Phase 1 — Accounts and authentication (plan section 15). Do not start until Phase 0 commit/tag confirmed.
