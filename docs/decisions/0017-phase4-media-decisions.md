# ADR 0017 — Phase 4 media ambiguity decisions

Status: Accepted (2026-12-14). Simplest secure option per plan §0.4. Resolves
plan-review findings C1–C5, H1–H5, M1–M7, L1–L4 for the Phase 4 media pipeline.

## ADR-1 (C1) Capability and visibility

§5.1 has only `media.upload`. No new capability is added. Reads and content
serving require `project.view` plus §5.2 visibility; **all** writes (upload,
PATCH label/caption, share/unshare, link/unlink, DELETE) require
`media.upload`. Link/unlink additionally requires `catalog.write` (checked in
the view/service, since `capability_map` carries one capability per action).
External members (builder/viewer) see only `visibility=shared` + `ready`
assets (else 404); internal members see `pending_scan`/`ready`/`rejected`,
never `deleted`. Content is `ready`-only for everyone. There is no asset
restore endpoint.

## ADR-2 (C5) AssetLink authorisation and target registry

`media/targets.py` is a registry mapping `target_type` → (app_label,
model_name) resolved lazily via `apps.get_model`, plus an optional
external-visibility hook. `requirements.AppConfig.ready()` registers `room`
and `requirement` only in Phase 4; later phases register the rest. Link
creation verifies the target exists in the same project and is not archived
(mirroring `ProjectScopedPrimaryKeyRelatedField`). External asset visibility
= shared + ready AND (no links OR ≥1 linked target visible to the member).
The visibility hook is supplied by the owning app's registration, so `media`
(layer 4) never imports `requirements` (layer 5) upward.

## ADR-3 (H1) Quota accounting

Per-project quota `PROJECT_UPLOAD_QUOTA_BYTES` is counted in the upload
transaction under a project row lock (`select_for_update`) as the sum of
`size_bytes` over `ready` + `pending_scan` non-deleted assets. Per-file
`UPLOAD_MAX_BYTES` is enforced while streaming to quarantine; exceeding it
aborts with 413, deletes the partial file and creates no row. Quota excess
is also 413. Uploads are throttled by `ScopedRateThrottle` scope `uploads`
(60/hour/user) on create; the backend is the authority (the frontend proxy
timeout is only a transport bound).

## ADR-4 (H2) Image handling

Type detection is signature-only (JPEG/PNG/WebP/PDF magic bytes); SVG, HEIC
and everything else → 415. Kind/type mismatch → 400; `schedule_export` is
system-only and user uploads of that kind → 400. A header pixel check
(`UPLOAD_MAX_PIXELS`, `Image.MAX_IMAGE_PIXELS`) runs before full decode.
Processing: `verify()` → reopen → EXIF-orient → re-encode stripping all
metadata (JPEG, or PNG when the image has alpha; CMYK/palette converted
appropriately; animated WebP flattened to its first frame — documented
limitation). `LOAD_TRUNCATED_IMAGES` stays `False`;
`DecompressionBombWarning` is treated as an error. Corrupt/truncated images
become `rejected(invalid_image)` in the worker (the upload already returned
202; the UI surfaces the rejected state).

## ADR-5 (H4) Purge

`purge_deleted_assets` skips assets referenced by a `ScheduleRevision`
(resolved lazily via `apps.get_model('exports', 'ScheduleRevision')` guarded
by app-registry presence — absent in Phase 4, so a no-op; the check covers
`pdf_asset`/`csv_asset` FKs and snapshot reference ids when the app exists).
Purge deletes **bytes only**: the row stays `deleted` with storage keys
cleared. Business rows are never hard-deleted.

## ADR-6 (M1) Hash, size and ETag basis

`sha256` is computed over the re-encoded original (for PDFs, the original
bytes). `size_bytes` is the re-encoded original size (the quota basis).
`width`/`height` are the original (EXIF-oriented) dimensions, null for PDFs.
ETag per variant is `"<sha256>-<variant>"`.

## Further decisions

- **C2 Proxy:** `content-security-policy` and `x-content-type-options` are
  added to the proxy response-header allowlist so authorised content keeps
  its sandbox/nosniff headers through the frontend origin. The request
  allowlist is unchanged.
- **C3 Scanner:** a `clamav` service joins `compose.yaml` under the `scan`
  profile (private network, hardened, healthcheck, no published ports). The
  INSTREAM client uses the stdlib `socket` module (no new dependency). The
  `eicar_stub` backend detects only the EICAR test string. Production refuses
  the stub (S23). Scanner outage never falls back to the stub or to serving
  unscanned bytes — fail closed.
- **C4 Marker/health:** production system checks require the media marker
  and `SCAN_BACKEND=clamav`. `/health/ready` includes the marker only when
  `APP_ENV=production` (dev/test/e2e with the stub and a temp `MEDIA_ROOT`
  stay green). Gunicorn does not run Django system checks at startup, so the
  ready endpoint is the runtime enforcement.
- **H3 Worker:** `process_asset` takes ids only, reloads and re-checks state,
  is re-runnable and time-limited. Entry guard: only `pending_scan` acts;
  `ready`/`rejected`/`deleted` are no-ops. Scanner-unreachable retries with
  countdown (~10×/1h) then `rejected(scan_unavailable)`; infected →
  `rejected(malware)` with bytes deleted. Variants are written to temp keys
  then moved to final `assets/<aa>/<uuid>/…` keys; quarantine is cleaned in
  all paths.
- **M2 Endpoint shapes:** `POST /projects/{pid}/assets/` (multipart `file`,
  `kind`, `label`, `caption`, optional `link_type`+`link_id`, `visibility`
  default `internal`) → 202; GET list/retrieve; PATCH label+caption;
  `POST …/assets/{id}/share/` + `/unshare/` (idempotent, audited);
  `POST …/assets/{id}/links/` `{target_type,target_id,sort_order,is_cover}`;
  `DELETE …/assets/{id}/links/{link_id}/`; `DELETE …/assets/{id}/`
  soft-delete (`purge_after = now + ASSET_PURGE_DELAY_DAYS`, default 30,
  audited); `GET …/assets/{id}/content/?variant=original|display|thumb&
  download=1` (FileResponse from the private dir, stored Content-Type,
  nosniff, `CSP: sandbox; default-src 'none'`, ETag, `Cache-Control:
  private, no-cache`, PDFs always attachment, filename slug from label never
  the original filename; PDF display/thumb → 404 envelope). No PUT. Upload
  with `visibility=shared` audits `asset.uploaded` only (the visibility enum
  is metadata) — no separate share event.
- **M3 Reject reasons:** `malware | scan_unavailable | invalid_image |
  stale_pending`.
- **M4 Storage:** `PrivateFileSystemStorage` via the Django storage API only;
  `url()` raises; the `STORAGES` default is rooted at `MEDIA_ROOT`; no public
  serving route exists.
- **M5 Beat:** purge runs daily; `reject_stale_pending_assets` runs hourly
  (>24h pending → `rejected(stale_pending)` + quarantine removed).
- **M6 Frontend upload:** progress via `XMLHttpRequest` with the CSRF token
  from the existing client helpers; polling `refetchInterval` while any asset
  is `pending_scan`.
- **M7 Commands:** `init_media_marker`, `storage_check`, `media_audit`
  (report-only), `verify_media` (size + sha256 for ready assets;
  `--write-manifest` writes a JSON manifest).

## Addendum — expert implementation review fixes (2026-12-14, APPROVE WITH FIXES)

- **M2 Archived-project external visibility:** `media/selectors.visible_to()`
  returns an empty queryset for external members when the project is
  archived (fresh `status="archived"` read), consistent with requirements
  Phase 3 F1. The content endpoint resolves through the same queryset, so
  external retrieve/content/list all 404/empty; internal members unaffected.
  Regression test `test_m2_external_cannot_see_assets_of_archived_project`.
- **M4 Fail-closed target registry:** `targets.is_target_visible_to()` now
  defaults to NOT visible for external members when no registration/hook
  exists (internal members unaffected), instead of fail-open visible.
- **L1 `media_audit`:** missing `assets/` directory is guarded (reports and
  exits cleanly); soft-deleted-but-unpurged assets' files are labelled
  `deleted-pending-purge`, never counted as orphans.
- **L4 Frontend gating:** room/requirement uploaders with a link now also
  require `catalog.write` (backend remains the authority).
- **L1–L4:** routes are named `/assets/`; download filenames are an ASCII slug
  of the label with `asset-<shortid>` fallback; archived projects reject
  non-GET with 409 via `ProjectScopedViewSet`; the Spectacular description is
  updated for Phase 4.
