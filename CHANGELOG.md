# Changelog

## [Unreleased]

### Added — Phase 0 Foundation
- Repository layout, `AGENTS.md`, README, `.env.example`, tailored `.gitignore`, `.dockerignore`, `.editorconfig`.
- Docs skeleton (architecture, data model, security, API, testing, extending, progress) and ADRs 0001–0005.
- Backend: Django 5.2 project, base/development/test/production settings, typed env loader, scoped production startup checks, Celery wiring with trivial health task, `core` app (UUID/timestamp bases only), `quantize_money`/`convert`, `csv_safe`, pagination, error envelope, request-ID middleware, JSON logging with redaction, health endpoints (DB+Redis readiness), DRF default-deny defaults with throttle scopes, import-linter core-only contract.
- Frontend: Next.js 16 + TypeScript strict + Tailwind v4 + shadcn/ui minimal init, ESLint/Prettier, Vitest, Playwright config, API proxy route handler with unit tests, `/healthz`, OpenAPI type generation, placeholder home shell.
- Docker: backend/frontend Dockerfiles, base/dev/test Compose (db, redis, backend, worker, beat, frontend; base publishes no host ports), Traefik and media-bind example overrides.
- `Makefile` (scoped Phase 0 `ci`), CI workflow, `scripts/preflight.sh`.
- Tests: money, csv_safe, error envelope, health, log redaction (S21 basic), frontend proxy (S20), Compose render (S22).
