# 0005 — Toolchain provisioning and local test database fallback

Context: Review found Docker/uv/Node absent, host Python 3.14 vs required 3.13. Plan 0.2 fallback: Compose written-not-executed if Docker unavailable; tests against local PG17/Redis if available.
Decision: Provision uv standalone + Python 3.13 via uv, Node 24 tarball into gitignored `.tools/`. No Docker daemon hacks. Backend test settings default to SQLite when DATABASE_URL unset (local only; CI/Docker use PostgreSQL 17 via DATABASE_URL), Redis health check disabled in test settings unless REDIS_URL set. Pin Redis image `redis:7.4.2-alpine`, Postgres `postgres:17.4-alpine`.
Consequence: Backend/frontend tests verifiable locally; Compose/image builds deferred to CI (BLOCKERS.md). SQLite deviation recorded; no SQLite in Docker/production settings path when DATABASE_URL is postgres.
