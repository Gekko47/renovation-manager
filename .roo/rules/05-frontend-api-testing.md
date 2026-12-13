# Frontend, API contract and testing (always on, §3.4 §6 §10 §13)
API: /api/v1/ JSON (+multipart), UUIDs, decimals strings, no PUT — state changes
POST to the verb sub-resource, DELETE only assets/links. One error envelope from
core (error.code/message/details/request_id, codes in docs/API.md), never stack
traces. Pagination limit/offset default 50 max 200 → count,next,previous,results.
After API change run make schema, commit backend/openapi.yaml +
frontend/src/lib/api/schema.d.ts; never hand-write API types or endpoint lists.
Frontend: thin app/ routes → features/ (api.ts, hooks.ts, schemas.ts, components/,
index.ts public surface); features import only components/, lib/, other features'
index.ts. TanStack Query server state, no global store. UI hides actions from
my_membership.capabilities (usability only, backend authority). Browser only talks
frontend origin; Route Handler proxy app/api/… forwards only /api/v1/… to
env-fixed BACKEND_INTERNAL_URL with header allowlists (§3.2 S20), never build
destination from request data. No dangerouslySetInnerHTML, user text as text, user
URLs http(s) only rel=noopener noreferrer, nonce CSP, WCAG 2.2 AA keyboard/360px,
loading/empty/error states, confirmation dialogs for consequential actions, axe in
Playwright e2e every main screen.
Testing/CI: make ci = lint + typecheck (mypy/tsc strict) + make layers +
backend/frontend/infra tests + schema-check + compose-check; run before finishing
any task, make e2e for user-visible changes. CI only calls make targets — parity
ADR 0008: pinned uv+Node24 every job, frozen installs. Tests with change: service
success/validation/permission (+concurrency), anonymous/non-member/each-role,
table-driven workflows, query-count lists. Real PostgreSQL in CI (local SQLite ADR
0005 fallback only, not for trigger/lock behaviour). Fictional data only. Coverage
gates §13 deferred/report-only until Phase 15 (ADR 0004) — never lower gate to
pass. SHA-256 repo: CI actions/checkout@v6 (ADR 0013), never downgrade.
