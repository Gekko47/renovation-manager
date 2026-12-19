# ADR 0058 — Durable queued uploads (E7) committed as phase U5B

Status: Accepted (2026-12-19).

## Context

Decision-log E7 asks what happens on poor signal in stores: fail fast, queue
captures and retry, or full offline. The UX revision plan keeps full offline as
a v1 non-goal, while the current capture flow preserves the selected `File`,
values and draft id only in memory; a reload/close on a failed upload loses the
queued work. On 2026-12-19 the owner decided durable queued uploads are required
now, not deferred (owner decision 4), and instructed that they be promoted into
committed scope.

The app has no service worker, serves a static export from Django on one
origin, uses CSRF-protected cookie auth, and already has a core idempotency
contract for other critical writes. A device queue must therefore be
explicit, foreground-only, user-scoped, privacy-bounded and replay-safe.

## Decision

Commit **phase U5B — Durable queued uploads** after U5 (`ImageCapture`,
`AlternativeForm`, context binder, visit session) and before U6/U7/U8/U9/U10.

### Queue storage and privacy

- Use a versioned, bounded **IndexedDB** queue in the frontend (for example
  `frontend/src/features/capture-queue/`). No service worker, background sync,
  push or full-offline browsing/editing is added.
- Scope records by authenticated **user + project + device**; never replay
  across users. Clear successful items and explicit Discard immediately; on
  sign-out confirm pending discard (if any) and clear the queue. Local storage
  must not hold tokens, cookies, secrets, OCR extracted text, raw originals or
  unrelated PII.
- Bounds: **max 20 pending captures, 100 MB total, 7 days** per
  user/project/device (pinned and tested in U5B; exceeding a bound/quota must
  surface a clear user action, never silently drop data).
- Store only the pending capture payload: the client-downscaled photo blob
  intended for upload (same ~1,600 px long-edge limit as U5; not the raw
  original), minimal draft fields and save intent (`Save` vs `Save and
  complete`), context ids (store/item/room/visit), a generated idempotency key,
  timestamps, attempt/backoff metadata and a sanitized last error. User-entered
  values/decimal strings are preserved verbatim for server validation; no money
  arithmetic/conversion occurs locally.
- Queue state is device-local only. No server-side queue resource, public
  endpoint or new published port is added.

### Behavior and UI

- Queueing happens only after an explicit user Save/Save-and-next/Save-and-
  complete action fails due to network/upload error (permission or validation
  errors are not silently queued). Keep the existing immediate in-memory retry
  as the fast path.
- Sync runs only while the app is open/foreground and online, plus manual Retry,
  and only while the same user is authenticated. Use single-flight per item,
  exponential backoff with a cap, and stop/prompt on 401/403 without cross-user
  replay. Keep 4xx validation/conflict errors visible as `needs attention`
  rather than blind-retrying; retry network/5xx. Invalidate TanStack Query on
  success and remove the item only after server confirmation.
- Add a pending-uploads indicator/list on Stores home, visit session and capture
  (review before sync, per-item status, pending count) with explicit Retry and
  Discard (confirmation), progress, accessible `role=status`/`role=alert`
  live-region updates, 44 px controls and a 360 px layout. Copy: “Saved on this
  device. Uploading when connection returns.” No hidden/background uploads and
  no offline-mode claims.
- OCR remains suggestion-only and is not auto-run from a queued item; after
  upload the user may request OCR as usual. External members cannot enqueue or
  see forbidden internal data; capability/server authority is unchanged.

### Idempotency and backend contract

- The queue replays the capture through the existing product/media endpoints.
  Pin in the U5B implementation/OpenAPI the minimal queued write path (draft
  option create `POST /options/`, asset upload `POST /assets/`, and the offer/
  price/complete steps the selected intent requires).
- Add additive `Idempotency-Key` support on that queued write path using the
  existing core idempotency model/semantics: client-generated UUID; same
  key+body returns the original response/status; different body returns
  `409 idempotency_conflict`; scoped by actor + project + operation; expiry/
  purge through existing idempotency cleanup; missing header keeps current
  non-queued behavior. Replay must not create duplicate draft options, asset
  rows/files/processing, offers, prices or audit events; lost-response and
  concurrent same-key tests are required. Cross-user/cross-project key reuse is
  rejected or isolated and never returns another actor’s response. Add an
  OpenAPI/schema/docs update (and a migration only if the existing idempotency
  record needs an additive scope field; document it).
- Preserve authenticated/project-scoped/capability checks and the standard error
  envelope; no server queue state or new public endpoint. Existing S17-style
  idempotency coverage stays green; no new S-id is allocated by this ADR. If
  implementation changes a registered control, update the register in lockstep
  (both tables, checker, self-tests).

### Tests and acceptance

- Backend: idempotency replay/conflict/body-hash/scoping/concurrency/lost-
  response/no-duplicate-audit/no-duplicate-file-processing; existing
  authorization/cross-project/archived/capability/query-count/schema tests stay
  green.
- Frontend unit: IndexedDB persistence across reload, bounds/eviction/quota
  failure, defensive parsing/versioning, sign-out clear/cross-user isolation,
  backoff/single-flight/401-403 stop/4xx needs-attention, no upload without
  explicit Save, Retry/Discard confirmation, success cleanup, pending indicator
  accessibility/copy, no service-worker registration, no storage of tokens/
  secrets/OCR text.
- E2E: block/abort network or go offline → Save capture → queued status → reload
  preserves queue → restore network/manual Retry → exactly one draft/asset/offer
  appears and queue clears; simulated lost response/retry proves no duplicate;
  401/403 stop prompt; Discard removes; sign-out clear; axe desktop/360; no
  horizontal overflow; verify no `/service-worker` registration/offline caching.
- Acceptance: capture saved at a store survives reload/tab discard under poor
  signal, displays pending status, and syncs once when online/Retry is tapped;
  no duplicates after retry/lost response; bounded, user-scoped, privacy-safe
  storage; no hidden uploads/service worker/background sync/full offline;
  existing capture/visit tests and schema/schema-check/ci/e2e gates green.

## Consequences

- U5B adds a frontend queue module/UI/tests, possible additive idempotency
  support/schema update on capture writes, docs/tests/e2e and guide copy; U5
  retains immediate retry and U6/U7/U8/U9/U10 depend on U5B per the plan.
- Device-stored pending photos/draft data are deliberately permitted inside
  the bounded queue, with clear-on-success/sign-out and no secrets/OCR text; the
  risk is tracked as R-13 in the implementation plan. Full offline (X3.1)
  remains future. No code was implemented by this ADR.
