# Renovation Manager

Secure, self-hosted web app for managing a whole-home renovation: projects, rooms,
requirements, suppliers, product options with dated prices, decisions, purchase
orders, budgets and immutable schedule revisions. See
[`docs/IMPLEMENTATION_PLAN.md`](docs/IMPLEMENTATION_PLAN.md) (source of truth) and
[`docs/PROGRESS.md`](docs/PROGRESS.md) for phase status. **Phase 0 (foundation) only**
is implemented so far — no accounts/login UI, projects, media or domain features yet.

## Quick start

Prerequisites: Docker Engine with Compose v2, Python 3.13 with `uv`, Node.js 24 LTS
with `npm`, GNU `make`. Run `./scripts/preflight.sh` to check.

```sh
make setup   # install deps + copy .env.example to .env if absent (never generates a production secret)
make up      # dev stack (Docker): http://localhost:3000/healthz and /api/v1/health/ready via proxy
make ci      # scoped Phase 0 gate: lint + typecheck + layers + backend/frontend tests + schema-check + compose-check/test-infra
```

Without Docker, backend/frontend tests can run locally (see `docs/PROGRESS.md` and
`docs/BLOCKERS.md`): backend test settings default to SQLite when `DATABASE_URL` is
unset; frontend needs Node on `PATH`.

## Layout

`backend/` Django 5.2 + DRF (apps in `backend/apps/`, layered — see plan 3.3) ·
`frontend/` Next.js 16 + TypeScript strict + Tailwind v4 + shadcn/ui (minimal) ·
`compose.yaml` production-shaped base (no published ports) with `compose.dev.yaml` /
`compose.test.yaml` overrides · `deploy/examples/` operator examples · `docs/` ·
`scripts/` · `Makefile` (only CI entry points).

## Configuration

All config from environment variables (Appendix A of the plan); `.env.example` holds
placeholders only. Never commit `.env` or secrets.
