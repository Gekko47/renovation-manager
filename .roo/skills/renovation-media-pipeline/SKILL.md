---
name: renovation-media-pipeline
description: Implement or review the Renovation Manager media pipeline (Phase 4, reused in 7/11/13) — signature-based type detection, quarantine, ClamAV/eicar_stub scanning fail-closed, Pillow re-encode stripping EXIF, thumbnails, authorised serving, purge tasks, S11-S14/S23 tests. Use for any upload, asset, or file-serving change.
---

# Media pipeline (treat every upload as hostile)

Plan: §7 (pipeline), §4.2 media models, §8 tasks. App: `media` (layer 4) — below the apps it
serves; links use `AssetLink(target_type, target_id)` resolved via `media/targets.py`
(`apps.get_model`, registered from each owning app's `AppConfig.ready()`).

## Upload path

1. Capability check, per-file limit `UPLOAD_MAX_BYTES` enforced **while streaming**, per-project
   quota `PROJECT_UPLOAD_QUOTA_BYTES` → 413. Throttle scope: uploads 60/hour/user.
2. Detect type from **file signature only** (JPEG/PNG/WebP/PDF magic bytes) — never extension
   or client `Content-Type`. Reject everything else (incl. SVG, HEIC) with 415. For images,
   reject `width × height > UPLOAD_MAX_PIXELS` before full decode; set `Image.MAX_IMAGE_PIXELS`.
3. Write to quarantine `MEDIA_ROOT/quarantine/<random-uuid>` (never a user-supplied name/path).
   Create `MediaAsset(status=pending_scan)`, enqueue `process_asset(asset_id)`, return 202.

## Worker `process_asset` (ids only, re-check state, safe to re-run)

1. Scan: `clamav` (clamd INSTREAM) or `eicar_stub` (dev/test only; production refuses stub, S23).
   Infected → `rejected(malware)`, bytes deleted. Scanner unreachable → retry/backoff ~10×/1h,
   then `rejected(scan_unavailable)`. **Fail closed: unscanned files are never served.**
2. Images: Pillow `verify()`, reopen, EXIF-orient, **re-encode with no metadata** (EXIF/GPS
   always removed, no opt-out in v1); JPEG (PNG if alpha); `display` ≤1600px + `thumb` ≤400px.
   PDFs: move unchanged after clean scan. Final keys `assets/<aa>/<uuid>/…`; compute `sha256`, `ready`.

## Serving and lifecycle

- `GET …/assets/{id}/content/?variant=original|display|thumb` (+`?download=1`): authorise
  (capability + §5.2 external rules; external = `visibility=shared` only) on **every** request;
  status must be `ready`. Stream via `FileResponse` from the private dir — no public route.
  Headers: stored validated `Content-Type`, `nosniff`, `Content-Security-Policy: sandbox; default-src 'none'`,
  `ETag`=sha256, `Cache-Control: private, no-cache`; PDFs always attachment; filenames from a
  label slug, never the original filename.
- Soft-delete only (`status=deleted`, `purge_after = now + ASSET_PURGE_DELAY_DAYS`, audited);
  purge task deletes bytes but **skips assets referenced by a ScheduleRevision snapshot**.
  Stale `pending_scan` >24h → rejected + quarantine bytes removed. Commands: `init_media_marker`,
  `storage_check`, `media_audit` (report-only), `verify_media`. Production startup + `/health/ready`
  fail closed without `MEDIA_ROOT/.renovation-media-ok` (S23).
- Storage via Django storage API only (`PrivateFileSystemStorage`, no public URLs); app code
  never builds filesystem paths from user input.

## Tests

S11 oversize/malformed/spoofed (SVG/HEIC) rejection, S12 EICAR rejected + bytes removed +
scanner-outage fail-closed, S13 EXIF/GPS stripped + decompression bombs rejected,
S14 id/path/traversal guessing never returns bytes, S05 shared-only visibility, S23 marker/stub.
Integration-marked real-ClamAV test; eager tasks in unit tests. E2E journey 3 (upload → processed).
