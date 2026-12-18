# SSRF checklist (Phase 14, S25) — every row must pass or the feature stays disabled

## Hostile inputs to block (table-driven test)

- `127.0.0.1`, `[::1]`, `::ffff:127.0.0.1` (IPv4-mapped IPv6), `0.0.0.0`, `[::]`
- `169.254.169.254` (link-local/cloud metadata), `10/8`, `172.16/12`, `192.168/16`,
  `100.64/10` (CGNAT), multicast, reserved ranges — IPv4 and IPv6
- Decimal (`2130706433`), octal, and hex forms of `127.0.0.1`
- `localhost`, internal service names (`db`, `app`, `worker`, `backend`, `frontend`),
  trailing-dot variants
- Public hostname resolving to a private address (all resolved addresses must be global)
- Redirect (≤3 allowed) to a private address or non-http(s) scheme — revalidate each hop
- DNS rebinding: resolver answers public on check, private on connect — defeated only by
  validating inside the socket-creation hook and connecting to the validated IP
- Non-http(s) schemes, unusual ports (only 80/443), URLs with credentials, `@` confusion

## Fetch constraints

- Total timeout 10s; body cap 2MiB (`URL_IMPORT_MAX_BYTES`); content-type allowlist
  `text/html`, `application/xhtml+xml`; no cookies, no `Authorization`, no proxy env;
  never fetch sub-resources (images are URLs in the result, not downloads)
- TLS verified against the original hostname even though the socket uses the validated IP

## Data handling (S26)

- Extract title / OG title+description+image URL / JSON-LD `Product` (name, brand, sku,
  gtin, price, priceCurrency); strip tags, cap lengths, treat as untrusted text
- Result stored on `ImportJob` (202 + poll); UI shows per-field suggestions with explicit
  "use this" — saved option fields are never overwritten automatically
- Audit `import.requested`; rate limit 20/hour/user; task on the `imports` queue only
