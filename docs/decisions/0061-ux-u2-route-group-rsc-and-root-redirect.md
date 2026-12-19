# ADR 0061 — UX U2 route-group RSC payloads and root redirect ownership

- Status: Accepted
- Date: 2026-12-19
- Phase: UX Revision U2 (app shell, navigation, breadcrumbs and default landing)
- Related: ADR 0041 (consolidation), ADR 0048/0049 (static export and
  single-origin serving), ADR 0055 (UX owner decisions), ADR 0060 (no tags
  between UX phases), plan U2-T1/U2-T6.

## Context

Moving the pages into `(auth)` and `(app)` route groups preserved all 30 URL
shapes, but Next.js 16 static export now names per-page RSC segment payloads
with a route-group hash segment containing `!`, for example
`__next.!KGFwcCk.projects.$d$id.requirements.$d$reqId.__PAGE__.txt`.
`backend/apps/core/spa.py` rejected `!` in `SAFE_RELATIVE_RE`, so client-side
navigation to dynamic project routes received a 404 for the RSC payload and
could leave a transitional shell while falling back. Path resolution was still
constrained by `_safe_file` (root-relative, no traversal, regular files inside
`FRONTEND_RSC_ROOT`).

Separately, `/` is now the U2 client-side auth-aware redirect (`useMe`:
signed in → `/projects`, signed out → `/login`). On a signed-out visit the
`/api/v1/auth/me/` 401 was handled first by the global `authFetch` interceptor,
which redirected to `/login?next=%2F` before `HomeRedirect` could navigate to
`/login`.

## Decision

1. Allow `!` in `SAFE_RELATIVE_RE` so generated route-group RSC segment names
   are served. Keep every existing safety check: relative only, no backslash,
   no absolute path, no `..` segment, allowlist characters, and resolved file
   containment under `FRONTEND_RSC_ROOT`/`FRONTEND_TEMPLATES_ROOT`. Update the
   S37 test fixture and assertions in `backend/tests/security/test_phase6_spa.py`
   (same named test; register counts unchanged) and retain traversal 404 checks.
2. Export `shouldRedirectOn401(pathname, currentPathname)` from
   `frontend/src/lib/api/client.ts`; `authFetch` does not perform the global
   login redirect when the current pathname is `/`. `HomeRedirect` owns the
   signed-out `/` navigation to `/login`. Protected app routes still redirect
   through `AuthGuard` (with `next`), and login/invite/public-401 paths keep
   their existing exclusions.
3. No URL shape, public endpoint, capability, permission-matrix, schema,
   migration or security-register entry changes. U2's AddMenu entries navigate
   to existing create destinations temporarily until the U4/U5/U7 QuickAdd
   work replaces them.

## Consequences

- Dynamic project routes navigate and deep-link reliably with route groups;
  the server still fails closed on unsafe or escaping paths (404).
- `/` lands on `/login` when signed out without a spurious `next=%2F`, and on
  `/projects` (or forced password change) when signed in.
- Existing S37/S20 tests, register counts, public route set and no-tag policy
  (ADR 0060) remain unchanged.
