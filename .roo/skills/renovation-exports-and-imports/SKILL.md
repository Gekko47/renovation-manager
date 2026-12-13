---
name: renovation-exports-and-imports
description: Build Renovation Manager schedule revisions/exports (Phase 11) and the optional SSRF-safe URL import (Phase 14) — immutable snapshots with sha256, csv_safe formula defence, ReportLab PDF from snapshot only, idempotent issue, safe_http connect-time validation, S17-S19/S25/S26 tests. Use for any export, report, revision or URL-fetch work.
---

# Exports, revisions and URL import

Plan: §4.4 schedule revisions, §9 exports/reports, §11 S17–S19/S25/S26, Phase 14 rule.

## Schedule revisions (Phase 11, `exports` layer 10)

- `issue(...)` in one transaction: lock project row, assign next sequential `number`, build
  snapshot from current approved decisions of non-cancelled/non-archived requirements
  (optional room/category filter), `snapshot_sha256` over canonical JSON (sorted keys, no
  whitespace), save `status=generating`, enqueue `generate_revision_files(revision_id)`.
  `Idempotency-Key` required (S17). Worker renders **from the snapshot only**, never live data.
- Immutability: PostgreSQL trigger forbids updating `snapshot`, `snapshot_sha256`, `number`,
  `include_prices`, `issued_at` after insert (S18). Corrections = issue a new revision.
  Assets referenced by an issued snapshot are never purged (media skill).
- CSV: UTF-8 BOM, exact §9 columns, price columns empty when `include_prices=false`.
  **Every** string cell through `core/csv_safe.py::csv_safe()` (prefix `'` for leading
  `= + - @` tab/CR); numeric/decimal cells stay numeric. A test scans for `csv.writer`
  use outside the helper (S19). PDF: ReportLab A4 landscape, bundled DejaVu Sans (no network),
  grouped by room, thumbnails, page numbers, totals only when prices included.
- Downloads (`…/{id}/pdf|csv/`) are authorised per request (capability + §5.2: external sees
  shared revisions only; `include_prices` revisions need `prices.view`), audited
  `export.generated`, safe ASCII filenames. Reports (budget-summary/requirements/comparison
  CSV) are internal-only, `reports.export`, audited, rate-limited (exports 30/hour/user).

## URL import (Phase 14, `imports` layer 5) — optional, off by default

- `FEATURE_URL_IMPORT`/`URL_IMPORT_ENABLED` default **false**; nothing in Phases 0–13 fetches
  URLs (`product_url` is stored/shown only, `rel="noopener noreferrer"`). Separate
  `worker-imports` service (Compose profile `imports`), queue `imports`, 20/hour/user throttle.
- `safe_http.py` rules are absolute: http(s) + ports 80/443 only; validate **inside the
  socket-creation hook** (connect to exactly the validated IP — no check-then-connect/DNS
  rebinding window); reject any non-global address (loopback/private/link-local/multicast/
  reserved/unspecified, IPv4-mapped IPv6, metadata `169.254.169.254`, decimal/octal/hex IP
  forms, `localhost`, internal service names); **all** resolved addresses must pass; TLS
  verified against the original hostname; ≤3 redirects each fully revalidated; 10s total
  timeout; 2MiB body cap; `text/html`/`application/xhtml+xml` only; no cookies/auth/proxy;
  never fetch sub-resources. Full hostile-input table: [references/ssrf-checklist.md](references/ssrf-checklist.md).
- Extraction (title/OG/JSON-LD Product) is untrusted text: strip tags, cap lengths, store as
  suggestions only — per-field "use this" in the UI, never auto-overwrite saved fields (S26).
- **Phase 14 escape rule:** if any S25 test cannot be made to pass, leave the feature disabled,
  do not register its routes, document in `docs/BLOCKERS.md`. Shipping a partial SSRF defence
  is worse than no feature.

## Tests

S17 idempotent issue, S18 snapshot immutability, S19 formula neutralisation (string cells
prefixed, numeric cells untouched), snapshot determinism (same data → same sha256),
"later edits don't change an issued revision", PDF smoke (opens, page count, revision number),
CSV column test, S05 shared/price rules for downloads, S25/S26 for import.
