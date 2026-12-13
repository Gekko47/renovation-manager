# Security test register (§11.2) — id, requirement, phase

Tests named `test_sNN_…` in `backend/tests/security/`, `backend/tests/infra/`, or
`frontend/tests/e2e/`. Phase 15 adds `scripts/check_register.py` to `make ci` so a missing
S-id fails the build (S25/S26 exempt only if Phase 14 was skipped under its rule).

| Id | Requirement | Phase |
|---|---|---|
| S01 | Non-public endpoints 401 to anonymous; public set == §5.3 exactly | 1 ✓ |
| S02 | User A cannot read/change/archive/export User B's project data (all verbs) | 2+ |
| S03 | FKs cannot reference another project's objects (every writable relation) | 2+ |
| S04 | Permission matrix: every route × role/non-member/revoked/expired | 2+ (100% in 12) |
| S05 | External members never receive `internal_notes`, hidden objects, unentitled prices | 3+ (full sweep 12) |
| S06 | CSRF blocks forged state changes incl. login/MFA/reset/invite-accept | 1 ✓ (accept in 2) |
| S07 | Session expiry/logout/epoch revocation/password change invalidate sessions | 1 ✓ |
| S08 | Login/MFA/reset/invite throttled; unknown ≡ known email behaviour | 1 ✓ (invite in 2) |
| S09 | Invitation tokens single-use, expiring, hashed at rest, dead after revoke | 2 |
| S10 | Membership revoke/expiry denies the very next request | 2, 12 |
| S11 | Oversized/malformed/wrong-type (SVG, HEIC)/spoofed uploads rejected | 4 |
| S12 | EICAR rejected + bytes removed; scanner outage fails closed | 4 |
| S13 | Images lose EXIF/GPS; decompression bombs rejected | 4 |
| S14 | Guessed ids/paths/traversal never return bytes unauthorised | 4 |
| S15 | Injection/XSS payloads stored+returned inert in every text field | 3+ |
| S16 | Two concurrent approvals ⇒ exactly one approved per exclusive requirement | 8 |
| S17 | Duplicate `Idempotency-Key` ⇒ no duplicate orders/revisions; changed body conflicts | 9, 11 |
| S18 | Audit rows immutable; issued revision snapshots immutable | 2, 11 |
| S19 | CSV formula neutralisation; numeric cells stay numeric | 11 |
| S20 | Proxy forwards only `/api/v1/…`, strips headers, rejects traversal/oversize | 1 ✓ |
| S21 | No passwords/tokens/cookies/secrets in logs or error responses | 1 ✓ (extend per phase) |
| S22 | `compose.yaml` hardened render (no ports/privileged/host-net/socket; non-root etc.) | 0 ✓, 15 |
| S23 | Prod refuses start: no media marker, stub scanner, DEBUG, weak secret, `*` hosts | 1 ✓, 4 |
| S24 | Backup restore into empty DB passes `verify_restore` | 15 |
| S25 | URL import blocks private/loopback/metadata/rebinding/redirect tricks | 14 |
| S26 | Imported data is suggestion-only; never overwrites without user action | 14 |
