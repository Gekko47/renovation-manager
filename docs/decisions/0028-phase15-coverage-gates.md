# ADR 0028 — Phase 15 coverage gates

Status: Accepted (2026-12-16).  
Scope: Enforces the plan §13 coverage gates from Phase 15 onward. This supersedes
ADR 0004's report-only deferral for coverage; ADR 0004 remains the historical
record for Phase 0.

## Context

Plan §13 requires backend coverage ≥ 85 % overall and ≥ 95 % for `services.py`,
`selectors.py` and permission code, frontend coverage ≥ 70 %, and explicitly
says not to lower a gate to pass. The Phase 15 review (B5) found that
`make test-backend` runs `pytest -q` without coverage or a fail-under, the
per-path 95 % check is absent, and the frontend Vitest configuration has no
coverage provider or thresholds. ADR 0004 deferred these gates until the suites
grew; Phase 15 is the point where they become enforced gates.

## Decisions

1. **Backend overall gate (≥ 85 %).** `make test-backend` runs pytest with
   coverage over `apps` and `config` (the existing source roots; migrations and
   tests remain omitted) and enforces the threshold with
   `--cov-fail-under=85`. Coverage reporters are `term-missing` and
   `xml:coverage.xml` (or equivalent coverage configuration with a single
   fail-under source of truth). CI's `test-backend` job calls this make target
   and retains the XML/report as an artifact. No production module is excluded
   to pass the gate.
2. **Backend per-path gate (≥ 95 %).** Add a dedicated make target (for example
   `coverage-backend-paths`) run after pytest as part of `make test-backend`
   and `make ci`, using the same coverage data:

   ```text
   coverage report --fail-under=95 \
     --include='apps/*/services.py,apps/*/selectors.py,apps/*/permissions.py,apps/projects/capabilities.py,apps/projects/scoping.py,apps/projects/checks.py'
   ```

   The target fails if any required include pattern matches no measured file,
   so renaming or splitting permission code cannot silently drop it from the
   gate. The documented exact include paths are:
   - `apps/*/services.py`
   - `apps/*/selectors.py`
   - `apps/*/permissions.py`
   - `apps/projects/capabilities.py`
   - `apps/projects/scoping.py`
   - `apps/projects/checks.py`

   New permission helpers/modules must be classified into this list in the same
   change.
3. **Frontend gate (≥ 70 %).** Add `@vitest/coverage-v8` as a dev dependency
   (dependency reason recorded in the commit per §0.4 rule 6; lockfile updated
   with npm). Configure Vitest coverage with the `v8` provider, include
   `frontend/src/**/*.{ts,tsx}` excluding test files and the generated
   `src/lib/api/schema.d.ts` only (never production modules), report `text` and
   machine-readable output, and enforce a binding lines threshold of 70 %.
   `make test-frontend` runs `vitest run --coverage`, so the gate is enforced by
   `make ci` and CI. Statements, functions and branches are reported and
   recorded; the plan's single 70 % gate is enforced on line coverage.
4. **Enforcement and no lowering.** Coverage gates are part of `make ci` from
   the first Phase 15 commit. CI calls only make targets and keeps pinned
   uv/Node, frozen installs and `actions/checkout@v6` (ADR 0008). If the
   baseline is below a threshold, add meaningful tests; never lower a
   threshold, exclude production modules or skip tests to pass. The Phase 0
   report-only deferral from ADR 0004 ends with this ADR.
5. **Evidence.** Measure the baseline before enabling enforcement and record
   observed percentages (backend overall, per-path aggregate, frontend lines and
   reported metrics) in `docs/TESTING.md` and the Phase 15 final report in
   `docs/PROGRESS.md`.

## Consequences

`make ci` and CI fail when backend overall is below 85 %, the services /
selectors / permission paths are below 95 %, or frontend lines are below 70 %.
The frontend gains one dev dependency and the backend/frontend test targets take
longer because coverage is instrumented. Coverage reports are retained in CI;
gate weakening is explicitly disallowed.
