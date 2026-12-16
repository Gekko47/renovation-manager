# ADR 0027 — Phase 14 URL import decisions

Status: accepted (expert plan review 2026-12-16; simplest secure option per plan 0.4).
Scope: optional SSRF-safe product URL import, off by default. Backend and frontend
are implemented (frontend completed 2026-12-16); expert-review fixes are recorded
in the review-fix addendum below.

## Decisions

1. **Single flag name.** `FEATURE_URL_IMPORT` (default `false`, already in
   `config/settings/base.py`) is the only flag. The plan's `URL_IMPORT_ENABLED`
   alias is dropped. `URL_IMPORT_MAX_BYTES` (2 MiB) and
   `URL_IMPORT_TIMEOUT_SECONDS` (10 s) remain the caps; throttle scope `imports`
   (20/hour/user) already exists.
2. **Layering trap.** `imports` is layer 5 (sub-layer between `requirements` and
   `suppliers` in `.importlinter`, contract renamed `phase14-layers`). It must
   never import `products` (layer 6) and same-layer apps never import each other.
   `ImportJob` is therefore a standalone project-owned model with **no FK to
   `ProductOption`**. The frontend holds the option context; "use this" goes
   through the existing products PATCH. Importing never mutates a product (S26).
3. **Capability.** Reuse `catalog.write` for both POST and GET; no new capability.
   Owner/editor only. External builder/viewer get 403 (visible project, lacking
   capability, per 5.3); anonymous 401; non-member/revoked/expired 404.
4. **Feature-off fail-closed.** Routes are always registered (so the S04
   discovery test sees them), but when `FEATURE_URL_IMPORT` is false the viewset
   raises 404 after the normal auth/membership/capability checks (and **before**
   the archived-project 409 and before throttle evaluation), and the service and
   worker re-check the flag (worker marks the job `failed`/`feature_disabled`).
   Owner/editor therefore see 404 when disabled — even for repeated POSTs past the
   throttle limit or on an archived project; the 401/403/404 policy for other
   actors is unchanged. This is the documented fail-closed behaviour.
5. **Egress.** `compose.yaml` `networks.private.internal=true` blocks egress.
   `worker-imports` (Compose profile `imports`, queue `imports`) joins both
   `private` (db/redis) and a new non-internal `egress` network, has **no media
   volume** and no published ports. The default `worker` is pinned to
   `-Q celery` so it never consumes the `imports` queue; `CELERY_TASK_ROUTES`
   routes `apps.imports.tasks.*` to `imports`. S22 compose checks extended.
   `x-backend-env` also carries `FEATURE_URL_IMPORT` (default `false`),
   `URL_IMPORT_MAX_BYTES` (default `2097152`) and `URL_IMPORT_TIMEOUT_SECONDS`
   (default `10`) with `${VAR:-default}` interpolation; all backend/worker/beat
   containers inherit them, `deploy/examples/env.production.example` documents
   them, and `compose.dev.yaml` has a matching `worker-imports` dev override
   (no media volume). Operator enablement (no `docs/HANDOVER.md` yet): set
   `FEATURE_URL_IMPORT=true` in `.env`, keep limits explicit, and start the
   profile service with `docker compose --profile imports up -d worker-imports`
   after reviewing egress isolation.
6. **HTTP client.** Stdlib `http.client` only — no new dependency. Validation
   happens inside the socket-creation hook: `safe_http.fetch()` resolves once per
   hop via an injectable resolver seam, validates **all** returned addresses, then
   connects (injectable connector seam) to exactly the first validated sockaddr.
   There is no check-then-connect window and no second DNS lookup, so a rebinding
   resolver cannot change the answer. TLS wraps the pinned socket with
   `server_hostname` = the original (IDNA-encoded) hostname, so the certificate is
   verified against the original name while the socket uses the validated IP.
   One monotonic deadline covers DNS resolution, connect, TLS handshake, request
   send, headers and body reads (see review-fix addendum #1). The default HTTPS
   path always builds the verifying context (`CERT_REQUIRED`, `check_hostname`,
   TLS 1.2 minimum); the keyword-only seams are test-only and any injected
   `ssl_context` is validated for those properties.
7. **URL/IP validation.** http(s) with scheme-default ports only (80/443);
   userinfo, credentials, backslash/whitespace/control characters, out-of-range
   ports, underscores, zone ids, empty labels, trailing dots, `*.localhost`,
   single-label hosts (internal service names) and all-numeric/shorthand/hex/octal
   IP forms are rejected before DNS. Canonical IP literals are validated as IPs.
   Every resolved address must be globally routable: explicit deny prefixes
   mirroring the full IANA IPv4/IPv6 Special-Purpose Address Registries
   (loopback, private, link-local, multicast, reserved, unspecified, CGNAT
   100.64/10, benchmarking/documentation ranges, NAT64 64:ff9b::/96, 6to4
   2002::/16, IPv4-mapped/teredo IPv6, the whole 2001::/23 IETF block incl.
   ORCHID/ORCHIDv2/DETs, 5f00::/16, 2620:4f:8000::/48, AS112/AMT IPv4 blocks)
   plus `is_global`/`is_reserved` — never `is_global` alone. IDNA encoding happens
   before DNS and TLS.
8. **Redirects.** At most 3, each fully revalidated (scheme, port, host, DNS,
   addresses); https→http downgrade rejected; relative `Location` resolved with
   `urljoin` then revalidated; meta-refresh is never followed.
9. **Response limits.** 10 s monotonic total deadline (slow-drip included);
   2 MiB streaming body cap (lying `Content-Length` cannot bypass it);
   `text/html`/`application/xhtml+xml` only (parameters allowed, missing type
   rejected, never sniffed); any `Content-Encoding` header value other than
   empty/`identity` is refused (checked across all header occurrences via
   `get_all`, no decompression-bomb surface); header size/count limits from
   `http.client` map to a sanitised error. No cookies, auth, proxy, or
   sub-resource fetches.
10. **Job model.** `ImportJob(requested_by, url, status, result, error_code,
    completed_at)`, project-owned with a direct project FK. Status:
    `pending|running|succeeded|failed`. Error codes are a closed taxonomy:
    `invalid_url`, `blocked_address`, `dns_failure`, `connect_failure`,
    `tls_failure`, `timeout`, `too_large`, `unsupported_content_type`,
    `unsupported_encoding`, `http_status`, `too_many_redirects`,
    `redirect_downgrade`, `invalid_response`, `feature_disabled`, `forbidden`.
    Results are retained with the job until the project is deleted (no separate
    retention job in v1). The worker is re-runnable: terminal jobs are a no-op,
    `pending`/`running` jobs are (re)processed; stale `running` jobs are picked
    up again on redelivery. Task time limits are tight (soft 30 s / hard 40 s).
11. **Extraction.** Title, Open Graph title/description/image URL and JSON-LD
    `Product` (name, brand, sku, gtin, price, priceCurrency) are extracted with
    stdlib `html.parser`, tag-stripped, whitespace-collapsed and length-capped.
    Caps align with the ProductOption API/frontend limits so every suggestion
    can be applied via "Use this" and saved: name/manufacturer/sku 200, gtin
    (barcode) 64, description 500. Malformed JSON-LD is tolerated. Price stays a
    decimal **string** (never a float, never converted to money, creates no
    `OfferPrice`). The nested `result.product.price` key is the already-classified
    `price` field in `PRICE_FIELDS`; the endpoint is `catalog.write`-gated and the
    serializer additionally nulls `result` for external members (defence in
    depth).
12. **Audit.** `import.requested` (constant added to `audit/events.py`, as
    documented in `docs/DATA_MODEL.md`) is recorded in the same transaction as
    job creation with ids/enums only — never the URL, query, or fetched content.

## Review-fix addendum (expert review 2026-12-16)

All findings fixed with regression tests; no shortcut/fallback weakening.

1. **Monotonic deadline across DNS/connect/TLS/send/headers/body.** `safe_http`
   enforces one `deadline` propagated through every stage:
   - DNS: the resolver runs in a daemon thread and the caller waits at most the
     remaining deadline (`thread.join(timeout=remaining)`), then re-checks the
     clock. A blocked `getaddrinfo()` cannot be cancelled, so on timeout the
     daemon thread is abandoned and its result discarded (no thread pool, no
     unbounded accumulation; libc eventually returns and the Celery hard limit
     bounds each worker). Errors map to `dns_failure`, expiry to `timeout`.
   - Connect: the connector receives the remaining deadline; the deadline is
     re-checked after it returns and the socket is closed on expiry.
   - TLS: the production path uses `do_handshake_on_connect=False` and a
     non-blocking `do_handshake()` loop with `select()` bounded by the remaining
     deadline (no operation gets a fresh full timeout). The injectable
     `tls_wrapper` seam receives a deadline-aware `_DeadlineSocket` proxy and the
     deadline is checked before/after the wrapper; raw sockets are closed on
     abort. `_DeadlineSocket` enforces the remaining deadline on send, headers
     and body reads.
   - Tests: clock-advancing slow resolver seam, wall-clock blocked resolver
     bounded wait, slow TLS handshake seam proving timeout + close, slow
     headers/body/chunked drip (existing), clock-driven read abort (existing).
2. **Full IANA special-purpose address audit.** `_DENY_V6` now includes the
   entire `2001::/23` IETF protocol-assignments block (covering ORCHIDv2
   `2001:20::/28`, DETs `2001:30::/28`, Teredo/benchmarking/ORCHID/PCP/TURN/AMT/
   AS112 sub-ranges), `::/8`, `5f00::/16`, `2620:4f:8000::/48`, plus existing
   documentation/NAT64/6to4/ULA/link-local/multicast blocks. `_DENY_V4` adds
   AS112-v4 `192.31.196.0/24`, AMT `192.52.193.0/24` and direct-delegation AS112
   `192.175.48.0/24`. Belt-and-braces `is_global`/`is_reserved` checks remain.
   Hostile-table rows include `2001:20::1`, `2001:30::1`, `2001:1::1`,
   `2001:3::1`, `2001:4:112::1`, `5f00::1`, `2620:4f:8000::1` and the new IPv4
   special blocks.
3. **Compose/profile env wiring.** `compose.yaml` `x-backend-env` adds
   `FEATURE_URL_IMPORT: ${FEATURE_URL_IMPORT:-false}`,
   `URL_IMPORT_MAX_BYTES: ${URL_IMPORT_MAX_BYTES:-2097152}` and
   `URL_IMPORT_TIMEOUT_SECONDS: ${URL_IMPORT_TIMEOUT_SECONDS:-10}`; backend,
   worker, worker-imports and beat inherit them. `deploy/examples/env.production.example`
   (and `.env.example`) document all three; `compose.dev.yaml` has a
   `worker-imports` dev override matching dev conventions (source mounts,
   eicar_stub, writable rootfs, no media volume). Infra tests assert values,
   profile/queue/network invariants, no ports, no media volume and the dev
   override.
4. **Feature-off ordering.** `ProjectScopedViewSet.initial` runs
   `check_feature_gate(request)` after active-membership + capability checks and
   **before** the archived-project 409; `ImportJobViewSet` raises 404 there when
   disabled and skips `check_throttles()` while disabled. DRF still authenticates
   first, so anonymous 401, non-member/revoked/expired 404 and builder/viewer 403
   are unchanged. Repeated owner/editor POSTs while disabled are always 404
   (never 429 after 20), and an archived project while disabled is 404 (409 only
   when enabled). Pinned by S26 tests.
5. **Duplicate `Content-Encoding`.** Headers are read with `get_all()` and every
   value must be empty or `identity`; `identity` + `gzip` is rejected as
   `unsupported_encoding` (test with two header lines).
6. **Extraction cap alignment.** Field caps now match ProductOption API/frontend
   limits: name/manufacturer/sku 200, gtin/barcode 64 (was 100), description 500;
   boundary tests cover exact preservation and truncation.
7. **Seam hardening.** All injection seams remain keyword-only and documented
   test-only. Any supplied `ssl_context` must be a verifying context
   (`CERT_REQUIRED`, `check_hostname=True`, minimum TLS 1.2) or `fetch()` raises
   `ValueError` before any resolver/socket work. Default HTTPS path tests spy on
   `ssl.create_default_context` and use a recording fake verifying context to
   assert the original IDNA hostname and `do_handshake_on_connect=False`.
8. **Same-layer import-linter contract.** Added
   `phase14-imports-independence` (`type = forbidden`): `apps.requirements` and
   `apps.suppliers` (same layer 5) must not import `apps.imports`; the
   `phase14-layers` contract remains. `make layers`: 2 kept, 0 broken.

9. **Final pre-commit polish (2026-12-16).** Added two regression tests:
   cross-project `ImportJob` detail rejection (same owner of projects A and B
   fetching B's job through A's URL → 404; own project → 200; non-member of B
   denied under both URLs) in `backend/tests/security/test_s26_url_import.py`,
   and the production default TLS path deadline abort (verifying injected
   `ssl_context` whose `wrap_socket` returns a socket stuck in
   `SSLWantWriteError`/`SSLWantReadError`; the non-blocking `do_handshake()`
   loop waits through `select` bounded by the remaining monotonic deadline,
   aborts as `timeout`, and closes both wrapped and raw sockets) in
   `apps/imports/tests/test_s25_safe_http.py`. No production code change.

Observed results (2026-12-16, final pre-commit polish): targeted imports/S26
suite **206 passed** (S25 **141**, extraction **11**, S26 **54**); `make layers`
**2 kept, 0 broken** (`phase14-imports-independence`, `phase14-layers`); infra
**3 passed**; `make ci` **PASS exit 0** — backend **1657 passed + 7 skipped**,
frontend **133 passed** (21 files), infra **3 passed**;
ruff/eslint/mypy/tsc/layers/schema-check/compose-check clean;
`makemigrations --check --dry-run` clean (No changes detected);
`make schema-check` clean (no diff). `make e2e` was not re-run in this
backend/docs polish (frontend unchanged; `compose.e2e.yaml` untouched; the
earlier frontend subtask observed 18 passed with `taskset -c 0 make e2e`).
Not committed/tagged by the subtask; orchestrator commit/tag pending.

## Escape rule

If any S25 hostile-table test cannot pass with the stdlib client, the feature
stays disabled and unregistered and the reason goes to `docs/BLOCKERS.md`.
The S25 suite is the gate and is implemented first (see
`backend/apps/imports/tests/test_s25_safe_http.py`).
