# ADR 0042 — Consolidation Phase 1: image-only uploads, legacy PDF handling, decode sandbox and optional scanner

Status: Accepted for implementation (2026-12-17).

Scope: Consolidation Phase 1A (PDF generation/UI removal, legacy compatibility) and
Phase 1B (upload hardening, decode sandbox, scanner seam, serving headers,
S28–S31 register expansion) under `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`
and ADR 0041 decision 1.

## Decisions

1. **Phase 1A is truly image-only (option (a)).** PDF upload acceptance is
   removed in Phase 1A from magic-byte detection, `KIND_ALLOWED_FORMATS`, the
   `process_asset` branch and all PDF-accepted test fixtures. PDF uploads are
   rejected as unsupported types (415). Phase 1B delivers the remaining
   upload/decode/scanner/serving hardening and all S28–S31 register entries.
2. **Legacy PDFs are read-only and expand/contract.** `ScheduleRevision.pdf_asset`
   remains as a nullable legacy model field/column for one release (no drop
   migration, no writes, not serialized/OpenAPI). New revisions generate CSV
   only. The existing `schedule-revisions/{id}/pdf/` route is retained as a
   narrow legacy attachment download that only serves an existing `pdf_asset`
   with the same visibility/capability checks, attachment disposition, CSP
   sandbox, nosniff, CORP and private no-cache headers; missing legacy asset is
   404. Media purge protection for `pdf_asset` references stays. A report-only
   `report_legacy_pdfs` command lists legacy revisions/assets (no deletes, no
   bytes). `RemoveField` is scheduled for a later release after one deployed
   release, with a PostgreSQL trigger regression test.
3. **Declared/detected MIME policy.** Detection is magic-byte based. Missing,
   empty or generic `application/octet-stream` declared types are treated as
   unspecified and rely on magic-byte detection plus kind/type allowlists. Any
   other declared MIME must normalise (`image/jpg` → `image/jpeg`,
   `image/x-png` → `image/png`) to the detected image type, otherwise the
   upload is rejected (400). `ALLOWED_UPLOAD_TYPES` defaults to the narrow
   `image/jpeg,image/png,image/webp` allowlist.
4. **Animation and trailing data.** Animated/multi-frame images are rejected by
   default (reversing ADR 0017's flatten-to-first-frame behaviour for
   animations). JPEGs with non-whitespace trailing data after EOI (for example
   an appended archive) are rejected. Truncated/corrupt headers are rejected at
   upload (400); the worker still re-validates in the sandbox.
5. **Sandboxed decode/re-encode.** Decoding, EXIF/GPS stripping, re-encoding and
   thumbnails run in a narrow parent/child sandbox (`apps/media/sandbox.py` +
   `apps/media/sandbox_decode.py`). Limits come from
   `UPLOAD_DECODE_MEMORY_MB=768`, `UPLOAD_DECODE_CPU_SECONDS=20` and a 30s wall
   timeout (`UPLOAD_DECODE_WALL_TIMEOUT_SECONDS`). Child failures, non-zero
   exits, timeouts and resource failures map to the existing `invalid_image`
   rejection; `resource` limits are applied only where supported. Decode
   concurrency is bounded by a semaphore (`UPLOAD_DECODE_CONCURRENCY=2`);
   per-service memory/CPU hardening is finalised with the single-runtime work
   in Phase 7.
6. **Scanner modes.** `SCAN_BACKEND` accepts explicit `none`, `clamav` and
   `eicar_stub`. Base default is `none`; development/test/e2e stacks set
   `eicar_stub` explicitly. Production checks (E011) accept `none` or `clamav`,
   reject `eicar_stub`, empty and unknown values, and require an explicit
   non-default `CLAMAV_HOST` for `clamav`. `none` logs one startup line and
   still enforces mandatory image validation and sandbox decode before assets
   become `ready`; `clamav` fails closed when unavailable with no silent
   fallback. The effective backend is stored on `MediaAsset.scan_backend`
   (read-only; blank for legacy) and recorded in upload audit metadata. No
   bundled ClamAV service/profile/volume is shipped; CI keeps a separate
   optional `clamav-integration` job.
7. **Serving headers.** Media and export responses use server-side content
   type, nosniff, CSP sandbox, `Cross-Origin-Resource-Policy: same-origin`,
   server-generated `Content-Disposition` on every response (images inline,
   CSV/legacy PDFs as attachment), `Cache-Control: private, no-cache` and safe
   304 headers. `text/html` and `image/svg+xml` are never served from media.

## Consequences

- Receipts/quotations/technical sheets/business cards can no longer be attached
  as PDFs; image-only is enforced by magic bytes and the sandbox.
- Operators are secure without ClamAV by default; scanning is an explicit
  optional backend. Existing legacy PDF assets and revision downloads remain
  readable under authorisation until the later column removal.
- The security register expands to S01–S31 in the same change as the named
  tests and mirror updates; S12 and S23 wording reflects scanner `none`/`clamav`
  semantics.
