# Testing

> Phase 0 skeleton: plan section 13 verbatim. Coverage gates deferred in Phase 0 (ADR 0004).

# 13. Testing strategy

| Layer | Tooling | What it covers |
|---|---|---|
| Unit | pytest | models, constraints, services, money, workflows (table-driven), csv_safe |
| API | pytest + DRF test client | auth, permissions, validation, error envelope, pagination, idempotency |
| Security | pytest (`security` marker) | register S01–S26 |
| Integration | pytest (`integration` marker) | PostgreSQL triggers and locks, Redis, Celery, ClamAV |
| Infra | pytest (`backend/tests/infra`) | `docker compose config --format json` assertions (S22), startup checks (S23) |
| Frontend unit | Vitest + Testing Library | forms, components, `lib/money.ts` formatting, capability gating |
| End to end | Playwright + axe | the seven journeys below, on desktop and 390 px mobile viewports |

Standards:

- Use real PostgreSQL in tests (no SQLite). Factories in `tests/factories.py` (factory-boy). Never use real personal data; `seed_demo` produces obviously fictional data.
- Every service function has tests for success, validation failure, permission failure and (where relevant) concurrency.
- Coverage gates: backend ≥ 85 % overall and ≥ 95 % for `services.py`, `selectors.py` and permission code; frontend ≥ 70 %. Do not lower a gate to pass.
- Playwright journeys: (1) sign in, create project, rooms, requirements; (2) add options, compare, reject and restore; (3) upload a photo and see it processed; (4) propose, approve, see budget change; (5) create, place and receive an order; (6) issue a revision, invite a builder, builder accepts and sees only shared content, owner revokes, builder is denied; (7) mobile draft capture. Journeys are added as their phase lands.

---
