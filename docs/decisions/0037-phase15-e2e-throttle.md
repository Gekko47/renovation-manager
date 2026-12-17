# 0037 — Phase 15 e2e cumulative authenticated throttle fix

## Context

Phase 15 added the every-route axe sweep (`frontend/tests/e2e/a-axe-sweep.spec.ts`)
to the full Playwright suite. `make e2e` then failed in
`frontend/tests/e2e/a-purchasing.spec.ts` after clicking "Place order": the order
detail showed `Too many attempts. Please try again later.` and the order stayed
`draft`. That message is the frontend mapping of an API `429 throttled` response.

## Diagnosis

- All Playwright journeys and the axe sweep sign in as the same seeded owner
  (`e2e@example.com`) against the Compose test stack.
- The test stack uses `config.settings.test` and shared Redis, so DRF's generic
  authenticated `UserRateThrottle` (`600/min` in base settings) accumulates every
  API request across the single-user suite.
- Observed evidence: a single `a-purchasing.spec.ts` run issued 154 requests in
  ~19 seconds (inspected from the cached `throttle_user_<uuid>` list). The new
  route sweep plus the preceding journeys exceed 600 requests inside a 60-second
  window, producing a 429 in the next journey. This matches the pre-existing
  cumulative-throttle flake noted in Phases 11–14; Phase 15's axe sweep made it
  deterministic in the full suite.
- The single failing spec passes alone, and the production/security throttles
  (login/MFA/reset/invitation service throttles and scoped uploads/exports/imports
  limits) are unrelated.

## Decision

Raise only the generic authenticated `user` rate in
`backend/config/settings/test.py` from `600/min` to `6000/min`. Production base
settings remain `600/min`; the `anon`, `uploads`, `exports` and `imports` rates
stay identical to base settings. A test in
`backend/tests/infra/test_throttle_settings.py` pins both the production value
and the test-only override so no other scope or production setting can drift.

No security check, test assertion, coverage gate or production throttle was
weakened; the test stack simulates a single user driving a whole suite rather
than a security boundary.

## Addendum 2026-12-17 (ADR 0039 iteration 2)

The full e2e suite also drives multiple fresh browser contexts from one IP
(owner sign-ins plus external builder preview/accept/login flows), making 89
anonymous API requests; local Redis MONITOR measured 55 anonymous requests in
one 60-second window and CI's faster run crossed the test stack's `anon`
60/min limit at the 15th test's login (run #23, ADR 0039). `config.settings.test`
now also overrides only `anon` to `6000/min`; production remains `anon: 60/min`
and `user: 600/min`, scoped uploads/exports/imports are unchanged, and
`backend/tests/infra/test_throttle_settings.py` pins all of these values.
Wording above that "`anon` ... rates stay identical to base settings" is
superseded for test settings only by ADR 0039. After the change, run #25
(`50029838239`, head `2d88a58`) was observed green with all 9 jobs success
(and scheduled run #24 on `9e52df7` also passed all 9 jobs).
