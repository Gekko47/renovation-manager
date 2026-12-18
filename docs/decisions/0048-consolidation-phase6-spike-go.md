# ADR 0048 — Consolidation Phase 6A P6 spike: static export + Django serving GO

Status: Accepted for implementation (2026-12-18).

Scope: Consolidation Phase 6A/6B under
`docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md` and ADR 0041 decisions 5/6.
Records the time-boxed **P6 spike outcome (GO)**, the observed PoC evidence and
the findings that shape the Phase 6A/6B implementation. Conditional register IDs
**S37** (CSP nonce placeholder/substitution) and **S38** (slow-client/request
limits) are registered in the canonical register, `docs/SECURITY.md`,
`scripts/check_register.py` `EXPECTED_IDS` and named `test_s37_*`/`test_s38_*`
tests because the decision is GO; **S20** is retargeted from the Node proxy to
the Django single-origin duties in the same change.

## Decision

**P6 spike result: GO** to serve the exported Next.js static frontend from
Django on the single published app port, with no separate Node runtime or
frontend proxy service.

Time-box: P6-T1 two days. All four mandatory PoC criteria were satisfied with
observed artifacts inside a throwaway PoC (`/home/gekko/p6-spike-20261218`,
outside the repository; no product code was changed for the spike itself).
**Timebox expiry = NO-GO** was not reached.

## Spike evidence (observed 2026-12-18)

Tools: Node v24.11.0, Next.js 16.5.1, Python 3.13.18, Django 5.2.20,
WhiteNoise 6.11.0 (implementation pinned `whitenoise>=6.11,<7`; `uv.lock`
resolved 6.12.0), Chromium via Playwright, Docker 29.1.3.

### Criterion 1 — `output: "export"` build with route-handler/proxy/`headers()` removal (PASS)

- PoC `next.config.mjs`: `output: "export"`, `trailingSlash: true`,
  `images: { unoptimized: true }`, no `headers()`. No route handlers
  (`app/api/.../route.ts`, `app/healthz/route.ts`) and no `src/proxy.ts` were
  present; the root layout did not call `await headers()`.
- `npx next build` succeeded (Next.js 16.5.1, Turbopack) and exported static
  HTML. The real frontend's `headers()`/route-handler/proxy dependency removal
  is therefore proven replaceable; layout `await headers()` replacement is
  proven by static prerendering + client pathname hook.

### Criterion 2 — `generateStaticParams` placement, params hook, required routes (PASS)

- `generateStaticParams` placed in a server `layout` for each dynamic segment
  (`app/projects/[id]/layout.jsx` → `[{id: "_"}]`,
  `app/projects/[id]/requirements/[reqId]/layout.jsx` → `[{reqId: "_"}]`)
  produced all required exported templates (8 HTML files):
  - `/index.html`
  - `/reset-password/confirm/index.html`
  - `/projects/_/audit/index.html` — static child under dynamic parent
  - `/projects/_/capture/index.html` — static child under dynamic parent
  - `/projects/_/requirements/_/compare/index.html` — `compare` route shape
- Browser (Chromium) direct load and deep-link refresh at
  `/projects/proj-123/audit/`,
  `/projects/proj-123/requirements/req-9/compare/`,
  `/projects/proj-123/capture/?requirement=req-7` and
  `/reset-password/confirm/?token=tok-123` returned HTTP 200 and rendered the
  route params from `usePathname()` (`proj-123`, `req-9`, `req-7`, `tok-123`).
  `useSearchParams` inside `<Suspense>` works in static export (capture and
  reset-password confirm).
- Client-side navigation with Next `<Link>` across dynamic routes was also
  exercised. Finding: Next performs `HEAD` probes and RSC `.txt` fetches for
  the real dynamic path (for example
  `/projects/proj-9/audit/__next._tree.txt`,
  `/projects/proj-9/audit/index.txt` and
  `.../__next.projects.$d$id.audit.__PAGE__.txt`). The serving view must map
  any matching route shape to the exported placeholder `.txt` files for that
  template directory; with that mapping, navigation completed with all
  RSC responses 200 and zero full-page reloads.

### Criterion 3 — Minimal Django serving, CSP nonce, WhiteNoise, single-origin flow (PASS)

- Minimal Django PoC loaded a `routes.json` manifest and served placeholder
  HTML for known route patterns only (including `compare`, `capture`,
  `reset-password/confirm`, static child under dynamic parent); unknown paths
  returned 404. `/api/v1/*`, `/healthz` and `/media/*` were never handled by
  the SPA view (API/health returned their own JSON; media/unknown returned 404).
- Post-build nonce placeholder injection: **finding** — `strict-dynamic`
  requires the nonce not only on `<script>` tags but also on
  `<link rel="preload" as="script">` tags emitted by Next; without a nonce on
  the preload link Chromium blocked a chunk (`script-src-elem` violation).
  Adding the placeholder to both tag kinds (121 tagged elements across 8 HTML
  files; 0 script tags lacking a placeholder) eliminated all CSP violations.
- Django response substituted the placeholder with a fresh
  `secrets.token_urlsafe(16)` nonce per request, set the exact CSP
  (`default-src 'self'; script-src 'self' 'nonce-…' 'strict-dynamic'; …`),
  `Permissions-Policy: camera=(self)`, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: same-origin` and `Cache-Control: no-store`; all script tags
  matched the header nonce, no placeholder remained, and nonces were unique
  across requests.
- A parser-injected inline `<script>` without a nonce in served HTML was
  blocked in Chromium with a CSP violation; the nonced Next scripts hydrated
  successfully.
- WhiteNoise 6.11.0 served `/_next/static/*` with immutable caching when
  configured with `WHITENOISE_ROOT` plus a callable
  `WHITENOISE_IMMUTABLE_FILE_TEST(path, url)` matching
  `url.startswith("/_next/static/")` (observed `Cache-Control:
  max-age=315360000, public, immutable`); traversal and missing assets returned
  404. Finding: the immutable-test callable signature is `(path, url)` and the
  first argument is the absolute filesystem path, not the relative path.
- Single-origin request flow (CSRF enforced): `GET /api/v1/auth/csrf/` set the
  `csrftoken` cookie; `POST /api/v1/auth/login/` without the CSRF header was
  blocked (403) and succeeded with it; the session cookie carried `HttpOnly`
  and `SameSite=Lax`; a user with `must_change_password` received the 403
  `password_change_required` envelope on project API routes while
  `/api/v1/auth/me/` remained allowed; changing the password cleared the flag
  and the next project request succeeded; an anonymous request returned the 401
  envelope.

### Criterion 4 — Dev workflow and Node-free runtime image (PASS)

- Dev workflow PoC: the exported `out/` build was served by Django directly
  (`manage.py runserver`) as the single origin; no Node proxy or route handler
  was involved. Rebuild + reload works without a Node server.
- Multi-stage Docker PoC built with a Node builder stage producing the static
  files and a Python runtime stage copying only the built output. In the
  runtime container `which node` exited non-zero (`node absent`) while the
  static output was present. The runtime image therefore omits Node.

## Implementation decisions derived from the spike (Phase 6A/6B)

- Next config: `output: "export"`, `trailingSlash: true`,
  `images: { unoptimized: true }`; remove `headers()`, `src/proxy.ts`,
  `src/lib/proxy.ts`, `src/app/api/[...path]/route.ts` and
  `src/app/healthz/route.ts`.
- Shared route table (`frontend/src/lib/route-table.json`) drives both the
  client `useRouteParams()` pathname hook (replacing `use(params)` in all 22
  page files) and `scripts/generate-routes.mjs` (emits `routes.json` and
  validates exported templates). Server `layout.tsx` files carry
  `generateStaticParams` for every dynamic segment (`projects/[id]`,
  `requirements/[reqId]`, `options/[optId]`, `orders/[oid]`, `rooms/[roomId]`,
  `schedules/[revId]`, `suppliers/[sid]`, `visits/[vid]`, `invite/[token]`).
- Build pipeline: `next build` → `generate-routes.mjs` → `inject-nonce-placeholder.mjs`
  (all `<script>` and `<link rel="preload" as="script">` tags) →
  `prepare-dist.mjs` (separates static assets, HTML templates, RSC `.txt`
  files and `routes.json` into `frontend/.dist/`).
- Django serving (`apps/core/spa.py` + `config/urls.py`): `routes.json` known
  shapes only; 404 unknown; never handles `/api/`, `/healthz` or `/media/`;
  serves placeholder RSC payloads mapped by route shape; per-response nonce
  substitution of the placeholder in HTML with fresh CSP/security headers and
  `Cache-Control: no-store`; WhiteNoise serves `/_next/static/*` immutable;
  `/healthz` is a Django liveness JSON alias for `/api/v1/health/live` (no
  `/health/ready` alias); `/api/v1/health/ready` keeps DB + pending-migration +
  production media-marker checks.
- Request hardening: Django request-id validation retained; Content-Length
  body-cap middleware before body parse (413 envelope), Django
  `DATA_UPLOAD_MAX_MEMORY_SIZE`/streaming cap, encoded traversal/double-slash
  tests, response security headers. `gunicorn.conf.py` uses `gthread`, 2
  workers × 4 threads, timeout 120 s, graceful 30 s, keepalive 5 s, request
  line/field/size limits and `worker_tmp_dir=/dev/shm`; `GUNICORN_WORKERS`
  remains an explicit validated override (default 2).
- Single image and Compose: one root `Dockerfile` (Node build stage → static
  `.dist`; Python runtime with no Node); runtime image owns the `app` service
  (`${APP_PORT:-8080}:8000`), the `frontend` service/image is removed, and
  `worker`/`importer` reuse the same image. The dev workflow uses the same
  single origin (Django serving `frontend/.dist`; `make frontend-build` before
  `make up`).
- S20 retargeted from the removed Node proxy to the Django single-origin duties
  (request-id validation, body cap 413, traversal/double-slash rejection,
  security headers, no SPA fallback for API/health/media). Frontend proxy tests
  are removed atomically and backend `test_s20_*` tests added.
- `.roo/rules/05-frontend-api-testing.md` is amended in the same change to
  describe the Django single-origin serving/CSP/S20 boundary.
- Register: **S37** and **S38** rows added identically to the canonical plan
  register and `docs/SECURITY.md`; `EXPECTED_IDS` becomes S01–S38 + S42–S45;
  `test_check_register.py` self-tests updated; `S37`/`S38` named tests added
  without skipping. **S39–S41 remain reserved for Phases 7/8.**

## Fallback recorded (not taken)

The P6 NO-GO fallback would keep the Node `frontend` service/image as the
single published port owner (`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:3000`),
retain the Next proxy/route handlers and `BACKEND_INTERNAL_URL`, skip S37/S38
registration (recording them skipped here), and apply the NO-GO rows of the
P5/P6 topology matrix. Because the decision is GO, this fallback is not
applied and S37/S38 are registered.
