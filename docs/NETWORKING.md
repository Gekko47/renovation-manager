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

## Proxy examples

Set `PUBLIC_APP_URL` to the `https://` address first. Copy the example next to `compose.yaml`.

| Proxy | Start from | Certificate |
|---|---|---|
| Traefik in Docker | [compose.traefik.example.yaml](../deploy/examples/compose.traefik.example.yaml) | Traefik |
| Caddy | [Caddyfile.example](../deploy/examples/Caddyfile.example) | Caddy, by itself |
| nginx | [nginx.example.conf](../deploy/examples/nginx.example.conf) | You supply it |
| Tailscale, for your own devices only | The command below | Tailscale |
| Cloudflare Tunnel | The steps below | Cloudflare |

**Proxy in Docker** (Caddy, nginx, cloudflared): save
[compose.proxy.example.yaml](../deploy/examples/compose.proxy.example.yaml) as `compose.proxy.yaml`. It closes
the published port and puts `app` on the proxy's network as `renovation-manager:8000`.

```bash
docker network create --subnet 172.29.0.0/24 proxy   # only if you have no proxy network yet
docker compose -f compose.yaml -f compose.proxy.yaml up -d
```

If your proxy network has another range, set `PROXY_NETWORK_SUBNET` in `.env`. Find it with
`docker network inspect proxy --format '{{(index .IPAM.Config 0).Subnet}}'`.

**Proxy on the host itself:** keep `compose.yaml` as it is and use `127.0.0.1:8080` as the target. The app works
without further settings, but counts all visitors as one address for its sign-in limits. To count them
separately, set `APP_TRUSTED_PROXY_CIDRS` to the address the app sees the proxy at. That is normally the first
address of the `edge` network, `172.28.0.1/32`.

**Tailscale:** the app is then reachable for devices in your tailnet, not from the internet. Set
`PUBLIC_APP_URL` to the address that the second command prints, and recreate the container.

```bash
tailscale serve --bg 8080
tailscale serve status
```

**Cloudflare Tunnel:** run `cloudflared` on the proxy network and give its public hostname the service
`http://renovation-manager:8000`. Cloudflare then decrypts all traffic, photos included, on its own servers. Add an
access rule there if only your household should reach the sign-in page.

Caddy and nginx were run against the release image on 2026-12-27: redirect to HTTPS, sign-in and the upload
limit all worked. The Tailscale and Cloudflare steps have not been tried with this app.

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

## Egress isolation for the optional URL import (Phase 8, S41, ADR 0051)

The consolidated topology keeps `db` and `app` on the Docker-`internal`
`private` network and gives only the profile-gated `importer` an `egress`
network. The `egress` network is intentionally **not** `internal` because the
optional URL import must reach the public internet; its isolation from
private/LAN/metadata destinations is enforced one layer lower by host
`DOCKER-USER` firewall rules and verified by the operator-run script. The
application-level SSRF validation (`backend/apps/imports/safe_http.py`, S25:
public-IP-only connect-time validation, redirect revalidation, time/size caps,
`FEATURE_URL_IMPORT=false` by default) remains the **primary** control.

### Compose network posture (S41)

- `private` (`${PRIVATE_NETWORK_SUBNET:-172.30.0.0/24}`, `internal: true`):
  `db`, `app`, `importer`.
- `edge` (`${EDGE_NETWORK_SUBNET:-172.28.0.0/24}`, IP masquerading off): `app`
  only, so the published port works (ADR 0063). The Traefik overlay drops it.
  **This network is not an outbound block** (see below).
- `egress` (`${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}`, pinned subnet,
  non-external, no published ports): `importer` only. `db` and `app` never join
  it.
- Only `app` publishes the single loopback-default port
  (`${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:8000`); `db` and `importer`
  publish no ports. `importer` has no `/data`/media volume, runs read-only
  non-root with all capabilities dropped and uses its separate
  `IMPORTER_SECRET_KEY[_FILE]`.
- The `imports` profile stays off unless an operator explicitly enables it
  and sets `FEATURE_URL_IMPORT=true` after reviewing this section.

### Blocking `app` egress

Masquerading off only stops replies from returning: packets still leave the
host. `app` also sets `dns: ["127.0.0.1"]`, so external names do not resolve.
To block outbound traffic, add these rules on the Docker host (substitute your
`EDGE_NETWORK_SUBNET`; `-I` puts each on top, so keep the order), and persist
them with your distribution's firewall tooling:

```sh
sudo iptables -I DOCKER-USER -s 172.28.0.0/24 -j DROP
sudo iptables -I DOCKER-USER -s 172.28.0.0/24 -m conntrack --ctstate ESTABLISHED,RELATED -j RETURN
```

They do not cover services on the Docker host itself. An external ClamAV
(`CLAMAV_HOST`) must be given as an IP address or a service name on a shared
network, and these rules need an exception for it.

### Host firewall rules (`DOCKER-USER`)

Pin the egress subnet (for example `172.31.0.0/24`; substitute your
`EGRESS_NETWORK_SUBNET`) and insert drop rules in `DOCKER-USER` ahead of
Docker's per-network accept rules. They must block traffic **from** the egress
subnet **to** private, link-local, CGNAT and metadata ranges while leaving
public internet egress (and the chosen DNS resolver path) working:

```sh
# IPv4 (root on the Docker host)
sudo iptables -I DOCKER-USER -s 172.31.0.0/24 -d 10.0.0.0/8 -j DROP
sudo iptables -I DOCKER-USER -s 172.31.0.0/24 -d 172.16.0.0/12 -j DROP
sudo iptables -I DOCKER-USER -s 172.31.0.0/24 -d 192.168.0.0/16 -j DROP
sudo iptables -I DOCKER-USER -s 172.31.0.0/24 -d 169.254.0.0/16 -j DROP
sudo iptables -I DOCKER-USER -s 172.31.0.0/24 -d 100.64.0.0/10 -j DROP
# IPv6 equivalents when IPv6 is enabled
sudo ip6tables -I DOCKER-USER -s <egress-v6-subnet> -d fc00::/7 -j DROP
sudo ip6tables -I DOCKER-USER -s <egress-v6-subnet> -d fe80::/10 -j DROP
# Persist through your OS firewall tooling (netfilter-persistent, firewalld...).
```

- Cloud metadata `169.254.169.254` is covered by `169.254.0.0/16`.
- Rules filter forwarded container traffic; verify they sit in `DOCKER-USER`
  (before Docker's own rules), persist across Docker/OS restarts, and are
  re-applied after Docker network upgrades.
- **DNS forwarding must be tested after the rules are applied.** Resolve a
  public name from the importer/egress network (for example
  `docker compose --profile imports run --rm --no-deps --entrypoint python3 importer -c "import socket; print(socket.getaddrinfo('example.com', 443))"`).
  If the host resolver is on a private/LAN address (common on home/NAS hosts),
  the private-range drop also blocks DNS forwarding; explicitly allow traffic to
  that resolver (only) or configure a public resolver in the container. Retest
  after every firewall or network change.
- **NAS/OS limitations:** NAS platforms (for example Synology DSM, QNAP QTS,
  TrueNAS SCALE) may restrict, reset or hide `iptables`/`DOCKER-USER` rules on
  reboot/upgrade. The repository makes no portable host-firewall guarantee.
  Record the limitation in operator notes, keep the app-level SSRF checks as
  primary, and consider an operator-managed egress firewall/proxy appliance
  when the host cannot enforce the rules.
- Never allow wildcard rules (`0.0.0.0/0`, `::/0`) for proxy trust or egress,
  never publish `db`/`importer` ports, and never use host networking,
  privileged containers or the Docker socket.

### Operator verification script

`scripts/check-egress-isolation.sh` (operator-run, **not** run by CI; it never
claims CI-verified host firewall rules):

```sh
scripts/check-egress-isolation.sh --dry-run   # print planned throwaway commands
scripts/check-egress-isolation.sh --confirm   # real host probe
scripts/check-egress-isolation.sh --confirm --network <compose-project>_egress
```

- Requires explicit `--confirm` (or `EGRESS_CHECK_CONFIRM=1`); `--dry-run`
  runs no Docker commands and prints `NOT VERIFIED`.
- Creates/removes only its own throwaway bridge network in the pinned egress
  subnet (or probes an operator-named network without removing it), and runs a
  read-only, non-root (`10001:10001`), `cap_drop: ALL`, `no-new-privileges`
  container with no host mounts and no Docker socket. It probes RFC1918, CGNAT,
  link-local, metadata (`169.254.169.254`) and IPv6 ULA/link-local targets.
- Any reachable target fails closed with remediation guidance; the public DNS
  lookup result is reported as a warning to test DNS forwarding separately.
- Offline/static/mocked `test_s41_*` tests verify script safety, the egress
  network posture and that app SSRF checks remain primary with no host firewall;
  they need no host firewall privileges.
