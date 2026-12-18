# ADR 0049 — Consolidation Phase 6B: single-origin static export, CSP/S20 retarget and single app image

Status: Accepted (2026-12-18). Implements the P6 GO decision recorded in
[ADR 0048](0048-consolidation-phase6-spike-go.md); ADR 0041 decisions 3, 5 and
6 remain in force.

## Context

The P6 spike proved that Next.js 16 static export plus Django/WhiteNoise serving
satisfies the Phase 6A/6B requirements without a Node runtime or proxy:
`compare`, `capture` (with `searchParams`), `reset-password/confirm` and
static children under dynamic parents build and deep-link refresh; placeholder
HTML plus `routes.json` can be served by Django with per-response nonce
substitution and a trusting-nothing proxy posture. This ADR records the
implementation decisions made while delivering 6A/6B.

## Decisions

### 1. Static export and route manifest

- `frontend/next.config.ts` uses `output: "export"`, `trailingSlash: true` and
  `images: { unoptimized: true }`; the Next proxy, route handlers (`app/api`,
  `app/healthz`, `src/proxy.ts`, `src/lib/proxy.ts`) and `headers()` are
  removed. `frontend/src/app/layout.tsx` no longer calls `await headers()`.
- `frontend/src/lib/route-table.json` is the single source of the 30 route
  shapes (static pages, all dynamic pages and nested static children). It drives
  both `frontend/src/lib/route-params.ts` (`useRouteParams`, `matchRoute`) and
  `frontend/scripts/generate-routes.mjs` (`routes.json` emitted into `.dist`).
  Server `layout.tsx` files for every dynamic segment provide
  `generateStaticParams` returning the placeholder `_`.
- All page components use `useRouteParams()`; client `useSearchParams` access
  stays inside `<Suspense>` (capture and reset-password confirm).
- Build pipeline: `next build` -> `generate-routes.mjs` ->
  `inject-nonce-placeholder.mjs` (adds `__CSP_NONCE__` to every `<script>` and
  every `<link rel="preload" as="script">` and fails if a script cannot be
  tagged) -> `prepare-dist.mjs` (separates `static/`, `templates/`, `rsc/` and
  `routes.json` into gitignored `frontend/.dist/`, failing if an HTML template
  lacks the placeholder).
- Next's real RSC payload filenames contain literal `$d$id`/`$d$reqId`
  segments (for example `__next.projects.$d$id.rooms.__PAGE__.txt`). Django
  maps a requested RSC path directory through the route table to the
  placeholder template directory instead of requiring the placeholder spelling
  in the filename; `_safe_relative` allows `$` in filenames while still
  rejecting traversal and non-manifest shapes.

### 2. Django single-origin serving and CSP (S20/S37)

- `backend/apps/core/spa.py` loads and validates `routes.json` from
  `FRONTEND_DIST_DIR`, serves only known route shapes, returns 404 for unknown
  paths, never falls back to the SPA shell for `/api/`, `/healthz`, `/health/`
  or `/media/`, and serves RSC `.txt` payloads as `text/plain` with no-store.
- HTML responses substitute the placeholder with a fresh
  `secrets.token_urlsafe(16)` nonce per response, set
  `Content-Security-Policy` (`script-src 'self' 'nonce-…' 'strict-dynamic'`,
  `style-src` with `unsafe-inline` only, `object-src 'none'`,
  `frame-ancestors 'none'`), `Permissions-Policy: camera=(self)`,
  `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin`,
  `Cache-Control: no-store`, and HSTS when Django's security settings enable it.
- The SPA view is `@csrf_exempt` and accepts only GET/HEAD; other methods get
  the standard 405 envelope (avoiding an HTML CSRF 403 from the catch-all for
  unmatched paths). `/healthz` is a Django JSON alias identical to
  `/api/v1/health/live`; `/health/ready` deliberately does not exist.
- WhiteNoise 6.12.0 (lock resolution of `whitenoise>=6.11,<7`) serves
  `/_next/static/` with immutable caching via
  `WHITENOISE_IMMUTABLE_FILE_TEST(path, url)` checking
  `url.startswith("/_next/static/")`; `WHITENOISE_INDEX_FILE=False`;
  `WHITENOISE_ROOT=FRONTEND_STATIC_ROOT`.
- Request hardening: `PathSafetyMiddleware` rejects encoded `%2e`/`%2f`/`%5c`,
  backslashes, `//` and `..` paths with 404; `RequestBodyLimitMiddleware`
  rejects Content-Length above `MAX_REQUEST_BODY_BYTES` with a 413
  `payload_too_large` envelope before body parsing;
  `DATA_UPLOAD_MAX_MEMORY_SIZE` matches that cap and
  `RequestDataTooBig` maps to the same envelope. Gunicorn runs
  `gthread` with 2 workers × 4 threads, 120 s timeout, 30 s graceful timeout,
  5 s keepalive, request line/field limits and `worker_tmp_dir=/dev/shm`
  (`backend/gunicorn.conf.py`); `GUNICORN_WORKERS`/`GUNICORN_THREADS` are
  validated 1–64 overrides. Worker/importer retain the PostgreSQL
  `DB_STATEMENT_TIMEOUT_MS`; safe_http URL-import deadlines are unchanged.
  Operators configure reverse-proxy body/timeout limits above the app values
  (documented in `NETWORKING.md`/`DEPLOYMENT.md`).
- Register: S20 is retargeted in both register tables from the Node proxy to
  these Django duties; S37 and S38 are registered because ADR 0048 is GO.
  `scripts/check_register.py` `EXPECTED_IDS` is S01–S38 + S42–S45 and
  `.roo/rules/05-frontend-api-testing.md` is amended atomically. Frontend proxy
  unit tests (`proxy.test.ts`, `proxy-policy.test.ts`) are removed; backend
  `test_s20_*`, `test_s37_*` and `test_s38_*` tests cover the duties.

### 3. Single image, Compose and dev/e2e workflows

- Root `Dockerfile`: `node:24.24.0-trixie-slim` build stage runs `npm ci` and
  `npm run build`; `python:3.13.18-slim-trixie` runtime copies only
  `/frontend/.dist` to `/app/frontend-dist`, copies `backend/gunicorn.conf.py`
  and fails the build if `node` or `npm` is present in the runtime. Root
  `.dockerignore` excludes host toolchains/caches/tests/docs.
- `frontend/Dockerfile` and `backend/Dockerfile` are removed. Compose services
  are `db`, `app`, `worker`, `importer`; `worker`/`importer` use the same image.
  The single published port is
  `${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000` on `app`. The Traefik overlay
  clears the base port with `!reset []`, routes to port 8000 and pins
  `TRUSTED_PROXY_CIDRS` from `TRAEFIK_TRUSTED_PROXY_CIDRS`; the direct edge
  default remains trust-nothing.
- Dev/e2e use the same single origin: `make up` builds `frontend/.dist` first
  and `compose.dev.yaml` mounts it read-only at `/app/frontend-dist` while
  publishing `127.0.0.1:3000:8000`; `compose.e2e.yaml` also publishes
  `127.0.0.1:3000:8000` with empty `TRUSTED_PROXY_CIDRS`.
  `scripts/e2e.sh` asserts no `node` binary in the running app container, seeds
  the SPA e2e user, and runs Playwright against `http://localhost:3000`.
- Release/security tooling (`scripts/release.sh`, `scripts/release.py`,
  `scripts/security.sh`, `scripts/security_report.py`, `scripts/prod_boot.sh`,
  `scripts/_backup_common.sh`, `scripts/fresh_clone_test.sh`) operates on the
  single `APP_IMAGE`/`app` service; the legacy `backend` backup-service alias
  maps to `app` for compatibility. Security scans skip generated
  `frontend/.dist`/`out` directories; the app image's new high finding
  CVE-2026-137717 (no-fix Debian krb5 packages pulled by
  `postgresql-client-17`) is narrowly allowlisted with an expiry and rationale.

### 4. E2E and documentation

- Playwright runs single-origin: `health.spec.ts` covers `/healthz` and
  `/api` health boundaries; `z-phase6-spa.spec.ts` covers the SPA shell/CSP
  nonce and preload readiness, an injected inline script blocked by CSP,
  deep-link refresh for `compare`, `capture`, a static child under a dynamic
  parent and `reset-password/confirm`, the published 413 body cap and direct
  untrusted forwarded-header spoofing sharing one throttle bucket.
- Documentation is updated across README, `.roo/rules/05`, `ARCHITECTURE`,
  `DEPLOYMENT`, `OPERATIONS`, `HANDOVER`, `TESTING`, `NETWORKING`, `API`,
  `EXTENDING`, `SECURITY`, `BLOCKERS`, `PROGRESS` and `CHANGELOG`.

## Consequences and risks

- The SPA and RSC mapping depend on Next.js static export file naming. The build
  scripts fail closed on missing nonce placeholders and `routes.json` validation,
  and S37 tests exercise the real dynamic-payload shape; a Next upgrade must
  re-run the Phase 6 build and tests.
- HTML is served with a fresh nonce and `no-store`, so it is not cached by
  intermediaries; hashed `/_next/static/` assets remain immutable and cached.
- The runtime image is Node-free; frontend changes require rebuilding the image
  (or `make frontend-build` in the dev workflow). The image is larger only in
  its build stage, not at runtime.
- An allowlisted CVE must be revisited before its 2027-01-15 expiry or when
  Debian publishes a fix; rebuilding the runtime image with updated packages is
  the remediation.
- Phase 7 will restructure worker/importer into the single `app` runner; this
  ADR keeps the Phase 6 service layout (`app`, `worker`, `importer`) and does
  not pre-empt that phase.
