# 0014 — CI run #5 failure: recovery-code attempts consumed django-otp TOTP throttle; shape-guard TOTP input

Context: GitHub MCP `actions_list` for `Gekko47/renovation-manager` returned
`total_count: 5`; run #5 id `49142133841`, `run_number: 5`, `event: push`,
`status: completed`, `conclusion: failure`, head
`d1002de6acc8b8aaa5213558f06de844361ac5beeb2aa6a907b56d1dee76a959` (matches
local `d1002de`, tag `phase-1`), created `2026-12-13T17:42:31Z`, updated
`2026-12-13T17:43:43Z`. The ADR 0013 checkout fix worked: every job's
`Run actions/checkout@v6` step succeeded (`Detected SHA-256 repository object
format`, fetch `+d1002de6...:refs/remotes/origin/main` succeeded). Seven of
eight jobs succeeded (`lint-typecheck-layers`, `compose-check`,
`test-frontend`, `schema-check`, `integration`, `e2e`, `security`); only
`test-backend` (job `151169277742`) failed, at step 7 `Run make test-backend`.
Verbatim job log:

    ......................F...............................................   [100%]
    ____________ test_mfa_disable_and_regenerate_reject_recovery_codes _____________
    >       assert dis.status_code == 204, dis.content
    E       AssertionError: b'{"error":{"code":"validation_error","message":"Validation failed.","details":{"code":["Invalid code."]},"request_id":"76fdbcc5-cf3d-43c9-8bc0-cf48c9a11aa5"}}'
    E       assert 400 == 204
    apps/accounts/tests/test_mfa.py:188: AssertionError
    FAILED apps/accounts/tests/test_mfa.py::test_mfa_disable_and_regenerate_reject_recovery_codes - AssertionError: ...
    1 failed, 69 passed in 21.43s
    make: *** [Makefile:54: test-backend] Error 1
    ##[error]Process completed with exit code 2.

Root cause (proven locally with a temporary reproduction test, since
removed): `_verify_password_and_totp` passed any submitted code — including
the 8-char base32 recovery codes the D5 test intentionally submits to the
disable/regenerate endpoints — straight to django-otp
`TOTPDevice.verify_token`. A non-TOTP code fails verification and calls
`throttle_increment`, setting `throttling_failure_count=1`. django-otp then
enforces an exponential backoff (`OTP_TOTP_THROTTLE_FACTOR` default 1:
1s, 2s, 4s, ...): a subsequent `verify_token` inside the window returns
False without even checking the token. Locally the intervening
logout/login/recovery-verify steps take >1s (local suite ~45s), so the
control TOTP succeeded; on the faster runner (suite 21.43s) the control
step at `test_mfa.py:188` landed inside the window and got a spurious
400 `Invalid code.`. Reproduction before the fix showed
`throttle_count=1` after the recovery-code attempts; after the fix it
stays `0` and the control returns 204 immediately.

Decision: shape-guard TOTP input in `apps/accounts/services.py` before
calling `verify_token` — in `_verify_password_and_totp`, `verify_mfa`, and
`confirm_totp`, only a code that is exactly `device.digits` numeric
characters reaches `verify_token`; anything else (recovery codes are
8-char base32, never a 6-digit TOTP) is rejected as `Invalid code.` without
consuming the device throttle. Genuine 6-digit guesses still go through
`verify_token` and remain throttled, so brute-force resistance is
unchanged; no test was weakened and no assertion changed. Bare `make ci`
PASS after the fix (backend 70, frontend 14, infra 2).

Consequence: GitHub-green is NOT claimed by this ADR. It requires the
pushed fix to be observed in a new run (#6) via the GitHub MCP Actions
tools. Phase 2 remains blocked until then.
