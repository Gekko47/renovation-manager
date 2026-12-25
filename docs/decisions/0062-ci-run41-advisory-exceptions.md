# ADR 0062 — CI run #41: temporary exceptions for five unfixed advisories

Status: Accepted for implementation (2026-12-25). Owner sign-off pending.

## Context
CI run #41 (`66a8c54`) failed only in `security`. A local `make security`
reported five high findings missing from the allowlist: pip-audit
`CVE-2026-137940` (Pillow 13.0.0) and Trivy `CVE-2026-144713`,
`CVE-2026-144715` (krb5), `CVE-2026-154739`, `CVE-2026-154740` (SQLite).
No fixed Pillow release or Debian 13 package existed.

## Decision
One narrow row each in `docs/security-allowlist.md`, expiring 2027-01-15.
The application does not use `ImageMath`, configures no Kerberos realm and
runs no SQLite SQL in production. No gate, scanner or image change.

## Consequences
The rows need owner sign-off before `v1.0.0-rc2` is tagged. Review by
2027-01-15, when the gate starts failing again; delete each row once a fix
is available and the image is rebuilt.
