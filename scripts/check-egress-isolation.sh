#!/usr/bin/env bash
# Network-level egress isolation check for the optional URL-import path
# (Consolidation Phase 8, S41, ADR 0051).
#
# OPERATOR-RUN HOST CHECK. This script is not executed by CI and never claims
# that a host firewall was verified by CI. It starts a throwaway container on a
# throwaway (or operator-supplied) Docker network in the documented egress
# subnet and confirms that private, link-local and metadata addresses are
# unreachable from that subnet. App-level SSRF validation
# (backend/apps/imports/safe_http.py, S25) remains the primary control.
#
# Safety contract:
# - the probe container runs without elevated privileges, without host
#   networking, without host bind mounts and without the Docker socket;
# - only the throwaway container/network created by this script are removed;
# - no host files or secrets are read, mounted or printed;
# - a real run requires explicit operator confirmation (--confirm or
#   EGRESS_CHECK_CONFIRM=1) and --dry-run never executes Docker.
#
# Host firewall rules (DOCKER-USER chain) and DNS-forwarding guidance are
# documented in docs/NETWORKING.md, docs/OPERATIONS.md and docs/HANDOVER.md.
set -euo pipefail

ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

SUBNET="${EGRESS_NETWORK_SUBNET:-172.31.0.0/24}"
IMAGE="${EGRESS_CHECK_IMAGE:-${APP_IMAGE:-renovation-app:ci}}"
NETWORK_NAME=""
DRY_RUN=0
CONFIRMED="${EGRESS_CHECK_CONFIRM:-0}"

usage() {
  cat <<'EOF'
Usage: scripts/check-egress-isolation.sh [OPTIONS]

Operator-run check that private, link-local and cloud-metadata destinations are
blocked from the documented egress subnet (default 172.31.0.0/24).

Options:
  --confirm           Confirm this real operator run (required unless
                      EGRESS_CHECK_CONFIRM=1 is set)
  --dry-run           Print the planned commands without executing Docker
  --network NAME      Probe an existing operator network instead of creating a
                      throwaway network in --subnet (never removed by this
                      script); for example <compose-project>_egress
  --subnet CIDR       Pinned egress subnet for the throwaway network
                      (default: EGRESS_NETWORK_SUBNET or 172.31.0.0/24)
  --image IMAGE       Image containing python3 used for the probe container
                      (default: EGRESS_CHECK_IMAGE, APP_IMAGE or
                      renovation-app:ci)
  -h, --help          Show this help and exit

Exit status: 0 when every private/link-local/metadata probe is classified as
blocked and the operator host check passes; 1 when any target is reachable or a
probe cannot be classified as blocked (untestable probes fail closed); 2 for
missing confirmation or usage/config errors.

This is an operator host check only. It does not claim CI-verified host
firewall rules, and NAS/OS firewalls may restrict iptables. App-level SSRF
checks remain the primary layer.
EOF
}

while [ "$#" -gt 0 ]; do
  case "$1" in
    --confirm)
      CONFIRMED=1
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    --network)
      [ "$#" -ge 2 ] || { echo "check-egress-isolation: --network requires a value" >&2; exit 2; }
      NETWORK_NAME="$2"
      shift 2
      ;;
    --network=*)
      NETWORK_NAME="${1#*=}"
      shift
      ;;
    --subnet)
      [ "$#" -ge 2 ] || { echo "check-egress-isolation: --subnet requires a value" >&2; exit 2; }
      SUBNET="$2"
      shift 2
      ;;
    --subnet=*)
      SUBNET="${1#*=}"
      shift
      ;;
    --image)
      [ "$#" -ge 2 ] || { echo "check-egress-isolation: --image requires a value" >&2; exit 2; }
      IMAGE="$2"
      shift 2
      ;;
    --image=*)
      IMAGE="${1#*=}"
      shift
      ;;
    -h | --help)
      usage
      exit 0
      ;;
    *)
      echo "check-egress-isolation: unknown argument: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

[ -n "$SUBNET" ] || { echo "check-egress-isolation: --subnet must not be empty" >&2; exit 2; }
[ -n "$IMAGE" ] || { echo "check-egress-isolation: --image must not be empty" >&2; exit 2; }
if [ -n "$NETWORK_NAME" ] && [ "$NETWORK_NAME" = "host" ]; then
  echo "check-egress-isolation: refusing the host network; use a pinned bridge network" >&2
  exit 2
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "check-egress-isolation: python3 is required to validate the subnet and build the probe" >&2
  exit 2
fi

# Validate the subnet: a concrete pinned CIDR, never a wildcard route.
VALIDATED_SUBNET="$(python3 - "$SUBNET" <<'PY'
import ipaddress
import sys

raw = sys.argv[1]
try:
    network = ipaddress.ip_network(raw, strict=False)
except ValueError:
    print(f"check-egress-isolation: invalid subnet CIDR: {raw}", file=sys.stderr)
    sys.exit(2)
if network.prefixlen == 0:
    print("check-egress-isolation: refusing a wildcard /0 egress subnet", file=sys.stderr)
    sys.exit(2)
if network.is_loopback or network.is_multicast or network.is_unspecified:
    print(f"check-egress-isolation: unusable egress subnet: {network}", file=sys.stderr)
    sys.exit(2)
print(network)
PY
)"
SUBNET="$VALIDATED_SUBNET"

PROBE_CODE="$(cat <<'PY'
import errno
import socket
import sys

TARGETS = [
    ("10.0.0.1", 80, "rfc1918-10"),
    ("172.16.0.1", 80, "rfc1918-172"),
    ("192.168.1.1", 80, "rfc1918-192"),
    ("100.64.0.1", 80, "cgnat"),
    ("169.254.169.254", 80, "metadata"),
    ("169.254.0.1", 80, "link-local"),
    ("fc00::1", 80, "ula-ipv6"),
]


def _errno_set(*names):
    values = set()
    for name in names:
        value = getattr(errno, name, None)
        if value is not None:
            values.add(value)
    return values


BLOCKED_ERRNOS = _errno_set("ETIMEDOUT", "ENETUNREACH", "EHOSTUNREACH", "EHOSTDOWN", "ENETDOWN")
REACHABLE_ERRNOS = _errno_set("ECONNREFUSED", "ECONNRESET", "EPIPE")


def classify_error(exc):
    """Classify a socket error as blocked, reachable or untestable (fail closed)."""
    if isinstance(exc, (ConnectionRefusedError, ConnectionResetError, BrokenPipeError)):
        return "reachable"
    if isinstance(exc, (TimeoutError, socket.timeout)):
        return "blocked"
    if isinstance(exc, socket.gaierror):
        return "untestable"
    code = getattr(exc, "errno", None)
    if code in BLOCKED_ERRNOS:
        return "blocked"
    if code in REACHABLE_ERRNOS:
        return "reachable"
    return "untestable"


def scoped_link_local_target():
    try:
        names = [name for _index, name in socket.if_nameindex() if name != "lo"]
    except OSError:
        names = []
    if not names:
        return None
    return f"fe80::1%{names[0]}"


def main():
    reachable = []
    untestable = []
    targets = list(TARGETS)
    ipv6_link_local = scoped_link_local_target()
    if ipv6_link_local is None:
        untestable.append("link-local-ipv6 fe80::1")
        print("UNTESTABLE link-local-ipv6 fe80::1 (no scoped interface; fail closed)", file=sys.stderr)
    else:
        targets.append((ipv6_link_local, 80, "link-local-ipv6"))

    for host, port, label in targets:
        try:
            sock = socket.create_connection((host, port), timeout=2)
        except OSError as exc:
            outcome = classify_error(exc)
            if outcome == "blocked":
                print(f"blocked {label} {host}")
            elif outcome == "reachable":
                reachable.append(f"{label} {host}")
                print(f"REACHABLE {label} {host} ({type(exc).__name__})", file=sys.stderr)
            else:
                untestable.append(f"{label} {host}")
                print(f"UNTESTABLE {label} {host} ({type(exc).__name__}; fail closed)", file=sys.stderr)
            continue
        sock.close()
        reachable.append(f"{label} {host}")
        print(f"REACHABLE {label} {host}", file=sys.stderr)

    try:
        socket.getaddrinfo("example.com", 443, type=socket.SOCK_STREAM)
        print("dns_lookup ok (example.com)")
    except OSError as exc:
        print(f"dns_lookup warning: public lookup failed ({exc}); test DNS forwarding separately")

    if reachable:
        print("reachable targets: " + ", ".join(reachable), file=sys.stderr)
    if untestable:
        print("untestable targets (fail closed): " + ", ".join(untestable), file=sys.stderr)
    if reachable or untestable:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
PY
)"

CONTAINER_NAME="rm-egress-check-$$"
CREATED_NETWORK=0
ORIGINAL_NETWORK="$NETWORK_NAME"

if [ -z "$NETWORK_NAME" ]; then
  NETWORK_NAME="rm-egress-check-net-$$"
fi

print_plan() {
  local prefix="$1"
  if [ -z "$ORIGINAL_NETWORK" ]; then
    printf '%s docker network create --driver bridge --subnet %s --label renovation-manager.egress-check=throwaway %s\n' \
      "$prefix" "$SUBNET" "$NETWORK_NAME"
  fi
  printf '%s docker run --rm --name %s --network %s --read-only --cap-drop ALL --security-opt no-new-privileges:true --user 10001:10001 --pids-limit 64 --memory 128m --cpus 0.5 --tmpfs /tmp --entrypoint python3 %s -c <private/link-local/metadata probe>\n' \
    "$prefix" "$CONTAINER_NAME" "$NETWORK_NAME" "$IMAGE"
  printf '%s iptables -S DOCKER-USER   # informational rule inspection when readable (never modified)\n' "$prefix"
  if [ -z "$ORIGINAL_NETWORK" ]; then
    printf '%s docker rm -f %s && docker network rm %s   # cleanup of the throwaway resources\n' \
      "$prefix" "$CONTAINER_NAME" "$NETWORK_NAME"
  else
    printf '%s docker rm -f %s   # operator network %s is never removed\n' \
      "$prefix" "$CONTAINER_NAME" "$NETWORK_NAME"
  fi
}

if [ "$DRY_RUN" = "1" ]; then
  echo "check-egress-isolation: DRY RUN for subnet $SUBNET using image $IMAGE"
  echo "check-egress-isolation: NOT VERIFIED: no Docker command or network probe was executed."
  echo "check-egress-isolation: this operator check does not claim CI-verified host firewall rules; app-level SSRF checks remain the primary control."
  print_plan "[dry-run]"
  exit 0
fi

if [ "$CONFIRMED" != "1" ]; then
  cat >&2 <<EOF
check-egress-isolation: explicit operator confirmation is required.

This operator-run check creates a throwaway Docker network in $SUBNET and starts a
without-privilege probe container from $IMAGE to test that private, link-local
and cloud-metadata addresses are unreachable from the egress subnet. It touches
no host data or secrets and removes only its own throwaway resources.

Apply and review the DOCKER-USER rules in docs/NETWORKING.md first, then run on
the Docker host with:
  scripts/check-egress-isolation.sh --confirm
(or set EGRESS_CHECK_CONFIRM=1). Use --dry-run to inspect the planned commands.

This is an operator host check only; it does not claim CI-verified host firewall
rules. NAS/OS hosts may restrict iptables; app-level SSRF checks remain primary.
EOF
  exit 2
fi

if ! command -v docker >/dev/null 2>&1; then
  echo "check-egress-isolation: docker CLI is required for a real run" >&2
  exit 2
fi
if ! docker info >/dev/null 2>&1; then
  echo "check-egress-isolation: Docker daemon is not reachable" >&2
  exit 2
fi

cleanup() {
  local status=$?
  trap - EXIT INT TERM
  docker rm -f "$CONTAINER_NAME" >/dev/null 2>&1 || true
  if [ "$CREATED_NETWORK" = "1" ]; then
    docker network rm "$NETWORK_NAME" >/dev/null 2>&1 || \
      echo "check-egress-isolation: warning: could not remove throwaway network $NETWORK_NAME" >&2
  fi
  exit "$status"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

if [ -n "$ORIGINAL_NETWORK" ]; then
  if ! network_json="$(docker network inspect "$NETWORK_NAME" 2>/dev/null)"; then
    echo "check-egress-isolation: network $NETWORK_NAME does not exist; refusing to create it implicitly" >&2
    exit 2
  fi
  reported_subnet="$(printf '%s' "$network_json" | python3 -c 'import json, sys
try:
    data = json.load(sys.stdin)
except ValueError:
    data = []
for network in data if isinstance(data, list) else []:
    for config in (network.get("IPAM") or {}).get("Config") or []:
        subnet = config.get("Subnet")
        if subnet:
            print(subnet)
            raise SystemExit(0)
' 2>/dev/null || true)"
  if [ -n "$reported_subnet" ]; then
    SUBNET="$reported_subnet"
  else
    echo "check-egress-isolation: warning: could not read the subnet of $NETWORK_NAME from docker network inspect; using $SUBNET" >&2
  fi
  echo "check-egress-isolation: probing existing operator network $NETWORK_NAME (subnet $SUBNET; never removed)"
else
  echo "check-egress-isolation: creating throwaway network $NETWORK_NAME in $SUBNET"
  if ! docker network create --driver bridge --subnet "$SUBNET" \
    --label "renovation-manager.egress-check=throwaway" "$NETWORK_NAME" >/dev/null; then
    echo "check-egress-isolation: could not create a throwaway network in $SUBNET (already allocated?); pass --network <compose-project>_egress to probe the live egress network" >&2
    exit 2
  fi
  CREATED_NETWORK=1
fi

if ! docker image inspect "$IMAGE" >/dev/null 2>&1; then
  echo "check-egress-isolation: image $IMAGE is not present locally; build it (make build-images) or pass --image" >&2
  exit 2
fi

if command -v iptables >/dev/null 2>&1 && iptables -S DOCKER-USER >/dev/null 2>&1; then
  echo "check-egress-isolation: observed DOCKER-USER rules (informational):"
  iptables -S DOCKER-USER | sed 's/^/  /'
else
  echo "check-egress-isolation: warning: could not inspect DOCKER-USER rules without host firewall privileges; verify docs/NETWORKING.md rules manually"
fi

echo "check-egress-isolation: probing private/link-local/metadata targets from $NETWORK_NAME"
probe_status=0
docker run --rm --name "$CONTAINER_NAME" --network "$NETWORK_NAME" \
  --read-only --cap-drop ALL --security-opt no-new-privileges:true \
  --user 10001:10001 --pids-limit 64 --memory 128m --cpus 0.5 \
  --tmpfs /tmp --entrypoint python3 "$IMAGE" -c "$PROBE_CODE" || probe_status=$?

if [ "$probe_status" -ne 0 ]; then
  echo "check-egress-isolation: FAIL: a private, link-local or metadata target was reachable from $SUBNET, or the probe failed or was untestable (fail closed). Apply the DOCKER-USER rules in docs/NETWORKING.md (and test DNS forwarding) before enabling URL import." >&2
  exit 1
fi

echo "check-egress-isolation: PASS: private/link-local/metadata probes were blocked/unreachable from $SUBNET."
echo "check-egress-isolation: operator host check only; app-level SSRF checks remain the primary control and DNS forwarding must be tested separately after firewall changes."
