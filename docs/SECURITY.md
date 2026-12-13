# Security

> Phase 0 skeleton: plan section 11 verbatim. Phase 0 implements S20 (proxy), S21 basic (log redaction), S22 (compose render). Phase 1 (ADR 0007) implements S01 (adjusted public set), S06 (login/MFA/reset parts), S07, S08 (login/MFA/reset parts), S21 (login paths), S23 (settings portion: E007-E009).

## 11.1 Threats and controls (starting threat table)

| Threat | Control |
|---|---|
| Account takeover | Argon2id, throttling and lockout, generic errors, optional TOTP, session epoch revocation |
| Horizontal privilege escalation (user A reads project B) | Project-scoped URLs, `visible_to`, 404 policy, permission-matrix test |
| Cross-project reference via tampered UUID | `ProjectScopedPrimaryKeyRelatedField`, service-level project equality checks |
| External member sees internal data | Redaction sets, guard test, `visible_to`, per-member flags |
| CSRF | Django CSRF, explicit enforcement on unauthenticated POSTs, `SameSite=Lax` |
| XSS | React escaping, no raw HTML, CSP, safe link handling |
| Malicious upload | Signature check, size and pixel limits, re-encode, scan, quarantine, random keys, `nosniff`, sandbox CSP |
| Path traversal and file guessing | Random server-side keys, authorisation on every download |
| SSRF (Phase 14) | Public-IP-only, connect-time validation, redirect revalidation, size and time caps, feature off by default |
| Spreadsheet formula injection | `csv_safe` |
| Lost or duplicated critical actions | Transactions, row locks, partial unique indexes, idempotency keys |
| Tampering with history | Append-only audit trigger, immutable revision trigger, append-only price and status events |
| Secret leakage | Env-only secrets, startup validation, log redaction filter, gitleaks |
| Data loss | Backup and restore scripts, verified restore, media manifest and `verify_media` |
| Container breakout or exposure | Non-root, read-only filesystems, dropped capabilities, no published ports, no Docker socket |

## 11.2 Security test register

Tests live in `backend/tests/security/` (backend), `backend/tests/infra/` (Compose and container checks) or `frontend/tests/e2e/`. Name test functions with the register id (for example `test_s03_cross_project_reference_rejected`).

| Id | Requirement | Phase |
|---|---|---|
| S01 | Every non-public endpoint returns 401 to anonymous callers; the public endpoint set equals the list in 5.3 | 1 |
| S02 | User A cannot read, change, archive or export User B's project data (all resources, all verbs) | 2+ |
| S03 | Foreign keys cannot reference objects of another project (every writable relation) | 2+ |
| S04 | Permission matrix: every route × every role, non-member, revoked and expired member | 2+ |
| S05 | External members never receive `internal_notes`, hidden objects, or price fields they lack rights to (guard test and response tests) | 3+ |
| S06 | CSRF blocks forged state-changing requests, including login, MFA verify, password reset and invitation accept | 1 |
| S07 | Session expiry, logout, epoch revocation and password change invalidate old sessions | 1 |
| S08 | Login, MFA, reset and invitation endpoints are throttled; unknown and known emails behave identically | 1 |
| S09 | Invitation tokens are single-use, expire, are hashed at rest, and fail after revoke | 2 |
| S10 | Membership revoke or expiry denies the very next request | 2, 12 |
| S11 | Oversized, malformed, wrongly typed (including SVG, HEIC) and extension-spoofed uploads are rejected | 4 |
| S12 | The EICAR test file is rejected and its bytes removed; scanner outage fails closed | 4 |
| S13 | Uploaded images lose EXIF and GPS; decompression-bomb images are rejected | 4 |
| S14 | Guessing asset ids, paths or traversal strings never returns file bytes without authorisation | 4 |
| S15 | Injection and XSS payloads in every text field are stored and returned inert (JSON-escaped; rendered as text) | 3+ |
| S16 | Two concurrent approvals leave exactly one approved decision per exclusive requirement | 8 |
| S17 | Duplicate `Idempotency-Key` requests do not create duplicate orders or revisions; changed bodies conflict | 9, 11 |
| S18 | Audit rows cannot be updated or deleted; issued revision snapshots cannot be changed | 2, 11 |
| S19 | CSV exports neutralise formulas in string cells and keep numeric cells numeric | 11 |
| S20 | Frontend proxy forwards only `/api/v1/…`, strips disallowed headers, rejects traversal and oversize bodies | 1 |
| S21 | Logs and error responses contain no passwords, tokens, cookies, `Authorization` values or secrets (log-capture test) | 1 |
| S22 | `compose.yaml` renders with no published ports, no `privileged`, no `network_mode: host`, no Docker socket, application services run as non-root with `cap_drop: [ALL]`, `no-new-privileges` and read-only root filesystems | 0, 15 |
| S23 | Backend and worker refuse to start in production without the media marker file, with the stub scanner, with debug on, with a weak or missing secret key, or with `*` in allowed hosts | 1, 4 |
| S24 | Restoring a backup into an empty database passes `verify_restore` (row counts, media checksums) | 15 |
| S25 | (Phase 14) URL import blocks loopback, private, link-local, multicast, reserved and metadata addresses (IPv4 and IPv6, including IPv4-mapped IPv6 and decimal, octal and hex IP forms), non-http(s) schemes and unusual ports; revalidates every redirect; resists DNS rebinding | 14 |
| S26 | Imported data is only a suggestion and never overwrites saved fields without an explicit user action | 14 |

---


## Phase 1 implementation notes (ADR 0007)

- Public endpoint set is exactly: `GET auth/csrf/`, `POST auth/login/`,
  `POST auth/mfa/verify/`, `POST auth/password/reset/request/`,
  `POST auth/password/reset/confirm/`, `GET health/live`, `GET health/ready`
  (invitation endpoints join in Phase 2). A registry test asserts this set.
- Public POSTs enforce Django CSRF explicitly and return the 403
  `permission_denied` envelope on failure. Session idle/absolute timeouts and
  the session-epoch revocation are enforced by accounts middleware.
- Throttling is cache-backed with HMAC-hashed keys (never raw emails);
  limits and `Retry-After` behaviour are in ADR 0007. Unknown and known
  emails behave identically on login and reset-request paths.
- Frontend CSP is nonce-based via the Next 16 proxy (`src/proxy.ts`);
  `object-src 'none'`, `base-uri 'self'`, `frame-ancestors 'none'`, and
  `form-action 'self'` are retained.
