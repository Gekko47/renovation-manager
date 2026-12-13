# Blockers

## Docker unavailable in Phase 0 environment (2026-12-13)
- What: `docker` binary missing (`command not found`); no daemon to check. Host: git 2.56.1, Python 3.14.10 (system), GNU Make 4.4.1, curl 8.23.0.
- Impact: Compose files/Dockerfiles written but NOT executed locally; `make up`, image builds, dev-stack curl through proxy, and `docker compose config` render cannot run here. CI must execute them.
- Workaround (plan 0.2 fallback): provisioned uv 0.13.15 standalone + Python 3.13.18 via uv, Node v24.11.0 tarball into `.tools/`; backend tests run with test settings (SQLite default locally, PostgreSQL via DATABASE_URL in CI/Docker); frontend tests/build run with local Node; Compose validated by Python YAML parse + infra test assertions (skips docker render when binary absent, with message).
- Provisioned versions: uv 0.13.15, Python 3.13.18 (uv-managed), Node v24.11.0, npm (bundled with Node 24.11.0).

## Git identity
- See PROGRESS.md for commit/tag outcome in this environment.
