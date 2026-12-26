# ADR 0066: Phone store flow and replay-safe product capture

- Status: accepted (2026-12-26)
- Date: 2026-12-26
- Implements ADR 0058 (offline queue); changes ADR 0026 (capture sequence) in the points below

## Context

Logging a product in a store took nine taps and was lost when the signal dropped. A capture is
several writes (product, photo, offer, price, item, visit). If an answer is lost after the server
stored the data, a plain retry creates a second product.

## Decision

1. **Optional `Idempotency-Key`** on creating a product, photo, offer and price, and on completing
   a product. Without the header these endpoints behave as before. It stays required where it was.
   Uploaded files count by content.
2. **Same key at the same time:** the request takes a PostgreSQL advisory lock on user, path and
   key until its transaction ends. A second request waits and gets the stored answer.
3. **Keys are kept for 8 days** (was 48 hours), because the phone keeps unsent products for 7.
   After 7 days the app no longer retries by itself. It asks the person to check first, because a
   retry could then create a duplicate.
4. **One Save.** The draft and complete steps stay in the API, but the person sees one form. A
   product saved without an item is listed under "Products without an item".
5. **Camera through the file input** (`capture="environment"`), not a camera view of our own. It
   needs no camera permission and works without HTTPS. The barcode scanner still needs HTTPS.
6. **"Today" comes from the server:** a visit dated today is shown as open on every device. The
   browser keeps only the unfinished start form.
7. **What is queued:** only failures that can pass by themselves (no connection, timeout, server
   error, too many requests) and an expired session. A refused value stays in the form. Items are
   sent one at a time, only while the app is open, and only for the person who saved them.
8. **Sign-out** with unsent products asks first, then deletes them from the device.

## Consequences

- No migration, new endpoint, service worker or background upload.
- The idempotency table holds more rows; the daily purge still bounds it.
- Clearing the browser's site data deletes unsent products. The interface says they are saved on
  this device.
