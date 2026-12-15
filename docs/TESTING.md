# Testing

> Phase 0 skeleton: plan section 13 verbatim. Coverage gates deferred in Phase 0 (ADR 0004). Phase 2 counts and suite commands below (observed 2026-12-14).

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

## Current counts (observed 2026-12-15)

- Phase 9 adds: purchasing backend suite (workflow all-pairs PO 25 + delivery 9, money/tax table cases incl. half-up edge and foreign-currency exclusion, S02/S03/S05/S15/S16/S17, guards A9/A15, currency-lock activation, query-count bound incl. deliveries+lines, S05 approved-items redaction, empty-lines receive rejection), S04 matrix extension (+14 routes × 8 actors), core idempotency tests (replay/conflict/missing/per-user/purge), frontend purchasing unit tests (6: schemas, capability gating incl. external no-fetch, price-redacted rendering), e2e journey 5 (`a-purchasing.spec.ts`: create → place → schedule → partial receive → full receive, requirement progression visible, builder-with-orders.view read-only, builder-without denial, axe desktop + 360px). Observed 2026-12-15: `make ci` PASS (backend 1222 passed + 5 skipped, frontend 95 passed, infra 2 passed; ruff/mypy/eslint/tsc/layers/schema-check/compose-check clean); `make e2e` PASS (12 Playwright tests).

- Phase 2 baseline: `make ci` **PASS** — backend pytest **241 passed**; frontend vitest **36 passed** (8 files); infra **2 passed**; ruff, mypy (87 files), eslint, tsc, layers (1 kept), schema-check and compose-check all clean. `make e2e` **PASS** — **5 passed** (Phase 2 journey, auth journey, axe login, second-context denial, healthz).
- Phase 3 adds: 169-pair transition table test (independent literal oracle, F2), seeding/backfill migration test (F4), archive-guard registry, query-count bounds (requirements list + dashboard, F3), archived retrieve/restore regression tests (F1), restore archived-project guard (F5), category race 409 tests (F6), S03/S05/S15 Phase 3 security tests, extended S04 matrix (291 cases), frontend zod/money/capability tests, and e2e journey-1 with axe (desktop + 360px list/detail/room-detail) incl. archive→restore journeys. Test settings use the fast MD5 hasher (test-only; production hashers unchanged) so the enlarged matrix stays runnable.
- Phase 4 adds: media pipeline tests (upload/process/serve/share/link/purge/stale/quota, `backend/tests/media/`), S05/S10/S11–S15/S21/S23 security tests (`backend/tests/security/test_phase4_media_security.py`, real-ClamAV test `integration`-marked and skipped without a scanner), S04 matrix extension (10 asset routes × 8 actors = 80 cases), frontend media unit tests (6) + S20 proxy header/timeout tests, e2e journey 3 (upload → processed on room/requirement/files + axe desktop/360px). Observed 2026-12-14: `make ci` PASS (backend 550 passed + 1 integration skipped of 551 collected, frontend 48 passed, infra 2 passed); `make e2e` PASS (7 Playwright tests). Real ClamAV was not available locally — unit/e2e used the stub; the integration test was skipped, not claimed.
- Phase 5 adds (frontend slice): suppliers unit tests (12: zod website/email/phone/name rules, `safeHttpUrl`, directory search/filter/archived rendering, `internal.view`/`catalog.write` gating incl. external-never-sees-data, create-form API-envelope error mapping, supplier/branch archive-restore confirmation) and e2e `a-suppliers.spec.ts` (create supplier + branch, edit both, archive/restore both, axe desktop + 360px on directory and detail); media `linkSchema`/`PhotoGallery`/`FilesLibrary` extended with the `supplier` target (media unit test updated). Observed 2026-12-14: `make ci` PASS (backend 659 passed + 1 skipped, frontend 60 passed in 11 files, infra 2 passed; lint/tsc/layers/schema-check/compose-check clean); `make e2e` PASS (8 Playwright tests).
- Phase 5 expert-review fix pass (2026-12-14): +2 backend tests (409 double-archive/restore-of-active over HTTP; service validation rejecting over-length phone/bad website/email instead of truncating), query-count bound ≤10 over a 25-row fixture (observed 9), external-member no-fetch assertions (no `/suppliers/` or `/assets/` GET) inside the existing suppliers unit tests (frontend count unchanged at 60), and e2e extended with a supplier photo upload (supplier media link) + second-context builder denial. Observed after fixes: `make ci` PASS (backend **661 passed + 1 skipped**, frontend 60 passed, infra 2 passed); `make e2e` PASS (8 Playwright tests).
- Phase 6 adds: products backend tests (54 in `apps/products/tests/test_products.py`: 16-pair workflow table with independent literal oracle, GTIN/specifications/dimensions/product_url/price validation, draft rules, comparison tax conversion both directions + round-once, unpriced/foreign-currency, currency lock, `option_counts` internal/external, query-count bounds incl. a 6-option comparison, S02/S03/S05/S15, audit assertions, media-hook visibility) and the S04 permission-matrix extension; expert-review regressions (external hidden-option offers/prices 404 oracle, draft-completion-via-PATCH rejection, comparison price-status neutrality without `prices.view`, external-with-`prices.view` price-create 403). Frontend: `products.test.tsx` (17 tests: GTIN/barcode incl. space rejection, specifications/dimensions/`.5` form, decimal-place caps amount ≤4dp/tax_rate ≤2dp, capability gating + price redaction, reject confirmation flow). E2E: `a-products.spec.ts` journey 2 (add options, offer + price, compare, reject, restore, axe desktop/360px). Observed 2026-12-14: `make ci` PASS (backend **851 passed + 1 skipped**, frontend **77 passed** in 12 files, infra 2 passed; lint/tsc/mypy/layers/schema-check/compose-check clean); `make e2e` PASS (**9 Playwright tests**).
- Phase 7 adds: visits backend tests (13 in `apps/visits/tests/test_visits.py`: CRUD + audit ids-only, filters, S02 cross-project, S03 FK/M2M/branch-mismatch/archived-parent rejection, S05 external 403 + no data, S15 inert payloads, completion rules incl. double-complete 409 and archived-visit immutability, double-archive/restore 409, service validation incl. future `visited_on` allowed, archived-project 409, media-hook fail-closed visibility, query-count bound ≤12 over 10 rows) and the S04 matrix extension (11 visit/action routes × 8 actors = 88 cases). Frontend: `visits.test.tsx` (6 tests: zod schemas, internal rendering, external forbidden state + no-fetch assertions, shortcut prefill submitted on create, detail linked names + complete action, edit preserves branch/links). E2E: `a-visits.spec.ts` (log visit from supplier-page shortcut with `?supplier=` prefill, link requirement+option, photo upload, add/complete action, archive/restore, builder denial, axe desktop + 360px). Observed 2026-12-14: `make ci` PASS (backend **952 passed + 1 skipped** of 953 collected, frontend **83 passed** in 13 files, infra 2 passed; lint/tsc/mypy/layers/schema-check/compose-check clean); `make e2e` PASS (**10 Playwright tests**).
- `makemigrations --check --dry-run`: clean.

## Running the Phase 2 suites

```bash
make ci        # full scoped gate (lint, types, layers, backend+frontend+infra tests, schema-check, compose-check)
make e2e       # Docker stack + Playwright (10 tests; Phase 7 adds a-visits.spec.ts)

# Targeted backend suites (from repo root; uv resolves via .tools/bin/uv per ADR 0008)
cd backend && ../.tools/bin/uv run pytest tests/security/test_permission_matrix.py -q   # S04
cd backend && ../.tools/bin/uv run pytest tests/security/test_visibility_guard.py tests/security/test_s05_response_redaction.py -q  # S03/S05
cd backend && ../.tools/bin/uv run pytest apps/projects/tests apps/audit/tests -q        # S02/S03/S06/S09/S10/S18 + services
cd backend && ../.tools/bin/uv run pytest -k "s01 or s02 or s03 or s04 or s05 or s06 or s09 or s10 or s18" -q

# Frontend unit tests
cd frontend && npx vitest run   # 36 tests incl. projects schemas/capabilities/redaction/accept-form/confirm-dialog
```

---

## Phase 8 additions (ADR 0021)

- Backend `apps/decisions/tests/test_decisions.py` + `apps/comments/tests/test_comments.py`: decision workflow all-pairs (independent oracle), system-transition tables for options and requirements (B2), propose/approve/decline/revoke success + validation (blocked statuses, duplicate 409, option draft/rejected/archived/wrong-requirement), supersede flow with original-approver audit metadata, multi-selection approve/revoke, editor-without-`can_approve` capability pin (M2), reject auto-decline + option/requirement archive guards + `allow_multiple_selections` immutability (B3/M6/M7), `decision_in_use` fake-guard stub (B4), S02/S03 cross-project, S05 external decisions/comments, S15 inert note/body/reason absent from audit, timeline kinds + query counts (timeline ≤4 selector queries), S16 concurrent approvals (`transaction=True`, barrier threads; same-decision race PostgreSQL/CI-backed, skipped on SQLite).
- S04 permission matrix extended with 7 decision/comment routes × 8 actors (history route now owned by `RequirementTimelineViewSet`).
- Frontend `decisions.test.tsx` (6 tests: quantity-string zod validation, owner approve-via-confirm-dialog, external no-decisions-query gating, builder shared-only comment visibility options) and e2e `a-decisions.spec.ts` (journey 4 first half: propose → approve → approved visible; builder sees approved + shared comment only, no Decisions section; axe desktop + 360px).
