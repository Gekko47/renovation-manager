# Security scan allowlist

This file is the single exception register for **high** and **critical**
findings reported by `make security` (ADR 0032, plan §12.4/§15). The gate in
[`scripts/security_report.py`](../scripts/security_report.py) fails when:

- a high/critical finding is not listed here, or
- a row here is malformed, missing a real reason, missing an `added` date, is
  duplicated, or has expired, or
- a row's `Severity` ranks lower than the finding it matches — **allowlist
  severity must rank greater than or equal to the finding severity**; a
  lower-severity row is a gate error, not a suppression (for example a `high`
  row cannot allow a `critical` finding), or
- a scanner is missing/errors/skips in CI (CI never skips).

Medium and low findings are reported in `security-reports/summary.md` and
`security-reports/summary.json` but do not need an entry. Allowlist entries are
temporary, auditable exceptions with a reason and review/expiry date; fix the
finding and delete the row as soon as possible. Never add wildcards, path
globs or blanket rules here, and never put secret values in this file.

## How to run

```bash
make security-tools   # one-time: install pinned gitleaks, trivy, semgrep
make security         # run all scanners, write reports + SBOMs, enforce gate
```

`make security-tools` downloads the pinned standalone binaries after SHA-256
verification and installs Semgrep in a pinned uv tool environment; it needs
network access. `make security` itself only runs installed tools and scanners
that need their vulnerability database (`pip-audit`, `npm audit --omit=dev`,
Trivy). Outside CI a genuinely missing tool is skipped with an explicit
`skipped: ...` message; installed scanner failures are always fatal. Inside CI
(`CI=true`) a missing tool, a skipped step, or a scanner error is a hard
failure. `make security` generates CycloneDX JSON SBOMs under
`security-reports/sbom/` and uploads the sanitized reports/SBOMs as CI
artifacts; raw scanner outputs are deleted after parsing and secret values are
never printed.

To refresh the pinned tools, update `scripts/security/semgrep-rules.yml` (local
SAST rules) or `scripts/security/gitleaks.toml` (path exclusions for generated
directories only) in the same change and record the new tool versions in
`docs/SECURITY.md`.

## Schema

Entries live in the single markdown table below, under the exact heading
`## Allowlist entries`. The header row must have these six columns in order:

| Column | Meaning |
|---|---|
| Tool | One of `gitleaks`, `semgrep`, `pip-audit`, `npm-audit`, `trivy`. |
| Finding ID | The stable id emitted by the scanner. Gitleaks uses `<RuleID>@<path>` (path-scoped, with forward slashes); Semgrep uses the rule id; pip-audit uses the advisories id (`PYSEC-…`/`CVE-…`); npm audit uses the package name; Trivy uses the vulnerability or misconfiguration id (`CVE-…`, `DS-…`, etc.). Trivy secret findings use `<RuleID>@<target>`. |
| Severity | `high` or `critical` (the scanner's finding severity; gitleaks findings and pip-audit findings without severity metadata are treated as `high` fail-closed). The row's severity must rank greater than or equal to the actual finding severity (`critical` > `high`); a lower-severity row cannot suppress a higher-severity finding and is reported as a gate error. |
| Reason | Real explanation (at least 10 characters) of why the finding is accepted, what mitigates it, and the follow-up/owner. No placeholders such as `TODO`/`TBD`. |
| Added | UTC date the entry was added, `YYYY-MM-DD`; must not be in the future. |
| Expires | Optional UTC review/expiry date, `YYYY-MM-DD` or `-` for none. The gate fails when the current UTC date is on or after this date, and when the date is before `Added`. |

Rows are `tool | finding id | severity | reason | added | expires`. Unused
entries (whose finding no longer appears) are reported as warnings in
`summary.json` and should normally be removed once the finding is fixed.

## Allowlist entries

| Tool | Finding ID | Severity | Reason | Added | Expires |
|---|---|---|---|---|---|
| gitleaks | generic-api-key@backend/tests/security/test_s23_production_startup.py | high | Synthetic test-only fixture strings in the S23 production startup checks (used to assert rejection); not real credentials and never used as secrets. | 2026-12-16 | 2027-06-16 |
| trivy | CVE-2023-45853 | critical | Debian 12 zlib1g 1:1.2.13.dfsg-1+deb12u1 in python:3.13.18-slim-bookworm and node:24.24.0-bookworm-slim runtime images; no fixed Debian bookworm package is listed by Trivy (miniZip issue disputed upstream). Containers are non-root/read-only and do not expose zip handling to untrusted input. | 2026-12-16 | 2027-01-15 |
| trivy | CVE-2025-69720 | high | Debian 12 ncurses/libtinfo6 packages (6.4-4) in python:3.13.18-slim-bookworm and node:24.24.0-bookworm-slim runtime images; Trivy lists no fixed bookworm package. Headless containers do not parse untrusted terminal input; rebuild images when Debian publishes the fix. | 2026-12-16 | 2027-01-15 |
| trivy | CVE-2025-7458 | critical | Debian 12 libsqlite3-0 3.40.1-2+deb12u2 in the python:3.13.18-slim-bookworm backend runtime image; Trivy lists no fixed bookworm package. Production uses PostgreSQL; SQLite is only Python stdlib linkage and does not parse untrusted SQLite files. | 2026-12-16 | 2027-01-15 |
| trivy | CVE-2026-11822 | high | Debian 12 libsqlite3-0 3.40.1-2+deb12u2 in the python:3.13.18-slim-bookworm backend runtime image; Trivy lists no fixed bookworm package. Production uses PostgreSQL; SQLite is only Python stdlib linkage and does not parse untrusted SQLite files. | 2026-12-16 | 2027-01-15 |
| trivy | CVE-2026-11824 | high | Debian 12 libsqlite3-0 3.40.1-2+deb12u2 in the python:3.13.18-slim-bookworm backend runtime image; Trivy lists no fixed bookworm package. Production uses PostgreSQL; SQLite is only Python stdlib linkage and does not parse untrusted SQLite files. | 2026-12-16 | 2027-01-15 |
| trivy | CVE-2026-119373 | high | Debian 12 libsqlite3-0 3.40.1-2+deb12u2 in the python:3.13.18-slim-bookworm backend runtime image; Trivy lists no fixed bookworm package. Production uses PostgreSQL; SQLite is only Python stdlib linkage and does not parse untrusted SQLite files. | 2026-12-16 | 2027-01-15 |
| trivy | CVE-2026-119379 | high | Debian 12 libsqlite3-0 3.40.1-2+deb12u2 in the python:3.13.18-slim-bookworm backend runtime image; Trivy lists no fixed bookworm package. Production uses PostgreSQL; SQLite is only Python stdlib linkage and does not parse untrusted SQLite files. | 2026-12-16 | 2027-01-15 |
| trivy | CVE-2026-119586 | high | Debian 12 libsqlite3-0 3.40.1-2+deb12u2 in the python:3.13.18-slim-bookworm backend runtime image; Trivy lists no fixed bookworm package. Production uses PostgreSQL; SQLite is only Python stdlib linkage and does not parse untrusted SQLite files. | 2026-12-16 | 2027-01-15 |
| trivy | CVE-2026-16742 | high | Debian 12 libsystemd0/libudev1 252.39-1~deb12u2 in python:3.13.18-slim-bookworm and node:24.24.0-bookworm-slim runtime images; Trivy lists no fixed bookworm package. Containers do not run systemd/udev; libraries are base OS dependencies only. | 2026-12-16 | 2027-01-15 |
| trivy | CVE-2026-41992 | high | Debian 12 gzip 1.12-1 in python:3.13.18-slim-bookworm and node:24.24.0-bookworm-slim runtime images; Trivy lists no fixed bookworm package. The gzip CLI is not invoked by the application, entrypoint, or healthchecks; rebuild images when Debian publishes a fix. | 2026-12-16 | 2027-01-15 |
| trivy | CVE-2026-54369 | high | Debian 12 libacl1 2.3.1-3 in python:3.13.18-slim-bookworm and node:24.24.0-bookworm-slim runtime images; Trivy lists no fixed bookworm package. ACLs are a base OS library dependency only and no untrusted filesystem input is processed; rebuild when fixed. | 2026-12-16 | 2027-01-15 |
| trivy | CVE-2026-91094 | high | Debian 12 dpkg 1.21.23 in python:3.13.18-slim-bookworm and node:24.24.0-bookworm-slim runtime images; Trivy lists no fixed bookworm package. Package management is not run at runtime, apt lists are removed, and containers run non-root on a read-only rootfs. | 2026-12-16 | 2027-01-15 |
| trivy | CVE-2026-9538 | high | Debian 12 perl-base 5.36.0-7+deb12u4 in python:3.13.18-slim-bookworm and node:24.24.0-bookworm-slim runtime images; Trivy lists no fixed bookworm package. Perl is not invoked by the application, entrypoint, or healthchecks; it is only a base OS/dpkg dependency. | 2026-12-16 | 2027-01-15 |
