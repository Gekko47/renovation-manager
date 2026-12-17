# ADR 0036 — Phase 15 security remediation: base images, DRF upgrade and allowlist

Status: Accepted (2026-12-16; appended after final review F6/B4).
Scope: Phase 15 security scan remediation (plan §11.1, §12.1/§12.4, §15; review
B3/B6/B10; related ADRs 0029, 0032 and 0033). Covers pinned base-image refresh, build-time
Debian security upgrades, runtime tooling removal, Dockerfile healthchecks, the
`djangorestframework` upgrade and the narrow residual allowlist for Debian 12 base-image
advisories. The “Consequences and observed verification” section keeps the original
2026-12-16 observations dated and appends the final-review fix-pass evidence
(allowlist severity-rank hardening, ClamAV `clamdcheck.sh`, latest counts).

## Context

Running the Phase 15 scanner set (`make security`: gitleaks, semgrep, pip-audit,
`npm audit --omit=dev`, Trivy filesystem and image scans, CycloneDX SBOMs; ADR 0032)
against the pre-remediation tree surfaced release-blocking high/critical findings:

- **Base images:** `python:3.13.7-slim-bookworm` (backend) and
  `node:24.11.0-bookworm-slim` (frontend) carried Debian 12 packages with high/critical
  vulnerabilities reported by Trivy image scans (76 high/critical findings / 50 distinct
  advisories on the backend image; 96 / 73 on the frontend image before remediation).
- **Backend Python dependency:** `djangorestframework` 3.16.1 had 5 advisories reported by
  pip-audit/Trivy (`PYSEC-2026-3827`, `PYSEC-2026-3828`, `CVE-2026-114136`,
  `CVE-2026-114137`, `CVE-2026-114138`).
- **Dockerfile misconfiguration:** Trivy reported low `DS-0026` for missing Dockerfile
  `HEALTHCHECK` instructions (Compose healthchecks existed separately).
- **Residual Debian 12 packages:** after updating to the current pinned base tags, applying
  Debian security upgrades at build time and removing unused runtime package managers, 13
  distinct Debian 12 high/critical advisories remained because Trivy lists no fixed
  bookworm package yet. The high/critical gate must remain fail-closed rather than being
  lowered, so these require narrow, individually justified, dated exceptions.

## Decisions

1. **Refresh pinned base images and keep CI parity.**
   - `backend/Dockerfile` uses `python:3.13.18-slim-bookworm` (exact tag).
   - `frontend/Dockerfile` uses `node:24.24.0-bookworm-slim` (exact tag).
   - All CI jobs pin `actions/setup-node@v4` with `node-version: "24.24.0"` (alongside
     the existing pinned uv `0.13.15`, frozen installs and `actions/checkout@v6` from
     ADR 0008/0009/0013), matching the refreshed frontend base image. Local historical
     observations recorded in `docs/SECURITY.md` used the local Node 24.11.0/npm 11.6.1
     toolchain; when reproducing release evidence, use the CI-pinned Node version or note
     the local difference honestly.
   - Rationale: use current exact tags, avoid floating majors, clear the known high/critical
     exposure from older base packages, and keep build/test toolchains aligned.

2. **Apply Debian security upgrades at image build time.**
   Both Dockerfiles run:
   ```sh
   apt-get update \
     && apt-get upgrade -y --no-install-recommends \
     && rm -rf /var/lib/apt/lists/*
   ```
   and remove unused runtime tooling:
   - backend runtime: remove `pip`/`ensurepip` (`/usr/local/lib/python3.13/site-packages/pip*`,
     `ensurepip`, `/usr/local/bin/pip*`) because dependencies are installed into the uv
     virtualenv at build time;
   - frontend runtime: remove `npm`/`corepack` and their launchers because the Next.js
     standalone server needs only `node`.

   Rationale: pick up bookworm security updates not baked into the base tag and reduce the
   runtime attack surface/package inventory. Images remain multi-stage, non-root
   (`10001:10001`), with no secrets in layers and per-context `.dockerignore` files.

3. **Add Dockerfile `HEALTHCHECK` instructions.**
   - Backend: Python `urllib.request` probe of `http://localhost:8000/api/v1/health/live`.
   - Frontend: Node `fetch` probe of `http://localhost:3000/healthz`, exiting non-zero on
     failure.
   Compose service healthchecks remain in place (backend liveness, frontend health, worker
   Celery ping, beat schedule file, ClamAV official `clamdcheck.sh` against the pinned
   `clamav/clamav:1.4.7` image — replacing the unverified `clamdscan --ping` syntax,
   final-review B4); this clears Trivy `DS-0026` and gives standalone image users a health
   signal.

4. **Upgrade `djangorestframework` to 3.18.3 and regenerate the schema.**
   - Raise the dependency constraint in `backend/pyproject.toml` to
     `djangorestframework>=3.18,<3.19` and update `backend/uv.lock` (resolved to 3.18.3).
   - The five prior pip-audit/Trivy DRF advisories are fixed; no DRF allowlist rows are
     retained. `pip-audit` and Trivy filesystem scans report 0 findings.
   - Regenerate `backend/openapi.yaml` and `frontend/src/lib/api/schema.d.ts` with
     `make schema`; the only contract change is the added read-only `default: true` on
     `is_exclusive`. No frontend/backend application logic change was required for this
     upgrade.
   - Rationale: fix a real dependency advisory at the source instead of allowlisting it,
     and keep generated client types in sync.

5. **Allowlist the residual Debian 12 advisories narrowly and temporarily.**
   After the base refresh, upgrades and runtime tooling removal, Trivy still reports 13
   distinct high/critical Debian 12 advisories with no fixed bookworm package
   (`CVE-2023-45853`, `CVE-2025-7458` critical; `CVE-2025-69720`, `CVE-2026-11822`,
   `CVE-2026-11824`, `CVE-2026-119373`, `CVE-2026-119379`, `CVE-2026-119586`,
   `CVE-2026-16742`, `CVE-2026-41992`, `CVE-2026-54369`, `CVE-2026-91094`, `CVE-2026-9538`).
   Backend image findings dropped to 251 total findings / 17 high/critical occurrences
   across those 13 advisories; frontend image findings dropped to 213 / 10 occurrences
   across 7 of the same advisories.

   Each advisory has its own row in [`docs/security-allowlist.md`](../security-allowlist.md)
   with the specific CVE id, affected package/image scope, a real mitigation reason
   (non-root/read-only containers, no runtime package manager, package not exercised by
   the app, rebuild when Debian publishes a fix), `Added` 2026-12-16 and review/expiry
   **2027-01-15**. No wildcard, image-wide or blanket entry is allowed. A separate
   path-scoped gitleaks entry covers the two synthetic test-only fixture strings in
   `backend/tests/security/test_s23_production_startup.py` (added 2026-12-16, expires
   2027-06-16) — those are not credentials, but the scanner gate requires an explicit
   dated exception; the fixture is never used as a secret.

   Rationale: preserve the fail-closed high/critical gate, make the residual risk explicit
   and auditable, and schedule a mandatory review/rebuild when Debian publishes fixes.
   The images must be rebuilt and allowlist rows removed as soon as fixed packages are
   available; review before the expiry date regardless.

6. **Keep verification and scanning gates intact.**
   No scanner rule, severity threshold, test or coverage gate was weakened. Pinned scanner
   provisioning and CI semantics remain as decided in ADR 0032; `make build-images` is
   required before Trivy image scans/SBOMs, and `CI=true make security` never skips missing
   tools, skipped steps, scanner errors or unallowlisted high/critical findings.

## Consequences and observed verification

### Historical observation — 2026-12-16 (before the final-review fix pass)

- The pre-remediation release blockers recorded in `docs/BLOCKERS.md` (image CVEs + DRF
  advisories) were resolved locally. Observed 2026-12-16 after `make build-images`:
  `CI=1 make security` exited 0 with **14/14 allowlist entries matched, 0 unused, 0
  errors** (13 residual Debian advisory rows + 1 gitleaks synthetic fixture row). SBOMs
  under `security-reports/sbom/` are generated as CycloneDX JSON and are gitignored, not
  committed. At that historical point `make ci` exited 0 with backend **1836 passed, 8
  skipped** (SQLite fallback), backend coverage **94.37 % overall / 99 % required paths**,
  frontend **187 passed / 76.9 % lines**, and `make check-register` **26/26** (225 named
  test occurrences). These counts are superseded by the fix-pass observation below and
  retained here as dated history.

### Final-review fix-pass observation — 2026-12-16

- **Allowlist severity-rank hardening (F6):** `scripts/security_report.py` now enforces
  `SEVERITY_RANK[entry] >= SEVERITY_RANK[finding]`; a lower-severity allowlist row cannot
  suppress a higher-severity finding and a severity mismatch is a gate error. Deterministic
  unit tests live in `backend/tests/infra/test_security_report.py`. The allowlist contract
  in `docs/security-allowlist.md` states the rule explicitly.
- **ClamAV CI/healthcheck hardening (B4):** the CI `integration` job pins
  `clamav/clamav:1.4.7` (the `1.4.2` tag is absent on Docker Hub), uses the image's
  official `clamdcheck.sh` healthcheck (verified live locally against the pinned image),
  and sets `REQUIRE_CLAMAV=1`; the ClamAV EICAR test fails instead of skipping when the
  scanner is unavailable in CI/required mode.
- **Latest local observations (not GitHub CI):** `make ci` exited 0 with backend **1880
  passed, 8 skipped** (SQLite local fallback), backend coverage **94.34 % overall / 99 %
  required paths**, frontend **187 passed / 76.9 % lines**, and `make check-register`
  **26/26 ids mapped, 236 named test occurrences**. `CI=1 make security` continued to
  exit 0 against the rebuilt images with the 14 allowlist entries matched and 0 unused/0
  errors. Local live verification of the pinned `clamav/clamav:1.4.7` image passed its
  `clamdcheck.sh` healthcheck and an EICAR scan. Local real PostgreSQL S24 backup/restore
  verification was observed (see `docs/BACKUP_AND_RECOVERY.md` and `docs/PROGRESS.md`).
- Residual Debian 12 advisories are acknowledged and time-boxed to 2027-01-15; this is not
  a claim that those packages are free of vulnerabilities. Rebuild images when Debian
  publishes fixes and re-run `CI=1 make security`; do not extend the allowlist without a
  new review/ADR.
- **Later observed locally (2026-12-16):** full `make e2e` exited 0 with 20 Playwright
  tests (2.4m) and scripted fresh-clone verification from commit `ae7e862` exited 0 with
  20 Playwright tests (2.2m; workdir/log `/home/gekko/fresh-clone-phase15-20261216`); the
  first attempt from `7aa0a67` failed only in `make e2e-deps` (non-interactive sudo, fixed
  in `ae7e862`/ADR 0038). At that time Phase 15 commits and tags `phase-15`/`v1.0.0-rc1`
  existed locally only; they were subsequently pushed to `origin` (tags at `deda1b1`).
- **GitHub CI observation (updated 2026-12-17):** run #21 (`49938703249`, head `deda1b1`)
  observed **failure** overall with `security`, `integration` (real ClamAV) and
  `backup-restore` jobs succeeding, and `compose-check`/`test-backend`/`e2e` failing from
  test-only defects fixed on `main` (`9e52df7`; ADR 0039). Run #23 (`49945832124`, head
  `9e52df7`) observed 8/9 jobs success with the remaining `e2e` cumulative anonymous
  throttle failure, fixed test-only in `2d88a58`; **run #25 (`50029838239`, head `2d88a58`)
  observed SUCCESS with all 9 jobs success**, and scheduled run #24 (`50020232244`, head
  `9e52df7`) also succeeded all 9 jobs. Published tags remain at `deda1b1`. Real
  `DB_MODE=compose` backup/restore integration and production operator ClamAV verification
  remain pending (see `docs/PROGRESS.md` and `docs/BLOCKERS.md`).
- Local/CI toolchain note: CI pins Node 24.24.0 to match the frontend image; historical
  local Phase 15 observations used the local Node 24.11.0/npm 11.6.1 toolchain. Keep this
  difference explicit when reproducing results.
