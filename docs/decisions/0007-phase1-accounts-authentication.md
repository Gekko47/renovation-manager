# 0007 — Phase 1 accounts and authentication (revised scope)

Context: Architecture review revised Phase 1 before implementation. Phase 0 is
done at `f6be0de` (tag `phase-0`). This ADR records the revised decisions;
where they conflict with the plan text, this ADR wins for Phase 1.

## Decision

### Identity model
- `AUTH_USER_MODEL=accounts.User`, `USERNAME_FIELD=email`. The manager
  lower-cases the ENTIRE email on create and on login lookup
  (`get_by_natural_key`), unlike Django's domain-only normalisation.
- Fields per plan 4.2: lower-cased unique `email`, required non-blank
  `display_name`, `is_active`, `is_superuser`, `can_create_projects`
  (default False), `session_epoch` (default 0), nullable `anonymised_at`.
  Inherits only Phase 0 bases `UUIDModel`/`TimestampedModel` — NOT
  ProjectOwned/Archivable (Phase 2, ADR 0002).
- `is_staff` is always False (property; no Django admin). Operator
  `create_user` sets `can_create_projects=True`, `is_superuser=False`.
  `create_superuser` exists only for Django compatibility and is never used
  by commands or UI. There is NO registration endpoint.

### Models
- `SecurityEvent`: nullable user, closed event types (`login_success`,
  `login_failure`, `logout`, `mfa_enabled`, `mfa_disabled`,
  `password_changed`, `password_reset`, `sessions_revoked`), HMAC-SHA256
  email hash keyed from `SECRET_KEY`, `request_id`. Purged after
  `SECURITY_EVENT_RETENTION_DAYS` (default 180) by a daily beat task.
- `PasswordResetToken`: user FK, SHA-256 token hash, `expires_at`, `used_at`.
  A DB hashed-token table was chosen over stateless tokens for single-use,
  supersede-on-new-request, and purge semantics. Token lifetime 1 hour.
  Recovery codes use django-otp `StaticDevice` tokens (consumed on use,
  under a row lock in the verify service).

### Sessions
- Session-timeout middleware lives in the accounts app (layer 1 above core
  layer 0; `.importlinter` updated to the two-layer contract, core must not
  import accounts). It runs after session+auth middleware and stores
  `login_at`/`last_activity`/`session_epoch` in the session: idle timeout
  slides on `last_activity` per authenticated request, absolute lifetime is
  anchored at `login_at` and never refreshed. Expiry or epoch mismatch
  flushes the session and returns the 401 envelope directly.
  `SESSION_ENGINE=db` explicitly.
- Epoch semantics: password change increments the epoch, rotates the session
  key, calls `update_session_auth_hash`, and writes the new epoch into the
  current session (current survives, others die). Revoke-all increments the
  epoch and flushes the current session (caller is logged out). Logout
  flushes. The `revoke_sessions` command increments the epoch.
- Marker-less sessions (Phase 1 verification D2, amended): an authenticated
  session missing ANY of `login_at`/`last_activity`/`session_epoch` is
  reject-and-flushed (401 envelope), never silently initialised. The only
  supported login paths are the login service and MFA verify, both of which
  set the markers via `_complete_login`; silently initialising them in
  middleware would mask sessions created outside that path and reset
  idle/absolute clocks without re-authentication. Tests that need an
  authenticated session without password verification use
  `tests.helpers.force_login_with_markers`, which mimics the login-service
  session setup. Pinned by `test_s07_markerless_authenticated_session_rejected_and_flushed`
  and `test_s07_partial_markers_rejected`.

### CSRF
- `GET auth/csrf/` is public, calls Django's token getter, returns 204.
- Public POSTs (login, MFA verify, reset request/confirm) explicitly invoke
  Django CSRF enforcement in the view; failure raises DRF `PermissionDenied`
  so the response is the 403 `permission_denied` envelope, never a plain
  Django 403 page. Authenticated POSTs rely on DRF session CSRF via
  `SessionAuthentication401`. The frontend re-fetches the CSRF cookie after
  login and after MFA verification, and bootstraps it before the first
  non-GET request if absent. Authenticated-endpoint forged-CSRF regressions
  are pinned by `test_s06_csrf_missing_and_forged_on_authenticated_posts`
  (password change, logout, TOTP setup, revoke-all; missing + forged token
  → 403 envelope, no state mutation, valid token still works).

### Login and MFA
- Login normalises the email and uses Django `authenticate` (dummy hash for
  unknown users). Bad password, inactive, and anonymised accounts all return
  the generic 401 `Invalid email or password`.
- No-MFA success: rotate/flush via `auth.login`, store session fields, 200
  with the exact me payload. MFA success: store a pending marker
  (`mfa_pending`: user id + 5-minute expiry) WITHOUT authenticating, rotate
  the session key, return 200 `{mfa_required: true}` with no user payload.
- MFA verify checks pending expiry, verifies TOTP or a recovery code via
  django-otp `device.verify_token` (recovery consumed atomically under a
  row lock), binds the device with `django_otp.login`, rotates the key, sets
  session fields, and clears the pending marker. There is NO django-otp
  global middleware.
- `OTP_STATIC_THROTTLE_FACTOR=0`: django-otp's internal static-device
  backoff is disabled because the accounts service enforces its own
  MFA-verify throttle (5 failures/5 min per pending user, exhaustion expires
  the pending marker) and recovery codes are high-entropy. TOTP device
  throttling stays enabled.
- MFA endpoints (auth required except verify): setup creates/replaces an
  UNCONFIRMED device and returns the base32 secret + provisioning URI; a
  confirmed device makes setup return 409. Confirm activates with a valid
  code and returns exactly 10 recovery codes once. Disable and regenerate
  require password + current TOTP (never recovery codes — pinned by
  `test_mfa_disable_and_regenerate_reject_recovery_codes`, D5). Secrets/codes
  are never logged and never persisted client-side.

### Throttling
- Custom cache fixed-window counters in accounts services. Cache keys are
  HMAC-SHA256 hashes — raw emails never appear in keys or logs. Client IP
  honours `NUM_PROXIES`/`TRUSTED_PROXY_COUNT`. Counters increment only on
  failure (reset-request counts every request), are checked before credential
  verification, and login success clears the email+IP login counters.
  Limits: login IP 30/15 min, email 10/15 min; MFA verify 5/5 min per
  pending user; reset request email 5/h + IP 20/h; reset confirm IP 10
  failures/15 min. Responses are the 429 `throttled` envelope with
  `Retry-After` (the core exception handler now preserves that header).
  DRF anon/user scopes remain as backstop.

### Password change and reset
- Password change: wrong current password returns a 400 validation envelope
  with detail only on `current_password`; the new password goes through the
  configured validators (min length 12). Success follows the epoch rules
  above and records `password_changed`.
- Reset request ALWAYS returns 204 (unknown/inactive/anonymised and
  email-disabled are identical). When email is configured, a new token
  supersedes prior unused tokens and dispatch goes through the `send_email`
  Celery task. The task takes the token id plus the plain token (only the
  SHA-256 hash is stored, so the plain value must travel with the id); it
  reloads the row, rechecks expiry/used state and the hash, and is safe to
  run twice. SMTP failures are logged redacted; the HTTP response is
  unchanged. When email is NOT configured, no token is created and no mail
  is sent — the operator `set_password` command is the fallback.
- Email wiring in base settings from `.env.example`: SMTP when `EMAIL_HOST`
  is set, console backend in development, locmem in test, disabled no-op
  (locmem backend, `EMAIL_CONFIGURED=False`) otherwise.
- Reset confirm: password validators run before consumption (a weak password
  does not burn the token); consumption is an atomic conditional update on
  `used_at`; success increments the epoch, invalidates other tokens, and
  records `password_reset` (confirm only).
- Log redaction (Phase 1 verification D4, amended): S21 coverage now extends
  to MFA verify and password-reset paths (submitted codes, passwords, and
  the plain reset token must never appear in logs or error bodies). This
  uncovered a real leak fixed in `apps.core.logging`: Celery task-trace
  records carry the raw task call as string extras (`args`/`kwargs`), which
  interpolated the plain reset token into the log `message`. The redaction
  filter/formatter now neutralise string `args` extras and scrub
  task-call extras wholesale.

### Security events, me payload, commands, checks, URLs
- Event mapping: `login_success` (including MFA completion),
  `login_failure` (including MFA verify failure; unknown emails record a
  null user + HMAC hash), `logout`, `mfa_enabled` (confirm),
  `mfa_disabled`, `password_changed`, `password_reset` (confirm only),
  `sessions_revoked` (revoke-all endpoint and command). `request_id` comes
  from `RequestIdMiddleware`. Purge task deletes events older than retention
  and reset tokens expired/used more than 7 days ago; beat runs it daily.
- Me payload is EXACTLY `id,email,display_name,can_create_projects,
  mfa_enabled,features{}` (empty in Phase 1). Epoch, superuser flag, and
  `anonymised_at` are never exposed.
- Commands: `create_user` (email + display_name args, no-echo prompt,
  `--password-env` option for CI/e2e only), `set_password` (validators,
  epoch++), `revoke_sessions` (epoch++). `set_password` records
  `password_changed` and `revoke_sessions` records `sessions_revoked` for
  the target user.
- Production checks APPEND `core.E007` (HTTPS CSRF trusted origins),
  `core.E008` (secure session cookie), `core.E009` (secure CSRF cookie);
  E001–E006 are unchanged. Media-marker/scanner checks remain Phase 4.
- URLs under `api/v1`: `auth/csrf/`, `auth/login/`, `auth/mfa/verify/`,
  `auth/mfa/totp/setup|confirm|disable/`,
  `auth/mfa/totp/recovery-codes/regenerate/`, `auth/logout/`, `auth/me/`,
  `auth/password/change/`, `auth/password/reset/request|confirm/`,
  `auth/sessions/revoke-all/`.

### Dependencies
- Backend: `django-otp` (with `otp_totp`/`otp_static` apps+migrations).
  Frontend: `openapi-fetch`, `@tanstack/react-query`, `react-hook-form`,
  `zod`, `@hookform/resolvers`, `qrcode.react`; dev: `@axe-core/playwright`.
- Phase 0 settings are reused unchanged where possible (Argon2-first
  hashers, validators, cookie flags). Test settings override hashers with
  PBKDF2 for speed, so the Argon2-ordering test asserts the BASE settings
  module explicitly.

### Frontend
- Typed client (`openapi-fetch`, same-origin, credentials included): CSRF
  cookie → `X-CSRFToken` on non-GET, typed envelope errors
  (code/message/details/request_id), and a 401 on any non-public endpoint
  clears the query cache and redirects to login with a validated return
  URL. No tokens in web storage.
- Routes: `/login`, `/mfa`, `/account`, `/reset-password`,
  `/reset-password/confirm` (token read from the query string, then removed
  from the URL). The account page is behind a client-side guard driven by
  the me query; the return URL is validated as same-origin relative with
  fallback to `/account`, which is also the post-login landing page.
- Forms use react-hook-form + zod (min 12 where a new password is chosen),
  generic login/MFA errors, and copy-once handling for the MFA secret and
  recovery codes (in-memory state only).
- CSP nonce: Next 16 proxy convention in NEW `frontend/src/proxy.ts`
  (distinct from the API helpers in `frontend/src/lib/proxy.ts`). The
  static CSP moved out of `next.config.ts` into the proxy, keeping
  `object-src 'none'`, `base-uri 'self'`, `frame-ancestors 'none'`, and
  `form-action 'self'`, with `script-src 'self' 'nonce-…' 'strict-dynamic'`.
  The root layout reads `headers()` so pages render dynamically and Next
  stamps the per-request nonce on its scripts (verified: HTML nonce ==
  CSP header nonce; static prerendering would bake nonce-less scripts that
  the CSP then blocks). No ADR 0008 fallback was needed.
- `trailingSlash: true` in `next.config.ts`: Next's default 308
  (strip-slash) on `/api/v1/.../` URLs looped with Django's APPEND_SLASH
  301 and broke every browser API call (found by Playwright e2e). With
  trailingSlash enabled the API keeps Django's slashed URLs with no
  redirect; page URLs gain a trailing slash.

### Deferred (explicitly NOT built in Phase 1)
Registration, Django admin, passkeys/OAuth/social, email verification,
remember-me, localStorage tokens, projects/memberships/invitations/audit
(Phase 2), `anonymise_user` command (field only), `seed_demo`,
media-marker/storage checks and readiness changes (Phase 4), require-MFA
flags, lockout fields, session-list UI, trusted devices, HSTS-by-default.

### E2E
`make e2e` runs the real stack (`compose.yaml` + `compose.test.yaml` +
`compose.e2e.yaml`: production standalone frontend on localhost:3000,
test-settings backend), migrates, seeds the operator user via
`create_user --password-env` (falling back to `set_password`), clears any
stale MFA devices for reruns, and runs Playwright: sign in → enable MFA →
sign out → sign in with MFA → sign out everywhere, axe on login and
account, and a second-context denial check. This supersedes the Phase 0
scoped-gate note in ADR 0004 for the e2e target. Teardown failure is now
surfaced, not masked (Phase 1 verification D1): `scripts/e2e.sh` always
attempts `docker compose down` on exit (no output suppression; compose paths are absolute,
so teardown works even though the script ends in `frontend/` where the
relative paths previously made `down` always fail and get masked), prints a
loud error and exits non-zero if teardown fails, and preserves the test
run's exit status otherwise.
