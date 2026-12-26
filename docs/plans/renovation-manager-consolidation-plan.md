# Renovation Manager — Consolidation Implementation Plan

> **Reference only (2026-12-26).** The remaining work and its order are in [`completion-plan.md`](completion-plan.md) (ADR 0064). This plan has been built.

Repo: `github.com/Gekko47/renovation-manager`
Audience: autonomous coding agent
Written: 2026-12-17
Status: for owner approval (aligned to the revised repo; see section 0.1)

Goal: turn the current seven-service, build-on-host, production-only stack into a normal container app that works the way Immich does: images published to GHCR under one version, one release `compose.yaml` plus a short `.env`, one published port, self-bootstrapping, with backups and upgrades handled by the app. End state is `app` + `db` (+ optional `importer`).

---

## 0. How to use this plan

1. Read `AGENTS.md`, `docs/DEPLOYMENT.md`, `docs/BLOCKERS.md`, `docs/HANDOVER.md` and the ADRs in `docs/decisions/` first. Repo conventions win on style; this plan wins on scope. On any conflict, record it in `docs/BLOCKERS.md` and stop that task.
2. Work one phase at a time. A phase is done only when its acceptance checklist passes and the repo gate is green: `make ci` (lint, typecheck, layers, test-backend with the 85% coverage gate, test-frontend with the 70% lines gate, schema-check, compose-check, check-register, check-production, migrations-check, security) plus the phase-specific jobs. Do not start the next phase otherwise.
3. Every reversal of an existing decision gets a new ADR (next free number in `docs/decisions/`). Known reversals: ADR 0005 (test database fallback), ADR 0007 (Next.js per-request CSP nonce in `frontend/src/proxy.ts`), ADR 0017 (media kinds and allowed formats), ADR 0024 (PDF/CSV schedule revisions), ADR 0027 (URL import), ADR 0030 (backup bundle), the production scanner gate `core.E011`, the Redis gate `core.E006`, and the Celery/Redis choice. The next free ADR number is 0041 (0040 exists).
4. **VERIFY** marks an inference that was not confirmed by reading the code. Confirm it before acting. If it is false, record it in `docs/BLOCKERS.md` and adapt.
5. Phases are independently releasable. Tag a release after Phase 3, after Phase 4, optionally after Phase 5, and after Phase 7. Each release must upgrade cleanly from the previous one.
6. No new telemetry and no new third-party calls. URL import stays the only outbound feature.
7. Keep this plan free of drift: when a task changes the design, update this file in the same PR.

---

## 0.1 Alignment record (checked against the revised repo, 2026-12-17)

Revisions checked: `renovation-manager-main_1.zip` (revision 2) and the later `renovation-manager-main_1_.zip` (revision 3). Neither zip carries git metadata; the repo's own docs name head `2d88a58` and CI run #25 as green on all 9 jobs.

**What the revision changed.** Test-only throttle overrides (`anon` and `user` at 6000/min in `config/settings/test.py`, ADR 0037/0039), a Compose-render assertion in `backend/tests/infra/test_compose_render.py`, one axe-sweep locator, new ADR 0039, and documentation (CHANGELOG, BLOCKERS, DEPLOYMENT, HANDOVER, OPERATIONS, PROGRESS, SECURITY, TESTING, BACKUP_AND_RECOVERY). No production code, compose file, Dockerfile or settings module changed, so the first-draft baseline holds except where corrected below.

**Revision 3** changed 67 files, all frontend or docs: ADR 0040 "Rooms-first workflow and focused project tools" (project list after sign-in, opening a project lands on Rooms, a Project tools disclosure in the side menu, a store-visit dialog that collects store, room and renovation type), restyled pages and UI primitives, the `validateNext` fallback now `/projects`, a new `frontend/tests/e2e/project-tools.ts` helper, updated unit and e2e tests, and a new `docs/IDEAS.md` entry (photo specification OCR, explicitly outside v1). ADR 0040 states it adds no endpoint or migration, and the backend, compose files, Dockerfiles, settings and CI are byte-identical to revision 2. The route set (9 dynamic page segments plus `api/[...path]`), the four server-component pages (all static content), the single `headers()` call in `app/layout.tsx`, and the CSP in `proxy.ts` are unchanged, so every Phase 6 assumption still holds. Effects on this plan: the next free ADR number is 0041; e2e specs now reach project pages through the Project tools helper, which Phase 6 e2e updates must keep using; the login and MFA pages already wrap their forms in `Suspense`, which a static export needs for `useSearchParams`.

**Confirmed against the code:**
- The 11 Celery tasks: 5 enqueued (`send_invitation_email`, `send_email`, `process_asset`, `process_import_job`, `generate_revision_files`) and 6 periodic (`health_task`, `purge_idempotency_keys`, `purge_security_events`, `purge_deleted_assets`, `reject_stale_pending_assets`, `note_expired_memberships`).
- 44 `select_for_update` call sites; psycopg 3.
- Setting names and defaults: `UPLOAD_MAX_BYTES` 26214400, `UPLOAD_MAX_PIXELS` 50000000, `FEATURE_URL_IMPORT` false, `URL_IMPORT_MAX_BYTES` 2097152, `URL_IMPORT_TIMEOUT_SECONDS` 10, `TRUSTED_PROXY_COUNT` 1.
- Startup checks `core.E001`–`E012`; compose service names and profiles; ADR 0005, 0007 and 0027 as cited.
- The schedule-revision immutability trigger covers `snapshot`, `snapshot_sha256`, `number`, `include_prices`, `issued_at`, `shared_with_external`, `project_id`, `issued_by_id` (not `pdf_asset_id`).
- No `clearsessions` anywhere; sessions are database-backed.
- `renovation_app_implementation_plan_v2.md` is still in the repo root.

**Corrected in this version of the plan:**
1. **Backups already exist (ADR 0030).** Bundle format, `scripts/backup.sh`/`restore.sh`/`restore_test.sh`, `verify_restore`, `verify_media`, `media_audit`, `storage_check`, `init_media_marker`, `make backup`/`restore-test`/`test-s24`, and a green `backup-restore` CI job. Phase 4 now builds on these instead of replacing them.
2. **A security register is enforced.** `scripts/check_register.py` requires exactly S01–S26, each with a named test, matching `docs/IMPLEMENTATION_PLAN.md` section 11.2 and `docs/SECURITY.md`. This plan's control IDs are now `C01`–`C20` (no collision), and tasks amend S12, S20, S22 and S23 and add new S-ids.
3. **PDF is wider than assumed.** Five asset kinds accept PDF through `KIND_ALLOWED_FORMATS`; `process_asset` has an `is_pdf` branch; `exports/pdf.py` generates revision PDFs stored through `ScheduleRevision.pdf_asset`; `pypdf` and `reportlab` are dependencies; `openapi.yaml` and `schema.d.ts` mention PDF. Phase 1 covers all of it.
4. **`SCAN_BACKEND` defaults to `eicar_stub`** in `base.py`, and dev/e2e depend on it; `core.E011` rejects it in production. Phase 1 changes the default to `none` and keeps `eicar_stub` for dev, test and e2e.
5. **`core.E006` requires `REDIS_URL`**, and `CACHES`, `/health/ready` and CI's `integration` job use Redis. Phase 5 removes them.
6. **`APP_SERVICE_ROLE` and `MEDIA_EXEMPT_ROLES`** (`beat`, `worker-imports`) decide which service needs the media marker (E010/E012). Phases 3 and 7 rename and extend them.
7. **Throttling:** DRF's stock `AnonRateThrottle`/`UserRateThrottle` are the defaults and three views instantiate `ScopedRateThrottle()`; `get_client_ip()` lives in `apps/accounts/services.py`. Phase 2 uses these exact seams.
8. **`SECRET_KEY` use:** it derives the HMAC key that hashes identifiers (throttle keys, `SecurityEvent.email_hash`). MFA uses django-otp and is not derived from it. Losing the key breaks correlation of stored hashes, not logins. Still back it up.
9. **`AuditEvent.project_id` is required**, so system-level events (backup failures) cannot use it.
10. **Nine dynamic page segments, not ten** (plus the `api/[...path]` route handler).
11. **The Node proxy also does** request-id validation, an API path allow-list with traversal rejection, response header filtering, and per-path timeouts (120 s for assets, uploads, exports, schedule revisions and reports; 30 s otherwise). Phase 6 must reproduce each.
12. **CI and tags:** 9 jobs exist and run #25 is green. `main` and tags `phase-15` and `v1.0.0-rc1` were pushed, with the tags at the pre-fix `deda1b1`; the owner's tag decision is open in `docs/BLOCKERS.md`.
13. **Pinned shapes:** `backend/tests/infra/test_compose_render.py` pins service names and S22 (no published ports); `schema-check` diffs the committed `backend/openapi.yaml` and generated `frontend/src/lib/api/schema.d.ts`; `make layers` enforces the import-linter contracts (`apps.core` is the lowest layer). Every phase updates these in the same PR.

---

## 1. Target state and fixed decisions

| # | Decision |
|---|----------|
| D1 | PostgreSQL 17 stays. SQLite is evaluated later (Appendix A), not in this plan's main path. |
| D2 | Media lives on local disk under `/data` (named or bind volume). No SMB/NFS support is required. The database directory is also local disk. |
| D3 | Uploads are images only (allowlist). PDF uploads are rejected. PDF generation is removed. ClamAV is not bundled. |
| D4 | Traefik (or any reverse proxy) terminates TLS and routes. The app speaks plain HTTP on one port. One host port may be published for local and setup access; it binds to loopback by default. |
| D5 | Forwarded headers (`X-Forwarded-*`) are honoured only from an explicit CIDR list and stripped otherwise. The app must be safe with no proxy at all. |
| D6 | URL import is kept (off by default) with its existing SSRF checks, running in a separate optional `importer` container: same image, `egress` network, no media volume. |
| D7 | Distribution is Immich-style: one repo, one version, images on GHCR, a release `compose.yaml` and `.env.example` attached to each GitHub release, upgrade by `docker compose pull && docker compose up -d`. |
| D8 | End state is `app` + `db` (+ optional `importer`). Earlier releases keep Node and Redis until the phase that removes them lands. |

### Topology by release

```
Baseline : frontend(Node) -> backend ; worker ; worker-imports(profile) ; beat ; redis ; db ; clamav(profile scan)
After P3 : frontend -> backend ; worker ; beat ; redis ; db ; importer(profile imports)
After P5 : frontend -> backend ; worker ; db ; importer(profile imports)        (no redis, no beat, no celery)
After P7 : app (web + worker) ; db ; importer(profile imports)                  (no Node, no frontend image)
```

### Baseline facts this plan relies on (verified against the code, 2026-12-17)

- **Compose:** `compose.yaml` services are `db` (`postgres:17.4-alpine`), `redis` (`redis:7.4.2-alpine`), `backend`, `worker`, `worker-imports` (profile `imports`), `beat`, `frontend` and `clamav` (`clamav/clamav:1.4.7`, profile `scan`). The `private` network is `internal: true`; no ports are published; the frontend is only on `private`. The dev override sets `internal: false` because published ports do not bind on internal networks.
- **Roles and checks:** `APP_SERVICE_ROLE` is `backend`, `worker`, `worker-imports` or `beat`; `MEDIA_EXEMPT_ROLES = {beat, worker-imports}`. Production checks in `backend/config/checks.py`: `E002` secret, `E003` hosts, `E004` https URL, `E005` database, `E006` Redis URL, `E007` CSRF origins, `E008`/`E009` secure cookies, `E010`/`E012` media marker present and writable, `E011` scanner must be `clamav`.
- **Scanner and media:** `SCAN_BACKEND` defaults to `eicar_stub` in `base.py`; `CLAMAV_HOST` defaults to `clamav`. `KIND_ALLOWED_FORMATS` (ADR 0017) allows PDF for `technical_sheet`, `quotation`, `receipt`, `business_card` and `other`; `schedule_export` is system-only. Asset statuses: `pending_scan`, `ready`, `rejected`, `deleted`; rejection reasons: `malware`, `scan_unavailable`, `invalid_image`, `stale_pending`.
- **Exports:** `ScheduleRevision` has nullable `pdf_asset` and `csv_asset` foreign keys (PROTECT); `apps/exports/pdf.py`, `csv_writer.py` and `reports.py` exist.
- **Bootstrap** is manual: media marker (`init_media_marker`), `migrate`, `create_user` through `--entrypoint` overrides. `.env.example` is the dev file and fails against the base compose.
- **CI:** 9 jobs: `lint-typecheck-layers`, `test-backend`, `test-frontend`, `schema-check`, `compose-check`, `e2e`, `security`, `integration` (real PostgreSQL, Redis and ClamAV, `REQUIRE_CLAMAV=1`) and `backup-restore` (real PostgreSQL 17 client). Run #25 is green. `make build-images` builds `:ci` images for scanning only; nothing is published. No job boots `compose.yaml` under production settings the way a user would: `e2e` layers `compose.test.yaml` and `compose.e2e.yaml` (stub scanner, scan profile off).
- **Celery:** 11 tasks (listed in 0.1), 6 beat schedules, no `--concurrency`, prefetch multiplier 1; `generate_revision_files` has soft/hard limits of 300/360 s.
- **Client IP and throttles:** `get_client_ip()` uses `TRUSTED_PROXY_COUNT` (default 1) and counts `X-Forwarded-For` from the right; DRF `NUM_PROXIES` is the same value; default throttle classes are DRF's stock anon and user throttles, plus `ScopedRateThrottle()` in the exports, media and imports views. `production.py` sets `SECURE_PROXY_SSL_HEADER` unconditionally.
- **Node tier:** `frontend/src/proxy.ts` sets the per-request CSP nonce (ADR 0007); `app/layout.tsx` calls `headers()` to force dynamic rendering. `frontend/src/lib/proxy.ts` and `app/api/[...path]/route.ts` provide the same-origin API proxy (duties listed in 0.1, item 11). Of 30 pages/layouts only four are server components; data loads client-side with TanStack Query; `next/image` and `next/font` are unused.
- **Backups (ADR 0030):** operator-run, non-destructive bundles written by `scripts/backup.sh`; nothing schedules, rotates or deletes them (see Phase 4).
- **Registers and gates:** security register S01–S26 (`check_register.py`); import-linter contracts in `backend/.importlinter`; coverage gates backend 85% overall (94.35% at run #21) and frontend 70% lines; committed `backend/openapi.yaml`.
- **Base images:** `python:3.13.18-slim-bookworm`, `node:24.24.0-bookworm-slim` (Debian 12); 13 residual high/critical advisories are allowlisted until 2027-01-15 (`docs/security-allowlist.md`).
- **Secrets:** `SECRET_KEY` derives the identifier-hashing key (`hmac_hash`); MFA uses django-otp; there is no `clearsessions` job.

---

## Phase 0 — Baseline and guardrails (no behaviour change)

Goal: a known-good starting point and a written inventory so later phases do not guess.

**P0-T1 Branch and tag.** Create branch `consolidation`. Tag the current head `pre-consolidation` (local tag is fine). Confirm `make ci` is green and record the result.

**P0-T2 Inventory (write to `docs/consolidation/INVENTORY.md`).** The alignment check (section 0.1) already answered the questions below. Re-run these commands against the working tree, record any difference, and keep the file as the baseline for later phases:

```
grep -rniE "reportlab|pypdf|application/pdf|is_pdf|\.pdf" backend/apps backend/config backend/pyproject.toml -l
grep -rniE "SCAN_BACKEND|clamav|pending_scan|eicar" backend frontend/src docs compose*.yaml .github -l
grep -rniE "REDIS|celery|shared_task|\.delay\(" backend compose*.yaml .github Makefile -l
grep -rniE "HTTP_X_FORWARDED|REMOTE_ADDR|NUM_PROXIES|TRUSTED_PROXY|get_client_ip|ScopedRateThrottle" backend --include=*.py
grep -rn "select_for_update" backend/apps --include=*.py | grep -v /tests/ | wc -l
```

Answers to re-confirm: PDF is accepted for five asset kinds and processed through an `is_pdf` branch in `process_asset`; revision PDFs come from `exports/pdf.py` via `pdf_asset`; the immutability trigger does not reference `pdf_asset_id`; `SECRET_KEY` only feeds `hmac_hash`; `AuditEvent.project_id` is mandatory; there is no session cleanup; a database either has real data or does not (ask the owner).

**P0-T3 Test baseline.** Record current test counts and coverage so regressions are visible. Add no new tests in this phase.

**P0-T4 Housekeeping.**
- Store this plan as `docs/CONSOLIDATION_PLAN.md` and link it from `docs/IMPLEMENTATION_PLAN.md` and `AGENTS.md`. It amends the register and decisions named in section 0; it does not replace the repo's own plan.
- Resolve the open tag decision in `docs/BLOCKERS.md` first (tags `phase-15`/`v1.0.0-rc1` sit at pre-fix `deda1b1`; run #25 is green at `2d88a58`). Decide the baseline tag and the first consolidation version number, and make the Phase 3 release workflow ignore the legacy tags.

Acceptance: `INVENTORY.md` committed; every VERIFY above answered; tag decision recorded; `make ci` green.

---

## Phase 1 — Remove ClamAV and PDF, harden uploads

Goal: shrink the attack surface and the image, and replace the scanner with strict image handling. Land this as one PR (or one tightly sequenced series) so the scanner gate is never loosened without the hardening.

Code touchpoints (verified):
- Media: `apps/media/detection.py` (`DetectedType` for JPEG/PNG/WEBP/PDF, `KIND_ALLOWED_FORMATS`), `apps/media/services.py` (`process_asset` with an `is_pdf` branch and the existing pixel-limit handling), `apps/media/views.py` (content type on serving), `apps/media/scan.py`, `apps/media/tasks.py`.
- Exports: `apps/exports/pdf.py`, `services.py`, `views.py`, `reports.py`, `models.py` (`pdf_asset`).
- Settings and checks: `config/settings/base.py` (`SCAN_BACKEND`, `CLAMAV_*`), `config/checks.py` (`core.E011`).
- Dependencies: `pypdf`, `reportlab` in `backend/pyproject.toml`.
- API and frontend: `backend/openapi.yaml`, `frontend/src/lib/api/schema.d.ts`, `features/media/components/asset-uploader.tsx`, `features/schedules/*`.
- Existing tests to extend (keep their S-ids): `backend/tests/security/test_phase4_media_security.py` (S11–S14), `backend/tests/media/test_media_pipeline.py`.

**P1-T1 Upload allowlist through the existing mechanism.**
- Remove `"PDF"` from every entry in `KIND_ALLOWED_FORMATS` (`technical_sheet`, `quotation`, `receipt`, `business_card`, `other`), delete the PDF branch of `detection.py`, and keep `schedule_export` system-only. If a runtime override is wanted, source the dict from a new `ALLOWED_UPLOAD_TYPES` setting (default `image/jpeg,image/png,image/webp`); otherwise keep the dict as the single source of truth.
- Detect type by magic bytes, never by client `Content-Type` or extension; reject when the declared and detected types differ. Keep rejecting SVG and HEIC (S11 already says so). Reject multi-frame/animated images by default.
- Generate storage filenames server-side; never use client filenames for paths.
- **User-visible loss to state in the release notes and UI copy:** receipts, quotations, technical sheets and business cards can no longer be attached as PDFs; they must be photographed or converted to images first.

**P1-T2 Sandboxed decode and re-encode.**
- Move the existing non-PDF decode/re-encode/thumbnail block of `process_asset` (it already sets `Image.MAX_IMAGE_PIXELS` and turns `DecompressionBombWarning` into an error) into `apps/media/sandbox.py`, run as `python -m apps.media.sandbox_decode` in a child process.
- Child limits: `RLIMIT_AS` (`UPLOAD_DECODE_MEMORY_MB`, default 768), `RLIMIT_CPU` (`UPLOAD_DECODE_CPU_SECONDS`, default 20), wall-clock timeout (default 30 s) enforced by the parent. A timeout or nonzero exit maps to the existing `invalid_image` rejection reason (no new reason, so no enum or OpenAPI change).
- Keep the existing EXIF/GPS stripping (S13) and pixel limit behaviour; add a test that output contains no metadata.
- This replaces the Celery soft time limit that Phase 5 removes; do it now so nothing weakens later.

**P1-T3 Media serving headers.** Every media response sets: `Content-Type` from the database (never sniffed from the file), `X-Content-Type-Options: nosniff`, `Content-Security-Policy: default-src 'none'; sandbox`, `Cross-Origin-Resource-Policy: same-origin`, `Cache-Control: private`, and a server-generated `Content-Disposition` filename. Images may be inline; generated `schedule_export` CSV files are served as `text/csv` with `Content-Disposition: attachment`. Never serve `text/html` or `image/svg+xml`. Access checks stay on the authenticated API (S14).

**P1-T4 Scanner seam without bundled ClamAV.**
- Change the `SCAN_BACKEND` default in `base.py` from `eicar_stub` to `none`. Allowed values: `none`, `clamav` (optional external daemon via `CLAMAV_HOST`/`CLAMAV_PORT`; the default host `clamav` no longer resolves, so it must be set) and `eicar_stub` (dev, test and e2e only).
- Replace `core.E011` with: production accepts `none` or `clamav`, rejects `eicar_stub` (as today) and requires `CLAMAV_HOST` for `clamav`. Log one startup line when `none`, and record the scan backend on the asset so it is visible.
- With `none`, `process_asset` moves an asset from `pending_scan` to `ready` after decode without waiting on a scan. `reject_stale_pending_assets` and the `scan_unavailable`/`malware` reasons stay for the optional `clamav` path.
- Delete the `scan` profile, the `clamav` service and volume from compose, and the "always start with `--profile scan`" guidance. In the CI `integration` job keep a ClamAV service only if the optional backend is kept (see Open decisions); otherwise drop the service and `REQUIRE_CLAMAV`.

**P1-T5 Remove PDF generation.**
- Delete `apps/exports/pdf.py`, the PDF branches in `exports/services.py` and `views.py`, `reportlab` and `pypdf` from `pyproject.toml`/`uv.lock` (and the mypy override), and any fonts or templates. Keep `csv_writer.py` and the CSV path (S19 stays).
- `generate_revision_files` produces CSV only. The revision snapshot and its immutability trigger are untouched (S18).
- **Expand/contract:** stop writing `ScheduleRevision.pdf_asset`, keep the nullable column for one release, and drop it in a later migration. The immutability trigger's column list does not include `pdf_asset_id`, so a later drop does not require recreating it; add a test that the trigger still fires after the migration on both PostgreSQL and SQLite.
- Existing PDF rows: `manage.py report_legacy_pdfs` lists revisions with `pdf_asset` set and uploaded assets that have `content_type=application/pdf`. Keep those files downloadable as attachment only (sandbox CSP, nosniff). If no such rows exist, nothing else is needed.
- Regenerate `backend/openapi.yaml` and `frontend/src/lib/api/schema.d.ts` (`make schema-check` must pass).

**P1-T6 Frontend.** Remove PDF upload and download UI (`asset-uploader.tsx`, `features/schedules/*`), narrow file-picker `accept` lists to the allowlist, show a clear rejection message, and update unit and e2e tests. The `barcode-scanner.tsx` mention of PDF is a comment about barcode payloads; leave it alone.

**P1-T7 Hostile-upload tests.** Extend the existing S11/S13 tests; name new tests `test_s11_*`/`test_s13_*` so `check_register.py` keeps passing. Cover: PDF renamed `.jpg`, SVG with script, HTML polyglot, JPEG with trailing archive, truncated file, decompression bomb, multi-frame WebP, wrong declared type, EXIF GPS stripped, path-like client filename, oversize body, sandbox timeout, sandbox memory limit.

**P1-T8 Register and pinned tests.**
- Amend S12 in `docs/IMPLEMENTATION_PLAN.md` section 11.2 and `docs/SECURITY.md`: scanner `none` is explicit and recorded; `clamav`/`eicar_stub` fail closed when selected. Keep a named `test_s12_*`.
- Update `backend/tests/infra/test_compose_render.py` (service lists no longer include `clamav`), `make check-production` env if needed, `test_check_register.py` if it pins text, and the S23 production-startup test for the new E011.
- Write the ADR (reverses ADR 0017's PDF formats and the ClamAV gate).

**P1-T9 Re-measure.** Record image sizes and resident memory of `backend` and `worker` after removing ClamAV and the PDF libraries; note in `docs/DEPLOYMENT.md`.

Acceptance:
- `make ci` green, including `schema-check`, `check-register`, `check-production`, `layers` and `test-infra`.
- The hostile-upload suite passes; output images contain no EXIF/GPS.
- No `clamav` service, `scan` profile or PDF libraries remain in compose, lockfiles or docs (except the optional external-daemon note).
- Production starts with `SCAN_BACKEND=none` and the checks pass; with `eicar_stub` it still refuses.

Rollback: revert the PR. The only data left behind is the unused nullable `pdf_asset` column and any legacy PDFs, which stay readable.

---

## Phase 2 — Trusted-proxy model (strengthened forwarded headers)

Goal: client IP and scheme are trusted only when the TCP peer is a configured proxy. This must land before any host port is published, and it must work with Traefik, another proxy, or no proxy.

**Problem being fixed.** Today `production.py` trusts `X-Forwarded-Proto` unconditionally and `get_client_ip()` counts entries from the right of `X-Forwarded-For` using `TRUSTED_PROXY_COUNT`. A client that reaches the app directly can spoof both, which defeats per-IP throttling, audit and security-event IPs, and scheme checks.

**P2-T1 Settings.**
- Add `TRUSTED_PROXY_CIDRS` (comma-separated CIDRs, default empty = trust nothing).
- Remove `TRUSTED_PROXY_COUNT` and DRF `NUM_PROXIES` (pre-release; update docs and `.env` examples in the same PR).

**P2-T2 Middleware** `apps/core/middleware/trusted_proxy.py`, first in `MIDDLEWARE`:
1. Read `REMOTE_ADDR` (the TCP peer).
2. If the peer is **not** in `TRUSTED_PROXY_CIDRS`: delete `HTTP_X_FORWARDED_FOR`, `HTTP_X_FORWARDED_PROTO`, `HTTP_X_FORWARDED_HOST`, `HTTP_X_FORWARDED_PORT`, `HTTP_X_FORWARDED_PREFIX`, `HTTP_FORWARDED`, `HTTP_X_REAL_IP` from `request.META`. Set `request.client_ip = REMOTE_ADDR`.
3. If the peer **is** trusted: walk `X-Forwarded-For` right to left, skipping any address inside `TRUSTED_PROXY_CIDRS`; the first untrusted address is `request.client_ip`. If the header is missing or malformed, use the peer. Accept `X-Forwarded-Proto` only when it is exactly `http` or `https`, otherwise delete it. Always delete `X-Forwarded-Host` (hosts are validated by `ALLOWED_HOSTS`; keep `USE_X_FORWARDED_HOST` unset).
4. `SECURE_PROXY_SSL_HEADER` stays as is: it is now safe because untrusted peers cannot supply the header.

**P2-T3 Use one source of truth.**
- `apps/accounts/services.get_client_ip()` returns `request.client_ip` (fall back to `REMOTE_ADDR`).
- Add `apps/core/throttling.py` with `TrustedAnonRateThrottle`, `TrustedUserRateThrottle` and `TrustedScopedRateThrottle` overriding `get_ident()` to use `request.client_ip`. Point `DEFAULT_THROTTLE_CLASSES` at them and replace the three `ScopedRateThrottle()` instantiations (`exports/views.py`, `media/views.py`, `imports/views.py`). `apps.core` is the lowest import-linter layer, so it must not import from other apps; `make layers` enforces this.
- Grep for every place that records an IP (security events, audit metadata, invitations) and route them through the same value.
- Add a startup check: `TRUSTED_PROXY_CIDRS` entries must parse; warn (not error) if a CIDR is `0.0.0.0/0` or `::/0`.

**P2-T4 Interim Node hop (applies only while the Node frontend exists, Phases 2–5).**
- **Spike (1 hour).** Determine whether the Next.js 16 standalone server exposes the TCP peer address to route handlers. VERIFY.
- If yes: the route handler forwards the peer as the last `X-Forwarded-For` entry and strips inbound `X-Forwarded-*`/`Forwarded` headers from untrusted peers using the same CIDR logic (shared config via env).
- If no: interim rule. `APP_BIND` defaults to `127.0.0.1`; a non-loopback bind requires `ALLOW_DIRECT_EXPOSURE=true`, which forces trust-nothing mode (`TRUSTED_PROXY_CIDRS` ignored, client IP is the Node hop for everyone, per-account throttles still apply). Behind Traefik the supported mode is: no published port, `TRUSTED_PROXY_CIDRS` set to the private network that carries the Traefik-to-frontend-to-backend path. Record this limitation in `docs/NETWORKING.md`. Phase 6 removes the limitation.

**P2-T5 Docs** `docs/NETWORKING.md` (new): the three topologies (Traefik, other reverse proxy, direct), exactly what to set for each, how to find the proxy subnet (`docker network inspect proxy`), and a recommendation to pin that subnet in the Traefik network's IPAM so the CIDR is stable.

**P2-T6 Tests.**
- Unit matrix: trusted peer with good/bad/multi-hop XFF; untrusted peer with spoofed XFF/XFP/XFH; IPv6; malformed values; empty CIDR list.
- Integration test over a real socket from an address outside the trusted CIDR proving spoofed headers are ignored for throttling, audit IP, and `request.is_secure()`.
- Regression test that two clients behind one trusted proxy get distinct throttle buckets.
- `config/settings/test.py` loosens `anon` and `user` to 6000/min (ADR 0037/0039). Tests that assert throttling or spoof resistance must override the rates explicitly (as `tests/infra/test_throttle_settings.py` guards production values) so they do not pass vacuously.
- The spoof tests are the S27 register test (see the security register).

Acceptance: all tests pass; grep shows no remaining reads of `HTTP_X_FORWARDED_*` outside the middleware; `docs/NETWORKING.md` merged; ADR written.

Rollback: revert; no data impact.

---

## Phase 3 — Release pipeline, normal compose, bootstrap, local port

Goal: Immich-style experience. Download two files, set three variables, `docker compose up -d`.

### 3.1 Image build and publish

**P3-T1 Release workflow** `.github/workflows/release.yml`, trigger on tag `v*.*.*` (the legacy `phase-15` tag does not match; `v1.0.0-rc1` does, so exclude it or re-cut it per P0-T4):
1. Build `backend` and `frontend` images with buildx for `linux/amd64` and `linux/arm64` (owner confirms platforms).
2. Scan with Trivy; fail on unwaived HIGH/CRITICAL before pushing.
3. Push to `ghcr.io/gekko47/renovation-manager-backend:<version>` and `...-frontend:<version>`. No moving `latest`/`release` tag; compose pins an exact version.
4. Emit SBOM and provenance (`sbom: true`, `provenance: mode=max`) and sign by digest with cosign keyless (`id-token: write`).
5. Render `compose.yaml` with the version baked into the `APP_VERSION` default, then attach `compose.yaml` and `.env.example` to the GitHub release with `gh release upload`.
6. A `workflow_dispatch` dry-run mode builds everything without pushing.

Note: GHCR packages from a private repo are private by default. Document either making the packages public or `docker login ghcr.io` on the NAS.

**P3-T2 Base images and supply chain.**
- Move to the Debian 13 (`trixie`) variants of the Python and Node base images if tags exist for the pinned versions (VERIFY). Goal: retire the allowlist that expires 2027-01-15. If not possible, extend only the specific advisories with a written justification; no blanket extension.
- Pin third-party images (`postgres`, `redis`) by tag and digest.
- Add `.github/dependabot.yml` for `docker`, `github-actions`, `npm` and `uv`/`pip`.
- Remove `apt-get upgrade -y` from Dockerfiles; rely on rebuilt base images so builds are reproducible. Add OCI labels (`org.opencontainers.image.source`, `version`, `revision`).

### 3.2 Compose layout

Files after this phase:

| File | Purpose |
|------|---------|
| `compose.yaml` | Release file. `image:` only, no `build:`. This is the one users download. |
| `compose.build.yaml` | Adds `build:` contexts for local and CI builds. |
| `compose.dev.yaml` | Existing dev override (source mounts, loopback ports, Mailpit), updated to layer on `compose.build.yaml`. |
| `compose.traefik.yaml` | Optional overlay: external `proxy` network and Traefik labels, clears the published port. |
| `deploy/examples/` | Keep media-bind and other examples; move the Traefik example here if the overlay moves. |

**P3-T3 `compose.yaml` shape** (agent writes the full file; hardening flags from the current compose stay):

```yaml
name: renovation
services:
  frontend:
    image: ghcr.io/gekko47/renovation-manager-frontend:${APP_VERSION:-X.Y.Z}
    ports: ["${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:3000"]
    depends_on:
      backend: { condition: service_healthy }
    networks: [private, default]
  backend:
    image: ghcr.io/gekko47/renovation-manager-backend:${APP_VERSION:-X.Y.Z}
    env_file: .env
    environment: { RUN_BOOTSTRAP: "true" }
    volumes: ["${DATA_LOCATION:-./data}:/data"]
    depends_on:
      db: { condition: service_healthy }
      redis: { condition: service_healthy }
    networks: [private]
  worker:                       # same backend image, celery worker command
  beat:                         # same backend image, celery beat command
  redis:                        # pinned, private network only
  db:
    image: postgres:17.x-alpine@sha256:...
    environment: { POSTGRES_PASSWORD: "${DB_PASSWORD:?set DB_PASSWORD}" }
    volumes: ["${DB_DATA_LOCATION:-./postgres}:/var/lib/postgresql/data"]
    networks: [private]
  importer:                     # same backend image, queue "imports"
    profiles: [imports]
    networks: [private, egress]
networks:
  private: { internal: true }
  egress: {}
```

Rules: the database and Redis never publish ports; only `frontend` publishes one; `backend`, `worker`, `beat` stay on `private`; `importer` is the only service on `egress` and mounts no `/data`; keep `read_only`, `cap_drop: ALL`, `no-new-privileges`, tmpfs and resource limits from the current compose.

**P3-T4 Traefik overlay** `compose.traefik.yaml`: join the external `proxy` network, `ports: !reset []` (Compose 2.24+), labels with `Host(\`${PROXY_HOST:?set PROXY_HOST}\`)`, `traefik.docker.network=proxy`, `${TRAEFIK_ENTRYPOINT:-websecure}`, `${TRAEFIK_CERTRESOLVER:-letsencrypt}`. Add a commented security-headers middleware example (HSTS, referrer policy, content-type-options) and a request-body limit note.

### 3.3 Bootstrap

**P3-T5 `manage.py bootstrap`** (idempotent), run by the `backend` entrypoint only when `RUN_BOOTSTRAP=true`; `worker`, `beat` and `importer` wait for `backend` to be healthy.
1. Wait for the database.
2. Take a Postgres advisory lock so concurrent containers cannot race.
3. Check `/data` is writable by the container user; if not, fail with the exact `chown` command to run.
4. Create `/data/media`, `/data/backups`, `/data/secrets` (0700) and the media marker file.
5. If migrations are pending and `BOOTSTRAP_PREMIGRATE_BACKUP=true` (default), take a database dump first (see Phase 4), then `migrate`.
6. If there are zero users and `BOOTSTRAP_ADMIN_EMAIL` plus `BOOTSTRAP_ADMIN_PASSWORD_FILE` are set, create the first admin from the secret file (read once, never logged). No unauthenticated setup endpoint is added. The existing `create_user` command stays as the documented fallback.
7. Release the lock; log a single readiness line.

**P3-T6 Secret key handling.**
- Accept `DJANGO_SECRET_KEY` or `DJANGO_SECRET_KEY_FILE`. If neither is set, generate a 64-byte random key once into `/data/secrets/secret_key` (0600) and log a warning that this file must be in the owner's backups.
- Keep check `core.E002` but evaluate the resolved key (reject placeholder or short values).
- Verified use: `SECRET_KEY` derives the HMAC key behind `hmac_hash` (throttle cache keys, `SecurityEvent.email_hash`) plus Django's own signing and CSRF; MFA uses django-otp and is not derived from it. Losing the key therefore breaks correlation of stored hashes and invalidates signed values, not logins. Still include the key in every backup set (Phase 4) and document it.

**P3-T7 Local mode and https guardrails.**
- `APP_ENV=production` stays the default. Add `ALLOW_INSECURE_HTTP=false` (default). When true: permit an `http://` `PUBLIC_APP_URL`, set cookies non-Secure, disable HSTS, and print a loud startup warning. It must never be enabled implicitly.
- Replace single-origin CSRF config with `TRUSTED_ORIGINS` (comma-separated, scheme required) so a LAN origin can be listed beside the Traefik origin.
- Document the supported local routes: a Traefik LAN hostname with a real certificate (preferred), an SSH tunnel to the loopback port and `http://localhost`, or explicit insecure LAN mode.
- Keep `ALLOWED_HOSTS` explicit; reject `*` in production.

**P3-T8 Single minimal `.env.example`** (release asset) containing only: `APP_VERSION` (optional), `DATA_LOCATION`, `DB_DATA_LOCATION`, `DB_PASSWORD`, `PUBLIC_APP_URL`, `DJANGO_ALLOWED_HOSTS`, `TRUSTED_PROXY_CIDRS`, `BOOTSTRAP_ADMIN_EMAIL`, `BOOTSTRAP_ADMIN_PASSWORD_FILE`, and commented optionals. Move current dev values to `.env.dev.example`. Compose uses `${VAR:?message}` for required values.

**P3-T9 Docs.** Rewrite `README.md` quick start (download compose and `.env.example`, set variables, `docker compose up -d`, upgrade steps). Delete the duplicated sample compose from the README and link to the real file. Move `renovation_app_implementation_plan_v2.md` out of the repo root into `docs/archive/` (or delete once superseded). Update `docs/DEPLOYMENT.md`.

**P3-T10 CI: boot the real stack.** The existing `e2e`, `integration` and `backup-restore` jobs stay, but none boots the release compose under production settings. Add a job `prod-boot`: build images, start the release `compose.yaml` with a generated `.env`, wait for `/health/ready`, log in as the bootstrap admin, upload a valid image and a hostile file, assert the hostile file is rejected, then run the spoofed-header check from Phase 2 against the published port. This job is the proof the production path works.

**P3-T11 Service roles and checks.** Rename role `worker-imports` to `importer` and add `app` (Phase 7) wherever `APP_SERVICE_ROLE` is used: `config/checks.py` (`MEDIA_EXEMPT_ROLES = {beat, importer}`), compose, `test_compose_render.py`, docs. `E010`/`E012` (media marker present and writable) still apply to every role that mounts media. `E002` evaluates the resolved secret (env, file or generated), `E004` honours `ALLOW_INSECURE_HTTP`, `E007` honours `TRUSTED_ORIGINS`.

**P3-T12 Register and pinned tests.** S22 currently asserts `compose.yaml` renders with no published ports. Amend it (ADR plus `docs/IMPLEMENTATION_PLAN.md` section 11.2 and `docs/SECURITY.md`) to: exactly one published port, `${APP_BIND:-127.0.0.1}:${APP_PORT}`, on the web service; none on `db`, `redis`, `backend`, `worker`, `beat` or `importer`; no `privileged`, host network or Docker socket. Update `backend/tests/infra/test_compose_render.py` and the Compose-render assertions for the new files (`compose.yaml`, `compose.build.yaml`, `compose.traefik.yaml`). The existing `e2e` job layers `compose.test.yaml` and `compose.e2e.yaml`; keep it working on the new `compose.build.yaml`.

Acceptance:
- `docker compose up -d` with a three-variable `.env` yields a working app on the published port, with no manual commands.
- Release dry-run produces signed images, SBOM, and the two release assets.
- `prod-boot` job green; upgrade test: start v(N-1), add data, switch to v(N), data intact.
- No `internal: true` conflict: the published service is on a non-internal network.

Rollback: previous tag's compose and images remain usable; bootstrap changes are additive.

---

## Phase 4 — Data management (backups, restore, retention, upgrade safety)

Goal: the app protects its own data on a schedule, from inside the container, using the backup design that already exists (ADR 0030, S24, the green `backup-restore` CI job) instead of a new one. Everything runs from the app image and writes to a local path the owner controls.

### 4.0 What exists today (keep it working)

- **Bundle format** written by `scripts/backup.sh` for one UTC timestamp `<TS>`: `db-<TS>.dump` (`pg_dump -Fc`), `media-manifest-<TS>.json` (`verify_media --write-manifest`), `row-counts-<TS>.json` (`verify_restore --write-summary`), `media-<TS>.tar` (only when a media directory is set), `README-<TS>.txt`, and `manifest-<TS>.json` (sizes and sha256 for every file). Non-destructive: never overwrites, rotates or deletes.
- **Scripts and modes:** `scripts/backup.sh`, `restore.sh`, `restore_test.sh`, `_backup_common.sh`; `DB_MODE=local|compose`. The compose mode needs host Python 3 and the docker CLI.
- **Commands:** `verify_restore`, `verify_media`, `storage_check`, `media_audit`, `init_media_marker`.
- **Make and CI:** `make backup`, `make restore-test`, `make test-s24`; CI job `backup-restore` (PostgreSQL 17 client through `make install-pg-client-17`, `S24_REAL_POSTGRES_RESTORE=1`, bundle uploaded as an artifact); register test S24.
- **Gap this phase closes:** nothing schedules backups, prunes old bundles, takes a backup before migrations, or runs without host tooling.

### 4.1 Data layout

| Path | Contents | Notes |
|------|----------|-------|
| `${DATA_LOCATION}` -> `/data/media` | Re-encoded images, thumbnails, generated CSV exports, media marker | `MEDIA_ROOT` points here. |
| `/data/secrets/` | `secret_key` (only if generated) | Directory 0700, file 0600. Included in bundles. |
| `/data/backups/` | Backup bundles | 0700. Excluded from backing up itself. |
| `${DB_DATA_LOCATION}` -> Postgres data dir | Live database | Local disk only. |
| `/tmp` (tmpfs) | Scratch for decode and exports | Never persisted. |

Process umask is `027`. The container runs as non-root (UID 10001); if `/data` is not writable, bootstrap fails with the exact `chown` command.

### 4.2 Tasks

**P4-T1 Postgres client in the image.** Add `postgresql-client-17` to the backend image, matching the server major. Debian 13 ships it; Debian 12 needs the PGDG repository (CI already installs it for the host through `make install-pg-client-17`). The commands must run as the app user.

**P4-T2 In-container bundle command.** Add `manage.py backup_bundle` that produces the same bundle layout and file names as `scripts/backup.sh`, calling the existing helpers (`verify_media --write-manifest`, `verify_restore --write-summary`, `pg_dump -Fc`) and writing `manifest-<TS>.json`. Output goes to `/data/backups/<TS>/` or the existing flat layout (match what `restore.sh` and S24 expect). Include `secrets/secret_key` in the bundle when present. Keep `scripts/backup.sh` working (host mode stays supported and documented as the alternative); `make backup` and `make restore-test` keep passing unchanged. Optional second destination `BACKUP_EXTRA_PATH`: copy finished bundles with size/mtime skipping (a network share is fine here because it holds backup files, never the live database). Abort and log ERROR below `BACKUP_MIN_FREE_GB` (default 5); never delete anything to make room.

**P4-T3 Schedule and retention (new).** Periodic job `backup_daily`, cron from `BACKUP_SCHEDULE` (default `0 3 * * *`, empty disables). Before Phase 5 it is a Celery beat entry; Phase 5 ports it. Pruning removes whole bundles only: keep `BACKUP_KEEP_DAILY=7`, `BACKUP_KEEP_WEEKLY=4`, `BACKUP_KEEP_MONTHLY=3`, never the newest bundle that passes verification, and never a bundle without a valid manifest. `BACKUP_INCLUDE_MEDIA` (default true) controls whether `media-<TS>.tar` is written; document the size trade-off for large libraries.

**P4-T4 Verification.** Reuse `verify_restore`, `verify_media` and the sha256 manifest. Add `manage.py backup_verify <bundle>` (checksums, `pg_restore --list`, manifest counts, sampled media files) and a weekly periodic `backup_verify`. Failures go to an ERROR log and `manage.py backup_status`. Do **not** use `AuditEvent`: it requires a `project_id` and is project-scoped, so it cannot record system events.

**P4-T5 Restore.** Wrap the existing `scripts/restore.sh` flow in `manage.py restore_bundle <bundle> --confirm`: empty target database only, requires maintenance mode (flag file `/data/maintenance` makes the API return 503 except health endpoints), restores database and media, restores `secret_key` only with `--restore-secret`, runs `verify_restore`, then `migrate --check`. The supported path is restore into a fresh stack (empty `db`, empty `/data`). Update `docs/BACKUP_AND_RECOVERY.md`.

**P4-T6 Upgrade safety.**
- Bootstrap takes a pre-migration bundle when migrations are pending (`BOOTSTRAP_PREMIGRATE_BACKUP=true`, default).
- Migrations are forward-only; rolling back an app version means restoring the pre-migration bundle. Document this.
- Expand/contract rule: destructive migrations ship one release after the code stops using the column or table (as with `pdf_asset`). Add it to the PR checklist and `AGENTS.md`.
- Add a test that fails if the audit append-only triggers or the schedule-revision immutability trigger is missing after `migrate`, on both PostgreSQL and SQLite (S18).

**P4-T7 Operational data retention.** Port the six existing periodic tasks 1:1 and add the missing ones:

| Data | Rule |
|------|------|
| Idempotency keys | Existing daily `purge_idempotency_keys`. |
| Security events | Existing daily `purge_security_events`; document the configured retention. |
| Deleted assets | Existing daily `purge_deleted_assets` (files and rows). |
| Stale pending assets | Existing hourly `reject_stale_pending_assets`. |
| Expired memberships | Existing daily `note_expired_memberships`. |
| Import jobs | New: purge terminal jobs older than `IMPORT_JOB_RETENTION_DAYS` (default 90). |
| Sessions | New (none exists): daily `clearsessions`. |
| Audit events | Never purged (append-only). Add `manage.py export_audit --before DATE` (CSV, read-only) for archiving; document growth. |

**P4-T8 Media integrity (reuse, do not rebuild).** Schedule weekly runs of the existing `verify_media`, `media_audit` and `storage_check`, logging results. Orphan deletion stays an explicit operator action; nothing deletes automatically.

**P4-T9 Data steps for installs coming from the baseline.**
- Assets left in `pending_scan`: bootstrap runs a one-time, idempotent `finalize_pending_assets` that reprocesses them through the sandbox pipeline with the `none` scanner.
- Legacy PDFs: `report_legacy_pdfs` (Phase 1).
- Celery in-flight tasks (before the Phase 5 upgrade): enable maintenance mode and wait until `celery inspect active` is empty.
- If no real data exists, these paths still exist and are tested against a synthetic dataset.

**P4-T10 Postgres settings.** Pin the minor version and digest. Add conservative small-host flags in compose (`max_connections=50`, `shared_buffers=128MB`) and reconcile them with `mem_limit` after measurement. Document major upgrades as dump with the new image, then restore.

**P4-T11 Protect backups.** Bundles hold personal data and the secret key. Keep `/data/backups` at 0700 and encrypt off-site copies with the owner's tooling. Built-in encryption is out of scope. Update the operator schedule section of `docs/BACKUP_AND_RECOVERY.md`.

**P4-T12 CI.** Keep the `backup-restore` job unchanged. Add a step that runs `backup_bundle` inside the release compose stack, destroys the volumes, restores into a fresh stack, and compares row counts, media checksums and trigger presence.

Acceptance:
- S24 and `make restore-test` pass unchanged; the in-container bundle verifies and restores into a fresh stack with identical data.
- A scheduled bundle appears with a valid manifest; retention keeps the right bundles and never the last verified one.
- A pre-migration bundle is taken automatically on upgrade and can be restored.
- `backup-restore` CI job green; docs updated. `scripts/backup.sh` and `restore.sh` stay as the documented host-mode alternative (not removed in Phase 8).

Rollback: backup features are additive; disable with an empty `BACKUP_SCHEDULE`.

---

## Phase 5 — Remove Redis, Celery and beat (optional but recommended)

Goal: fewer moving parts. Background work and cache move into Postgres. This phase is gated by a spike. On a no-go, skip the phase: Celery and Redis stay, and Phases 6–7 still apply with Redis as a third service.

**P5-T0 Spike (time-box one day).** Evaluate Procrastinate (Postgres-backed queue with periodic tasks, retries, named queues, locks, Django integration) against this repo. Check: Django 5.2 and Python 3.13 support; database driver compatibility (VERIFY which driver the project uses); periodic tasks with cron; retry and backoff; separate queues; stalled-job recovery; graceful shutdown; enqueue after commit; sync task execution; worker concurrency flag. Write an ADR with go or no-go. If no-go, evaluate `django-tasks` once; if that also fails, skip this phase. Note that Procrastinate is PostgreSQL-only, so adopting it closes the SQLite option in Appendix A; record that trade-off in the ADR.

**P5-T1 Port the 11 tasks.** Five enqueued tasks: `send_invitation_email`, `send_email`, `process_asset`, `process_import_job`, `generate_revision_files`. Six periodic tasks: core health, purge idempotency keys, purge security events, purge deleted assets, reject stale pending assets, note expired memberships (plus the Phase 4 additions). Keep the existing rules: id-only arguments, reload and re-check state inside the task, safe to re-run. The tasks live in each app's `tasks.py` (`projects`, `accounts`, `media`, `exports`, `imports`, `core`); keep their dotted names stable for the periodic registrations. `generate_revision_files` currently has soft/hard limits of 300/360 s (see P5-T5).

**P5-T2 Queues and isolation.** Two queues: `default` and `imports`. Only the `importer` consumes `imports`; the main worker must never take import jobs (ADR 0027 isolation preserved). Add a test proving it.

**P5-T3 Enqueue semantics.** Enqueue after commit at the five call sites so a rolled-back transaction never leaves a job behind. Use queueing locks so periodic jobs cannot pile up.

**P5-T4 Retries.** Email: 5 tries, exponential backoff. `process_asset`: 3 tries, then mark the asset rejected with `processing_failed`. Import jobs: no automatic retry on validation or SSRF failures (closed error taxonomy); 2 tries on network errors. Revision files: 3 tries.

**P5-T5 Time limits without Celery.** The Celery 300/360 s limits disappear, so limits live inside the risky operations: sandbox child limits (Phase 1), `safe_http` deadlines (existing), SMTP timeout, and a worker-connection `statement_timeout`. Enable the queue's stalled-job recovery so a killed worker's job is retried.

**P5-T6 Cache and throttles.** Switch `CACHES` to `django.core.cache.backends.db.DatabaseCache`, run `createcachetable` in bootstrap, and keep throttles on the shared cache. Test throttle counters under concurrent requests. Remove `REDIS_URL` and `REDIS_HEALTH_REQUIRED`.

**P5-T7 Remove.** `redis` and `beat` services and images; `celery`/`redis` dependencies; Celery settings and `config/celery.py`; `core.E006` (production requires `REDIS_URL`); `REDIS_URL`, `REDIS_HEALTH_REQUIRED` and the `if REDIS_URL:` cache branch in `base.py`; the Redis check in `/health/ready`; Redis in `compose.dev.yaml`, `compose.e2e.yaml`, `compose.test.yaml`; the Redis service in the CI `integration` job; related docs and ADR 0005 notes. Update `test_compose_render.py` (the service list pins `redis` and `beat`) and the S23 production-startup test.

**P5-T8 Health.** Keep the `core-health` periodic job as a heartbeat. Add `manage.py worker_heartbeat --max-age 900` for the worker container healthcheck. `/health/ready` stays database plus migrations.

**P5-T9 Compose.** `worker`: queue `default`, concurrency 2, `stop_grace_period: 60s`. `importer`: queue `imports`. Re-measure memory and set `mem_limit` from real numbers.

**P5-T10 Tests.** Idempotent re-run of every task; kill the worker mid-task and confirm recovery; queue isolation; periodic schedule fires once; throttle under concurrency; failure paths leave assets and jobs in a defined terminal state.

Acceptance: the stack runs with no Redis and no beat; the CI `prod-boot`, `backup-restore` and hostile-upload jobs stay green; an upgrade from the Phase 4 release works with the documented drain step.

Rollback: restore the pre-migration backup and run the previous release. The queue tables are ignored by the old release.

---

## Phase 6 — Single web image: static frontend served by Django (gated)

Goal: remove the Node runtime, the `frontend` image and the `/api` proxy hop. This is the highest-risk phase; it is gated by a spike and can be skipped, in which case the plan stops at the Phase 5 release and Node stays.

**P6-T1 Spike (time-box two days).** Build the frontend with `output: "export"` and list every blocker. Known candidates:
- Route handlers `app/api/[...path]/route.ts` and `app/healthz/route.ts` are not allowed in a static export and are removed.
- `src/proxy.ts` (the per-request CSP nonce) is not supported in a static export and is replaced (P6-T5).
- `app/layout.tsx` calls `await headers()` (verified) only to force dynamic rendering so Next applies the per-request nonce; remove it with the nonce mechanism.
- 9 dynamic page segments cannot be enumerated at build time: `invite/[token]`, `projects/[id]` and, under it, `options/[optId]`, `orders/[oid]`, `requirements/[reqId]`, `rooms/[roomId]`, `schedules/[revId]`, `suppliers/[sid]`, `visits/[vid]`. The tenth dynamic path, `api/[...path]`, is the route handler being removed.
Write an ADR with go or no-go. No-go: stay on the Phase 5 release.

**P6-T2 Routing approach (placeholder params).** Give every dynamic segment `generateStaticParams` returning one placeholder (for example `_`), so the build emits one HTML file per route shape (such as `/projects/_/rooms/_/index.html`). Generate `routes.json` at build time mapping route patterns to those files. Django serves the placeholder file for any real path that matches a pattern.

**P6-T3 Client param hook.** Replace `useParams()` in the dynamic pages with a `useRouteParams()` hook that parses the real values from the browser pathname using the same route table. Update internal links and tests. Add a unit test per dynamic route.

**P6-T4 Same-origin API.** The browser calls `/api/v1/...` on the same origin. Delete `src/lib/proxy.ts`, the route handlers and `BACKEND_INTERNAL_URL`. Verified duties to reproduce in Django before this phase merges (P6-T8): request-header allow-list, response-header filtering, request-id validation (`^[A-Za-z0-9_-]{1,64}$`), an API path allow-list that rejects traversal (S20), `Content-Length` cap, per-path timeouts, and forwarded-header handling.

**P6-T5 CSP nonce without Next.js middleware (ADR 0007 reversal).**
- Post-build script `frontend/scripts/inject-nonce-placeholder.mjs` rewrites every `<script` tag in the exported HTML to `<script nonce="__CSP_NONCE__"`.
- Django generates a fresh nonce per HTML response, replaces `__CSP_NONCE__`, and sets the same CSP as today: `default-src 'self'; script-src 'self' 'nonce-<n>' 'strict-dynamic'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'; form-action 'self'`.
- Also set `Permissions-Policy: camera=(self)`, `X-Content-Type-Options`, `Referrer-Policy`, and (when HTTPS) HSTS.
- Test: no exported HTML contains a `<script` without the placeholder; a response has a unique nonce each time; inline script without the nonce is blocked in the browser e2e.

**P6-T6 Django serving.**
- WhiteNoise serves `/_next/static/*` with immutable caching. HTML responses use `Cache-Control: no-store`.
- New `spa` view resolves paths through `routes.json`, returns 404 for unknown routes, and never handles `/api/`, `/health*` or media paths.
- `/healthz` moves to Django.
- Next config: `images.unoptimized: true` (no `next/image` is used today).

**P6-T7 Dockerfile.** One multi-stage Dockerfile: Node stage builds `frontend/out`; Python runtime stage copies it to `/app/frontend`. Node is absent from the runtime stage. Remove the `frontend` image from the release workflow and the `frontend` service from compose. The published port now maps to the app (`${APP_PORT:-8080}:8000`).

**P6-T8 Parity of Node-proxy duties in Django.**
- Request-id handling: accept an inbound `X-Request-ID` only if it matches `^[A-Za-z0-9_-]{1,64}$`, otherwise generate one; reuse the existing logging field.
- Body size: reject by `Content-Length` before reading the body (413), plus `DATA_UPLOAD_MAX_MEMORY_SIZE` and streaming caps for uploads.
- Path handling tests for encoded traversal and double slashes (this is S20 moving to Django).
- Per-path timeouts: the Node tier allowed 120 s for assets, uploads, exports, schedule revisions and reports and 30 s elsewhere. Django has one worker timeout, so set `--timeout 120`, keep database `statement_timeout` and external-call deadlines short, and document Traefik's read and idle timeouts.
- Security headers on API and HTML responses come from Django middleware instead of the Next response filter; keep the response-header allow-list behaviour as tests.
- Gunicorn: `--worker-class gthread --workers 2 --threads 4 --timeout 120 --graceful-timeout 30 --keep-alive 5 --limit-request-line 4094 --limit-request-fields 50 --limit-request-field_size 8190 --worker-tmp-dir /dev/shm`. This protects against slow-client exhaustion now that Node no longer sits in front. Document Traefik read/idle timeouts.

**P6-T9 Trust model.** Remove the interim Node-hop rule from P2-T4. Django now sees the real TCP peer, so direct LAN exposure is supported and `ALLOW_DIRECT_EXPOSURE` is deleted.

**P6-T10 Tests.** Update Playwright e2e and `compose.e2e.yaml` to a single origin; add deep-link refresh tests for every dynamic route; add `/api` never falls through to the SPA.

**P6-T11 Register and pinned tests.** S20 ("Frontend proxy forwards only `/api/v1/…`, strips disallowed headers, rejects traversal and oversize bodies") is retargeted to the Django equivalents: amend `docs/IMPLEMENTATION_PLAN.md` section 11.2 and `docs/SECURITY.md`, delete the Node proxy unit tests, add backend tests named `test_s20_*`, and keep `make check-register` green. Regenerate `backend/openapi.yaml` and `frontend/src/lib/api/schema.d.ts` if health or API paths change. Update `compose.e2e.yaml` and `scripts/e2e.sh` for the single origin; keep the strict-mode `alert` locator fix in `a-axe-sweep.spec.ts` (the Next route announcer element is still present).

Acceptance: runtime image has no Node (`docker run --rm <image> which node` fails); all e2e pass on one origin; CSP tests pass; deep links work on refresh; image count in the release is one.

Rollback: previous release (Phase 5) with Node. No data migration is involved.

---

## Phase 7 — One container runtime: `app` + `db` (+ `importer`)

Goal: the web server and background worker share one container without a root supervisor. If Phase 6 was a no-go, still run this phase for `backend` + `worker` only (the `frontend` container stays separate).

**P7-T1 Runner** `backend/runner.py` (about 60 lines, no s6, no supervisord):
- Start `gunicorn config.wsgi:application -c gunicorn.conf.py` and `procrastinate worker --queue default --concurrency 2` as child processes.
- Forward SIGTERM and SIGINT to both; wait up to the stop grace period.
- If either child exits unexpectedly, terminate the other and exit non-zero so Docker restarts both ("fail together").
- Run as the non-root app user throughout. Set `init: true` in compose (zombie reaping) and `stop_grace_period: 60s`.
- If Phase 5 was a no-go, the runner starts `celery worker` plus `celery beat` instead and Redis remains a third service.

**P7-T2 Importer container.** Same image, command `importer` (starts `procrastinate worker --queue imports` only). Requirements: `APP_SERVICE_ROLE=importer` (already exempt from the media-marker checks, as `worker-imports` is today); `egress` and `private` networks; no `/data` mount; read-only root; `cap_drop: ALL`; its own `IMPORTER_SECRET_KEY` (a different Django secret from the app, so a compromised importer cannot forge sessions or tokens, VERIFY that the importer path needs nothing signed by the main key); off by default behind `profiles: [imports]` and `FEATURE_URL_IMPORT`.

**P7-T3 Healthchecks.** `app`: `/health/ready` (database reachable, migrations applied). Worker liveness inside `app` is checked with `manage.py worker_heartbeat` (also run by the container healthcheck) and logged. `importer`: `worker_heartbeat --queue imports`.

**P7-T4 Compose.** Rename services to `app`, `db`, `importer`; `app` runs with `APP_SERVICE_ROLE=app`, which is not exempt, so `E010`/`E012` apply to it. `app` is on `private` and `default`; `db` only on `private`; `importer` on `private` and `egress`. Update `compose.traefik.yaml` target port to 8000 and the dev, e2e and test overrides.

**P7-T5 Resource limits.** Measure under a load script (a 50-photo upload batch plus normal browsing). Set `mem_limit` for `app` from measured peak plus headroom (expect about 1 GiB) and for `db` (expect 512 MiB). Cap decode concurrency so a photo batch cannot starve web requests; keep worker concurrency at 2.

**P7-T6 Docs.** Update README quick start, `docs/DEPLOYMENT.md` and the architecture diagram.

Acceptance: `docker compose up -d` starts exactly `app` and `db`; killing the worker process restarts the container and loses no jobs; `docker inspect` shows non-root, read-only root, no added capabilities; all CI jobs green; upgrade test from the Phase 5 release passes.

Rollback: previous release plus restore of the pre-migration backup if the schema changed.

---

## Phase 8 — Hardening verification and release

Goal: prove the security claims and ship.

**P8-T1 Egress isolation (network layer for URL import).** Pin the `egress` network subnet in compose (`ipam`) and document host firewall rules in `docs/NETWORKING.md` that block traffic from that subnet to private and link-local ranges (RFC1918, `169.254.0.0/16`, IPv6 equivalents) using the `DOCKER-USER` chain. Provide `scripts/check-egress-isolation.sh` (operator-run) that starts a throwaway container on the `egress` network and tries to reach private targets and the metadata address. Note that NAS operating systems may restrict iptables and that DNS forwarding must be tested after the rules are applied. The app-level SSRF client remains the first layer and is unchanged.

**P8-T2 Security verification suite** (CI, one job `security-verify`):
- Forwarded-header spoof tests (Phase 2) against the published port.
- Hostile uploads and SSRF suites.
- Cookie flags, CSRF, CSP and header assertions on HTML, API and media responses.
- Slow-request test against gunicorn `gthread` settings.
- Logs contain no secrets or admin passwords.
- `docker inspect` assertions: non-root, read-only root, no privileged, no `docker.sock`, only expected capabilities, only the published port exposed.
- `cosign verify` of the release images; SBOM present; Trivy clean or waived with justification.

**P8-T3 Clean up.** Keep `scripts/backup.sh`, `restore.sh`, `restore_test.sh` and `_backup_common.sh` as the documented host-mode alternative (Phase 4 adds the in-container path beside them). Remove obsolete compose files and docs, and update the `Makefile` (`up`, `build-images`, `compose-check`, `backup`) and `scripts/fresh_clone_test.sh` to the new layout.

**P8-T4 Docs.** Rewrite `docs/DEPLOYMENT.md` and `docs/OPERATIONS.md`, update `docs/BACKUP_AND_RECOVERY.md`, `docs/NETWORKING.md`, `docs/SECURITY.md` (updated threat model: what moved, what changed in trust boundaries), `docs/BLOCKERS.md`, `docs/HANDOVER.md`, `CHANGELOG`.

**P8-T5 Release candidate.** Tag `vX.Y.0-rc1`. On the real target host, follow only the README from scratch. Fix every documentation gap found. Run an upgrade from the previous release. Then tag the final release.

Acceptance: the Definition of Done below is met.

---

## Security fix register

Control IDs here are `C01`–`C20`. The repo's own register (S01–S26, enforced by `scripts/check_register.py` against `docs/IMPLEMENTATION_PLAN.md` section 11.2 and `docs/SECURITY.md`) stays authoritative. Each control either amends an existing S-id (S-id text and named test updated, same number) or becomes a new S-id from S27 onward. Add the ids, their named tests, and the checker's expected count in the same PR that introduces the control.

| ID | Fix | Register | Phase |
|----|-----|----------|-------|
| C01 | Forwarded headers trusted only from `TRUSTED_PROXY_CIDRS`; stripped otherwise | new S27 | 2 |
| C02 | Upload allowlist by magic bytes; PDF, SVG, HTML, archives rejected | amend S11 | 1 |
| C03 | Sandboxed decode and re-encode with memory, CPU and time limits; EXIF/GPS stripped | amend S13, new S28 | 1 |
| C04 | Media served with server-set type, nosniff, sandbox CSP, CORP | amend S14 | 1 |
| C05 | Scanner gate replaced by an explicit `none`/`clamav` choice, recorded on the asset | amend S12 | 1 |
| C06 | No unauthenticated setup endpoint; first admin from a secret file | new S29 | 3 |
| C07 | Secret key from env or file, or generated once into `/data/secrets` (0600) and backed up | amend S23 | 3 |
| C08 | Loopback bind by default; one published port; `ALLOW_INSECURE_HTTP` explicit and noisy | amend S22 | 3 |
| C09 | Signed images, SBOM, provenance, digest-pinned third-party images, Trivy gate | `security` job | 3 |
| C10 | Trixie base images; no `apt-get upgrade` in builds; allowlist retired | `security` job | 3 |
| C11 | Throttles and audit/security-event IPs use the trusted client IP | amend S08, S27 | 2 |
| C12 | Per-request CSP nonce preserved through a build-time placeholder | new S30 | 6 |
| C13 | Node-proxy duties (path allow-list, body cap, request id) moved into Django | amend S20 | 6 |
| C14 | Slow-client protection (gthread, timeouts, request limits) | new S31 | 6 |
| C15 | No root supervisor; fail-together runner; `init: true` | amend S22 | 7 |
| C16 | Importer has its own secret key, no media mount, egress-only network | amend S25, new S32 | 7 |
| C17 | Network-level egress block and verification script | operator check | 8 |
| C18 | Throttle state in a shared cache, tested under concurrency | amend S08 | 5 |
| C19 | Pre-migration bundle and restore tested in CI | amend S24 | 4 |
| C20 | Backups 0700; off-site encryption documented | amend S24 | 4 |

Amendments forced by removals: S12 (scanner outage fails closed) applies only when a scanner is selected; S20 (frontend proxy) moves to Django; S22 (no published ports) allows the single loopback-bound port; S23 (stub scanner refusal) is rewritten for the new `core.E011`.

---

## CI verification matrix

The repo already runs nine jobs (run #25 green). Keep them, extend them as below, and add the four new ones.

| Job | State | Change |
|-----|-------|--------|
| `lint-typecheck-layers` | existing | Import-linter contracts cover new modules; `check-register` expected count updated (Phases 1, 3, 6, 7) |
| `test-backend` | existing | Hostile-upload, forwarded-header, queue and runner tests; 85% coverage gate kept |
| `test-frontend` | existing | Route table, `useRouteParams`, CSP placeholder tests; 70% lines gate kept (Phase 6) |
| `schema-check` | existing | Regenerated `openapi.yaml` and `schema.d.ts` when PDF fields go (Phase 1) and on any API change |
| `compose-check` | existing | `make test-infra` updated for the new compose files and service sets (Phases 1, 3, 5, 7); `build-images` builds the published images |
| `e2e` | existing | Single origin and the Project tools helper (Phase 6) |
| `security` | existing | Trivy on published images, SBOM, cosign verify, allowlist retirement (Phases 3, 8) |
| `integration` | existing | Drop Redis (Phase 5); drop ClamAV unless the optional backend is kept (Phase 1); add queue tests |
| `backup-restore` | existing | Unchanged; add the in-container bundle restore step (Phase 4) |
| `release-dry-run` | new | Build, scan, SBOM, sign, release assets (Phase 3) |
| `prod-boot` | new | Release compose under production settings, upload, spoof test (Phase 3) |
| `upgrade` | new | Previous release to current with data intact (Phase 3 onward) |
| `runtime-hardening` | new | `docker inspect` assertions and runner fail-together (Phase 7) |

---

## Risk register

| # | Risk | Mitigation |
|---|------|------------|
| R1 | Static export blocked by Next.js 16 constraints | Spike and ADR; fallback keeps Node (stop at Phase 5) |
| R2 | Procrastinate does not fit | Spike; fallback keeps Celery and Redis; see Appendix A |
| R3 | GHCR packages private; NAS cannot pull | Make packages public or document `docker login` |
| R4 | arm64 builds slow in CI | Build amd64 only unless the host needs arm64 |
| R5 | CSP regression after Node removal | Placeholder test and browser e2e |
| R6 | Secret key lost | Backed up with sets; documented consequence |
| R7 | OOM under photo batches | Measured limits, decode concurrency cap |
| R8 | NAS OS blocks `DOCKER-USER` rules | App-level SSRF checks remain; document the gap and the check script |
| R9 | Migrations make rollback impossible | Forward-only rule, pre-migration backup, expand/contract |
| R10 | Hidden dependency on removed Celery features | Inventory in Phase 0; tests in Phase 5 |
| R11 | Test-pinned shapes drift (compose render, register, OpenAPI, layers, coverage) | Each phase updates the pinned tests in the same PR and runs the full gate |
| R12 | PDF removal drops a user-visible capability (PDF quotes, receipts, sheets) | Release notes, UI copy, owner confirmation (Open decisions) |
| R13 | Tag baseline confusion (`v1.0.0-rc1` sits at pre-fix `deda1b1`) | Decide in P0-T4; release workflow ignores legacy tags |

---

## Open decisions for the owner

Defaults are what the agent uses if no answer is given.

1. Image platforms: default `linux/amd64` only; add `linux/arm64` if the host needs it.
2. HEIC/HEIF uploads: default off.
3. Does real data exist in the baseline? Default: assume none, still build and test the migration paths.
4. Queue choice: default Procrastinate if the spike passes. Choosing it closes the SQLite option (Appendix A); the ADR must record this.
5. Static export: go or no-go after the Phase 6 spike.
6. GHCR packages public or private: default public.
7. Retention values for security events and import jobs: defaults in Phase 4.
8. Reverse proxy examples beyond Traefik (Caddy or nginx): default Traefik only.
9. Keep or delete the optional external `clamav` backend code: default keep the code with no compose service (costs one ClamAV service container in `integration`); delete it to drop that job dependency.
10. Confirm receipts, quotations, technical sheets and business cards become image-only (default yes).
11. Baseline tag and first consolidation version number (P0-T4).

---

## Appendix A — Deferred: SQLite evaluation

Not part of the main path. Run only after Phase 7 if the owner wants a one-container, one-file option.

- The migrations already carry SQLite branches for the audit and schedule triggers, and settings fall back to SQLite when `DATABASE_URL` is unset (ADR 0005), but SQLite has only ever run locally, never in CI or production.
- Settings needed: WAL mode, a busy timeout, and `transaction_mode: "IMMEDIATE"` (Django 5.1+) so every `atomic` block takes the write lock at start. This is what makes the 44 `select_for_update` call sites safe, because that call is ignored on SQLite.
- Run the full backend suite on SQLite in CI. Race tests that only mean something on Postgres must be re-expressed or skipped explicitly with a reason.
- Add a SQLite branch to backup and restore (`VACUUM INTO` or the SQLite backup API). The database file must be on local disk.
- **Conflict to resolve first:** Procrastinate is PostgreSQL-only. If SQLite is a goal, choose a queue that supports both (for example a database-backed `django-tasks` backend plus a small periodic scheduler) in the Phase 5 spike, or accept that adopting Procrastinate ends the SQLite option.
- Decision gate: SQLite is adopted only if the suite is green on it and the owner accepts serialized writers.

---

## Appendix B — Final environment reference

| Variable | Default | Purpose |
|----------|---------|---------|
| `APP_VERSION` | baked into release compose | Image tag for all services |
| `APP_BIND` / `APP_PORT` | `127.0.0.1` / `8080` | Published host address and port |
| `DATA_LOCATION` | `./data` | Host path mounted at `/data` |
| `DB_DATA_LOCATION` | `./postgres` | Host path for Postgres data (local disk) |
| `DB_PASSWORD` | required | Database password |
| `PUBLIC_APP_URL` | required | Public https URL |
| `DJANGO_ALLOWED_HOSTS` | required | Explicit hosts, no `*` |
| `TRUSTED_ORIGINS` | `PUBLIC_APP_URL` | Extra CSRF origins with scheme |
| `TRUSTED_PROXY_CIDRS` | empty | Proxy CIDRs trusted for forwarded headers |
| `ALLOW_INSECURE_HTTP` | `false` | Explicit insecure LAN mode |
| `DJANGO_SECRET_KEY` / `_FILE` | generated into `/data/secrets` | Application secret |
| `BOOTSTRAP_ADMIN_EMAIL` / `BOOTSTRAP_ADMIN_PASSWORD_FILE` | unset | First admin when no users exist |
| `BOOTSTRAP_PREMIGRATE_BACKUP` | `true` | Backup before applying migrations |
| `APP_SERVICE_ROLE` | `app` / `importer` | Selects the media-marker checks per service |
| `ALLOWED_UPLOAD_TYPES` | `image/jpeg,image/png,image/webp` | Optional override of the allowlist in `KIND_ALLOWED_FORMATS` |
| `UPLOAD_MAX_BYTES` / `UPLOAD_MAX_PIXELS` | existing | Upload limits |
| `UPLOAD_DECODE_MEMORY_MB` / `_CPU_SECONDS` | `768` / `20` | Decode sandbox limits |
| `SCAN_BACKEND` | `none` | `none` or `clamav` (external daemon) |
| `CLAMAV_HOST` / `CLAMAV_PORT` | unset | Only with `clamav` |
| `FEATURE_URL_IMPORT` | `false` | Enable URL import |
| `URL_IMPORT_MAX_BYTES` / `_TIMEOUT_SECONDS` | `2097152` / `10` | Fetch limits |
| `IMPORTER_SECRET_KEY` | required if importer runs | Separate secret for the importer |
| `IMPORT_JOB_RETENTION_DAYS` | `90` | Purge terminal import jobs |
| `BACKUP_SCHEDULE` | `0 3 * * *` | Cron for backups; empty disables |
| `BACKUP_KEEP_DAILY/WEEKLY/MONTHLY` | `7` / `4` / `3` | Retention |
| `BACKUP_EXTRA_PATH` | unset | Optional second backup destination |
| `BACKUP_MIN_FREE_GB` | `5` | Skip backup below this free space |
| `PROXY_HOST` / `TRAEFIK_ENTRYPOINT` / `TRAEFIK_CERTRESOLVER` | required / `websecure` / `letsencrypt` | Traefik overlay only |

---

## Definition of done

1. A fresh host with only the README, `compose.yaml` and a short `.env` runs `docker compose up -d` and gets a working app on one published port, with no manual commands.
2. Running containers are `app` and `db` (plus `importer` when enabled), all non-root, read-only root, no extra capabilities.
3. Images are published to GHCR under one version, signed, with SBOM, and the release carries `compose.yaml` and `.env.example`.
4. Forwarded headers are trusted only from configured CIDRs; the spoof tests pass.
5. Only allowlisted images can be uploaded; the hostile-upload suite passes; ClamAV and PDF code are gone.
6. URL import works with its SSRF checks, only in the isolated `importer`, with the egress verification script documented.
7. Backups run on schedule, verify, retain correctly, and restore into a fresh stack; pre-migration backups are automatic.
8. Upgrade from the previous release preserves data.
9. All CI jobs in the matrix are green; docs, ADRs, `BLOCKERS.md` and `HANDOVER.md` are current.
10. The repo gates hold: `make ci` equivalents (lint, typecheck, layers, test-backend and test-frontend coverage gates, schema-check, compose-check, check-register, check-production, migrations-check, security) are green, and OpenAPI plus generated types are in sync.
11. The security register passes `make check-register` with the amended S11–S14, S20, S22–S25 and the new S27+ entries, each with a named test.
