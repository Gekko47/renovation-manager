# Extending

> Current state: v1.0.0-rc2 release-candidate work / Consolidation Phases 0–8
> (ADRs 0041–0051, 2026-12-18). The application is a layered Django backend plus a
> statically exported Next.js frontend served by Django on the single app origin,
> built phase by phase from [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md) and
> [`AGENTS.md`](../AGENTS.md). This guide describes the implemented extension points;
> follow the phase loop and ADR process for anything new.

## 1. Current architecture at a glance

Backend apps live in `backend/apps/` and are strictly layered by
`backend/.importlinter` (`make layers`). A higher layer may import a lower layer; never
the reverse; same-layer apps never import each other. Current contract state: **2 contracts
kept, 0 broken**:

- `phase14-layers` — linear chain:
  `dashboard (11) > exports (10) > budgets (9) > purchasing (8) > decisions (7) >
  comments (7 sub-layer) > visits (7) > products (6) > requirements (5) >
  suppliers (5 sub-layer) > imports (5 sub-layer) > media (4) > projects (3) >
  audit (2) > accounts (1) > core (0)`.
- `phase14-imports-independence` — forbidden contract: same-layer `requirements` and
  `suppliers` must not import `imports`.

Inside each app:

- `models.py` — data and database constraints only.
- `services.py` — **all writes and business rules**, one function per operation, wrapped in
  `transaction.atomic()` with `audit.record()` in the same transaction where the change is
  audited. Views never contain business logic.
- `selectors.py` — read queries, including `visible_to(member)` querysets.
- `serializers.py`, `views.py`, `urls.py` — explicit fields, project-scoped viewsets and
  capability maps; no `__all__`, no `PUT`.
- `workflow.py` — state tables/registries (where the app has a workflow); `tasks.py` —
  Procrastinate tasks via `apps.core.tasking` (ADR 0046); `tests/`.

Cross-cutting pieces:

- `projects/capabilities.py` — the capability definitions (`§5.1`); viewsets declare
  `capability_map` and the capability-map system check (`projects/checks.py`) fails if an
  action is missing.
- `projects/scoping.py` — `ProjectScopedViewSet` and
  `ProjectScopedPrimaryKeyRelatedField`.
- `projects/visibility.py` — `INTERNAL_ONLY_FIELDS` / `PRICE_FIELDS` redaction sets for
  external members.
- `projects/hooks.py` — registry for cross-app side effects that must not create upward
  imports (higher layers register; `projects` never imports them).
- `projects/models.py` — `ProjectOwnedModel`, `ArchivableModel`; `core` holds only the
  UUID/timestamp bases.
- `audit/events.py` — event-type constants; `audit.record()` writes ids/enums/amounts only.
- `media/targets.py` — lazy `AssetLink` target registry populated by owning apps from
  `AppConfig.ready()`.

Frontend features live in `frontend/src/features/<name>/` (`api.ts`, `hooks.ts`,
`schemas.ts`, `components/`, `index.ts` public surface) behind thin `frontend/src/app/`
routes. API types are generated from `backend/openapi.yaml` into
`frontend/src/lib/api/schema.d.ts`; never hand-write endpoint types or endpoint lists.
The frontend is a Next static export served on the single Django origin (Phase 6 GO,
ADR 0048/0049): each dynamic segment has a server `layout.tsx` with
`generateStaticParams` returning `_`, route shapes are listed in
`frontend/src/lib/route-table.json` (used by `route-params.ts` and
`scripts/generate-routes.mjs`), and the build emits gitignored `frontend/.dist/`
(`static/`, `templates/` with `__CSP_NONCE__` placeholders, `rsc/`, `routes.json`).
Django `apps/core/spa.py` serves only manifest shapes and substitutes a fresh CSP
nonce per HTML response; do not add a Node runtime or proxy.

For the full runtime diagram and request flow see [`ARCHITECTURE.md`](ARCHITECTURE.md); for
models see [`DATA_MODEL.md`](DATA_MODEL.md); for API conventions see [`API.md`](API.md).

## 2. Extension guide quick reference

| To add… | Do this |
|---|---|
| A new project-owned resource | Choose its layer/sub-layer; create the app at that layer; inherit `ProjectOwnedModel`; write `services.py`, `selectors.visible_to`, explicit serializers with project-scoped fields, a `ProjectScopedViewSet` with `capability_map`; add external visibility classification/hook; add audit events in `audit/events.py`; extend the permission-matrix test; regenerate OpenAPI; add a `features/<name>` folder. |
| A field | Model + migration, serializer explicit fields, tests, regenerate OpenAPI and frontend types, UI form/display. If money or internal-only, classify it in `projects/visibility.py` (`PRICE_FIELDS` / `INTERNAL_ONLY_FIELDS`) in the same change — the guard test fails otherwise. |
| A status or transition | Edit the single transition table in the owning app's `workflow.py`; add table-driven tests over every ordered pair with an independent literal oracle; update UI label maps where needed. System-only transitions are rejected on manual endpoints (409). |
| A role or capability | Edit `projects/capabilities.py` only. Extend `capability_map` declarations and the permission-matrix test expectations; `make ci` must stay green. |
| An export/report | Reuse `csv_safe()` for any CSV and existing selectors; exports render from snapshots where immutable; add `S19`-style tests and authorisation checks. |
| A media target | Register the target type in `media/targets.py` from the owning app's `AppConfig.ready()` with a fail-closed visibility hook; ensure link services re-verify same-project/archived targets; add tests. |
| A background job | Add an ids-only, re-runnable Procrastinate task via `apps.core.tasking.task` that reloads and rechecks state; choose queue `default` unless it is an isolated importer task (`imports`), declare a bounded `RetryStrategy`, add a `periodic_cron`/`periodic_id` only for recurring work (no beat), and rely on `TASK_ALWAYS_EAGER` in unit tests. |
| A feature flag | Add `FEATURE_<NAME>` to `config/env.py`/settings, default false; gate API routes fail-closed after auth/membership/capability; expose enabled set only if intentionally designed; document operator enablement. |
| An external integration | Add a provider interface and a disabled-by-default flag; run only in a dedicated worker; use the SSRF-safe client pattern (ADR 0027) and record an ADR. |
| A storage backend | Add an entry to Django `STORAGES` selected by environment variable; application code uses only the storage API (`apps.media.storage`). |
| A Django/Next major upgrade | Upgrade on a branch, run `make ci`, fix, record an ADR; update pinned base images/CI pins together and re-run security scans. |
| A new frontend page | Add a thin `app/` route + `features/<name>/` module using generated types, TanStack Query, react-hook-form+zod, capability-gated UI; use `useRouteParams()` for params (add any dynamic segment to `route-table.json` and a `layout.tsx` `generateStaticParams`) and Suspense for searchParams; add unit tests + e2e/axe and register the route in `frontend/tests/e2e/a-axe-sweep.spec.ts`. |

## 3. Adding a new backend vertical slice

1. **Decide and record.** Read the phase/plan section, `docs/PROGRESS.md` and existing
   code/tests. If a decision is ambiguous, choose the simplest secure option
   (security → correctness → simplicity → convenience) and write a short ADR in
   `docs/decisions/NNNN-title.md`; record blockers in `docs/BLOCKERS.md` and out-of-scope
   ideas in `docs/IDEAS.md`. Add the checked task list to `docs/PROGRESS.md`.
2. **Place the app at the right layer.** Add the app package under `backend/apps/`, register
   it in `INSTALLED_APPS` (`backend/config/settings/base.py`), URLs in
   `backend/config/urls.py` if needed, and update `backend/.importlinter` in the same change
   at the correct position/sub-layer; run `make layers` (contract state must stay kept).
3. **Models and migrations.** Inherit `ProjectOwnedModel` and (if archive/restore applies)
   `ArchivableModel` from `backend/apps/projects/models.py`; every project-owned model gets
   a direct project FK. Add constraints, CHECKs, partial unique indexes and `TextChoices`
   enums in the owning app. Generate migrations with `uv run python manage.py makemigrations`
   (inside `backend/`) and verify with `make migrations-check`. Never use floats for money;
   use `DecimalField` (unit prices 12,4; amounts 14,2; quantities 12,3 > 0) and decimal
   strings in the API.
4. **Services — all writes and business rules.** Put one function per operation in
   `services.py`, wrap multi-record writes in `transaction.atomic()`, use
   `select_for_update()` row locks for invariant operations, and call
   `audit.record(project_id, actor, event_type, target_type, target_id, metadata)` in the
   same transaction. Add event constants to `backend/apps/audit/events.py`. Verify
   same-project parents in the service (never trust serializer scoping alone). Audit
   metadata holds ids, old/new enum values and amounts only — never free-text notes,
   tokens, URLs or secret values. Use idempotency keys for duplicate-sensitive create/issue
   operations where required (see `core/idempotency.py`).
5. **Selectors — read paths.** Put read queries in `selectors.py` with
   `visible_to(member)` scoping by the caller's active membership; fetch related data in
   bulk (no N+1) and compute money totals server-side in Python `Decimal` via
   `core/money.py`. Add constant-bound query-count tests seeded with 1,000 rows using
   `backend/tests/query_helpers.py` (`QUERY_ROW_COUNT = 1000`, `seed_rows`,
   `assert_paginated_list_bounded`, `assert_unpaginated_list_bounded`,
   `assert_get_bounded`, `assert_bounded_queries`) for every list endpoint you touch/add.
6. **Workflows and guarded hooks.** If the resource has states, define a single transition
   table in `workflow.py` (or use `workflow.py` registries for archive guards/system
   transitions). Write a table-driven test that enumerates every ordered pair and asserts
   allowed pairs succeed and all others raise `InvalidTransition` (HTTP 409) using an
   independent literal oracle from the plan; test system-only targets are rejected manually.
   Archive guards and cross-app hooks are registered from the owning app/no signals for
   business logic; higher layers register into lower-layer registries rather than inverting
   imports.
7. **Serializers.** Use explicit fields (never `__all__`); writable project-owned foreign
   keys use `ProjectScopedPrimaryKeyRelatedField` (`projects/scoping.py`) so cross-project
   references are rejected; project, `created_by` and service-controlled status/flags/roles
   are read-only. Classify every new money or internal-only field in
   `projects/visibility.py` (`PRICE_FIELDS` / `INTERNAL_ONLY_FIELDS`) in the same change —
   `backend/tests/security/test_visibility_guard.py` introspects every serializer and fails
   otherwise. External members must never receive `internal_notes`, hidden objects or price
   fields they lack rights to; use the redacting serializer mixin and `visible_to`.
8. **Views and URLs.** Inherit `ProjectScopedViewSet`, declare `capability_map` for every
   action (missing = system-check error), keep capabilities only in
   `projects/capabilities.py`, and have views call services/selectors only. Follow the error
   policy: anonymous 401; no active membership/wrong project/hidden-from-role 404; visible
   but lacking capability 403. No `PUT`; state changes are `POST …/{id}/<verb>/` actions;
   `DELETE` only for assets/links (and draft PO line removal per plan). Use limit/offset
   pagination (default 50, max 200) and the core error envelope. Optional features call a
   fail-closed gate after auth/membership/capability and before archived/throttle handling.
9. **Media targets (if applicable).** Register the new target type from the owning app's
   `AppConfig.ready()` via `register_target()` in `media/targets.py`, with a visibility hook
   that fails closed for external members/archived targets. The link service verifies
   target existence, same project and edit permission; assets/targets are archived, never
   deleted. `media` stays below owning apps and resolves targets lazily via `apps.get_model`.
10. **Background tasks (if applicable).** Procrastinate tasks (`apps.core.tasking.task`)
    take ids only (or a row id for token re-derivation; never a plaintext token), reload
    and recheck state, are idempotent/re-runnable, declare a bounded `RetryStrategy`, and
    rely on worker `statement_timeout`/task limits (no per-task Celery time limits). Use
    queue `default` (or `imports` only for importer work); register recurring work with
    `periodic_cron`/`periodic_id` (procrastinate periodic deferrer; no Celery beat). Add
    enqueue sites after commit (`enqueue_after_commit`). Tests run eager
    (`TASK_ALWAYS_EAGER=True`); queue integration tests live in `backend/tests/queue/`
    (`make test-queue`); optional real ClamAV integration is marked `integration`.
11. **Tests.** For every service: success, validation failure, permission failure and
    concurrency where relevant (two-thread PostgreSQL-backed tests skip honestly on SQLite;
    CI runs PostgreSQL). Extend `backend/tests/security/test_permission_matrix.py` for every
    route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired; add S02/S03/
    S05/S15 tests and named `test_sNN_*` tests for any security register item you implement;
    ensure migrations apply to an empty and previous-phase database (`make migrations-check`);
    test anonymous/non-member/each role and audit metadata ids-only.
12. **Schema contract.** Run `make schema` and commit both `backend/openapi.yaml` and
    generated `frontend/src/lib/api/schema.d.ts`; never hand-edit types. `make schema-check`
    in `make ci` fails on drift. Add explicit `@extend_schema` annotations for filters/query
    parameters/actions as needed rather than casts in the frontend.
13. **Frontend slice.** Create `frontend/src/features/<name>/` with `api.ts` (generated
    types only), `hooks.ts` (TanStack Query server state, no global store), `schemas.ts`
    (react-hook-form + zod), `components/`, and `index.ts` public surface; features import
    only `components/`, `lib/` and other features' `index.ts`. Add thin `app/` routes.
    Gate actions/navigation on `my_membership.capabilities` for usability only (backend is
    authority). Display money via `lib/money.ts` as strings from the backend; never do
    client totals. No `dangerouslySetInnerHTML`; render user text as text; user URLs
    http(s)-only with `rel="noopener noreferrer"`. Provide loading/empty/error states,
    confirmation dialogs for consequential actions, keyboard operation, WCAG 2.2 AA and
    360 px usability. Add Vitest unit tests and Playwright e2e/axe coverage; add new routes
    to the explicit lists in `frontend/tests/e2e/a-axe-sweep.spec.ts` so the route sweep
    covers them at desktop and 360×740.
14. **Document and close the phase.** Update `docs/DATA_MODEL.md` (field-for-field vs
    migrations), `docs/ARCHITECTURE.md`, `docs/API.md`, `docs/SECURITY.md`,
    `docs/TESTING.md`, `CHANGELOG.md`, `docs/PROGRESS.md`, and any ADR. Complete the plan
    §0.6 checklist, run `make ci` (and `make e2e` for user-visible changes), fix until green,
    commit on `main` and tag `phase-N`; never claim unobserved GitHub/CI green.

## 4. Workflow tables

Each stateful app keeps one transition table in its `workflow.py`; a table-driven test
enumerates **every** ordered pair of states and asserts allowed pairs succeed and all others
raise `InvalidTransition` (HTTP 409, code `invalid_transition`). System-only transitions
(such as decision approval setting option/requirement status, delivery receipt updating an
order/requirement, worker-only revision status changes) are implemented in the owning layer
and exposed only through the owning service; manual endpoints reject system-only targets
manually with 409. Archive guards are registries (`register_archive_guard`) populated by
higher layers from `AppConfig.ready()` with no signals for business logic. Existing examples:
`requirements/workflow.py`, `products/workflow.py`, `decisions/workflow.py`,
`purchasing/workflow.py`, `exports/workflow.py`.

## 5. Access-control and redaction guards

These tests are part of the definition of done for any endpoint or field change:

- `backend/tests/security/test_permission_matrix.py` — every project route ×
  owner/editor/builder/viewer/anonymous/non-member/revoked/expired (S04), with discovery
  tests that fail if a route template lacks expectations.
- `backend/tests/security/test_visibility_guard.py` — introspects every serializer and
  requires every field whose name matches price/cost/amount/total/budget to be classified
  in `projects/visibility.py::PRICE_FIELDS`, and every `*notes*` field other than shareable
  notes to be in `INTERNAL_ONLY_FIELDS`; also scans for plain PK fields on project-owned
  relations (S03) and role visibility.
- `backend/tests/security/test_s05_full_sweep.py` — builder/viewer with every flag
  combination against one rich fixture, sentinel body assertions, write-verb sweep and
  owner positive controls; extend route families when adding routes.
- `backend/tests/security/test_s05_response_redaction.py` and app security tests —
  response-level redaction and price gating.
- `scripts/check_register.py` / `make check-register` — parses the canonical §11.2 register
  (and cross-checks `docs/SECURITY.md`) and fails if any registered S-id in the final
  S01–S45 set lacks a named test (`test_sNN_*` in backend test functions or `sNN` token in
  frontend test titles). Add named tests for new security controls; S25/S26 are required.
  Extending the register requires both register tables, `EXPECTED_IDS`, docstrings/errors
  and `test_check_register.py` self-tests in the same commit (ADR 0041 decision 6/ADR 0051).

Every endpoint must be authenticated (except the exact §5.3 public set), project-scoped,
capability-declared and consider external redaction. Error ordering: capability check first
where a visible member lacks capability (403), hidden/not-member/wrong-project 404, anonymous
401; malformed UUIDs are 404 envelopes, never 500.

## 6. Guarded lazy app-registry lookup (ADR 0019, Phase 6)

When a lower-layer app needs a count/probe over a higher-layer model (for example
`requirements` computing `option_counts` over `products.ProductOption`, or the project
currency-lock probe over `products.OfferPrice`), never import the higher app. Resolve the
model lazily instead:

```python
try:
    model = apps.get_model("products", "ProductOption")
except LookupError:
    model = None  # higher app not installed: degrade to zero counts
```

Rules: the lookup stays inside the selector/service that needs it; absence degrades
gracefully (zero counts, unlocked) and never raises; the higher app registers nothing — the
probe is purely read-only. This keeps the import-linter contract intact without hooks or
upward imports. Media target resolution uses the same guarded lazy lookup pattern.

## 7. Strict sub-layer insertion (ADR 0018, Phase 5; updated Phase 14)

`backend/.importlinter` has two contracts: `phase14-layers` (the linear chain above) and
`phase14-imports-independence` (a `forbidden` contract ensuring same-layer `requirements`
and `suppliers` never import `imports`). A new app that must sit between two existing layers
is inserted as a **strict sub-layer** rather than sharing a layer number: `suppliers` sits
between `requirements` and `media`, and Phase 14 placed `imports` between `suppliers` and
`media`. Rules for future insertions:

- Pick the sub-layer position from the real import needs (who must import whom), not from
  nominal layer numbers.
- The new app may import everything below it and nothing above it; same-layer apps still
  never import each other. When a same-layer non-import direction must be pinned explicitly,
  add a `forbidden` contract like `phase14-imports-independence`.
- Update `backend/.importlinter` in the same change and keep `make layers` green (currently
  2 contracts kept, 0 broken).

## 8. Schema, lint, test and phase commands

All commands are `Makefile` targets or documented Django commands; CI calls `make` targets
only and uses pinned toolchains/frozen installs (ADR 0008/0009/0013). From the repository
root:

```sh
make doctor                 # verify uv/node/npm resolution
make setup                  # frozen uv sync + npm ci + .env from example if absent
make lint                   # ruff check/format-check + eslint
make typecheck              # mypy strict + tsc --noEmit
make layers                 # import-linter contracts
make test-backend           # pytest + backend coverage gates (>=85% overall, >=95% paths)
make coverage-backend-paths # required services/selectors/permission-path >=95% path gate
make test-frontend          # Vitest + >=70% lines coverage gate
make frontend-build         # Next static export + route manifest + nonce placeholders -> frontend/.dist
make test-phase6            # Phase 6 SPA/CSP/S20/S37/S38 single-origin tests
make schema                 # regenerate backend/openapi.yaml + frontend types
make schema-check           # fail on generated schema drift
make migrations-check       # makemigrations --check --dry-run
make check-register         # final S01–S45 named-test register check
make check-production       # production-tagged check + check --deploy
make security-tools         # provision pinned scanner binaries (SHA-256 verified)
make security               # gitleaks/semgrep/pip-audit/npm audit/trivy/SBOM + allowlist
make security-verify        # consolidated security suites/register/posture (Phase 8)
make test-phase8            # Phase 8 targeted suites (S41/register/Compose)
make test-infra             # S22 Compose render/hardening tests
make test-integration       # integration-marked optional ClamAV + PostgreSQL row-lock tests
make test-s24               # backup/restore/verify_restore suite
make e2e                    # Compose test/e2e stack + Playwright + axe sweep (single origin)
make ci                     # full local gate (all of the above except e2e/integration)
```

Targeted backend tests can be run from `backend/` with the project's `uv` environment, for
example `cd backend && uv run pytest tests/security/test_permission_matrix.py -q` or
`../.tools/bin/uv run pytest ...` when using the documented local `.tools/` provisioning.
Frontend unit tests: `cd frontend && npx vitest run` (coverage: `npm run test:coverage`).
For migrations: `cd backend && uv run python manage.py makemigrations` then
`make migrations-check`.

## 9. ADR and phase process

- Source of truth: [`IMPLEMENTATION_PLAN.md`](IMPLEMENTATION_PLAN.md); rules:
  [`AGENTS.md`](../AGENTS.md); resume point: [`PROGRESS.md`](PROGRESS.md).
- Each phase: read the phase section and referenced plan sections; check existing code/tests;
  write the phase task list into `docs/PROGRESS.md`; build a vertical slice (models/
  migrations → services → serializers/views → permission declarations → backend tests →
  `make schema` → frontend → frontend-build → frontend tests → e2e → docs); run `make ci` and `make e2e` for
  user-visible changes and fix until green; complete the §0.6 checklist; update PROGRESS and
  CHANGELOG; commit on `main` and tag `phase-N`; only then move on.
- Ambiguity/blockers/dependencies: choose the simplest secure option and record a short ADR
  in `docs/decisions/`; follow library reality over plan assumptions; record external
  blockers in `docs/BLOCKERS.md` with impact/workaround and continue independent work; add a
  dependency only when needed with the reason in the commit. Never weaken a test/gate to
  pass, never disable CSRF/auth/throttling/permissions or wildcard hosts/CORS, never commit
  secrets/real data/hostnames or add telemetry/third-party calls (optional URL import is the
  sole off-by-default exception), and never delete/rewrite history, tagged migrations or
  backups.
- Hardware: verify commands actually run; record observed vs simulated vs blocked-on-push
  states honestly. GitHub CI green is only claimed with an observed run ID/head/conclusion.
- Current release state (v1.0.0-rc2 / Consolidation Phase 8) and remaining operator steps are recorded in
  [`PROGRESS.md`](PROGRESS.md) and [`HANDOVER.md`](HANDOVER.md).

## Consolidation Phase 3 extension points

- New secrets should be read through `config/env.py` helpers (`env_str` /
  `env_bool` or `resolve_secret`/`read_secret_file` for `_FILE` secrets) so
  missing/empty/unreadable/insecure files fail closed and values are never
  logged.
- Services that must be blocked during the forced-password-change state are
  automatically covered by `PasswordChangeRequiredMiddleware` unless added to
  its explicit allowlist; keep that allowlist minimal and auth-related only.
- Compose changes must update `compose.build.yaml`/overlays and
  `backend/tests/infra/test_compose_render.py`; new third-party images must be
  tag+digest pinned. Release image/version changes go through
  `scripts/release.sh`/`.github/workflows/release.yml` (never legacy tags).
- **Phase 6 single-origin extensions:** new frontend route shapes must be added
  to `frontend/src/lib/route-table.json` and exported by `npm run build`; if
  you change nonce/header handling keep `inject-nonce-placeholder.mjs`,
  `prepare-dist.mjs`, `apps/core/spa.py` and the S37/S20 tests in step. Do not
  add `src/proxy.ts`, route handlers, `headers()` or Node to the app image.
  New Compose services must reuse the single `APP_IMAGE`/root `Dockerfile`
  (Node build stage, Python runtime) and preserve the one published `app` port
  and `worker_tmp_dir=/dev/shm`; update `test_compose_render.py` and
  `test_phase6_s38_server_hardening.py`.

## Consolidation Phase 7 extension points (ADR 0050)

- The combined `app` runner (`backend/runner.py`) owns Gunicorn + the Procrastinate
  `default` worker. New long-running app child processes must be added inside the
  runner with the same fail-together/signal/grace contract and covered by `test_s39_*`;
  do not add a root supervisor or a second default worker service.
- New background work defaults to queue `default` (handled by the app worker child);
  only isolated URL-import work may use queue `imports` in the optional `importer`
  profile, which must keep its separate `IMPORTER_SECRET_KEY[_FILE]`, no media mount,
  no ports and `private` + `egress` networks. Add `test_s40_*` coverage if you change
  its Compose posture or secret resolution.
- Keep `backend/runner.py`, `backend/gunicorn.conf.py` and `backend/entrypoint.sh` copied
  in the root `Dockerfile`; update `backend/tests/security/test_phase7_s39_runner.py`,
  `test_phase7_s40_importer_isolation.py`, `test_compose_render.py`, S23/S38/S24 tests
  and `scripts/prod_boot.sh` runtime inspect/kill-child checks together.
