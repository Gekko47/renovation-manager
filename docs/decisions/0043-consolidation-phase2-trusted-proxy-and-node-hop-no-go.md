# ADR 0043 — Consolidation Phase 2: trusted-proxy model and Node-hop NO-GO

Status: Accepted (2026-12-18).

Scope: Consolidation Phase 2 under `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`
and ADR 0041 decisions 3/5 (single published port prerequisite, trusted-proxy
model, spike gates). Adds S27 to the security register.

## Context

Forwarded headers were previously trusted through `TRUSTED_PROXY_COUNT` /
DRF `NUM_PROXIES` and `SECURE_PROXY_SSL_HEADER` without checking the immediate
TCP peer. A client able to reach the backend directly could spoof
`X-Forwarded-For`/`X-Forwarded-Proto` and evade per-IP throttling or make a
request appear HTTPS. The frontend Node route handler also relayed the inbound
`X-Forwarded-For` unchanged.

ADR 0041 decision 5 requires a time-boxed spike to decide whether the Next.js
16 route handler can safely bridge the real TCP peer to Django. GO requires
obtaining the real peer (or a trustworthy equivalent) and applying shared CIDR
rules. Otherwise the documented fallback applies and no published port is
enabled.

## P2-T4 spike evidence (1-hour time-box, NO-GO)

Observed 2026-12-18 in this workspace with the installed Next.js **16.5.1**:

- Runtime probe with `.tools/node/bin/node` constructing `NextRequest` showed
  `ip: null`, `socket: null`, no own enumerable keys and no TCP/socket property
  anywhere on the `NextRequest`/`Request` prototype chain.
- `frontend/node_modules/next/dist/server/web/spec-extension/adapters/next-request.js`
  `NextRequestAdapter.fromNodeNextRequest` copies only method, headers, duplex,
  signal and body into the Web `NextRequest`; lines 105-107 and 126-127 leave
  `// geo` / `// ip` unset. The underlying `NodeNextRequest.originalRequest`
  (which holds the Node `IncomingMessage`/socket) is not exposed to route
  handlers.
- `frontend/node_modules/next/dist/server/web/spec-extension/request.d.ts`
  defines `NextRequest` as extending Web `Request` with only `cookies`,
  `nextUrl`, `page`, `ua` and `url`; there is no `ip` or socket API.

**Decision: NO-GO.** A route handler cannot obtain the real TCP peer or a
trustworthy equivalent. Any forwarded client address from the Node hop would
therefore be either unavailable or derived from untrusted inbound headers, and
there is no safe shared-CIDR bridge to prove. The GO criteria (real peer and
non-spoofable distinct buckets at the Node hop) are not met.

## Decisions

1. **Backend is the trusted-proxy enforcement point.** Add
   `TRUSTED_PROXY_CIDRS` (comma-separated IPv4/IPv6 CIDRs, default empty =
   trust none). Remove `TRUSTED_PROXY_COUNT` and DRF `NUM_PROXIES`.
   `apps/core/trusted_proxy.py` is first in `MIDDLEWARE` so every downstream
   consumer sees sanitised headers and `request.client_ip`.
2. **Default-deny header handling.** The immediate TCP peer (`REMOTE_ADDR`) must
   match a configured CIDR. Otherwise all forwarded headers are stripped and
   `client_ip` is the peer. From a trusted peer, `X-Forwarded-For` is walked
   right-to-left skipping trusted CIDRs; malformed/empty entries fail closed to
   the peer; valid `request.client_ip` is stored and `X-Forwarded-For` is
   rewritten to that single address. `X-Forwarded-Proto` is honoured only when
   exactly `http`/`https` (normalised), otherwise removed.
   `X-Forwarded-Host`/`Port`/`Prefix`, `Forwarded` and `X-Real-IP` are always
   stripped. `SECURE_PROXY_SSL_HEADER` remains safe because an untrusted or
   direct-exposure request can no longer supply the proto header.
3. **Fail closed on bad CIDR configuration.** Malformed entries and
   `0.0.0.0/0`/`::/0` (including mapped all-IPv4 wildcards) are ignored and
   emit system-check warning `core.W001`; they are never trusted. Valid CIDRs
   that remain are still honoured. Loopback bind detection (`APP_BIND`) accepts
   only explicit loopback IPv4/IPv6/`localhost` values.
4. **NO-GO interim rule.** `APP_BIND` defaults to `127.0.0.1` and `APP_PORT` to
   `8080`. A non-loopback `APP_BIND` fails production startup with `core.E013`
   unless `ALLOW_DIRECT_EXPOSURE=true` is set explicitly. Setting
   `ALLOW_DIRECT_EXPOSURE=true` forces trust-nothing mode (all forwarded headers
   stripped, `TRUSTED_PROXY_CIDRS` ignored) and is documented as an explicit
   insecure exposure choice. Trusted-proxy mode behind Traefik requires no
   published port or a proven pinned trusted CIDR path; Phase 6 revisits the
   Node-hop limitation.
5. **Node-hop bridge hardening (fallback).** `frontend/src/app/api/[...path]/route.ts`
   and `frontend/src/lib/proxy.ts` no longer forward inbound
   `X-Forwarded-For` (or any allowlisted forwarded header); they send only
   `X-Forwarded-Proto`/`X-Forwarded-Host` derived from fixed `PUBLIC_APP_URL`.
   With the default empty CIDRs the backend strips even those fixed headers, so
   direct spoofing through the published loopback port cannot affect client IP
   or scheme.
6. **Throttling/audit source of truth.** `apps/core/throttling.py` provides
   trusted-client-IP subclasses for DRF anon/user and scoped throttles, wired
   as defaults and in exports/media/imports views. `accounts.services.get_client_ip()`
   returns `request.client_ip` (falling back to `REMOTE_ADDR`), which is also
   the canonical source for any future audit/security IP. No IP storage field
   was added: D-07 confirmed audit/security events store no IP today, and no
   storage schema change is invented here.
7. **No published port in Phase 2.** `compose.yaml` remains unpublished and now
   wires `APP_BIND`/`APP_PORT`/`ALLOW_DIRECT_EXPOSURE` and
   `TRUSTED_PROXY_CIDRS` for the upcoming Phase 3A single loopback-default
   port. `compose.dev.yaml`/`compose.e2e.yaml` retain their loopback test ports.
8. **Register.** S27 is added to the canonical §11.2 table in
   `docs/CONSOLIDATION_IMPLEMENTATION_PLAN.md`, mirrored identically in
   `docs/SECURITY.md`; `scripts/check_register.py` expects S01-S31 and
   `test_check_register.py` self-tests cover the expanded set.
9. **Documentation.** `docs/NETWORKING.md` records direct/Traefik/other-proxy
   deployment, CIDR discovery/pinning, loopback default, insecure direct
   exposure warning, Node-hop limitation and Phase 6 revisit.

## Consequences

- Untrusted peers and direct-exposure mode can never influence client IP or
  `is_secure()` via forwarded headers.
- When the Node hop is in front and trust-nothing applies, all browser clients
  share the Node container's peer IP for IP-keyed throttles; per-account/email
  throttles still apply. Operators needing per-client IP throttles behind
  Traefik must use the proven internal no-published-port/CIDR deployment path
  (or wait for the Phase 6 single-runtime change).
- Tests: `backend/tests/security/test_s27_trusted_proxy.py` (unit matrix,
  malformed/wildcard CIDRs, IPv4/IPv6/mapped, `is_secure()`, throttle/account
  source, real-socket IPv4/IPv6 spoof and distinct-bucket tests with explicit
  low test rates); extended `test_s23_production_startup.py` E013/entrypoint
  cases; extended `test_compose_render.py` env/default/no-port assertions;
  frontend Node-hop spoof-stripping tests; corrected existing helper tests.
- Phase 3A can publish the single loopback-default web/app port with E013
  enforcement in place. Phase 6 may remove the Node hop and the interim
  limitation.
