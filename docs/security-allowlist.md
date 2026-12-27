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
| trivy | CVE-2025-69720 | high | Debian 13 ncurses/libtinfo6 6.5+20250216-2 in python:3.13.18-slim-trixie and node:24.24.0-trixie-slim runtime images; Trivy lists no fixed Debian 13 package. Headless containers do not parse untrusted terminal input; rebuild when Debian publishes the fix. | 2026-12-18 | 2027-01-15 |
| trivy | CVE-2026-119373 | high | Debian 13 libsqlite3-0 3.46.1-7+deb13u2 in the runtime images; Trivy lists no fixed Debian 13 package. Production uses PostgreSQL; SQLite is only Python stdlib linkage and does not parse untrusted SQLite files. | 2026-12-18 | 2027-01-15 |
| trivy | CVE-2026-119374 | high | Debian 13 libsqlite3-0 3.46.1-7+deb13u2 in the runtime images; Trivy lists no fixed Debian 13 package. Production uses PostgreSQL; SQLite is only Python stdlib linkage and does not parse untrusted SQLite files. | 2026-12-18 | 2027-01-15 |
| trivy | CVE-2026-119379 | high | Debian 13 libsqlite3-0 3.46.1-7+deb13u2 in the runtime images; Trivy lists no fixed Debian 13 package. Production uses PostgreSQL; SQLite is only Python stdlib linkage and does not parse untrusted SQLite files. | 2026-12-18 | 2027-01-15 |
| trivy | CVE-2026-119586 | high | Debian 13 libsqlite3-0 3.46.1-7+deb13u2 in the runtime images; Trivy lists no fixed Debian 13 package. Production uses PostgreSQL; SQLite is only Python stdlib linkage and does not parse untrusted SQLite files. | 2026-12-18 | 2027-01-15 |
| trivy | CVE-2026-137717 | high | Debian 13 krb5 packages (libgssapi-krb5-2/libk5crypto3/libkrb5-3/libkrb5support0 1.21.3-5+deb13u2, pulled in by postgresql-client-17) in the runtime image; Trivy lists no fixed Debian 13 package. No Kerberos/GSSAPI is configured or exposed and the app does not process untrusted Kerberos/GSSAPI credentials; runtime is non-root on a read-only rootfs with cap_drop ALL and no-new-privileges; rebuild once Debian publishes the fix. | 2026-12-18 | 2027-01-15 |
| trivy | CVE-2026-146838 | high | Debian 13 glibc packages (libc6/libc-bin 2.41-12+deb13u6) in the runtime images; Trivy lists no fixed Debian 13 package. Runtime is non-root on a read-only rootfs with cap_drop ALL and no-new-privileges; rebuild once Debian publishes the fix. Retained alongside CVE-2026-137717 because Trivy reclassified the two advisories between database updates (unused allowlist rows are warnings, not gate failures). | 2026-12-18 | 2027-01-15 |
| trivy | CVE-2026-16742 | high | Debian 13 libsystemd0/libudev1 257.13-1~deb13u1 in the runtime images; Trivy lists no fixed Debian 13 package. Containers do not run systemd/udev; libraries are base OS dependencies only. | 2026-12-18 | 2027-01-15 |
| trivy | CVE-2026-54369 | high | Debian 13 libacl1 2.3.2-2+b1 in the runtime images; Trivy lists no fixed Debian 13 package. ACLs are a base OS library dependency only and no untrusted filesystem input is processed; rebuild when fixed. | 2026-12-18 | 2027-01-15 |
| trivy | CVE-2026-76642 | high | Debian 13 util-linux packages (bsdutils/libblkid1/liblastlog2-2 and related) 1:2.41.5-0+deb13u1 in the runtime images; Trivy lists no fixed Debian 13 package. Runtime does not invoke these utilities on untrusted input; non-root read-only containers; rebuild when fixed. | 2026-12-18 | 2027-01-15 |
| trivy | CVE-2026-78408 | high | Debian 13 util-linux packages (bsdutils/libblkid1/liblastlog2-2 and related) 1:2.41.5-0+deb13u1 in the runtime images; Trivy lists no fixed Debian 13 package. Runtime does not invoke these utilities on untrusted input; non-root read-only containers; rebuild when fixed. | 2026-12-18 | 2027-01-15 |
| trivy | CVE-2026-78409 | high | Debian 13 util-linux packages (bsdutils/libblkid1/liblastlog2-2 and related) 1:2.41.5-0+deb13u1 in the runtime images; Trivy lists no fixed Debian 13 package. Runtime does not invoke these utilities on untrusted input; non-root read-only containers; rebuild when fixed. | 2026-12-18 | 2027-01-15 |
| trivy | CVE-2026-78410 | high | Debian 13 util-linux packages (bsdutils/libblkid1/liblastlog2-2 and related) 1:2.41.5-0+deb13u1 in the runtime images; Trivy lists no fixed Debian 13 package. Runtime does not invoke these utilities on untrusted input; non-root read-only containers; rebuild when fixed. | 2026-12-18 | 2027-01-15 |
| trivy | CVE-2026-91094 | high | Debian 13 dpkg 1.22.22 in the runtime images; Trivy lists no fixed Debian 13 package. Package management is not run at runtime, apt lists are removed, and containers run non-root on a read-only rootfs. | 2026-12-18 | 2027-01-15 |
| trivy | CVE-2026-9538 | high | Debian 13 perl-base 5.40.1-6+deb13u1 in the runtime images; Trivy lists no fixed Debian 13 package. Perl is not invoked by the application, entrypoint, or healthchecks; it is only a base OS/dpkg dependency. | 2026-12-18 | 2027-01-15 |
| pip-audit | CVE-2026-137940 | high | Pillow 13.0.0 (latest release, no fixed version): ImageMath integer divide/modulo can crash the process. The app does not use ImageMath; upgrade when a fixed release ships (ADR 0062). | 2026-12-25 | 2027-01-15 |
| trivy | CVE-2026-144713 | high | Debian 13 krb5 1.21.3-5+deb13u2 (pulled in by postgresql-client-17); no fixed Debian 13 package. No Kerberos realm or auth_to_local rules are configured; rebuild when fixed (ADR 0062). | 2026-12-25 | 2027-01-15 |
| trivy | CVE-2026-144715 | high | Debian 13 krb5 1.21.3-5+deb13u2 (pulled in by postgresql-client-17); no fixed Debian 13 package. No Kerberos realm or auth_to_local rules are configured; rebuild when fixed (ADR 0062). | 2026-12-25 | 2027-01-15 |
| trivy | CVE-2026-154739 | high | Debian 13 libsqlite3-0 3.46.1-7+deb13u2; no fixed Debian 13 package (FTS5 overflow). Production uses PostgreSQL and the app runs no SQLite SQL and opens no SQLite files; rebuild when fixed (ADR 0062). | 2026-12-25 | 2027-01-15 |
| trivy | CVE-2026-154740 | high | Debian 13 libsqlite3-0 3.46.1-7+deb13u2; no fixed Debian 13 package (FTS5 overflow). Production uses PostgreSQL and the app runs no SQLite SQL and opens no SQLite files; rebuild when fixed (ADR 0062). | 2026-12-25 | 2027-01-15 |
| trivy | CVE-2026-113351 | high | Debian 13 libexpat1 2.9.0-1~deb13u1, comes with tesseract-ocr; no fixed Debian 13 package. Large XML documents exhaust a reused parser (DoS). Tesseract gets only a JPEG the app re-encoded, and the app parses no XML with this library; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-115506 | high | Debian 13 libexpat1 2.9.0-1~deb13u1, comes with tesseract-ocr; no fixed Debian 13 package. Nested XML entities use excessive CPU (DoS). Tesseract gets only a JPEG the app re-encoded, and the app parses no XML with this library; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-117610 | high | Debian 13 libexpat1 2.9.0-1~deb13u1, comes with tesseract-ocr; no fixed Debian 13 package. Crash on an empty XML external entity (DoS). Tesseract gets only a JPEG the app re-encoded, and the app parses no XML with this library; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-118370 | high | Debian 13 libexpat1 2.9.0-1~deb13u1, comes with tesseract-ocr; no fixed Debian 13 package. Out-of-bounds write on a multi-gigabyte XML document. Tesseract gets only a JPEG the app re-encoded, and the app parses no XML with this library; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-12064 | high | Debian 13 libcurl4t64 8.14.1-2+deb13u7, comes with tesseract-ocr; no fixed Debian 13 package. Concerns the curl command with schemeless SFTP/SCP addresses. The app does not run curl, and Tesseract gets only a fixed local file name; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-137992 | high | Debian 13 libexpat1 2.9.0-1~deb13u1, comes with tesseract-ocr; no fixed Debian 13 package. Repeated XML attribute declarations use excessive CPU (DoS). Tesseract gets only a JPEG the app re-encoded, and the app parses no XML with this library; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-52490 | high | Debian 13 libtiff6 4.7.0-3+deb13u3, comes with tesseract-ocr; no fixed Debian 13 package. Concerns the tiffcrop command, which the app does not run. Tesseract gets only a JPEG the app re-encoded; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-6653 | critical | Debian 13 libxml2 2.12.7+dfsg+really2.9.14-2.1+deb13u3, comes with tesseract-ocr; no fixed Debian 13 package. Use-after-free on crafted XML. Tesseract gets only a JPEG the app re-encoded, and the app parses no XML with this library; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-73066 | high | Debian 13 tesseract-ocr/libtesseract5 5.5.0-1+b1; no fixed Debian 13 package. Needs a crafted .traineddata file; the app uses only the packaged English data and nobody can supply a model or language; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-74860 | high | Debian 13 libxml2 2.12.7+dfsg+really2.9.14-2.1+deb13u3, comes with tesseract-ocr; no fixed Debian 13 package. Double free in the libxml2 Python bindings, which are not installed. Tesseract gets only a JPEG the app re-encoded, and the app parses no XML with this library; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-8458 | high | Debian 13 libcurl4t64 8.14.1-2+deb13u7, comes with tesseract-ocr; no fixed Debian 13 package. Wrong connection reused with Negotiate authentication. Nothing in the app makes requests with libcurl, and Tesseract gets only a fixed local file name; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-86138 | high | Debian 13 libxml2 2.12.7+dfsg+really2.9.14-2.1+deb13u3, comes with tesseract-ocr; no fixed Debian 13 package. Heap overflow in the XML name dictionary. Tesseract gets only a JPEG the app re-encoded, and the app parses no XML with this library; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-86140 | high | Debian 13 libxml2 2.12.7+dfsg+really2.9.14-2.1+deb13u3, comes with tesseract-ocr; no fixed Debian 13 package. Stack overflow when validating XML against a DTD. Tesseract gets only a JPEG the app re-encoded, and the app parses no XML with this library; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-86142 | high | Debian 13 libxml2 2.12.7+dfsg+really2.9.14-2.1+deb13u3, comes with tesseract-ocr; no fixed Debian 13 package. Heap overflow in XPointer evaluation. Tesseract gets only a JPEG the app re-encoded, and the app parses no XML with this library; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-86143 | high | Debian 13 libxml2 2.12.7+dfsg+really2.9.14-2.1+deb13u3, comes with tesseract-ocr; no fixed Debian 13 package. Negative length passed to XML output callbacks. Tesseract gets only a JPEG the app re-encoded, and the app parses no XML with this library; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-86144 | high | Debian 13 libxml2 2.12.7+dfsg+really2.9.14-2.1+deb13u3, comes with tesseract-ocr; no fixed Debian 13 package. XInclude ignores the no-network flag. Tesseract gets only a JPEG the app re-encoded, and the app parses no XML with this library; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-88047 | high | Debian 13 tesseract-ocr/libtesseract5 5.5.0-1+b1; no fixed Debian 13 package. Needs a crafted .traineddata file; the app uses only the packaged English data and nobody can supply a model or language; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-88048 | high | Debian 13 tesseract-ocr/libtesseract5 5.5.0-1+b1; no fixed Debian 13 package. Needs a crafted .traineddata file; the app uses only the packaged English data and nobody can supply a model or language; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-88051 | high | Debian 13 tesseract-ocr/libtesseract5 5.5.0-1+b1; no fixed Debian 13 package. Needs a crafted .traineddata file; the app uses only the packaged English data and nobody can supply a model or language; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-88052 | high | Debian 13 tesseract-ocr/libtesseract5 5.5.0-1+b1; no fixed Debian 13 package. Needs a crafted .traineddata file; the app uses only the packaged English data and nobody can supply a model or language; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-88053 | high | Debian 13 tesseract-ocr/libtesseract5 5.5.0-1+b1; no fixed Debian 13 package. Needs a crafted .traineddata file; the app uses only the packaged English data and nobody can supply a model or language; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-88806 | high | Debian 13 libx11-6/libx11-data, comes with tesseract-ocr; no fixed Debian 13 package. Needs a malicious X server. The container has no display and connects to none; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
| trivy | CVE-2026-88807 | high | Debian 13 libxrender1, comes with tesseract-ocr; no fixed Debian 13 package. Needs a malicious X server. The container has no display and connects to none; rebuild when fixed (ADR 0068). | 2026-12-27 | 2027-01-15 |
