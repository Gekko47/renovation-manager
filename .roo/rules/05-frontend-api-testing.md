# Frontend, API contract and testing (always on, §3.4 §6 §10 §13)
Consolidation override (ADR 0041): source of truth during consolidation is
`docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` with ADR 0041 (legacy
`docs/IMPLEMENTATION_PLAN.md` retained with a supersession marker). API and
frontend layering/testing rules remain in force. PostgreSQL-only target: local
tests use `make test-db-up`; the ADR 0005 SQLite fallback is superseded for
consolidation. Consolidation Phase 6 GO (ADR 0048) retargeted the former Node
proxy/CSP/S20 duties atomically to the Django single-origin design below; the
single approved published web/app port is the only port exception with loopback
default. No gate, coverage threshold, test or security check may be weakened to
pass.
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
the app origin: Django serves the exported Next.js static build and `/api/v1/…`
on one origin (`apps/core/spa.py`, `core/middleware.py`, `config/urls.py`); there
is no Next.js proxy/route handler or `headers()` in production or dev. `/api`,
`/healthz`, `/api/v1/health/*` and `/media` never fall back to the SPA shell, and
unknown routes return 404. `frontend/next.config.ts` exports statically
(`output: "export"`, `trailingSlash: true`); `frontend/scripts/generate-routes.mjs`
emits the shared `routes.json` manifest consumed by Django and
`frontend/src/lib/route-params.ts`. Dynamic pages use `useRouteParams()`; client
`searchParams` access stays in Suspense. CSP: `inject-nonce-placeholder.mjs`
tags every `<script>` and script-preload `<link>` with `__CSP_NONCE__`; Django
substitutes a fresh per-response nonce into every HTML response with
`script-src 'self' 'nonce-…' 'strict-dynamic'` (no `unsafe-inline` in script-src,
`Permissions-Policy: camera=(self)`, `nosniff`, `Referrer-Policy`, HSTS when
applicable). Do not reintroduce `src/proxy.ts`, route handlers or a Node runtime
in the app image. No dangerouslySetInnerHTML, user text as text, user URLs
http(s) only rel=noopener noreferrer, nonce CSP, WCAG 2.2 AA keyboard/360px,
loading/empty/error states, confirmation dialogs for consequential actions, axe in
Playwright e2e every main screen.
Testing/CI: make ci = lint + typecheck (mypy/tsc strict) + make layers +
backend/frontend/infra tests + schema-check + compose-check + check-register +
check-production + migrations-check + security; run before finishing any task,
make e2e for user-visible changes. CI only calls make targets — parity ADR 0008:
pinned uv+Node24 every job, frozen installs. Tests with change: service
success/validation/permission (+concurrency), anonymous/non-member/each-role,
table-driven workflows, query-count lists. S20 backend tests cover request-id
validation, body cap 413 before parse, traversal/double-slash 404 and security
headers; S37 covers CSP placeholders/substitution and inline-script blocking;
S38 covers gunicorn/request limits. E2E runs single-origin against
`http://localhost:3000` (deep-link refresh for compare, capture,
reset-password/confirm and static-child-under-dynamic-parent routes; `/api` never
SPA; health `/api/v1/health/live|ready` and `/healthz`; desktop/360 axe;
spoof/throttle). Dev serves the same origin from `frontend/.dist` (`make
frontend-build` before `make up`). Real PostgreSQL for local tests, CI and
production (ADR 0041 decision 4; `make test-db-up`; ADR 0005 SQLite fallback
superseded for consolidation). Fictional data only. Coverage gates §13
deferred/report-only until Phase 15 (ADR 0004) — never lower gate to pass.
SHA-256 repo: CI actions/checkout@v6 (ADR 0013), never downgrade.
