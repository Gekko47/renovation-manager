# ADR 0054 — CI run #32 security failure: Trivy severity reclassification and allowlist reconciliation

Status: Accepted for implementation (2026-12-18).

Scope: GitHub Actions workflow run **#32** (`CI`) on branch `consolidation`,
head SHA `b7cfc1618f9c18ce313caed09a23803f11e96c2d9352b1c3769e72976bcbc0aa`
(`b7cfc16`), job `security` (step `Run make security`) and its exception
register [`docs/security-allowlist.md`](../security-allowlist.md). No scanner
rules, gate logic, image contents, workflow jobs or unrelated code changed.

## Observed run #32 evidence (real GitHub logs)

- Workflow run **#32** (ID `50408567043`), workflow `CI`, push to branch
  `consolidation`, head `b7cfc16`, conclusion **failure**.
- All jobs succeeded (`compose-check`, `schema-check`, `test-backend`,
  `test-frontend`, `lint-typecheck-layers`, `backup-restore`, `e2e`) **except**
  `security` (step `Run make security`).
- `security-verify` was **skipped** because it `needs: [security]`, so it
  remains unobserved green.
- Exact failure lines from the `security` job log:

```text
security: result FAIL
security: gitleaks: ran (8.30.1), 5 finding(s), 5 high/critical
security: semgrep: ran (1.189.0), 1 finding(s), 0 high/critical
security: pip-audit: ran (pip-audit 2.10.1), 0 finding(s), 0 high/critical
security: npm-audit: ran (11.21.3), 0 finding(s), 0 high/critical
security: trivy-fs: ran (Version: 0.77.0), 0 finding(s), 0 high/critical
security: sbom-backend: ran (Version: 0.77.0), 0 finding(s), 0 high/critical
security: sbom-frontend: ran (Version: 0.77.0), 0 finding(s), 0 high/critical
security: trivy-image-app: ran (Version: 0.77.0), 295 finding(s), 56 high/critical
security: sbom-image-app: ran (Version: 0.77.0), 0 finding(s), 0 high/critical
security: 1 unallowlisted high/critical finding(s):
  - trivy CVE-2026-137717 (high): image:app image:app: libgssapi-krb5-2 1.21.3-5+deb13u2 (fixed: no fix listed); image:app image:app: libk5crypto3 1.21.3-5+deb13u2 (fixed: no fix listed); image:app image:app: libkrb5-3 1.21.3-5+deb13u2 (fixed: no fix listed); image:app image:app: libkrb5support0 1.21.3-5+deb13u2 (fixed: no fix listed)
security: allowlist entries=15 matched=14 unused=1 errors=0
```

Prior run **#31** (`ebf0d54`, immediate parent of the dev fix commit) was
**green** with the same image package versions and Trivy 0.77.0, reporting 54
high/critical and `allowlist entries=15 matched=15 unused=0`; at that point
`CVE-2026-137717` was medium and `CVE-2026-146838` (Debian 13 glibc
`libc6`/`libc-bin 2.41-12+deb13u6`) was high. Run #32's fresh Trivy DB
reclassified `CVE-2026-137717` medium→high and `CVE-2026-146838` high→medium
(295 findings, 56 high/critical). This is **not** a regression from commits
`012f02e` or `b7cfc16`.

## Root cause

- `scripts/security_report.py` gates only high/critical findings, keyed by
  `(tool, finding id)`, and enforces `SEVERITY_RANK[row] >=
  SEVERITY_RANK[finding]`.
- Between run #31 and run #32 the upstream Trivy vulnerability DB changed the
  severity metadata for two Debian 13 base-image advisories. ADR 0052 had
  removed the `CVE-2026-137717` row (after run #30's DB classified it medium)
  and added a narrow `CVE-2026-146838` row. With run #32's DB,
  `CVE-2026-137717` became an unallowlisted high finding while the
  `CVE-2026-146838` row became unused.
- Verified in `scripts/security_report.py`: unused allowlist rows are reported
  as a warning in `summary.json`/`summary.md`/console (`unused=...`) and are
  **not** added to `errors` or `violations`; `result = "pass" if not errors and
  not violations else "fail"`. `scripts/security_verify.sh` likewise checks
  `summary["errors"]`, `summary["violations"]` and unallowlisted findings, not
  unused rows. The gate was therefore failing solely on the unallowlisted high
  `CVE-2026-137717`, not on the unused row.

## Decision / fix

- Add a narrow row in `docs/security-allowlist.md` for
  `trivy | CVE-2026-137717 | high`, scoped to Debian 13 krb5 packages
  `libgssapi-krb5-2`, `libk5crypto3`, `libkrb5-3`, `libkrb5support0`
  `1.21.3-5+deb13u2` (pulled in by `postgresql-client-17`) in the runtime
  image; Trivy lists no fixed Debian 13 package; Kerberos/GSSAPI is not
  configured or exposed and the app does not process untrusted Kerberos/GSSAPI
  credentials; runtime is non-root on a read-only rootfs with `cap_drop: ALL`
  and `no-new-privileges`; rebuild once Debian publishes the fix.
  `Added: 2026-12-18`, `Expires: 2027-01-15`.
- Retain the narrow `CVE-2026-146838` high row (Debian 13 glibc
  `libc6`/`libc-bin 2.41-12+deb13u6`, no fixed Debian 13 package) and note in
  its reason that the pair has been reclassified between Trivy DB updates;
  because unused rows are warnings, either DB classification can match its row
  while the other is reported unused, without weakening the gate.
- Result: **16 entries (15 trivy + 1 gitleaks)**. Under run #32's DB
  `CVE-2026-137717` matches and `CVE-2026-146838` is an unused warning; under
  run #31's DB the reverse happens. Any other unallowlisted high/critical
  finding, malformed/expired/duplicate row, scanner error or CI skip still
  fails the gate. No ignore rules, DB pinning/stale DB, wildcard/blanket
  allowlist or gate change were introduced.
- Added deterministic test
  `backend/tests/infra/test_security_report.py::test_security_report_unused_allowlist_entry_is_warning_not_failure`
  proving a matched high finding plus an unused allowlist row exits 0
  (`result=pass`, `errors=[]`, `violations=[]`, `matched` one, `unused` one).
  Existing S36 allowlist parser/format tests cover the table row format.

## Security exception sign-off required

Both `CVE-2026-137717` and `CVE-2026-146838` are temporary, expiring exceptions
to the fail-closed security gate. They **require security/owner sign-off**
before `v1.0.0-rc2` is tagged/published and **must be reviewed or removed by
2027-01-15** (or sooner if Debian publishes a fixed Debian 13 package; then
rebuild the runtime image and delete the row). Never widen or blanket-suppress
the allowlist.

## Local verification (observed 2026-12-18, UTC)

- Local default Trivy DB before refresh: `UpdatedAt 2026-12-18T13:11:18Z` (the
  old classification). Because Trivy reported the cached DB as latest until
  `NextUpdate`, a fresh download was forced by moving
  `$XDG_CACHE_HOME/trivy/db/metadata.json` aside and running
  `.tools/security/bin/trivy image --download-db-only`; refreshed metadata:
  `UpdatedAt 2026-12-18T19:11:35Z`, `NextUpdate 2026-12-19T19:11:35Z`,
  `DownloadedAt 2026-12-18T23:32:41Z`.
- Reproduced run #32 **before** the allowlist change: `CI=1 make security` →
  exit 2, `security: result FAIL`, `trivy-image-app ... 295 finding(s), 56
  high/critical`, `1 unallowlisted high/critical finding(s): trivy
  CVE-2026-137717 (high)` listing the four krb5 packages
  `1.21.3-5+deb13u2 (fixed: no fix listed)`, `allowlist entries=15 matched=14
  unused=1 errors=0` (local npm 11.6.1 vs CI 11.21.3; all other steps matched).
- Targeted tests: `cd backend && DATABASE_URL=postgres://postgres:postgres@127.0.0.1:55432/renovation_test ../.tools/bin/uv run pytest tests/infra/test_security_report.py tests/infra/test_s36_base_image_hygiene.py -q`
  → **8 passed** in 2.45s.
- After fix: `CI=1 make security` → exit 0, `security: result PASS`, `295
  finding(s), 56 high/critical`, `allowlist entries=16 matched=15 unused=1
  errors=0`; `security-reports/summary.json` shows
  `unused=["trivy:CVE-2026-146838"]`, findings `CVE-2026-137717 high count=4
  allowlisted=True` and `CVE-2026-146838 medium count=2 allowlisted=False`, no
  errors/violations.
- `make test-db-up` → ready (`renovation-test-db` already running). `make ci`
  → **exit 0**: ruff check/format clean, eslint 0 errors (1 pre-existing
  `SupplierBranch` unused warning), mypy 330 files no issues, tsc exit 0,
  layers `2 kept, 0 broken`, backend **2173 passed, 2 skipped** in 315.57s,
  coverage **90.78% overall** and **98% required paths**, frontend **25 files /
  185 passed** and **76.88% lines**, schema generation summary, compose-check
  `docker compose config OK`, check-register `OK - 45/45 ids mapped, 427 named
  test occurrence(s)`, check-production no issues, migrations-check `No
  changes detected`, security PASS `entries=16 matched=15 unused=1 errors=0`.
- `git diff --check` → clean.

## Unobserved / honest limits

- GitHub Actions run #32 remains **failed**. The fix is committed locally on
  `consolidation` and **not pushed**; a new pushed CI run is required to observe
  `security` and `security-verify` green. Do not claim GitHub CI green.
- `security-verify` was skipped on run #32 and remains unobserved until a new
  run where `security` succeeds.
- The post-fix `make security` was observed only with the refreshed 19:11 DB
  (`CVE-2026-137717` high matched, `CVE-2026-146838` medium unused). The
  refreshed local DB replaced the older 13:11 snapshot; the opposite
  classification's pass behaviour rests on the verified unused-row logic, the
  new deterministic unused-row test and run #31's observed 15/15 result, not on
  a second fresh scan with the old DB. Local checkouts with a stale Trivy DB
  should refresh (`trivy image --download-db-only`, forcing a metadata refresh
  if the cache does not expire yet) before treating a scan as current evidence.
- No push, tag or history rewrite was performed; legacy tags `phase-15`
  (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) remain untouched and `v1.0.0-rc2`
  is not tagged.
