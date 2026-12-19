# ADR 0059 — Auth policy (C1/C2/C4) and offline-only breach check for workstream W1

Status: Accepted (2026-12-19).

## Context

Decision-log C1/C2/C4 cover MFA requirements, failed-login lockout and password
policy. The current code has optional TOTP with no per-user requirement,
fixed-window login throttles (10/15 min email and 30/15 min IP), MFA/reset
scopes, min 12 password length with `CommonPasswordValidator`, and no max-30
length or breach check. Breach detection via a third-party service would
violate the repository rule against third-party runtime calls/telemetry.

The owner answered on 2026-12-19 (owner decision 8): C1/C2/C4 policy and an
offline-only breach-check approach are approved. The implementation plan keeps
current auth behavior/copy in the UX phases and records the approved policy in
pre-launch security workstream **W1** so UX work does not silently change auth.

## Decision

Approve the following policy for implementation in W1 (its own phase plan/ADR/
tests before launch; not in UX phase code):

- **C1 — MFA:** optional by default. Provide a setup/admin option to require MFA
  for admin-capable accounts, and an invite/member-creation option to require
  MFA enrollment for the invited person; viewers remain optional. Preserve the
  existing TOTP/recovery-code/one-time-code flow, show clear enrollment/enforcement
  copy, and record security events/audit as appropriate without leaking secrets.
- **C2 — Failed logins:** progressive throttle to severe with a short lockout
  after repeated failures. Pin the exact thresholds, lockout duration/expiry,
  recovery/unlock path and whether an email notice is sent when email is
  configured in the W1 implementation ADR. Keep separate account/IP buckets
  with atomic counters on PostgreSQL/cache, preserve `429`/`Retry-After`, avoid
  account enumeration in responses/copy, and cover trusted client IP behavior.
- **C4 — Passwords:** minimum 12 and maximum 30 characters; retain the existing
  common-password/numeric/similarity checks (`CommonPasswordValidator`);
  enforce the max length/copy consistently on backend and forms.
- **Offline-only breach check:** validate against a vetted local/bundled
  compromised-password dataset with **no network/third-party/API call** and no
  plaintext password transmitted or persisted. Pin the list source/version/
  SHA-256, use a bounded in-memory lookup with acceptable performance, load it
  locally at build/runtime, and fail closed in production when required list
  configuration/data is missing. Update the list via a pinned release/dependency
  process, not runtime fetch. Include tests for positive/negative/boundary/
  unicode/huge-password/performance/list-missing cases and static assertions
  proving no outbound call or telemetry.
- **Adjacent pre-launch items:** C3 external 14-day session cap, C12 threat
  model/scanner/pen test, C13/C14 logging/retention/lost-MFA operator command,
  C11 weekly dependency-update automation and C5 external pen test remain in W1
  where still applicable; they do not block the UX phases.
- **W1 scope/acceptance criteria:** additive settings/checks/models/migrations
  only as needed; serializers/forms/UI for C1/C4; PostgreSQL/real-cache atomic
  throttle/concurrency tests; no-enumeration/trusted-IP tests; offline breach
  dataset tests proving no outbound calls and fail-closed missing-data behavior;
  update existing S01/S06/S07/S08/S32/S04/S05 tests (allocate/register a new S-id
  only in lockstep with both register tables, `scripts/check_register.py` and
  `test_check_register.py` if a new control requires one); schema/migrations/
  layers/security/docs/PROGRESS/CHANGELOG; full PostgreSQL `make ci`/`make e2e`
  evidence. UX phases keep current auth UI/error copy and make no claim that W1
  is implemented.

## Consequences

- UX phase U3 keeps its current MFA/password UI and copy; W1 later adds the
  approved C1/C2/C4 behavior and offline breach list without an external
  service.
- No external/third-party breach lookup is approved or added. The implementation
  plan records W1 as a concrete follow-up workstream with acceptance criteria.
- No application code, tests, configuration or register rows were changed by
  this ADR; thresholds and exact implementation remain for W1's own ADR/tests.
