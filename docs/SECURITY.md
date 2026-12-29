# Security

> Status: v1.0.0-rc2 release candidate / Phase 15 (hardening and release readiness, 2026-12-16; ADRs 0028–0036) plus Consolidation Phase 1B (ADR 0042, 2026-12-18), Phase 2 (ADR 0043, 2026-12-18), Phase 3A/3B (ADR 0044), Phase 4A/4B (ADR 0045: S43–S45 backup/restore, secret-key handling and safety-gated retention), Phase 5 GO (ADR 0046: Procrastinate queue, atomic DatabaseCache, plain-token email design, Redis/Celery/beat removal, S42); Phase 6 GO (ADR 0048/0049, 2026-12-18: static-export single-origin Django serving, CSP nonce placeholder/substitution, S20 retarget, S37/S38, single Node-free app image, frontend proxy removal); Phase 7 GO/GO (ADR 0050, 2026-12-18: combined non-root fail-together app runner with web + default worker, importer separate secret/isolation, S39/S40); and Phase 8 (ADR 0051, 2026-12-18: S41 network-level egress isolation/operator verification script, consolidated `security-verify`, final register S01–S45) implement the full §11 threat controls and the final **S01–S45** register, with scanner/allowlist/SBOM evidence, gate cross-references and data-protection defaults recorded below. Phase history: Phase 0 implements S20 (proxy), S21 basic (log redaction), S22 (compose render). Phase 1 (ADR 0007) implements S01 (adjusted public set), S06 (login/MFA/reset parts), S07, S08 (login/MFA/reset parts), S21 (login paths), S23 (settings portion: E007-E009). Phase 2 (ADR 0015) implements S01–S05, S06 (invitation accept), S09, S10, S18. Phase 4 (ADR 0017) implements S05 (media shared-only), S11–S14, S15 (media text), S20 (media headers/timeout), S21 (media filenames), S22 (compose render; the bundled ClamAV profile it added was removed in Phase 1B, ADR 0042), S23 (media marker + scanner) — see Phase 4 implementation notes below. Phase 14 (ADR 0027) implements S25 (SSRF-safe URL import), S26 (suggestions never auto-overwrite), S22 extension (worker-imports profile/egress/hardening) — see Phase 14 implementation notes below. Consolidation Phase 1B (ADR 0042) implements S28–S31 and amends S12/S23 (image-only uploads, sandboxed decode, explicit `none`/optional external `clamav`). Consolidation Phase 2 (ADR 0043) implements S27 (trusted-proxy CIDR model, trusted throttles/IP source, Node-hop NO-GO fallback, `core.E013`). Consolidation Phase 5 GO (ADR 0046) adds S42 and removes Redis/Celery/beat (`core.E006`, Redis readiness/CI services eliminated; PostgreSQL queue/cache only). Consolidation Phase 6 GO (ADR 0048/0049) retargets S20 to Django single-origin serving, adds S37/S38 and removes the Next.js proxy/route handlers and Node frontend runtime.

## Reporting a vulnerability

This is a self-hosted release candidate; there is no public bug-bounty programme or hosted
service managed by the project. Report suspected vulnerabilities privately to the
maintainer/operator through their agreed private channel. Include the affected release or
commit, a clear description of impact, reproduction steps and relevant configuration
placeholders (never live secrets, session cookies, passwords, tokens, personal data or
production backups). Do not test against a deployment you are not authorised to test and
coordinate disclosure with the operator. Security controls and test coverage for the
register are summarised below; operator responsibilities for exposure, secrets, TLS,
firewall/egress isolation, penetration testing and incident response are in
[`HANDOVER.md`](HANDOVER.md) and [`OPERATIONS.md`](OPERATIONS.md).

## 11.1 Threats and controls (starting threat table)

| Threat | Control |
|---|---|
| Account takeover | Argon2id, throttling and lockout, generic errors, optional TOTP, session epoch revocation |
| Horizontal privilege escalation (user A reads project B) | Project-scoped URLs, `visible_to`, 404 policy, permission-matrix test |
| Cross-project reference via tampered UUID | `ProjectScopedPrimaryKeyRelatedField`, service-level project equality checks |
| External member sees internal data | Redaction sets, guard test, `visible_to`, per-member flags |
| CSRF | Django CSRF, explicit enforcement on unauthenticated POSTs, `SameSite=Lax` |
| XSS | React escaping, no raw HTML, CSP, safe link handling |
| Malicious upload | Image-only magic-byte allowlist (JPEG/PNG/WebP), declared/detected MIME check, animated/JPEG-trailing/truncated rejection, size/pixel limits, sandboxed decode/re-encode with memory/CPU/wall limits and EXIF/GPS stripping, optional fail-closed ClamAV or explicit recorded `none`, quarantine, random keys, `nosniff`, sandbox CSP, CORP |
| Hostile text or images given to the photo reader | Off by default; only the re-encoded copy is read, in child processes with resource limits and no network; output is capped plain text that a person confirms (S46–S49) |
| Wrong product or price saved from a misread photo | Suggestions are never records; every value is shown beside its photo and confirmed by a person (S47, ADR 0070) |
| Spoofed visitor address behind a proxy | Forwarded headers are dropped unless the sender is in a pinned network (S27); proxy examples replace what a visitor sent |
| Two people overwrite each other's edits | `ETag`/`If-Match` on items and alternatives (412 `edit_conflict`) |
| Lost or shared phone | Unsent photos on the device belong to one user, are limited in number and age, and are removed at sign-out; sign out everywhere |
| Known flaws in system packages | Every image is scanned; exceptions need a reason and an end date (`security-allowlist.md`) |
| Path traversal and file guessing | Random server-side keys, authorisation on every download |
| SSRF (Phase 14) | Public-IP-only, connect-time validation, redirect revalidation, size and time caps, feature off by default |
| Spreadsheet formula injection | `csv_safe` |
| Lost or duplicated critical actions | Transactions, row locks, partial unique indexes, idempotency keys |
| Tampering with history | Append-only audit trigger, immutable revision trigger, append-only price and status events |
| Secret leakage | Env-only secrets, startup validation, log redaction filter, gitleaks |
| Data loss | Backup and restore scripts, verified restore, media manifest and `verify_media` |
| Container breakout or exposure | Non-root, read-only filesystems, dropped capabilities, at most the single approved loopback-default web/app port, no privileged/host-network/Docker socket |

## 11.2 Security test register

> **Canonical-source note (ADR 0041 decision 6; final in consolidation Phase 8):** the canonical register table is `## 11.2 Security test register` in [`CONSOLIDATION_IMPLEMENTATION_PLAN.md`](CONSOLIDATION_IMPLEMENTATION_PLAN.md); this section is the required byte-identical mirror and contains the final **S01–S45** register (Phase 2 added S27, ADR 0043; Phase 3A/3B added S32–S36 and amended S22/S23, ADR 0044; Phase 4 added S43–S45, ADR 0045; Phase 5 GO added S42, ADR 0046; Phase 6 GO added S37/S38 and retargeted S20, ADR 0048/0049; Phase 7 added S39/S40, ADR 0050; Phase 8 added S41, ADR 0051). The historical `docs/IMPLEMENTATION_PLAN.md` §11.2 table is retained for traceability with a supersession marker. S12/S23 wording and named tests were amended in Phase 1B (ADR 0042); S22/S23 wording and named tests were amended in Phase 3A/3B (ADR 0044); S20 was amended with its Phase 6B behaviour change.

Tests named for the register live across `backend/tests/`, `backend/apps/*/tests/` and `frontend/tests/` (unit and e2e); `scripts/check_register.py` (`make check-register`) discovers them and fails if any registered S-id lacks a named test. Only real test modules/collected Python test definitions (`test_sNN_…`, for example `test_s03_cross_project_reference_rejected`) and executable frontend `it`/`test` titles containing the `sNN` token satisfy an id; helper classes, non-test modules, `describe`-only titles, comments and string literals do not, and unreadable/unparseable test sources fail the gate. Self-tests live in `backend/tests/infra/test_check_register.py`.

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
| S12 | The EICAR test file is rejected and its bytes removed; scanner `none` is an explicit, recorded production mode (mandatory image validation/re-encode still applies); `clamav`/`eicar_stub` fail closed when selected and production rejects stub/unknown values | 4, 1B |
| S13 | Uploaded images lose EXIF and GPS; decompression-bomb images are rejected | 4 |
| S14 | Guessing asset ids, paths or traversal strings never returns file bytes without authorisation | 4 |
| S15 | Injection and XSS payloads in every text field are stored and returned inert (JSON-escaped; rendered as text) | 3+ |
| S16 | Two concurrent approvals leave exactly one approved decision per exclusive requirement | 8 |
| S17 | Duplicate `Idempotency-Key` requests do not create duplicate orders or revisions; changed bodies conflict | 9, 11 |
| S18 | Audit rows cannot be updated or deleted; issued revision snapshots cannot be changed | 2, 11 |
| S19 | CSV exports neutralise formulas in string cells and keep numeric cells numeric | 11 |
| S20 | Django single-origin serving routes only `/api/v1/…`, validates/generates request ids, rejects encoded traversal and double-slash paths (404), rejects oversize bodies (413 before parse), sets API/HTML security headers, and never falls back to the SPA for `/api`, `/health*` or `/media` | 1, 6 |
| S21 | Logs and error responses contain no passwords, tokens, cookies, `Authorization` values or secrets (log-capture test) | 1 |
| S22 | `compose.yaml` renders with exactly one published port on the web/app service (`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}`), no ports on `db`/`redis`/`backend`/`worker`/`beat`/`importer`, no `privileged`, no `network_mode: host`, no Docker socket, application services run as non-root with `cap_drop: [ALL]`, `no-new-privileges` and read-only root filesystems | 0, 15, 3A |
| S23 | Production backend processes (`backend`, `app`, `worker`, `beat`, `importer`) refuse to start with the stub scanner, debug on, a weak/missing resolved secret key, `*` in allowed hosts, insecure HTTP/cookie/origin settings without explicit `ALLOW_INSECURE_HTTP=true`, a non-loopback `APP_BIND` without explicit `ALLOW_DIRECT_EXPOSURE=true`, or other bad production settings; `SCAN_BACKEND` accepts explicit `none` or `clamav` with an explicit non-default `CLAMAV_HOST` and rejects `eicar_stub`/empty/unknown; the media marker/writability check applies to media-using roles (`backend`, `app`, `worker`) only, `beat`/`importer` are exempt from that check only, and production settings force the gate even when `APP_ENV` is unset | 1, 4, 15, 1B, 3A, 3B |
| S24 | Restoring a backup into an empty database passes `verify_restore` (row counts, media checksums) | 15 |
| S25 | (Phase 14) URL import blocks loopback, private, link-local, multicast, reserved and metadata addresses (IPv4 and IPv6, including IPv4-mapped IPv6 and decimal, octal and hex IP forms), non-http(s) schemes and unusual ports; revalidates every redirect; resists DNS rebinding | 14 |
| S26 | Imported data is only a suggestion and never overwrites saved fields without an explicit user action | 14 |
| S27 | Forwarded headers honoured only from `TRUSTED_PROXY_CIDRS` and stripped otherwise; throttles, audit/security IP and `is_secure()` use the trusted client IP; spoof tests are non-vacuous and real-socket tested | 2 |
| S28 | Uploads accept image-only magic-byte-verified JPEG/PNG/WebP; PDF/SVG/HEIC/HTML/archives, extension spoofing, declared/detected mismatch and animated/multi-frame images are rejected | 1 |
| S29 | Decode/re-encode runs in the sandboxed child with memory/CPU/wall limits; output strips EXIF/GPS and preserves pixel/size limits | 1 |
| S30 | Media and export responses set server-side content type, nosniff, sandbox CSP, CORP, `Content-Disposition`, private no-cache and safe 304 headers; never serve HTML/SVG | 1 |
| S31 | Optional ClamAV deployment fails closed on unavailable/failing scanner and EICAR, ships no bundled daemon, and cannot silently fall back to `none` | 1 |
| S32 | Bootstrap admin is created only from generated/operator secret material with no unauthenticated setup endpoint; unique credentials are local-only/0600/never logged; the account is restricted to allowed auth/change/logout endpoints until the first password change succeeds, which clears the flag and consumes the credentials file | 3 |
| S33 | Secret key resolves from env or `_FILE` with validation, or is generated once to `/data/secrets/secret_key` 0600; never logged; backup inclusion/exclusion semantics tested | 3 |
| S34 | Single-port posture defaults to loopback; `ALLOW_INSECURE_HTTP` is explicit and noisy; `TRUSTED_ORIGINS` requires schemes; `ALLOWED_HOSTS` never wildcard in production | 3 |
| S35 | Release images are signed by digest with SBOM/provenance, scanned/allowlisted before push, third-party images digest-pinned, and CI uses Make wrappers/pinned tools | 3 |
| S36 | Base-image hygiene: verified Debian 13 or narrowly justified bookworm allowlist; no `apt-get upgrade` removal without measured Trivy result; OCI labels | 3 |
| S37 | Per-request CSP nonce preserved via build-time placeholder + Django substitution; no exported HTML script lacks a nonce/placeholder; inline non-nonce script blocked | 6 (GO only; skipped/not registered on NO-GO) |
| S38 | Slow-client/request-limit protection: gthread workers/threads/timeouts/request limits, `/dev/shm` tmpdir, DB/external deadlines, body cap; tested against the published server | 6 (GO only; skipped/not registered on NO-GO) |
| S39 | No root supervisor: fail-together runner for web/worker, `init: true`, stop grace, non-root/read-only/cap-drop runtime verified by `docker inspect` | 7 |
| S40 | Importer isolation: separate secret key, no media mount, egress-only network, read-only/hardened, profile off by default, only consumes `imports` | 7 |
| S41 | Network-level egress isolation rules/subnet documented and verified by the operator script; app SSRF checks remain primary; offline/static/mocked tests require no host firewall privileges | 8 |
| S42 | Adopted shared cache (`DatabaseCache`) preserves throttle semantics/concurrency/trusted IP on real PostgreSQL; test DB cache table handling verified (conditional on Phase 5 GO; fallback keeps Redis pinned tests) | 5 (GO only; skipped/not registered on NO-GO) |
| S43 | Pre-migration backup is automatic and verified; in-container restore into a fresh stack passes row counts/media checksums/triggers in CI | 4 |
| S44 | Backup bundles contain secret-key entry only when present with mode 0600/manifest checksum, restore only with explicit opt-in, backups 0700 and offsite encryption documented, no secret leaks | 4 |
| S45 | Automatic retention deletes only verified whole bundle sets under the backup root **after a same-run scheduled backup and `backup_verify` of the new bundle succeed; refuses on backup/verify failure or no-new-bundle**; never newest verified/pre-migration/invalid/manifest-missing/extra-path/symlink/outside-path bundles; dry-run/status/opt-out and tests | 4B |
| S46 | Text is read only from the re-encoded copy of a photo, in a child process without app secrets and with memory, CPU, output and time limits | R7 |
| S47 | Text read from a photo is untrusted: length-capped plain-text suggestions, never executed, never saved without a person choosing it | R7 |
| S48 | Reading text from photos is off by default and runs only on this server: no service endpoint or language can be supplied, and no network call is made | R7 |
| S49 | Text read from a photo is redacted when the photo is deleted, expires after 7 days and is never available to external members | R7 |

Register summary: the final **S01–S45** register is fully mapped to named tests by `scripts/check_register.py` (Phase 1B added S28–S31; Phase 2 added S27; Phase 3A/3B added S32–S36 and amended S22/S23 — ADR 0044; Phase 4A/4B added S43–S45 — ADR 0045; Phase 5 GO added S42 — ADR 0046; Phase 6 GO added S37/S38 and retargeted S20 — ADR 0048/0049; Phase 7 added S39/S40 — ADR 0050; Phase 8 added S41 — ADR 0051; no conditional ID is skipped because both spike ADRs recorded GO). Run `make check-register` for the current observed count; discovery rules and fail-closed scan behaviour are pinned by `backend/tests/infra/test_check_register.py`. Phase 9 implementation note (ADR 0022 A8): `core.IdempotencyKey` stores only
2xx responses in the same transaction as the write (`request_hash` = SHA-256 of canonical JSON
body); replay is verbatim (including order placement); same key with a different body → 409
`idempotency_conflict`; missing/oversized (>100 chars) key → 400; keys are
per-user/per-method/per-path and purged after 8 days (longer than phones keep unsent captures, ADR 0066) by the `purge_idempotency_keys` periodic task,
covered by `test_s17_*` in `apps/purchasing/tests/test_purchasing.py`. Phase 9 S05 note
(review fix 2026-12-15): `GET …/purchase-orders/approved-items/` redacts `PRICE_FIELDS`
(incl. `unpriced`) for external members lacking `prices.view` via `PurchasingRedactingMixin`
+ member context, covered by `test_s05_external_approved_items_without_prices_strips_prices`.

---

## Security scanning, allowlist and SBOM (Phase 15, ADR 0032)

`make security` runs the complete scanner set, normalizes every report, writes
CycloneDX SBOMs, and gates high/critical findings through
[`docs/security-allowlist.md`](security-allowlist.md). The wrapper is
[`scripts/security.sh`](../scripts/security.sh); deterministic parsing,
allowlist validation and summary generation live in
[`scripts/security_report.py`](../scripts/security_report.py). `make security`
is part of `make ci`, and CI calls the same Makefile targets only.

### Tools, pins and committed configuration

| Tool | Pinned version | Scope and configuration |
|---|---|---|
| gitleaks | 8.30.1 | Working-tree secret scan of the repository (including untracked, non-excluded source files; not full git history). Config [`scripts/security/gitleaks.toml`](../scripts/security/gitleaks.toml) extends the built-in default rules and excludes only generated/dependency/local-only directories (`.tools`, `.env`, `.venv`, `node_modules`, `.next`, coverage, `security-reports`, `backups`, media). Reports are parsed to rule/file/line metadata only; secret values (`Secret`/`Match`) are never printed or persisted, and raw output is deleted. Finding id format: `<RuleID>@<path>`. |
| semgrep | 1.190.0 (pinned uv tool) | Static analysis with the committed local ruleset [`scripts/security/semgrep-rules.yml`](../scripts/security/semgrep-rules.yml) (9 rules for dangerous Python/TypeScript constructs: eval/exec, `shell=True`, `os.system`/`os.popen`, pickle, unsafe `yaml.load`, Django `mark_safe`, `verify=False`, `dangerouslySetInnerHTML`, JS `eval`). No registry ruleset is fetched; metrics and version checks are disabled. |
| pip-audit | 2.10.1 (backend pinned uv/frozen environment) | Audits the backend lock/environment via `uv run --frozen pip-audit --format json`. pip-audit emits no severity metadata, so findings are treated as `high` fail-closed. |
| npm audit | npm 11.6.1 (local Node 24.11.0); npm 11.21.3 with CI Node 26.15.1 | `npm audit --omit=dev --json` in `frontend` for production dependencies only. |
| trivy | 0.77.0 | Filesystem scan (`--scanners vuln,misconfig,secret`) over the repository excluding generated/tool/dependency directories; image scan of the built single `renovation-app:ci` app image (exported with `docker save` to a temporary tar and scanned with `trivy image --input`; the tar is removed); CycloneDX JSON SBOM generation for backend/frontend filesystem artifacts and, when built, the app image. |
| SBOM | Trivy CycloneDX JSON | Written to `security-reports/sbom/backend.cdx.json` and `frontend.cdx.json` (filesystem dependency SBOMs) plus `app-image.cdx.json` when the single app image is built. `security-reports/` is gitignored, uploaded as the CI `security-reports` workflow artifact, and never committed; SBOMs contain no secrets. |

Pinned tool provisioning: `make security-tools` downloads the gitleaks 8.30.1 and
trivy 0.77.0 standalone Linux x86_64 release tarballs from pinned GitHub release
URLs after SHA-256 verification into the gitignored `.tools/security/bin`, and
installs semgrep 1.190.0 into a pinned uv tool environment under
`.tools/security/`; it needs network access and uses no floating `latest` tags.
`make security` itself downloads no scanners or rulesets. Scanner processes that
must fetch vulnerability feeds (`pip-audit`, `npm audit`, Trivy DB) still need
network access; raw scanner outputs are held in a temporary directory and
removed on exit.

### Running the scanners and local vs CI semantics

```bash
make security-tools   # one-time pinned tool provisioning (SHA-256 verified)
make security         # run every scanner, write reports/SBOMs, enforce allowlist
CI=true make security # CI semantics: missing tool/skip/scanner error is fatal
```

Outside CI (`CI` unset/false), a scanner that is genuinely not installed is
skipped with an explicit `security: skipped: <tool> not installed` message (and
an unbuilt `renovation-*-ci` image leaves the Trivy image scan/SBOM steps
explicitly `skipped: image ... not built (run make build-images)`); installed
scanner failures are never swallowed. Inside CI (`CI=true`), a missing tool, a
skipped step, a scanner error, or an unallowlisted high/critical finding is a
hard failure. Sanitized outputs are written to `security-reports/`:
`summary.json`, `summary.md`, `findings.json`, `versions.txt`, and `sbom/*.cdx.json`.
The CI `security` job runs `make security-tools`, `make build-images` (for the
Trivy image scans) and `make security`, then uploads `security-reports/` even on
failure.

### Allowlist process

[`docs/security-allowlist.md`](security-allowlist.md) is the single exception
register for high/critical findings. The table under `## Allowlist entries` has
the exact columns `Tool | Finding ID | Severity | Reason | Added | Expires`.
The gate fails on any unallowlisted high/critical finding and on any malformed,
duplicated, missing-reason/missing-date, or expired entry (expiry is inclusive
of the failure date: an entry is expired when the current UTC date is on or
after `Expires`). **Severity rank is enforced:** an allowlist row's severity
must rank greater than or equal to the finding's severity (`SEVERITY_RANK[entry]
>= SEVERITY_RANK[finding]`); a lower-severity row (for example `high` for a
`critical` finding) cannot suppress it and is reported as a gate error, not a
suppression. Deterministic unit tests in
`backend/tests/infra/test_security_report.py` cover matching ranks and
high-vs-critical rejection. An exception also stops counting once Trivy or
pip-audit lists a fixed version, and CI warns 21 days before a row expires.
Medium and low findings are reported in
`security-reports/` but are not gated. Unused entries are reported as warnings
and should be removed once fixed. Reasons must be real explanations (no
placeholders), rows never contain wildcards, and no secret values are stored
here.

### Historical scan results (2026-12-16, Phase 15 dual-image tree before Phase 6 consolidation)

> **Historical record — not current scanner posture.** These results were observed on
> the Phase 15 dual-image tree, which built and scanned the now-removed
> `renovation-backend:ci` and `renovation-frontend:ci` images and produced
> `backend-image.cdx.json` / `frontend-image.cdx.json` SBOMs. After the Phase 6
> single-image consolidation, the current scanner posture is the single
> `renovation-app:ci` app image and `app-image.cdx.json` SBOM described in
> [Tools, pins and committed configuration](#tools-pins-and-committed-configuration)
> above. The evidence below is retained unchanged for traceability.

Observed locally with the pinned tools provisioned into `.tools/security/bin`,
uv 0.13.15 and the local Node toolchain 24.11.0 (npm 11.6.1); CI pins Node
24.24.0 via `actions/setup-node`, matching the refreshed
`node:24.24.0-bookworm-slim` base image. `make build-images` built
`renovation-backend:ci` (base `python:3.13.18-slim-bookworm`, Debian security
upgrades applied at build time, runtime pip/ensurepip removed) and
`renovation-frontend:ci` (base `node:24.24.0-bookworm-slim`, Debian security
upgrades applied at build time, npm/corepack removed from the standalone
runtime stage). Both Dockerfiles now declare `HEALTHCHECK`. `CI=1 make security`
passed against those images: result **PASS**, 14/14 allowlist entries matched,
0 unused, 0 errors. `make security` in local mode also passed. GitHub CI run #21
(`49938703249`, head `deda1b1`) observed the `security` job **success** with 14/14
allowlist matches; overall run #21 failed on 3 unrelated jobs fixed in ADR 0039.
The resulting fix run **#25** (`50029838239`, head `2d88a58`, completed
`2026-12-17T10:22:26Z`) was observed **success with all 9 jobs success** (and
scheduled run #24 on `9e52df7` also succeeded all jobs).

| Scanner | Version | Observed result | Findings and disposition |
|---|---|---|---|
| gitleaks | 8.30.1 | Pass with allowlisted finding | 2 `generic-api-key` hits in `backend/tests/security/test_s23_production_startup.py` (lines 27 and 340): synthetic test-only fixture strings used to assert rejection, not credentials. Path-scoped allowlist entry (`generic-api-key@backend/tests/security/test_s23_production_startup.py`, expires 2027-06-16). No secret values were printed. |
| semgrep | 1.189.0 | Pass | 0 findings with the committed local ruleset. |
| pip-audit | 2.10.1 | Pass | 0 findings after upgrading `djangorestframework` 3.16.1 → 3.18.3 in `backend/pyproject.toml` + `backend/uv.lock` (constraint `>=3.18,<3.19`). The prior 5 advisories (`PYSEC-2026-3827`, `PYSEC-2026-3828`, `CVE-2026-114136`, `CVE-2026-114137`, `CVE-2026-114138`) are fixed and their allowlist entries were removed. |
| npm audit --omit=dev | npm 11.6.1 (local Node 24.11.0) | Pass | 0 vulnerabilities across 33 production dependencies. |
| trivy filesystem | 0.77.0 | Pass | 0 findings. The prior `djangorestframework 3.16.1` lockfile advisories are fixed by the 3.18.3 upgrade, and the low `DS-0026` Dockerfile `HEALTHCHECK` misconfiguration is resolved by adding `HEALTHCHECK` to both Dockerfiles (Compose healthchecks unchanged). No secret findings. |
| trivy image — backend | 0.77.0 | Pass with narrow allowlisted residual | 251 findings total, 17 high/critical occurrences across 13 distinct advisories — all Debian 12 base OS packages with Trivy `fixed: no fix listed` in the rebuilt image (`zlib1g`, `ncurses`/`libncursesw6`/`libtinfo6`, `libsqlite3-0`, `libsystemd0`/`libudev1`, `gzip`, `libacl1`, `dpkg`, `perl-base`). Down from 76 high/critical findings (50 distinct) in `python:3.13.7-slim-bookworm` before the base refresh, build-time Debian security upgrade and runtime pip removal. No backend Python dependency findings. Every residual advisory has its own allowlist row (specific CVE id, reason, expiry 2027-01-15); no wildcard or blanket image entry. |
| trivy image — frontend | 0.77.0 | Pass with narrow allowlisted residual | 213 findings total, 10 high/critical occurrences across 7 distinct advisories — the subset of the same Debian 12 no-fix packages present in `node:24.24.0-bookworm-slim`; the bundled npm `tar` advisories reported previously are gone after npm/corepack removal from the runtime stage. Down from 96 high/critical findings (73 distinct) in `node:24.11.0-bookworm-slim`. All residual advisories are covered by the same per-advisory allowlist rows (expiry 2027-01-15). |
| SBOM | Trivy 0.77.0 | Generated | `security-reports/sbom/backend.cdx.json` (CycloneDX 1.7, 44 components), `frontend.cdx.json` (91 components), `backend-image.cdx.json` (140 components) and `frontend-image.cdx.json` (110 components). Nothing under `security-reports/` is committed. |

With the refreshed base images and narrow per-advisory residual allowlist,
`CI=1 make security` passes locally after `make build-images`. The gate remains
fail-closed for any new high/critical finding, any scanner error or skip in CI,
and any malformed or expired allowlist entry.

### Phase 15 local verification summary (2026-12-16, after final-review fixes)

Recorded locally for the release-candidate tree (not GitHub CI — see the limitations below):

- `make ci` exited 0; backend **1880 passed, 8 skipped** (SQLite local fallback;
  PostgreSQL row-lock and real-ClamAV integration tests skip honestly in the default local
  run) with **94.34 % overall coverage** and **99 %** on the required
  `services.py`/`selectors.py`/permission paths; frontend **187 passed** with **76.9 %
  lines** coverage; lint, typecheck, layers, schema-check, compose-check,
  the then-current Phase 15 register check (S01–S26; historical — the register
  completes at S01–S45, 45/45 ids and 426 named occurrences; see §11.2),
  `check-production` and `migrations-check` all passed.
- `CI=1 make security` exited 0 against the rebuilt images (`14/14` allowlist entries
  matched, 0 unused, 0 errors) with severity-rank enforcement and its deterministic tests;
  SBOMs are written under `security-reports/sbom/` and are gitignored, not committed.
- Local real PostgreSQL S24 backup/restore verification was observed (backup → scratch
  restore → `verify_restore`); the GitHub CI `backup-restore` job succeeded in observed
  runs #21 (head `deda1b1`), #24 and #25 (head `2d88a58`, all 9 jobs success).
- Historical Phase 15 (2026-12-16): the pinned `clamav/clamav:1.4.7` image was verified
  live locally (the official `clamdcheck.sh` healthcheck passed and an EICAR scan through
  the backend returned the expected infected verdict), and the then-bundled CI
  `integration` job that pinned the same image and set `REQUIRE_CLAMAV=1` succeeded in
  observed runs #21 (head `deda1b1`), #24 and #25 (head `2d88a58`, all 9 jobs success).
  Under ADR 0042 Compose no longer ships ClamAV; the default `integration` job now uses
  `SCAN_BACKEND=eicar_stub`, and the optional `clamav-integration` job pins the image,
  uses `clamdcheck.sh` and sets `REQUIRE_CLAMAV=1`.
- The route-enumerated axe sweep (`frontend/tests/e2e/a-axe-sweep.spec.ts`, 2 tests
  covering public pages and all enumerated authenticated project routes at desktop and
  360 px) passed in the Compose e2e stack; full `make e2e` was also observed locally exit 0
  with **20 Playwright tests passed** (2.4m, both axe sweep tests included).
- `scripts/fresh_clone_test.sh` (ADRs 0034, 0038) was executed on 2026-12-16 from commit
  `ae7e86205c1eedfb7872e002f21b223e4a3a81877145f14d01285da2b74cc5fb`: **PASS exit 0**,
  phases 1–7, full `make e2e` **20 Playwright tests passed in 2.2m**, dev/e2e stacks,
  volumes and networks cleaned, workdir/log retained at
  `/home/gekko/fresh-clone-phase15-20261216/fresh_clone_test.log`. The first attempt from
  `7aa0a67` failed only in `make e2e-deps` (non-interactive `sudo`/`apt-get`, `spawn su
  ENOENT`); fixed in `ae7e862` (ADR 0038) without lowering the CI passwordless-sudo path.
- **GitHub CI observation (2026-12-17):** `main` and tags `phase-15`/`v1.0.0-rc1` were
  pushed (tags at `deda1b1`); run #21 (`49938703249`, head `deda1b1`) observed **failure**
  overall with 6/9 jobs succeeding and 3 failing from test-only defects (`compose-check`,
  `test-backend`, `e2e`); run #23 (`49945832124`, head `9e52df7`) observed 8/9 jobs
  success with the remaining `e2e` cumulative anonymous-throttle failure; both causes were
  fixed test-only in ADR 0039; **run #25 (`50029838239`, head `2d88a58`, completed
  `2026-12-17T10:22:26Z`) observed SUCCESS with all 9 jobs success**, and scheduled run
  #24 (`50020232244`, head `9e52df7`) also succeeded all 9 jobs. Real
  `DB_MODE=compose` backup/restore integration and verification of an optional external
  ClamAV deployment (if one is enabled) remain pending/operator work. See
  [`PROGRESS.md`](PROGRESS.md), [`TESTING.md`](TESTING.md) and [`BLOCKERS.md`](BLOCKERS.md).

### Related Phase 15 gate status

- **Coverage gates (ADR 0028):** `make test-backend` runs backend coverage with the
  ≥85 % overall gate and the ≥95 % `services.py`/`selectors.py`/permission-path
  gate; `make test-frontend` runs Vitest coverage with the ≥70 % lines gate.
  Observed percentages and suite counts are recorded in `docs/TESTING.md` and
  `docs/PROGRESS.md`. CI uploads `backend-coverage` and `frontend-coverage`
  artifacts.
- **Final register S01–S45, including S20/S23/S24/S27/S28–S31 and the consolidation
  additions S32–S45 (ADRs 0031, 0041, 0042, 0043, 0044, 0045, 0046, 0048, 0049, 0050, 0051):**
  `make check-register` runs `scripts/check_register.py` in `make ci` and the
  CI lint job; it parses the canonical §11.2 register (above and in
  `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`), scans backend app/test packages and
  `frontend/tests/`, and fails if any of the 45 ids lacks a named test
  (`S25`/`S26` are required — Phase 14 is complete; S27 landed with Phase 2;
  S37/S38/S42 are registered because ADR 0046/0048 recorded GO; S41 landed with
  Phase 8). Matching is restricted to
  real test modules/collected Python test definitions and executable frontend
  `it`/`test` titles (not describes/comments/strings/helpers), unreadable or
  unparseable sources fail the gate, and self-tests live in
  `backend/tests/infra/test_check_register.py`. S20 has a named unit test title
  in `frontend/tests/unit/proxy.test.ts`; S23 named tests live in
  `backend/tests/security/test_s23_production_startup.py`; S24 named tests live
  in `backend/tests/security/test_s24_backup_restore.py`; S27 named tests live in
  `backend/tests/security/test_s27_trusted_proxy.py` and
  `backend/tests/infra/test_compose_render.py`; S41 named tests live in
  `backend/tests/security/test_s41_egress_isolation.py`. Current observed
  output: `45/45 ids mapped, 426 named test occurrence(s)`.
- **S23 production startup (ADR 0029):** `backend/entrypoint.sh` runs
  `manage.py check --tag production --fail-level ERROR` (including the
  capability-map check) before `exec` when `APP_ENV=production` **or**
  `DJANGO_SETTINGS_MODULE=config.settings.production`; production settings force
  `APP_ENV="production"` and non-console email. `APP_SERVICE_ROLE` (`app`/
  `importer`; settings default `backend` for direct runs) exempts only
  `importer` from the media marker/writability checks (`E010`/`E012`); every
  other production check runs for all roles, and unset/empty/unknown/
  case-variant roles fail closed. `make check-production`
  runs the production-tagged and `check --deploy --fail-level ERROR` checks
  against a synthetic CI-only environment and is called by `make ci` and CI.
- **S24 backup/restore (ADR 0030):** `scripts/backup.sh` (non-destructive,
  timestamped dump + media manifest + row-count summary + optional media tar +
  sha256 bundle manifest), `scripts/restore.sh` (named empty target database,
  `--force` confirmation for non-empty, never drops), `scripts/restore_test.sh`
  (disposable scratch database, drops only that scratch DB). `PYTHON_BIN`
  defaults to `backend/.venv/bin/python` when executable, else `python3`;
  `DB_MODE=compose` runs database tools in `COMPOSE_DB_SERVICE` and management
  commands through `COMPOSE_BACKEND_SERVICE`
  (`docker compose run --rm --no-deps -T` with the service environment and
  temporary host path bind mounts; host stdlib Python still required, no host
  backend venv required), while `MANAGE_CMD` overrides both modes on the host
  and `COMPOSE_BACKEND_SERVICE` is validated. `make backup` and
  `make restore-test` are the Make entry points; local real PostgreSQL S24
  backup/restore verification was observed. The CI `backup-restore` job runs
  against `postgres:17.4-alpine` with matching PostgreSQL 17 client tools,
  migrates, runs `seed_demo` (fictional data + media fixture), then `make
  backup`, `make restore-test` and `make test-s24` with
  `S24_REAL_POSTGRES_RESTORE=1`, uploading the backup bundle artifact; it
  succeeded in observed GitHub CI runs #21 (head `deda1b1`), #24 and #25
  (head `2d88a58`, all 9 jobs success).
- **S22 Compose (ADR 0033; ClamAV removal ADR 0042):** `make compose-check` and
  `make test-infra` run the S22 render/hardening tests for `compose.yaml` (no
  published ports, no privileged/host network/Docker socket, non-root/read-only/
  cap_drop/no-new-privileges/healthchecks/limits, explicit `APP_SERVICE_ROLE` per
  backend service). Compose ships no ClamAV service/profile/volume and therefore no
  ClamAV `cap_add`, `CLAMAV_NO_FRESHCLAMD`, `/var/log/clamav` tmpfs or
  `clamdcheck.sh`; operators may point `SCAN_BACKEND=clamav` at an optional external
  daemon with an explicit non-default `CLAMAV_HOST`. CI runs both in `compose-check`
  and builds the images with `make build-images`; the default `integration` job runs
  `SCAN_BACKEND=eicar_stub` while the separate optional `clamav-integration` job pins
  `clamav/clamav:1.4.7`, uses `clamdcheck.sh` and sets `REQUIRE_CLAMAV=1`.

## Data protection defaults and limitations (plan §11/§14.2)

Defaults:

- Treat the home address, uploaded photos/documents and notes as private; collect
  only what the application needs. There is no public sharing or open
  registration.
- External partners (builder/viewer) access only through explicit project
  membership, capability checks and per-member flags, with `INTERNAL_ONLY_FIELDS`
  and price-field redaction enforced by the visibility guard and response tests.
- Project archive is read-only and reversible; rejected options, audit rows and
  issued schedule revisions are never hard-deleted or rewritten; users are
  deactivated/anonymised rather than deleted, preserving history.
- Audit events are retained for the life of the project; security events go to
  the separate accounts security-event store (purged per
  `SECURITY_EVENT_RETENTION_DAYS`, default 180 days). Backups, media-byte copies,
  offsite/retention, key custody and periodic restore tests are operator
  responsibilities — see [`BACKUP_AND_RECOVERY.md`](BACKUP_AND_RECOVERY.md),
  [`DEPLOYMENT.md`](DEPLOYMENT.md) and [`OPERATIONS.md`](OPERATIONS.md).

Limitations and follow-ups recorded honestly:

- **Residual Debian 12 base-image advisories (reviewed 2026-12-16):** after
  refreshing to `python:3.13.18-slim-bookworm` and
  `node:24.24.0-bookworm-slim`, applying Debian security upgrades at image
  build time, and removing unused runtime tooling (pip/ensurepip, npm/corepack),
  13 distinct high/critical Debian 12 advisories remain because Trivy reports
  no fixed upstream bookworm package yet (`CVE-2023-45853`, `CVE-2025-7458`
  critical; `CVE-2025-69720`, `CVE-2026-11822`, `CVE-2026-11824`,
  `CVE-2026-119373`, `CVE-2026-119379`, `CVE-2026-119586`, `CVE-2026-16742`,
  `CVE-2026-41992`, `CVE-2026-54369`, `CVE-2026-91094`, `CVE-2026-9538`).
  Each is allowlisted individually in `docs/security-allowlist.md` with the
  package/image scope, mitigation and expiry 2027-01-15; images run non-root,
  read-only and without package managers in the runtime. Rebuild and remove the
  rows when Debian publishes fixes.
- **djangorestframework advisories resolved (2026-12-16):** `djangorestframework`
  was upgraded from 3.16.1 to 3.18.3 in `backend/pyproject.toml` and
  `backend/uv.lock`; `pip-audit` and Trivy filesystem scans now report 0
  findings and the allowlist rows were removed. The regenerated OpenAPI schema
  adds `default: true` on the read-only `is_exclusive` field
  (`backend/openapi.yaml`, `frontend/src/lib/api/schema.d.ts`).
- **Optional external ClamAV status (updated 2026-12-18, ADR 0042):** Compose ships no
  ClamAV service/profile/volume and no `clamdcheck.sh`; the `clamav/clamav:1.4.7` image
  (the `1.4.2` tag is absent on Docker Hub) remains the pinned optional daemon image.
  Production defaults to explicit `SCAN_BACKEND=none` (mandatory image validation and
  sandbox decode still apply); `clamav` is optional, requires an explicit non-default
  `CLAMAV_HOST`, and fails closed on an unavailable/failing scanner or EICAR without
  falling back to `none`. Unit/e2e default stacks explicitly use `eicar_stub`. The
  default CI `integration` job uses `SCAN_BACKEND=eicar_stub` and has no ClamAV service;
  the separate optional `clamav-integration` job pins `clamav/clamav:1.4.7` with
  `clamdcheck.sh` and sets `REQUIRE_CLAMAV=1` so `test_s12_clamav_integration_eicar`
  fails (not skips) when the real scanner is required. Historical Phase 15 local
  verification (2026-12-16) passed the pinned image healthcheck and an EICAR scan.
  Operators who deploy an external daemon must verify it before relying on it (see
  `docs/BLOCKERS.md` and `docs/HANDOVER.md`).
- **PostgreSQL-only (ADR 0041 decision 4):** local tests use `make test-db-up` and `make ci` runs on real PostgreSQL 17.4; the ADR 0005 SQLite fallback is closed for consolidation. CI `test-backend`/`integration` run against PostgreSQL 17.4 only (Redis removed on Phase 5 GO, ADR 0046).
- **No FX conversion:** foreign-currency prices are shown, excluded from totals
  and counted in `foreign_currency_prices`. URL import (`FEATURE_URL_IMPORT`) is
  off by default and remains an operator enablement decision after network
  isolation review.
- **Scanner scope limits:** gitleaks scans the working tree (not full git
  history); semgrep uses the committed local ruleset rather than a registry
  pack; npm audit covers production dependencies only; pip-audit reports no
  severity so findings are failed closed as high; Trivy image scans require the
  images to be built (locally skipped with a clear message when absent; CI
  builds them and does not skip).
- No telemetry is enabled and no third-party calls are made by the application;
  URL import is the sole off-by-default exception when explicitly enabled by an
  operator under its SSRF-safe client.

---


## Phase 10 implementation notes (ADR 0023)

- S03: allocation `category`/`room` FKs use `ProjectScopedPrimaryKeyRelatedField` and are re-validated same-project + non-archived in the service inside `transaction.atomic()`; cross-project and archived targets → 400 (`test_s03_cross_project_and_archived_targets_400`).
- S04: permission matrix extended with the 4 budget routes (`budget/`, `budget/allocations/` GET+POST, `budget/allocations/{id}/` PATCH) × owner/editor/builder/viewer/anonymous/non-member/revoked/expired; `budget.view` gates reads (owner/editor, or external with `can_view_budget`), `budget.manage` gates writes (owner only).
- S05: external members without `can_view_budget` get 403 on the summary and allocations list; with it they get 200 regardless of `prices.view` (B7), with allocation `notes` stripped (`INTERNAL_ONLY_FIELDS`); editor PATCH → 403. Visibility guard classifies the new fields (`amount`/`contingency_amount`/`foreign_currency_prices` already classified; `budget` dashboard key and `unpriced_requirements` added to `PRICE_FIELDS`).
- S15: allocation notes are stored/returned as inert text (`test_s15_allocation_notes_inert_text`); audit metadata for `budget.allocation_changed` carries ids/scope/old/new amounts only — never notes (B8).
- Currency lock: creating the first allocation activates the existing project currency/basis lock (`project_currency_locked` probes `budgets.BudgetAllocation`); covered by `test_currency_lock_after_first_allocation`.


## Phase 14 implementation notes (ADR 0027)

- S25 — `apps/imports/safe_http.py` uses stdlib `http.client` with keyword-only test seams (default path uses the real verifying context); validation runs inside the socket-creation hook (`_PinnedConnection.connect`), resolving once, validating ALL answers (full IANA special-purpose deny prefixes + `is_global`/`is_reserved`; mapped/NAT64/6to4/Teredo/CGNAT/benchmarking/documentation/metadata/ORCHIDv2/DETs/AS112/AMT/SRv6), and connecting only to the validated sockaddr (no check-then-connect/rebinding window). TLS verifies against the original IDNA hostname while the socket uses the validated IP; any injected `ssl_context` must require cert + hostname verification and TLS ≥ 1.2. Redirects ≤3 each fully revalidated (including redirects to hostnames resolving private), https→http downgrade rejected, meta-refresh never followed.
- S25 deadline and response limits (expert-review fixes 2026-12-16; Phase 5 review 2026-12-18): ONE monotonic deadline covers DNS resolution (resolver runs in a bounded daemon-thread pool with a process-wide semaphore `MAX_CONCURRENT_DNS_LOOKUPS=4`, waited on only for the remaining deadline and abandoned on expiry because blocking `getaddrinfo` is not cancellable; slots are held until returned and new lookups fail fast when saturated; errors → `dns_failure`, expiry → `timeout`), connect (remaining timeout + post-check), TLS handshake (default path uses `do_handshake_on_connect=False` + non-blocking `do_handshake()` with `select()` bounded by remaining; test seam gets a deadline-aware `_DeadlineSocket` proxy and before/after checks), send, headers and body via `_DeadlineSocket`. 2 MiB streaming cap (declared Content-Length is only an upper bound; malformed ignored); `text/html`/`application/xhtml+xml` only; no cookies/auth/proxy; ALL `Content-Encoding` header occurrences are checked with `get_all()` and any non-empty non-`identity` value (e.g. duplicate `identity` + `gzip`) is refused as `unsupported_encoding` without decompression. Table-driven `test_s25_*` tests (`apps/imports/tests/test_s25_safe_http.py`, **142 passed**) cover hostile URL/IP forms incl. newly added IANA rows (`2001:20::1`, `2001:30::1`, `2001:1::1`, `2001:3::1`, `2001:4:112::1`, `5f00::1`, `2620:4f:8000::1`, `192.31.196.1`, `192.52.193.1`, `192.175.48.1`), mixed/rebinding resolvers, redirects + hostname-resolving-private redirect, TLS hostname mismatch, default verifying-context path + IDNA `server_hostname`, slow/blocked DNS deadlines, repeated-timeout resolver-thread bounding, slow TLS handshake in the injected seam and the production default path (non-blocking handshake loop through `select` bounded by the deadline, aborting as `timeout` and closing both wrapped and raw sockets), slow headers/body/chunked drip, lying Content-Length, oversized headers, duplicate Content-Encoding, content-type allowlist and gzip bomb — with no real DNS/network (socketpair + injected seams).
- URL syntax blocked before DNS: non-http(s), userinfo, scheme-default ports only (80/443), whitespace/control/CRLF/backslash, trailing dot/empty labels/underscores/zone ids, `localhost`/`*.localhost`, single-label internal names, all-numeric/hex/octal/shorthand IP forms; canonical IP literals validated directly. Special-purpose deny lists mirror the IANA IPv4/IPv6 registries (incl. the full `2001::/23` block) and are asserted alongside `is_global`/`is_reserved`.
- S26 — `ImportJob.result` is suggestion-only; extraction (`apps/imports/extraction.py`) strips tags, caps lengths aligned with ProductOption API/frontend limits (name/manufacturer/sku 200, gtin/barcode 64, description 500), tolerates malformed JSON-LD, keeps prices as untrusted strings (JSON numbers parsed with `parse_float=str`/`parse_int=str`), never fetches sub-resources and only allows http(s) OG image URLs. `test_s26_*` tests (`backend/tests/security/test_s26_url_import.py`, **54 passed**; `apps/imports/tests/test_extraction.py`, **11 passed**) pin: no ProductOption/Offer/OfferPrice/Decision created or changed, external result redaction, actor matrix (builder/viewer 403, anonymous 401, non-member/revoked/expired 404), cross-project detail rejection (job of another project fetched under a wrong project URL → generic 404 with no leak; own project → 200; non-member of the job's project denied under both URLs), feature-off fail-closed ordering (repeated 404 never 429; archived project 404 before 409; feature-on archived still 409), POST throttle 20/hour with GET detail unthrottled, extraction boundary lengths, worker membership/flag rechecks before and after fetch, sanitised error taxonomy, and `import.requested` audit ids-only (no URL/query).
- S22 extension — `compose.yaml` adds `worker-imports` (profile `imports`, queue `imports`, private + egress networks, no media volume, no ports, hardened non-root) and pins the default worker to `-Q celery`; `x-backend-env` now carries `FEATURE_URL_IMPORT` (`${FEATURE_URL_IMPORT:-false}`), `URL_IMPORT_MAX_BYTES` (`2097152`) and `URL_IMPORT_TIMEOUT_SECONDS` (`10`) inherited by backend/worker/worker-imports/beat; `deploy/examples/env.production.example` + `.env.example` document them and `compose.dev.yaml` has a matching `worker-imports` override with no media volume. `tests/infra/test_compose_render.py` (**3 passed**) asserts env interpolation defaults, profile/queue/network invariants, no ports/media volume, hardening and the dev override. `CELERY_TASK_ROUTES` routes `apps.imports.tasks.*` to `imports`; task limits soft 30 s / hard 40 s.
- Capability/visibility: `catalog.write` gates both POST and GET (no new capability); feature-off gate runs after membership/capability and before the archived-project 409 and throttles, preserving anonymous 401 / non-member 404 / builder-viewer 403; S04 permission matrix extended with the two imports routes (feature enabled in matrix only; feature-off policy tested separately). Nested `price`/`price_currency` suggestion keys are classified in `PRICE_FIELDS` and `result` is redacted for external/missing member context. `.importlinter` keeps `phase14-layers` with `apps.imports` at layer 5 plus added `forbidden` contract `phase14-imports-independence` (requirements/suppliers must not import imports) — `make layers`: 2 kept, 0 broken. `imports` never imports products.
- S25 gate result: every S25 row passes with the stdlib client, so the escape rule was not invoked; routes are registered and the feature remains off by default. Final pre-commit polish 2026-12-16 (two regression tests added, no production change): `make ci` PASS exit 0 (backend **1657 passed + 7 skipped**, frontend **133 passed**, infra **3 passed**; lint/types/layers/schema-check/compose-check clean); targeted imports + S26 **206 passed** (S25 141, extraction 11, S26 54); `make layers` 2 kept, 0 broken; `makemigrations --check --dry-run` clean; no commit/tag/push (pending orchestrator gate); GitHub-green not claimed.


- Phase 11 (ADR 0024) implements S17 (revision part), S18 (revision part), S19, S05 (shared/price download rules):
  - S17 — `test_s17_idempotent_issue_replay_conflict_missing` (`apps/exports/tests/test_exports.py`): replay returns the same revision, changed body -> 409 `idempotency_conflict`, missing key -> 400; on_commit enqueue fires once (no second generation on replay).
  - S18 — `test_s18_immutable_columns_rejected_mutable_allowed`: vendor-branched trigger rejects updates to snapshot/sha256/number/include_prices/issued_at/shared_with_external/project/issued_by on PostgreSQL and SQLite; worker columns remain mutable.
  - S19 — `test_s19_formula_cells_neutralised_numeric_untouched` + `test_s19_csv_writer_only_in_exports_helper`: every string cell passes `csv_safe()`; Decimal/int cells stay numeric; `csv.writer` appears only in `apps/exports/csv_writer.py`.
  - S05 — `test_s05_external_download_matrix`: external members see only shared revisions (priced ones only with `prices.view`), hidden -> 404, `notes` stripped, snapshot never serialised; `include_prices` classified in `PRICE_FIELDS`.
  - Downloads are authorised per request on the exports endpoints only; `schedule_export` assets are invisible on all media routes (`media.visible_to` excludes the kind) and the upload rejection of that kind is unchanged. Exports throttle (30/hour) covers issue/downloads/reports (429 tested). Historical Phase 11 note (superseded by consolidation Phase 1A/ADR 0042): the former ReportLab PDF generator escaped all user text and stored only a sanitised code on generation failure; ReportLab/pypdf and PDF generation were removed and revisions now generate CSV only.

## Phase 7 implementation notes (ADR 0020)

- Visits are internal-only (§5.2): reads require `internal.view`, writes `catalog.write`; external builder/viewer members get 403 capability-first on every visit/action route and no visit data (S05). `internal_notes` was already classified in `INTERNAL_ONLY_FIELDS`; the S05 guard passes unchanged.
- S03: supplier/branch FKs and requirement/option M2M links are service-validated same-project + non-archived inside `transaction.atomic()` (serializer scoping alone is never trusted); branch must belong to the visit's supplier; cross-project and archived-parent links rejected by test.
- S04: permission matrix extended with every visit/action route (11 routes × owner/editor/builder/viewer/anonymous/non-member/revoked/expired).
- S15: visit notes and action descriptions are stored as inert text (JSON responses, never HTML); audit metadata carries ids only — never notes/descriptions.
- Completion: `complete` sets `completed_at`/`completed_by` under a `select_for_update` row lock; double-complete 409; actions immutable once the visit is archived; completed actions cannot be edited.
- Media: `supplier_visit` target hook is internal-member AND non-archived (fail-closed for externals, suppliers precedent).

## Phase 6 implementation notes (ADR 0019)

- **Capability map (B1):** options/offers/comparison list+retrieve = `project.view` with `visible_to` filtering; all writes/status/preferred/archive/restore = `catalog.write`; price-history list = `prices.view`; price create = `catalog.write`. Capability is checked before queryset visibility, so an external member without `prices.view` gets 403 on the price list, while one with `prices.view` on a hidden option gets 404. An external member WITH `prices.view` still gets 403 on price CREATE (S05 assertion, review MINOR 8).
- **External 404 rule (BLOCKING 3):** offers/prices list existence is checked against `selectors.visible_to(...)`, so a hidden option/offer returns 404 — indistinguishable from a nonexistent UUID — never 200-empty. External visibility: approved, non-draft, non-archived options whose requirement is `EXTERNAL_VISIBLE`; only the preferred offer (and its prices) is visible.
- **Comparison redaction (MAJOR 5):** without `prices.view` the price block is omitted AND the price-status signals are neutral — every `unpriced` is `False` and `foreign_currency_prices` is 0 — so priced/foreign/unpriced options are indistinguishable. `internal_notes` is redacted on options/offers for external members (serializer mixin + visibility guard classification).
- **S02/S03:** cross-project option/offer/price access 404; foreign supplier/branch/requirement/preferred-offer FKs rejected 400 (project-scoped fields + service same-project checks); archived parents rejected.
- **S04:** permission matrix extended to every Phase 6 route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired.
- **S05:** external redaction + price gating tests (`test_s05_external_redaction_and_price_gating`, `test_s05_comparison_external_404_when_requirement_not_visible`, `test_s05_comparison_price_status_neutral_without_prices_view`); visibility guard classifies the new price/notes fields.
- **S15:** XSS payloads in every option/offer/price text field stored/returned inert; `product_url` http(s)-only (never fetched), rendered with `rel="noopener noreferrer"`.
- **Draft guard (MAJOR 4):** PATCH cannot complete a draft or draft a non-draft (400) until Phase 13 — no status change is possible on drafts.
- Audit metadata holds ids/enums/amounts only; the status-transition reason lives only on `OptionStatusEvent`, never in audit metadata.

## Phase 5 implementation notes (ADR 0018)

- Capability-first 403 (ADR-2): every supplier/branch route requires `internal.view` (reads) or `catalog.write` (writes); external members (builder/viewer) get 403 and never supplier data. The frontend mirrors this as usability only — the shell Suppliers link, directory and detail render only with `internal.view`, write actions only with `catalog.write`, and supplier queries are disabled without it — backend remains the authority.
- S15/XSS: supplier/branch user text (names, contact details, notes) is rendered as text (no `dangerouslySetInnerHTML`); `website` is validated http(s)-only server-side and in the zod schema, and the UI renders it as a link only when `safeHttpUrl()` accepts http(s), always with `rel="noopener noreferrer"` — non-http(s) values stay plain text and are never an `href`.
- Media: the `supplier` asset target visibility hook fails closed for external members and archived suppliers (ADR-7); the files library only offers supplier linking to `internal.view` holders.
- S04 permission matrix covers every supplier/branch route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired (backend slice).

## Phase 3 implementation notes (ADR 0016)

- S03 — cross-project room/category FKs rejected on create/PATCH (400), cross-project detail 404, archived FK targets rejected; plain-PK scan (`test_s03_no_plain_pk_field_on_project_owned_relation`) covers the new serializers (`ProjectScopedPrimaryKeyRelatedField` on requirement room/category and status-event requirement).
- S05 — external builder/viewer (including `prices.view` holders) never receive `internal_notes` or `estimated_unit_cost` on requirements (list + detail, ADR-4) nor room `internal_notes`; invisible requirements are absent from lists and 404 on detail, with `on_hold` following `status_before_pause` ∈ `EXTERNAL_VISIBLE`; dashboard counts use the same visibility and omit recent audit events without `audit.view` (ADR-6). Guard test `test_s05_every_price_or_notes_field_is_classified` covers the new fields.
- S15 — XSS payloads in room/requirement name, description, internal_notes, level and transition reason are stored and returned as inert JSON text (frontend renders user text as text, no raw HTML).
- S04 — permission matrix extended to every Phase 3 route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired; capability-before-visibility (403 for writes lacking capability, 404 for reads of invisible objects) documented per ADR-2. S01 public set unchanged; S02 covered by the matrix anonymous cases.

## Phase 2 implementation notes (ADR 0015)

- **Error policy (§5.3):** anonymous → 401 `unauthenticated`; no active membership, wrong project, or hidden-from-role → 404 `not_found`; visible but lacking the declared capability → 403 `permission_denied`. Malformed UUIDs → 404 envelope, never 500.
- **Membership is read from the DB on every request** (never cached in the session), so revoke/expiry denies the very next request (S10).
- **Public set (§5.3)** now also includes the invitation endpoints: `GET /api/v1/invitations/{token}/` (masked preview) and `POST /api/v1/invitations/{token}/accept/` (CSRF-enforced, throttled). Everything else requires authentication.
- Implemented register items and their tests:
  - S01 — `test_s01_public_endpoint_set_exact`, `test_s01_anon_401_envelope_on_non_public` (`backend/apps/accounts/tests/test_auth_flow.py`).
  - S02 — `test_s02_nonmember_cannot_read_or_change_project` (`backend/apps/projects/tests/test_projects.py`).
  - S03 — `test_s03_cross_project_member_and_invitation_ids_404` (`test_projects.py`); `test_s03_no_plain_pk_field_on_project_owned_relation` (`backend/tests/security/test_visibility_guard.py`).
  - S04 — `test_s04_permission_matrix` and companions (`backend/tests/security/test_permission_matrix.py`): every Phase 2 route × owner/editor/builder/viewer/anonymous/non-member/revoked/expired.
  - S05 — `test_s05_every_price_or_notes_field_is_classified` (`test_visibility_guard.py`); `test_s05_project_list_redacts_external`, `test_s05_project_list_owner_sees_tax_rate` (`backend/tests/security/test_s05_response_redaction.py`). External members never receive `internal_notes`, `default_tax_rate`, or `created_by`.
  - S06 (accept) — `test_s06_accept_requires_csrf` (`backend/apps/projects/tests/test_invitations.py`).
  - S09 — `test_s09_preview_masked_and_single_use_accept_new_user`, `test_s09_expired_and_revoked_tokens_fail` (`test_invitations.py`): tokens single-use, expiring, SHA-256 hashed at rest, shown once.
  - S10 — `test_s10_revoke_and_expiry_deny_next_request` (`test_projects.py`).
  - S18 — `test_s18_audit_rows_cannot_be_updated_or_deleted` (`test_projects.py`): append-only trigger raises on UPDATE/DELETE (PostgreSQL + SQLite).
- Audit metadata guard: recursive validation rejects forbidden key parts and email/URL-shaped string values; metadata holds ids/enums/amounts only.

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

## Phase 8 implementation notes (ADR 0021)

- Decisions are internal-only: list/create/actions/timeline require `internal.view` / `decisions.propose` / `decisions.approve` (approve+revoke = `decisions.approve`, decline = `decisions.propose`); external members get 403 capability-first and the frontend fires no decisions query for them (S05 `test_s05_decisions_never_visible_to_external`).
- Comments: POST `visibility=internal` requires `internal.view`, `visibility=shared` requires `comments.write_shared` (viewer has neither → 403); external reads return shared comments only on visible targets (hidden target → 404) (S05 `test_s05_shared_comments_only_for_external`).
- Concurrency (S16): approve locks requirement → decision → option; partial uniques guarantee one approved per exclusive requirement and one active decision per (requirement, option). `test_s16_concurrent_approvals_leave_one_approved` (transaction=True, barrier threads) proves the invariant; the same-decision race is PostgreSQL/CI-backed (skipped on SQLite, which has no `select_for_update`).
- Audit: `decision.proposed|approved|declined|revoked|superseded` and `comment.created` carry ids/enums only — never note/body/reason text (S15). The original approver of a superseded decision is preserved in the `decision.superseded` metadata (`original_decided_by`).
- Archive guards: requirement archive 409 while a proposed/approved decision exists; option archive likewise; `allow_multiple_selections` immutable once any decision exists (400). `decision_in_use` is a registry seam defaulting False (Phase 9 registers the real order-line check); a fake guard in tests proves approve-supersede and revoke fail 409 `decision_in_use` with no state change.

## Phase 13 implementation notes (ADR 0026)

- Completion is a write gated by `catalog.write`; `ProjectScopedViewSet.initial` checks capability before object visibility, so external builder/viewer gets 403 on a hidden draft (ordering pinned in products tests and the S04 matrix). Non-member/revoked/expired get 404, anonymous 401. `CompleteOptionSerializer.requirement` is a `ProjectScopedPrimaryKeyRelatedField` (project-scoped, archived-filtered) and `complete_option()` re-verifies `_verify_requirement()` + non-blank name inside `transaction.atomic()` under an option row lock (S03). Audit `option.completed` metadata is `{}` — ids only, never barcode/notes.
- External draft visibility (S05): `?is_draft=true` returns an empty list for externals; draft retrieve is 404; draft complete is capability-first 403. The S05 full sweep now includes a `SENTINEL-DRAFT-OPTION` in ALWAYS_ABSENT, an `options/?is_draft=true` route (200, empty), draft detail (404), and a complete verb in the write sweep; owner positive control lists the draft. S04 matrix adds the complete route × 8 actors.
- Unassigned media filter: `MediaAssetFilterSet.unassigned` is applied to `selectors.visible_to(member, MediaAsset)` and excludes assets present in `AssetLink` for visible assets, so external visibility (`_external_asset_visible`), `schedule_export` exclusion and deleted exclusion compose. Media (layer 4) imports no higher layer (layers contract kept); external subset tested (S05); query count bounded.
- Frontend: `Permissions-Policy: camera=(self)` added in `src/proxy.ts` (unit-tested). Scanner feature-detects native `BarcodeDetector`, lazily imports `barcode-detector` only as fallback (MIT; ADR 0026), restricts formats to EAN-8/EAN-13/UPC-A/UPC-E/Code-128, requests camera only on Scan tap, stops tracks on stop/unmount, and always keeps manual entry (validated by `isValidBarcode()` GTIN rules). Upload retry preserves File+values and reuses `uploadAssetXhr` with the saved draft id; no IndexedDB offline queue and no invented Idempotency-Key; ambiguous create failures direct the user to the draft list / Files library (unassigned). Capture route/nav gated on `catalog.write` (external forbidden, no capture-specific queries); upload controls additionally need `media.upload`.

## Phase 12 implementation notes (ADR 0025)

- S05 full sweep (`backend/tests/security/test_s05_full_sweep.py`): builder/viewer x all 8 flag combinations (`can_view_prices`/`can_view_budget`/`can_view_orders`) against one rich fixture — per-flag statuses and response-body sentinel absence across the full enumerated GET family list: projects list, project detail, members list, member detail, invitations list/detail (403), audit-events list/detail (403), rooms/room detail, categories/category detail, requirements/requirement detail/candidate requirement (404)/history (403), options/approved/rejected (404)/candidate (404), offers, prices (403 without `prices.view`), comparison, suppliers list/detail (403), visits (403), decisions (403), comments, assets list/shared detail/shared content and internal asset detail/content (404), dashboard, budget/allocations (403 without `budget.view`), orders/order/approved-items/deliveries (403 without `orders.view`), schedule revisions list/shared unpriced/shared priced (404 without `prices.view`)/unshared (404)/priced PDF and CSV (404 without `prices.view`), and budget-summary/requirements/comparison reports (403 capability-first). Deliberate exception: `issued_by_name` is shareable document attribution on shared revisions/PDFs (ADR 0025 addendum; pinned by `test_s05_issued_by_name_is_shareable_document_attribution`). Verb sweep proves viewer strictly read-only and builder cannot approve/decline/propose, reject options, or write catalog/orders/budget/members/invitations (shared comments remain builder-only); mutation counts cover membership, invitation, product, offer, supplier, comment, media, revision and audit rows in addition to rooms/requirements/decisions/orders/budgets. S04 matrix unchanged (no new routes) and re-verified.
- Membership expiry (S10): expired memberships are denied on the next request (active-membership check reads the DB every request); the daily `note_expired_memberships` task writes `membership.expired_noted` once per expired membership (`expired_noted_at` dedupe, system actor, ids/enums only in audit metadata).
- Member-list redaction: external members never receive `user`/`user_email`/`display_name` in `MembershipSerializer` output (ADR 0025); the serializer fails closed when member context is absent or from another project, and the invitation-accept path passes the new membership explicitly; invitations remain `members.manage`-only.
- Last-owner invariant: finite owner expiry, demotion and revocation require another non-expiring owner (409), so staggered expiries cannot orphan a project. `change_member`, `revoke_member` and `accept_invitation` lock the project row (and target membership where applicable) before the guard so concurrent owner changes serialize (S16 two-thread tests, PostgreSQL CI; skipped on SQLite).

## Consolidation Phase 2 implementation notes (ADR 0043)

- **S27 trusted-proxy model:** `TRUSTED_PROXY_CIDRS` (default empty = trust none) and `apps/core/trusted_proxy.py` first in `MIDDLEWARE`. Untrusted peers and `ALLOW_DIRECT_EXPOSURE=true` have all forwarded headers stripped and `client_ip=REMOTE_ADDR`; trusted peers walk `X-Forwarded-For` right-to-left skipping trusted CIDRs (malformed fails closed to peer), accept only exact `http`/`https` `X-Forwarded-Proto`, and always strip `X-Forwarded-Host`/`Port`/`Prefix`, `Forwarded`, `X-Real-IP`. Malformed/wildcard CIDRs are ignored with `core.W001`. `request.client_ip` feeds DRF trusted throttle classes, account IP throttles (`get_client_ip()`) and safe `is_secure()`; no IP storage field was added (D-07).
- **NO-GO spike and exposure rule:** Next.js 16.5.1 exposes no TCP peer/socket to route handlers (`NextRequest` probe `ip: null, socket: null`; adapter leaves `// ip` unset), so the Node hop never forwards inbound `X-Forwarded-For` (fixed `PUBLIC_APP_URL` proto/host only). `APP_BIND` defaults to `127.0.0.1`; non-loopback bind fails production `core.E013` unless `ALLOW_DIRECT_EXPOSURE=true`, which forces trust-nothing mode. `compose.yaml` remains unpublished in Phase 2 and wires the exposure/CIDR env; see [`NETWORKING.md`](NETWORKING.md).
- **Tests:** `backend/tests/security/test_s27_trusted_proxy.py` (25 tests, including real-socket IPv4/IPv6 spoof and distinct-bucket checks with explicit low test rates), `test_s23_production_startup.py` (E013/entrypoint/W001), `test_compose_render.py` (loopback default/env wiring/no Phase 2 port), frontend Node-hop stripping tests.

## Consolidation Phase 1 implementation notes (ADR 0042)

- **Image-only uploads (1A/1B, S28):** magic-byte allowlist JPEG/PNG/WebP only; PDF/SVG/HEIC/HTML/archives rejected (415), extension/declared-type mismatch rejected (400), missing/generic `application/octet-stream` relies on magic bytes, animated/multi-frame WebP and JPEG trailing data (after EOI) rejected, truncated/corrupt headers rejected at upload. `ALLOWED_UPLOAD_TYPES` defaults to the narrow `image/jpeg,image/png,image/webp` list.
- **Sandboxed decode (S29):** `apps/media/sandbox.py` spawns `sandbox_decode.py` with a minimal environment (no Django settings/secrets), memory/CPU rlimits, pixel cap and a wall timeout; the child rejects multi-frame/animated and pixel-limit violations, re-encodes without EXIF/GPS and writes original/display/thumb outputs. Timeouts/non-zero exits/malformed output map to `invalid_image`. A semaphore caps decode concurrency (`UPLOAD_DECODE_CONCURRENCY`, default 2).
- **Scanner seam (S31, amends S12):** `SCAN_BACKEND` accepts explicit `none` (base production default; one startup log line; mandatory validation/sandbox decode still apply and asset records `scan_backend=none`), optional external `clamav` (fails closed on outage/EICAR, never silent falls back, requires explicit non-default `CLAMAV_HOST` in production) and `eicar_stub` (dev/test/e2e only; rejected by production E011). The effective backend is stored on `MediaAsset.scan_backend` (read-only, blank for legacy) and upload audit metadata. No bundled ClamAV service/profile/volume; CI has a separated optional `clamav-integration` job.
- **Serving headers (S30):** media content responses and export CSV/report/legacy PDF downloads set stored content type, `X-Content-Type-Options: nosniff`, CSP sandbox, `Cross-Origin-Resource-Policy: same-origin`, server-generated `Content-Disposition` (inline images, attachment CSV/legacy PDF), `Cache-Control: private, no-cache` and safe 304 headers; `text/html` and `image/svg+xml` are never served.
- **Legacy PDF expand/contract (1A):** `ScheduleRevision.pdf_asset` remains nullable and unexposed; new revisions generate CSV only; legacy PDF route is a read-only attachment download when the asset exists; `report_legacy_pdfs` lists legacy references without deleting; purge keeps protecting `pdf_asset` references. ReportLab/pypdf removed from dependencies.


## Consolidation Phase 3A/3B security notes (ADR 0044, S32–S36)

- **Base images and measured Trivy evidence (S36):** Debian 13 (`trixie`) tags
  were verified available and digest-pinned in both Dockerfiles
  (`python:3.13.18-slim-trixie@sha256:168d3a5d…`,
  `node:24.24.0-trixie-slim@sha256:dba4ec11…`), the uv builder image is
  digest-pinned and `apt-get upgrade -y` is retained. OCI labels are present in
  the runtime images. Measured Trivy 0.77.0 scans of the built images (observed
  2026-12-18): backend and frontend each 0 critical; 13 unique high findings
  with no fixed Debian 13 package (ncurses/libtinfo6, libsqlite3-0,
  libsystemd0/libudev1, libacl1, util-linux packages, dpkg, perl-base), all
  narrowly allowlisted in `docs/security-allowlist.md` until 2027-01-15 with
  reasons. The previous bookworm advisory rows were replaced by this measured
  set; third-party Compose images (`postgres`, `redis`, `mailpit`) are
  tag+digest pinned and Dependabot covers actions/docker/npm/uv.
- **Release supply chain (S35):** `.github/workflows/release.yml` accepts only
  new `v*.*.*` tag pushes; manual `workflow_dispatch` requires an explicit
  validated `version` input (default `v1.0.0-rc2`) and is dry-run only (no
  push/sign/upload/release). Legacy `phase-15` and `v1.0.0-rc1` and invalid
  versions are rejected by script-level `VERSION` validation in every
  `release-*` wrapper (not only the workflow). Every step calls a Make wrapper
  only; `release-login` authenticates GHCR before push and pipes the token via
  `--password-stdin` without ever printing it. One buildx build (`--load
  --iidfile`) produces a single image ID recorded in `build-evidence.env`; the
  Trivy scan and allowlist gate run on that exact image ID with evidence in
  `scan-evidence.env`; `release-push` pushes without rebuilding and refuses
  unless scan evidence matches the pushed digests (recorded in `digests.env`).
  CycloneDX SBOM and SLSA provenance attestations are attached to the pushed
  digest and fail closed in release mode (local mode warns/skips); keyless
  cosign sign/verify operate by digest and are pinned to the expected GitHub
  Actions certificate identity/issuer. `release.sh verify` parses the
  `release.py` JSON result and requires `status=verified` with
  `by_digest=true` in release mode; malformed, skipped or unverified results
  fail closed, as do a missing tool, non-digest reference, unauthorized
  identity or timeout. The clean `skipped` result is accepted only in local
  mode when the helper exits 0, never in the release job. Raw scanner report
  dirs (`security-reports/release/.raw-*`)
  are trap-removed on every exit path (including scan failure) and only
  sanitized summaries/findings/SBOM artifacts are uploaded — never raw scanner
  output or push logs. Release assets are `compose.yaml` + `.env.example` +
  `README.md`. Static/mocked `test_s35_*` tests run offline.
- **Bootstrap admin and forced change (S32):** generated per-deployment admin
  credentials are local-only (`/data/secrets/bootstrap/admin-credentials.txt`,
  0700/0600, atomic create, never logged/overwritten/committed); no setup HTTP
  endpoint (S01 unchanged); `must_change_password` restricts every non-allowed
  API route with 403 `password_change_required`; change clears the flag,
  increments the session epoch and consumes the credentials file. Named
  `test_s32_*` tests plus `test_s04_password_change_required_*` cover every
  owner/editor/builder/viewer/anonymous/non-member/revoked/expired actor.
- **Secrets (S33):** env wins; validated `_FILE` (0600; missing/empty/unreadable/
  insecure fails closed naming variable+path, read once, never logged); otherwise
  `/data/secrets/secret_key` is generated before production checks by the
  stdlib-only preflight. Generated-key inclusion vs operator-store key separate
  backup semantics are documented in README/HANDOVER/BACKUP_AND_RECOVERY and
  tested.
- **Local mode and origins (S34):** loopback default single port; non-loopback
  bind requires explicit `ALLOW_DIRECT_EXPOSURE=true` (E013); insecure HTTP is
  explicit and logs a warning; `TRUSTED_ORIGINS` requires a scheme; production
  `ALLOWED_HOSTS` never accepts `*`; E004/E007/E008/E009/E013 and the
  `make check-production` resolved-key/local-port cases are tested.
- **Observed local verification (2026-12-18, PostgreSQL via `make test-db-up`):**
  `make ci` PASS exit 0 — backend 2015 passed/2 skipped (92.99% overall, 98%
  required paths), frontend 26 files/195 passed (77.5% lines, 74.17% branches,
  72.14% functions), register 36/36 ids with 328 named test occurrences
  (S32 14, S33 8, S34 5, S35 13, S36 3), layers 2 kept/0 broken,
  schema/compose/migrations/production checks clean, security PASS
  (`allowlist entries=14 matched=14 unused=0 errors=0`). `make lint`/
  `make typecheck` clean; `make test-infra` 45 passed; `make e2e` 21 passed
  (2.1m) including the forced-change journey with axe and 360 px.
  `make release-validate`/`release-dry-run` passed; `make prod-boot` runtime
  assertions are blocked locally only by host chown permissions (approved
  deviation in ADR 0044 Decision 7: static/overlay trusted-proxy assertions
  covered by the infra/security tests, runtime assertions run in the CI
  `prod-boot` job) and
  `make release-scan` by sandbox docker-socket access (see `docs/BLOCKERS.md`);
  GitHub CI/release not observed.


## Consolidation Phase 4A/4B security notes (ADR 0045, S43–S45)

- **S43 pre-migration backup + in-container restore verification:** runtime image includes
  Debian 13 `postgresql-client-17` (non-root runtime preserved); `manage.py backup_bundle`
  writes the flat layout under 0700/0600 with sha256 manifest, pre-migration
  (`pre_migration: true`) and extra-path copy-only support; `backup_verify` checks
  manifest/sha256, `pg_restore --list`, row-count/media-manifest schemas, sampled media
  archive checksums and optional secret entry; `restore_bundle` verifies the bundle, uses
  maintenance mode, validates all refusal preconditions before `pg_restore` (including a
  non-empty media directory even when the bundle has no media archive and a non-empty
  non-symlink 0600 secret source for `--restore-secret`), refuses non-empty database/media
  without `--force --confirm-force`, restores media safely, runs `verify_restore` and
  migration checks; `entrypoint.sh` skips the entire `RUN_BOOTSTRAP` preflight/bootstrap
  sequence and S23 startup checks only for explicit operator backup/restore/maintenance
  `manage.py` verbs (basename match; no listener process bypassed). Bootstrap takes and
  verifies a pinned pre-migration bundle before
  pending migrations on existing schema (default `BOOTSTRAP_PREMIGRATE_BACKUP=true`) and
  refuses migration on backup/verify failure; pre-migration bundles are never auto-pruned.
  Maintenance flag `/data/maintenance` (0600; symlinks fail closed) returns the standard
  503 `maintenance_mode` envelope except health endpoints (S01 public set unchanged).
  PostgreSQL audit append-only triggers are asserted after migrate and after scratch
  restore; CI `backup-restore` runs `make ci-backup-restore-container` against a fresh
  scratch database/media/secret path and drops the scratch DB on every exit path. Named
  tests: `test_s43_*` (`backend/tests/security/test_s43_backup_restore_container.py`).
- **S44 bundle secret-key handling:** with `BACKUP_INCLUDE_SECRET_KEY=true`, a present
  generated `<DATA_DIR>/secrets/secret_key` (or explicit `BACKUP_SECRET_KEY_FILE`)
  regular/non-symlink mode-0600 non-empty file is copied to `secret-key-<TS>` at 0600 and
  listed as manifest kind `secret_key` with checksum and `mode: "0600"`; env-only/absent
  keys record `secret_key_included: false` and no secret entry. Secret values and
  connection URLs are never printed, logged or written to `.backup-status.json` (0600,
  atomic temp+replace); `/data/backups` is 0700 and files 0600; offsite encryption is
  documented. Restore writes the key only with explicit `--restore-secret` (0600 in 0700
  dir); an existing key is never overwritten without `--force-secret`; insecure mode,
  symlink source and tampered entries fail verification. Host `scripts/backup.sh` stays
  non-destructive, never prunes and never includes the secret key (manifest
  `secret_key_included: false`). Named tests: `test_s44_*`
  (`backend/tests/security/test_s44_backup_secret.py`).
- **S45 safety-gated automatic retention:** `scheduled_backup` (advisory-locked,
  time-limited) creates a new bundle, verifies it in the same run and invokes
  `backup_prune --run-id` only when both succeeded and retention is enabled. The gate is
  keyed by run id/bundle timestamp in the durable status file; backup failure, verify
  failure, no-new-bundle, missing/mismatched `last_backup`/`last_verify`, stale status
  (`BACKUP_RUN_MAX_AGE_SECONDS`) and replayed/consumed runs refuse without deleting.
  Retention keeps the newest verified bundle, daily/weekly/monthly representatives and
  all pre-migration bundles; never deletes invalid/missing-manifest bundles,
  `BACKUP_EXTRA_PATH`, symlinks, traversal names or anything outside the backup root
  (reported instead); deletes only manifest-listed files plus the manifest after
  per-set safety validation; `--dry-run`/`--status-only` reports without deleting and
  `BACKUP_RETENTION_ENABLED=false` disables deletion. D-32 ImportJob retention is
  soft-retention/redaction in place (no hard delete, audit links preserved, excluded from
  default selectors) because no owner-approved hard-delete exception ADR exists. Named
  tests: `test_s45_*` (`backend/tests/security/test_s45_backup_retention.py`), D-32
  `apps/imports/tests/test_retention.py`, plus maintenance/audit-export/finalize tests.
  Observed register mapping at Phase 4: `make check-register` -> **39/39 ids mapped**
  (S01–S36, S43–S45); Phase 5 GO later added S42 (see the Phase 5 notes below).

## Consolidation Phase 5 security notes (ADR 0046, S42)

- **S42 DatabaseCache/throttle semantics/concurrency/trusted IP:** Django 5.2's stock
  `DatabaseCache` does not override `BaseCache.incr` (non-atomic get+set; the P5 spike
  observed 25/200 lost updates). `apps/core/cache.py::AtomicDatabaseCache` implements
  PostgreSQL row-locked `add`/`incr` (expiry preserved) plus `ttl()` and preserves
  Django's max-entry/expired-row culling (`MAX_ENTRIES`/`CULL_FREQUENCY`/`_cull`);
  named tests prove exact 200/200 concurrent increments, one concurrent `add` winner,
  DRF throttle exact limit under concurrency (5 of 20), preserved
  anon/user/uploads/exports/imports rates, trusted-IP buckets/spoof immunity through the
  trusted-proxy middleware, a real scoped view (`ImportJobViewSet` with
  `TrustedScopedRateThrottle`), remaining-TTL `Retry-After`, concurrent account
  counter increments, bounded cache volume after many unique adds/increments, and
  exact configured limits for login email/IP, reset request, MFA verify and invitation
  accept under real PostgreSQL concurrency (Phase 5 review, ADR 0047). Account
  throttles use an atomic reserve/consume operation and fail closed (deny) on cache
  backend errors instead of treating the count as 0/no-op. `apps/core/cache_router.py`
  routes the cache table through the `cache` DB alias (own connection,
  `TEST: {"MIRROR": "default"}`) so throttle writes survive a rolled-back business
  transaction (including invalid invitation accepts). Migration
  `core/0003_cache_table.py` creates `renovation_cache` (columns/index match Django's
  cachetable) on fresh/upgrade/test DBs; `createcachetable` remains an idempotent
  repair/no-op. The Django P5 spike also documented the table bootstrap (see ADR 0046).
- **Plain-token email/invitation handling (D-30/R-08):** password-reset and invitation
  rows store a random non-secret `token_nonce` + SHA-256 `token_hash`; the plain token is
  derived in memory as `HMAC-SHA256(SECRET_KEY, "<purpose>:<row id>:<nonce>")`
  (`apps/core/tokens.py`). A shared helper re-derives the token from the row id + nonce
  + current `SECRET_KEY` and verifies the stored hash with `hmac.compare_digest`; it
  rejects blank/legacy nonces, tampered nonces/hashes and rotated `SECRET_KEY` at the
  worker send AND at reset-confirm/invitation-preview/invitation-accept consumption
  (fail closed; ADR 0047). Queue payloads carry only the row id; workers reload/verify
  the hash and never log the token. No plaintext token is stored at rest or in the
  PostgreSQL queue. `SECRET_KEY` rotation invalidates pending links (documented in
  OPERATIONS/HANDOVER).
- **Queue isolation/heartbeat/health:** Procrastinate 3.12 on PostgreSQL; queues `default`
  (`worker`) and `imports` (`importer` only); importer role clears the periodic registry
  so it cannot schedule `default` work. Durable `core.WorkerHeartbeat` rows back
  `manage.py worker_heartbeat --queue ... --max-age 900` healthchecks; the heartbeat is
  refreshed only while a `LoopLiveness` timestamp updated by the real Procrastinate
  worker loop and job middleware is fresh, so a deadlocked/hung loop stops refreshing
  and the check turns stale/non-zero (process-death integration test; ADR 0047).
  `/api/v1/health/ready` checks DB + pending migrations + production media marker and
  does not include worker liveness (explicit ADR 0047 deviation: Compose worker/importer
  healthchecks are the worker-liveness gate; web readiness stays independent of worker
  availability). Successful jobs are deleted on completion; failed/aborted/cancelled
  jobs are retained for inspection for `TASK_FAILED_JOB_RETENTION_HOURS` (default 168 h)
  and then removed by the periodic `purge_old_jobs` task (bounded retention; ADR 0047).
  `retry-stalled-jobs` recovers stalled `doing` jobs; worker-only
  `DB_STATEMENT_TIMEOUT_MS` bounds database work without affecting web.
- **Production hardening (Phase 5 review):** `core.E014` rejects `TASK_ALWAYS_EAGER=true`
  in production so tasks never run inline in the web process. URL-import DNS lookups are
  bounded by a process-wide resolver semaphore (`MAX_CONCURRENT_DNS_LOOKUPS=4`);
  abandoned libc `getaddrinfo` threads are capped and new lookups fail fast when
  saturated (residual risk documented in `safe_http.py`; no task-queue hard time limit
  is assumed).
- **Redis/Celery/beat removal:** `redis`/`beat` services, `celery`/`redis` dependencies,
  `config/celery.py`, `CELERY_*`/`REDIS_URL`/`REDIS_HEALTH_REQUIRED`, `core.E006`,
  Redis cache branch/readiness and CI Redis service entries are removed; no new
  published port/network is added. The importer isolation, hardening and single-port
  posture (S22/S23/S27) remain in force with `importer` as the only S23 media-exempt
  role. Observed local `make check-register`: 40/40 ids mapped (S01–S36 + S42–S45).

## Consolidation Phase 6 security notes (ADR 0048/0049, S20 retarget, S37/S38)

- **S20 retarget:** the Node proxy/route handlers are removed; Django is the single
  origin. `apps/core/spa.py` serves only manifest route shapes, never falls back to the
  SPA for `/api`, `/healthz`, `/api/v1/health/*` or `/media`, returns 404 for unknown paths
  and the standard 405 `method_not_allowed` envelope with `Allow: GET, HEAD` for
  non-GET/HEAD, and maps RSC payloads (including Next `$d$id` filenames)
  through the route table. `PathSafetyMiddleware` rejects encoded `%2e`/`%2f`/`%5c`,
  backslash and double-slash paths (404). `RequestBodyLimitMiddleware` rejects
  Content-Length over `MAX_REQUEST_BODY_BYTES` (`UPLOAD_MAX_BYTES` + 1 MiB) with the 413
  `payload_too_large` envelope before parsing; `DATA_UPLOAD_MAX_MEMORY_SIZE` matches and
  `RequestDataTooBig` maps to the same envelope. `SecurityHeadersMiddleware` wraps all
  responses (including 404/413/503 short-circuits and WhiteNoise static assets) so
  `nosniff`/`Referrer-Policy` apply everywhere and API responses stay `no-store`.
  `/_next/static/*` is served immutable by WhiteNoise 6.12.0; HTML is `no-store`.
- **S21 access logging:** gunicorn access logging is disabled (`accesslog` unset) so
  request lines containing reset/invitation tokens are never written to container
  stdout; Django app logs pass through `apps.core.logging` redaction (including
  token-bearing `/invite/<token>` and `/invitations/<token>` path segments).
- **S37 CSP nonce:** `frontend/scripts/inject-nonce-placeholder.mjs` tags every `<script>`
  and script-preload `<link>` (required under `strict-dynamic`) with `__CSP_NONCE__` and
  fails if a script cannot be tagged; `prepare-dist.mjs` fails if an HTML template lacks
  the placeholder. Every Django HTML response substitutes a fresh
  `secrets.token_urlsafe(16)` nonce and sends `script-src 'self' 'nonce-…'
  'strict-dynamic'` (no `unsafe-inline` in script-src), `style-src` with
  `unsafe-inline` only, `object-src 'none'`, `base-uri 'self'`, `frame-ancestors 'none'`,
  `form-action 'self'`, `Permissions-Policy: camera=(self)`, `X-Content-Type-Options:
  nosniff`, `Referrer-Policy: same-origin` and HSTS when enabled. Named S37 tests cover
  unique nonces, placeholder coverage, build fail-closed behaviour and the required route
  shapes; e2e confirms an injected inline script without a nonce is blocked.
- **S38 slow-client/request limits:** `backend/gunicorn.conf.py` runs `gthread` with 2
  workers × 4 threads, 120 s timeout, 30 s graceful timeout, 5 s keepalive, request
  line/field/field-size limits and `worker_tmp_dir=/dev/shm`; `GUNICORN_WORKERS` and
  `GUNICORN_THREADS` are validated (1–64) and forwarded to the `app` container by
  `compose.yaml`. Workers/importer retain the PostgreSQL `DB_STATEMENT_TIMEOUT_MS`;
  URL-import fetch deadlines remain in `safe_http.py`; the reverse proxy must set body
  limits `>= UPLOAD_MAX_BYTES` and timeouts above 120 s.
- **Single image/allowlist:** the single root image copies only the built static `.dist`
  into the Python runtime and fails the build if `node`/`npm` is present; `frontend` and
  `backend` Dockerfiles are removed. Security scans skip generated `frontend/.dist`/`out`.
  Two no-fix high advisories in the Debian 13 base runtime image are narrowly allowlisted
  with expiry 2027-01-15: `CVE-2026-137717` (krb5 packages
  `libgssapi-krb5-2`/`libk5crypto3`/`libkrb5-3`/`libkrb5support0` `1.21.3-5+deb13u2`,
  pulled in by `postgresql-client-17`; Kerberos/GSSAPI is not configured or exposed) and
  `CVE-2026-146838` (glibc `libc6`/`libc-bin` `2.41-12+deb13u6`); Trivy lists no fixed
  Debian 13 package for either. Trivy reclassified this pair between DB updates
  (ADR 0052/0054): both rows are retained because unused allowlist rows are warnings, so
  either classification matches its row without weakening the gate. The runtime is
  non-root on a read-only rootfs with `cap_drop: ALL`/`no-new-privileges` and rebuilds once
  Debian publishes a fix; the allowlist is 16 entries (15 trivy + 1 gitleaks). Both
  exceptions require security/owner sign-off and review/removal by 2027-01-15.
- **Observed local results (after the security-review blocking-fix pass, 2026-12-18):**
  `make test-phase6` 34 passed; `make test-infra` 45 passed; `make check-register` 42/42
  ids (404 named occurrences); `make ci` exit 0 (backend 2125 passed / 2 skipped, 90.74%
  overall / 98% required paths; frontend 25 files/185 passed, 76.88% lines; security PASS
  with 15/15 allowlist entries matched and 0 unused/errors); `make e2e` exit 0 with 27
  Playwright tests passed (2.3m) including CSP inline-script blocking and untrusted
  forwarded-header throttle; schema/migrations/layers/compose/production checks clean;
  `git diff --check` clean. GitHub CI for this uncommitted tree is not observed (see
  `BLOCKERS.md`).

## Consolidation Phase 7 security notes (ADR 0050, S39/S40, 2026-12-18)

- **S39 non-root fail-together runner:** `backend/runner.py` is the app image's default
  `CMD`. It runs as uid/gid `10001:10001` (no root supervisor), with Compose `init: true`,
  `read_only: true`, `cap_drop: ["ALL"]`, `no-new-privileges:true`, tmpfs `/tmp` +
  `/dev/shm`, `pids_limit: 256`, `cpus: 1.0`, `mem_limit: 1g` and `stop_grace_period:
  60s`. It starts Gunicorn (`--config /app/gunicorn.conf.py
  config.wsgi:application`) and `python manage.py worker --queue default --concurrency 2
  --name worker`. SIGTERM/SIGINT are forwarded and waited up to the runner's internal
  55s grace (below Compose's 60s so it can reap and exit before Docker kills it); a
  requested shutdown exits 0 only when both children stop in time and exits 1 if SIGKILL
  escalation was required. Any child exit terminates the sibling, escalates to SIGKILL
  after grace and exits non-zero so Compose restarts the container. `scripts/prod_boot.sh`
  writes `docker inspect` output to a workspace file parsed via a file argument (never a
  stdin heredoc pipeline) and asserts non-root, read-only, cap-drop ALL, init, single
  loopback published port, no Docker socket, plus the worker-child kill/restart check.
  Named `test_s39_*` unit, real-subprocess integration (clean SIGTERM, SIGTERM-ignored
  SIGKILL escalation, spawn-failure cleanup) and Compose/Dockerfile static tests cover
  these contracts.
- **S40 importer isolation/secret:** `importer` uses the same image, profile `imports`
  (off by default), `init: true`/`stop_grace_period: 60s`, read-only/non-root/cap-drop,
  no `/data` or media volume, no ports, `private` + non-internal `egress`, and only queue
  `imports`. `settings.SECRET_KEY` for the importer role derives only from
  `IMPORTER_SECRET_KEY`/`IMPORTER_SECRET_KEY_FILE` (env wins; `_FILE` must be a readable
  non-empty 0600 regular file; missing/empty/unreadable/insecure fails closed naming the
  variable/path). Resolution is role-scoped: non-importer roles never read
  `IMPORTER_SECRET_KEY[_FILE]` (a bad importer `_FILE` cannot break `app`) and importer
  never reads the main key. `core.E002` requires a strong non-placeholder importer key
  for the importer role and never accepts `DJANGO_SECRET_KEY` as a substitute;
  non-importer roles do not require it. Compose keeps
  `IMPORTER_SECRET_KEY`/`_FILE` (`${VAR:-}`, never `:?`) on `importer` only, never in
  the shared anchor, blanks `DJANGO_SECRET_KEY[_FILE]` on `importer`, and `app` never
  receives the importer key; profile-off rendering never requires the key.
  `FEATURE_URL_IMPORT` remains false by default. Named `test_s40_*` tests cover
  profile-off static + real `docker compose config` render (no profile), no
  media/ports/networks, role-scoped secret resolution, separate secret env/`_FILE`
  precedence and fail-closed errors.
- **Health/aliases:** canonical paths remain `/api/v1/health/live|ready` and `/healthz`
  (no `/health/ready`); readiness checks DB + migrations + production media marker and
  intentionally excludes worker liveness (ADR 0047). The `app` healthcheck now combines
  the readiness probe with `worker_heartbeat --queue default --max-age 900`; importer
  keeps `--queue imports`. `COMPOSE_BACKEND_SERVICE` defaults to `app` and legacy `backend`
  maps to `app` for backup/restore/prod-boot tooling.
- **Register/tests:** canonical `## 11.2` and this mirror include identical S39/S40
  rows; `EXPECTED_IDS` at Phase 7 was S01–S40 + S42–S45 (S41 reserved until Phase 8).
  Observed local Phase 7 results are recorded in `docs/PROGRESS.md`; unobserved
  runtime/CI items are recorded honestly in `docs/BLOCKERS.md`.

## Consolidation Phase 8 security notes (ADR 0051, S41, 2026-12-18)

- **S41 network-level egress isolation:** the pinned `egress` network
  (`${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}`, non-internal, no published ports,
  non-external) is joined only by the profile-gated `importer`; `db` and `app`
  stay on the Docker-`internal` `private` network. Host `DOCKER-USER` drop rules
  (documented in `docs/NETWORKING.md`) block RFC1918 (`10.0.0.0/8`,
  `172.16.0.0/12`, `192.168.0.0/16`), CGNAT (`100.64.0.0/10`),
  link-local/metadata (`169.254.0.0/16`, `169.254.169.254`) and IPv6 ULA/link-local
  (`fc00::/7`, `fe80::/10`) destinations from the egress subnet. DNS forwarding
  must be tested after rules are applied; NAS/OS hosts may restrict `iptables`
  (documented limitation, no portable guarantee). The operator-run
  `scripts/check-egress-isolation.sh` requires explicit `--confirm`, creates/removes
  only a throwaway network/container with no privileged mode, host networking,
  host bind mounts or Docker socket, probes private/link-local/metadata targets,
  prints `NOT VERIFIED` in `--dry-run`, and never claims CI-verified host firewall
  rules. The probe fails closed on any reachable target or untestable probe:
  socket errors are classified explicitly (refused/reset/broken-pipe or a
  successful connect means reachable → failure; timeout/unreachable/no-route
  means blocked; DNS/address errors and unknown errors are untestable → failure),
  and the IPv6 link-local probe uses a scoped `fe80::1%<iface>` when a
  non-loopback interface exists (no scoped interface → untestable → failure).
  App-level SSRF validation (`backend/apps/imports/safe_http.py`, S25)
  remains the primary control and `FEATURE_URL_IMPORT` stays false by default.
  Named `test_s41_*` tests are offline/static/mocked and require no host firewall
  privileges: script safety + throwaway network, explicit operator confirmation +
  honest dry-run/claims, Compose egress/private posture + docs, SSRF-primary
  fallback, `security-verify` wiring, mocked probe error classification/scoped
  link-local and `main()` fail-closed cases, no-Node runtime check fail-closed,
  and CI `security-verify` job not running release-mode verification on tags.
- **Consolidated verification (`security-verify`):** `scripts/security_verify.sh`
  (`make security-verify`; CI `security-verify` job) runs the cross-cutting
  security suites (S11–S14, S20–S23, S25–S34, S37–S41), `scripts/check_register.py`,
  Compose/register self-tests, and conditional runtime/report/signature checks:
  `docker inspect`/uid/no-Node posture when Docker + built image exist (the
  no-Node check uses an explicit exit status — `42` means node/npm present, `0`
  means absent — and any other non-zero status fails closed as "could not run"),
  SBOM/Trivy report verification against `security-reports/summary.json` (downloaded
  from the `security` job in CI), and cosign release signature verification
  (conditional on release artifacts/tag/digests; release-mode verification fails
  closed when release digests are absent, and the release workflow owns
  `make release-verify`; the CI `security-verify` job sets
  `SECURITY_VERIFY_RELEASE_VERIFY=0` so tag pushes do not run it without digests).
  Absent prerequisites report `skipped`/`not claimed` rather than success; the
  final log line reports completion with the stages as reported above; live
  `prod-boot`, host egress probes and production scanner verification remain
  operator/CI-only steps recorded in `docs/BLOCKERS.md`/`docs/HANDOVER.md`.
- **Final register:** Phase 8 registers S41, completing the **S01–S45** set;
  `scripts/check_register.py` `EXPECTED_IDS = S01–S45` with byte-identical mirror
  rows in the canonical plan §11.2 and this document. Conditional IDs S37/S38/S42
  are registered because ADR 0046/0048 recorded GO; no conditional ID is skipped.
- **Release candidate `v1.0.0-rc2`:** the tag is not created by the agent; legacy
  `phase-15` (`deda1b1`) and `v1.0.0-rc1` (`12e0902`) remain untouched. Observed
  local gates and unobserved host/CI items are recorded in `docs/PROGRESS.md` and
  `docs/BLOCKERS.md`; never claim unobserved CI/host verification.

## Accounts and data safety notes (ADR 0067)

- **Sign-in:** the lock per address is taken before the password is checked and fails closed. It
  treats unknown addresses the same. Tests: `tests/security/test_account_security.py`.
- **Accepted risk:** someone who knows an address can keep its sign-in locked. See ADR 0067.
- **Leaked passwords:** checked offline against a bundled list with a pinned SHA-256
  (`accounts.E001` stops a production start when it does not match).
- **Export:** needs `project.manage`. Text cells go through the same formula protection as other
  CSV files. The file is served like other private files, never from a public path.
- **Archive and required two-factor** are enforced where project access is decided
  (`apps/projects/scoping.py`), so they cover every project route. Tests:
  `apps/projects/tests/test_access_rules.py`.

## Reading text from photos (ADR 0068, ADR 0069, ADR 0070, S46-S49)

- **Off by default.** Checked when a job is created, before it is read and before the result is kept.
- **Input:** only the re-encoded display copy. The reader runs in a child process without app settings
  and with limits on memory, processor time, total time and output (`apps/ocr/sandbox_ocr.py`). It is
  the first process stopped when the container runs out of memory.
- **Output is untrusted.** It is stripped of control characters, capped at 200 characters a line and
  shown as plain text. A person chooses each value, and the normal form validation still applies.
- **No network:** no address or language can be supplied. The models are part of the image, and the child
  process refuses every connection before any library is loaded.
- **Kept briefly:** suggestions are cleared with the photo and after 7 days. They are not in logs,
  audit entries or exports. Builders and viewers get 403.
- **Sorting many photos** follows the same rules. Suggested products and places are not records: a person
  confirms them, and the normal services save them after checking access again. Pictures are compared in
  a second child process with the same limits and no network (`apps/ocr/sandbox_match.py`). The worker
  keeps the numbers that describe the last 4 pictures in memory, not on disk, and only gives them back to
  that child process, which loads them as plain numbers (ADR 0072).
- Tests: `tests/security/test_s46_photo_text.py`, `apps/ocr/tests/test_mapper.py`,
  `apps/sorting/tests/test_sorting_api.py`.
