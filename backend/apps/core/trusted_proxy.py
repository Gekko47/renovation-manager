"""Trusted-proxy client-IP resolution (ADR 0041 decisions 3/5, ADR 0043, S27).

Forwarded headers are honoured only when the immediate TCP peer
(``REMOTE_ADDR``) belongs to ``TRUSTED_PROXY_CIDRS``. The setting is empty by
default, which trusts no peer (trust-nothing). ``ALLOW_DIRECT_EXPOSURE=true``
forces trust-nothing mode and ignores any configured CIDRs.

The middleware is first in ``MIDDLEWARE`` so every downstream component
(throttles, account security checks, ``request.is_secure()`` and future audit
IP readers) sees the trusted client IP and sanitised forwarded headers.
"""

from __future__ import annotations

import ipaddress
from collections.abc import Callable, Iterable
from typing import Any

from django.conf import settings
from django.http import HttpRequest, HttpResponse

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network

# Always removed. X-Forwarded-Host is never trusted (hosts are validated by
# ALLOWED_HOSTS; USE_X_FORWARDED_HOST stays unset). The remaining headers are
# not used by the application and are stripped even from trusted peers.
ALWAYS_STRIPPED_HEADERS = (
    "HTTP_X_FORWARDED_HOST",
    "HTTP_X_FORWARDED_PORT",
    "HTTP_X_FORWARDED_PREFIX",
    "HTTP_FORWARDED",
    "HTTP_X_REAL_IP",
)
# Removed whenever the immediate peer is untrusted (or direct exposure forces
# trust-nothing mode).
UNTRUSTED_FORWARDED_HEADERS = (
    "HTTP_X_FORWARDED_FOR",
    "HTTP_X_FORWARDED_PROTO",
) + ALWAYS_STRIPPED_HEADERS


def _raw_entries(raw: Any) -> list[str]:
    if raw is None:
        return []
    if isinstance(raw, str):
        return [part.strip() for part in raw.split(",") if part.strip()]
    if isinstance(raw, Iterable):
        entries: list[str] = []
        for part in raw:
            text = str(part).strip()
            if text:
                entries.append(text)
        return entries
    text = str(raw).strip()
    return [text] if text else []


def _parse_ip(value: str) -> IPAddress | None:
    text = value.strip()
    if text.startswith("[") and text.endswith("]"):
        text = text[1:-1]
    if not text:
        return None
    try:
        address = ipaddress.ip_address(text)
    except ValueError:
        return None
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        return address.ipv4_mapped
    return address


def _normalise_network(entry: str) -> tuple[IPNetwork | None, str | None]:
    """Parse one CIDR; return (network, problem). Wildcards are never trusted."""
    try:
        network = ipaddress.ip_network(entry.strip(), strict=False)
    except ValueError:
        return None, entry
    if isinstance(network, ipaddress.IPv6Network):
        net_ip = network.network_address
        if net_ip.ipv4_mapped is not None and network.prefixlen >= 96:
            v4_host = net_ip.ipv4_mapped
            network = ipaddress.ip_network(f"{v4_host}/{network.prefixlen - 96}", strict=False)
    if network.prefixlen == 0:
        return None, entry
    return network, None


def parse_trusted_proxy_cidrs(raw: Any) -> tuple[list[IPNetwork], list[str]]:
    """Return trusted networks and malformed/wildcard entries (ignored)."""
    networks: list[IPNetwork] = []
    problems: list[str] = []
    for entry in _raw_entries(raw):
        network, problem = _normalise_network(entry)
        if problem is not None:
            problems.append(problem)
        elif network is not None:
            networks.append(network)
    return networks, problems


def is_loopback_bind(value: Any) -> bool:
    """True only for explicit loopback bind hosts (IPv4, IPv6 or localhost)."""
    text = str(value or "").strip()
    if not text:
        return False
    if text.lower() == "localhost":
        return True
    address = _parse_ip(text)
    return address is not None and address.is_loopback


def _ip_in_networks(address: IPAddress, networks: list[IPNetwork]) -> bool:
    for network in networks:
        if isinstance(address, ipaddress.IPv4Address) and isinstance(
            network, ipaddress.IPv4Network
        ):
            if address in network:
                return True
        elif isinstance(address, ipaddress.IPv6Address) and isinstance(
            network, ipaddress.IPv6Network
        ):
            if address in network:
                return True
    return False


def _resolve_client_ip(
    peer: IPAddress, xff_value: str, networks: list[IPNetwork]
) -> IPAddress | None:
    """Right-to-left walk skipping trusted CIDRs; malformed chains fail closed."""
    parts = [part.strip() for part in xff_value.split(",")]
    if not parts or any(not part for part in parts):
        return None
    addresses: list[IPAddress] = []
    for part in parts:
        address = _parse_ip(part)
        if address is None:
            return None
        addresses.append(address)
    for address in reversed(addresses):
        if not _ip_in_networks(address, networks):
            return address
    return addresses[0]


def _parse_forwarded_proto(raw: Any) -> str | None:
    if raw is None:
        return None
    value = str(raw).strip().lower()
    if value in {"http", "https"}:
        return value
    return None


class TrustedProxyMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        meta = request.META
        remote_raw = str(meta.get("REMOTE_ADDR", "") or "")
        peer = _parse_ip(remote_raw)
        direct_exposure = getattr(settings, "ALLOW_DIRECT_EXPOSURE", False) is True
        raw_cidrs = getattr(settings, "TRUSTED_PROXY_CIDRS", [])
        if direct_exposure:
            networks: list[IPNetwork] = []
        else:
            networks, _problems = parse_trusted_proxy_cidrs(raw_cidrs)

        trusted_peer: IPAddress | None = (
            peer if peer is not None and _ip_in_networks(peer, networks) else None
        )
        if trusted_peer is not None:
            xff_raw = str(meta.get("HTTP_X_FORWARDED_FOR", "") or "")
            if xff_raw.strip():
                client = _resolve_client_ip(trusted_peer, xff_raw, networks)
                if client is None:
                    # Malformed chain: fall back to the immediate trusted peer.
                    client = trusted_peer
                    meta.pop("HTTP_X_FORWARDED_FOR", None)
                else:
                    # Keep only the validated effective client address.
                    meta["HTTP_X_FORWARDED_FOR"] = str(client)
            else:
                client = trusted_peer
                meta.pop("HTTP_X_FORWARDED_FOR", None)
            proto = _parse_forwarded_proto(meta.get("HTTP_X_FORWARDED_PROTO"))
            if proto is None:
                meta.pop("HTTP_X_FORWARDED_PROTO", None)
            else:
                meta["HTTP_X_FORWARDED_PROTO"] = proto
            request.client_ip = str(client)  # type: ignore[attr-defined]
        else:
            for header in UNTRUSTED_FORWARDED_HEADERS:
                meta.pop(header, None)
            request.client_ip = (  # type: ignore[attr-defined]
                str(peer) if peer is not None else remote_raw
            )

        for header in ALWAYS_STRIPPED_HEADERS:
            meta.pop(header, None)
        return self.get_response(request)


def client_ip_for_request(request: Any) -> str:
    """Canonical client IP accessor for DRF requests and Django requests."""
    direct = getattr(request, "client_ip", "")
    if direct:
        return str(direct)
    underlying = getattr(request, "_request", None)
    if underlying is not None:
        underlying_ip = getattr(underlying, "client_ip", "")
        if underlying_ip:
            return str(underlying_ip)
    meta = getattr(request, "META", None) or {}
    return str(meta.get("REMOTE_ADDR", "") or "")
