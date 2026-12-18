# Networking, trust model and exposure

This document covers Renovation Manager's client-IP trust model, the approved
single published-port policy, and deployment patterns for direct loopback,
direct LAN/host exposure and reverse proxies. It is the operational companion
to ADR 0041 decisions 3/5 and ADR 0043 (Consolidation Phase 2).

## Trust model (S27)

Django's `TrustedProxyMiddleware` (`backend/apps/core/trusted_proxy.py`) is the
first middleware in `MIDDLEWARE` and is the only place forwarded headers are
interpreted.

- **Immediate peer first.** `REMOTE_ADDR` (the real TCP peer) must belong to a
  CIDR in `TRUSTED_PROXY_CIDRS`. The setting is a comma-separated IPv4/IPv6
  CIDR list and defaults to **empty: trust no proxy**.
- **Untrusted peer (or empty list):** `X-Forwarded-For`, `X-Forwarded-Proto`,
  `X-Forwarded-Host`, `X-Forwarded-Port`, `X-Forwarded-Prefix`, `Forwarded` and
  `X-Real-IP` are stripped. `request.client_ip` is the peer address.
  `request.is_secure()` therefore reflects real TLS only.
- **Trusted peer:** `X-Forwarded-For` is walked right-to-left skipping addresses
  inside trusted CIDRs; the first untrusted address becomes `request.client_ip`
  and the header is rewritten to only that address. Malformed, empty or trailing
  entries fail closed to the peer address. `X-Forwarded-Proto` is accepted only
  when it is exactly `http` or `https` (case-insensitive, normalised); anything
  else is removed. `X-Forwarded-Host`/`Port`/`Prefix`, `Forwarded` and
  `X-Real-IP` are always removed.
- **Throttles and IP consumers:** `apps/core/throttling.py` supplies trusted-IP
  DRF throttle classes (default anon/user and scoped exports/media/imports);
  `accounts.services.get_client_ip()` returns `request.client_ip` (falling back
  to `REMOTE_ADDR`). Audit and security events do not persist an IP field today
  (D-07); any future IP reader must use the same `request.client_ip` source.
- **Configuration hygiene:** malformed entries and wildcard networks
  (`0.0.0.0/0`, `::/0`, including mapped all-IPv4 wildcards) are ignored and
  reported by system check `core.W001`; they are never trusted. Do not use
  broad RFC1918 ranges; pin the exact proxy network/host subnet.

## Exposure policy

The approved posture is **exactly one published web/app port**
(`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`), defaulting to loopback. `db`
and `importer` stay unpublished. Never use `network_mode: host`,
`privileged: true` or mount the Docker socket. Phase 5 GO (ADR 0046) removed the
`redis` service and `beat`; the queue/cache are PostgreSQL-only inside the
private network. Phase 6 GO (ADR 0048/0049) removed the Node `frontend`
service/proxy; the `app` service serves the API and exported static SPA on the
single origin. Phase 7 GO/GO (ADR 0050) merged the Procrastinate `default` worker
into the non-root `app` runner (no separate `worker` service/port); the optional
`importer` (profile `imports`, off by default) is the only other service and is
the only one joining the non-internal `egress` network, with no media volume/ports
and a separate `IMPORTER_SECRET_KEY[_FILE]`.

Phase 2 did **not** publish a port in `compose.yaml`; Phase 3A added the single
loopback-default port after this trusted-proxy model is in place. The env
wiring (`APP_BIND`, `APP_PORT`, `ALLOW_DIRECT_EXPOSURE`, `TRUSTED_PROXY_CIDRS`)
is present in Compose and the env examples.

### 1. Direct loopback (default, recommended)

- Leave `APP_BIND=127.0.0.1`, `ALLOW_DIRECT_EXPOSURE=false` and
  `TRUSTED_PROXY_CIDRS=` empty.
- Only processes on the same host can connect to the published port (typically
  an SSH tunnel or a TLS reverse proxy on the host using loopback).
- Forwarded headers from clients are ignored; `core.E013` passes.

### 2. Direct non-loopback / LAN exposure (explicit, warning)

- A non-loopback `APP_BIND` (for example `0.0.0.0`, `::` or a LAN address) is
  refused in production by `core.E013` unless
  `ALLOW_DIRECT_EXPOSURE=true` is set explicitly.
- `ALLOW_DIRECT_EXPOSURE=true` **forces trust-nothing mode**: all forwarded
  headers are stripped and `TRUSTED_PROXY_CIDRS` is ignored, even if populated.
- This mode is an explicit warning state: traffic is unproxied at the app
  boundary and HTTP/TLS, firewall and LAN isolation are the operator's
  responsibility. IP-keyed throttles use the real client peer address; forwarded
  headers from clients are ignored. Prefer mode 1 or 3.

### 3. Reverse proxy (Traefik or other)

- **Preferred (proven path):** the reverse proxy reaches Django/app over an
  internal network with **no published host port**, or the single published
  port remains loopback-only. Pin `TRUSTED_PROXY_CIDRS` to the exact internal
  network CIDR of the proxy hop (for example the Compose `proxy` network subnet
  placeholder `172.x.0.0/16`) and set `APP_BIND=127.0.0.1`.
  `ALLOW_DIRECT_EXPOSURE` stays `false`.
- **Single origin (Phase 6 GO, ADR 0048/0049):** Django is the edge; the Node
  hop and proxy are removed. `traefik`/operator proxy connects directly to `app`
  (`:8000`) over the internal proxy network or the loopback published port, and
  `TRUSTED_PROXY_CIDRS` pins the exact proxy subnet (the Traefik overlay sets it
  from `TRAEFIK_TRUSTED_PROXY_CIDRS`). The direct edge default remains
  trust-nothing. Per-client IP-keyed throttles work end to end behind a pinned
  hop; never add wildcard CIDRs or trust arbitrary peers.
- **Proxy limits:** configure the proxy body limit (`>= UPLOAD_MAX_BYTES`,
  default 26 MiB) and read/write/idle timeouts above gunicorn's 120 s timeout.
- **CIDR discovery:** inspect the Compose/operator network subnet on the host
  (for example `docker network inspect <network> --format '{{(index .IPAM.Config 0).Subnet}}'`)
  and pin that exact value in `TRUSTED_PROXY_CIDRS`. Recheck the value if the
  network is recreated. Never add public ranges or wildcard CIDRs. IPv4 and
  IPv6 CIDRs are both supported; IPv4-mapped IPv6 peers are normalised.

## Verification

- `make test-infra` (Compose env/defaults and no base published port).
- `pytest tests/security/test_s27_trusted_proxy.py` (unit matrix, malformed /
  wildcard CIDRs, IPv4/IPv6/mapped peers, `is_secure()`, throttle/account IP,
  real-socket IPv4/IPv6 spoof and distinct-bucket tests with explicit low test
  rates).
- `pytest tests/security/test_s23_production_startup.py` (E013 non-loopback
  refusal without `ALLOW_DIRECT_EXPOSURE=true`, loopback/default acceptance,
  entrypoint refusal, CIDR warning `core.W001`).
- `make check-production` (production-tagged checks with loopback defaults).
- Phase 6 e2e (`z-phase6-spa.spec.ts`) asserts direct untrusted
  `X-Forwarded-*` headers share one throttle bucket and health/SPA boundaries;
  `test_phase6_spa.py` / `test_phase6_s38_server_hardening.py` cover request
  safety, CSP nonce and gunicorn/body limits.

Operator checks on the target host should include curling the published port
from another host (must be refused when loopback-only), confirming `docker
compose config` shows only the approved published port and loopback IP, and
verifying spoofed `X-Forwarded-For`/`X-Forwarded-Proto` headers cannot change
throttle buckets or HTTPS detection. No host-firewall verification is claimed
by local tests.

## Consolidation Phase 3/6 hop configuration

- Release `compose.yaml` pins `private`
  (`${PRIVATE_NETWORK_SUBNET:-172.30.0.0/24}`, internal) and `egress`
  (`${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}`). The `app` service defaults to
  trust-nothing (`TRUSTED_PROXY_CIDRS` from `APP_TRUSTED_PROXY_CIDRS`, empty by
  default); the direct release edge ignores forwarded headers.
- `compose.traefik.yaml` (and `deploy/examples/compose.traefik.example.yaml`)
  clears the published port (`ports: !reset []`), joins only `app` to the
  external `proxy` network, routes to `app:8000` and sets
  `TRUSTED_PROXY_CIDRS=${TRAEFIK_TRUSTED_PROXY_CIDRS:-172.29.0.0/24}` for the
  Traefik hop (pin this to your actual proxy CIDR; never wildcard). Configure
  the proxy body limit (`maxRequestBodyBytes >= UPLOAD_MAX_BYTES`, default
  26 MiB) and read/write/idle timeouts above gunicorn's 120 s timeout.
- The single published port is loopback by default
  (`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`). Non-loopback `APP_BIND`
  requires explicit `ALLOW_DIRECT_EXPOSURE=true` (core.E013) and forces
  trust-nothing. Plain HTTP local/LAN/SSH-tunnel mode requires explicit
  `ALLOW_INSECURE_HTTP=true` (noisy warning) plus scheme-qualified
  `TRUSTED_ORIGINS`; production never accepts wildcard hosts/origins.
