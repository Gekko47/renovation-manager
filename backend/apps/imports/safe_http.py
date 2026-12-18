"""SSRF-safe HTTP fetch for the optional URL import (Phase 14, S25, ADR 0027).

Absolute rules (skill renovation-exports-and-imports):
- http(s) only, scheme-default ports (80/443) only;
- resolve + validate inside the socket-creation hook and connect to exactly the
  validated address (one DNS answer, no check-then-connect / rebinding window);
- every resolved address must be globally routable;
- TLS is verified against the original (IDNA-encoded) hostname while the
  socket uses the validated IP;
- at most 3 redirects, each fully revalidated; no https->http downgrade;
- 10 s monotonic total deadline, 2 MiB streaming cap;
- text/html or application/xhtml+xml only; no encoding/decompression,
  cookies, auth or proxies; sub-resources and meta-refresh are never fetched.

Stdlib only (http.client + socket) so no new dependency is required. The
resolver, connector, TLS context and clock are injectable seams; tests never
touch the network or real DNS.
"""

from __future__ import annotations

import http.client
import io
import ipaddress
import re
import select
import socket
import ssl
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlsplit

DEFAULT_MAX_BYTES = 2 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 10.0
MAX_REDIRECTS = 3
MAX_URL_LENGTH = 2048
_CHUNK_SIZE = 65536
# Phase 5 review: libc getaddrinfo cannot be cancelled. A bounded number of
# abandoned daemon resolver threads per process prevents repeated timeouts
# from accumulating unbounded threads; when saturated, new lookups fail fast.
MAX_CONCURRENT_DNS_LOOKUPS = 4
_RESOLVER_SLOTS = threading.BoundedSemaphore(MAX_CONCURRENT_DNS_LOOKUPS)

# Transient network failures eligible for the bounded import retry policy
# (Phase 5, ADR 0046). Validation/SSRF and policy errors are never retried.
TRANSIENT_ERROR_CODES = frozenset({"dns_failure", "connect_failure", "timeout"})

# Closed error taxonomy stored on ImportJob.error_code.
ERROR_CODES = frozenset(
    {
        "invalid_url",
        "blocked_address",
        "dns_failure",
        "connect_failure",
        "tls_failure",
        "timeout",
        "too_large",
        "unsupported_content_type",
        "unsupported_encoding",
        "http_status",
        "too_many_redirects",
        "redirect_downgrade",
        "invalid_response",
        "feature_disabled",
        "forbidden",
    }
)

ALLOWED_CONTENT_TYPES = frozenset({"text/html", "application/xhtml+xml"})
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})


class FetchError(Exception):
    """Sanitised fetch failure; `code` is one of ERROR_CODES."""

    def __init__(self, code: str) -> None:
        if code not in ERROR_CODES:
            raise ValueError(f"Unknown fetch error code: {code}")
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class FetchResult:
    url: str
    status_code: int
    content_type: str
    body: bytes


@dataclass(frozen=True)
class _ParsedUrl:
    scheme: str
    hostname: str  # IDNA-encoded ASCII hostname (or canonical IP literal)
    port: int
    target: str  # path + optional query
    normalized: str


# Explicit deny prefixes (belt and braces; is_global/is_reserved are checked as
# well). This mirrors the IANA IPv4 and IPv6 Special-Purpose Address Registries
# and intentionally denies every special-purpose block, including blocks Python
# considers globally routable (for example ORCHIDv2 and DETs under 2001::/23).
_DENY_V4 = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "0.0.0.0/8",  # "this network"
        "10.0.0.0/8",  # private-use
        "100.64.0.0/10",  # CGNAT shared address space
        "127.0.0.0/8",  # loopback
        "169.254.0.0/16",  # link-local / cloud metadata
        "172.16.0.0/12",  # private-use
        "192.0.0.0/24",  # IETF protocol assignments (incl. NAT64 discovery)
        "192.0.2.0/24",  # documentation TEST-NET-1
        "192.31.196.0/24",  # AS112-v4
        "192.52.193.0/24",  # Automatic Multicast Tunneling
        "192.88.99.0/24",  # deprecated 6to4 relay anycast
        "192.168.0.0/16",  # private-use
        "192.175.48.0/24",  # direct delegation AS112 service
        "198.18.0.0/15",  # benchmarking
        "198.51.100.0/24",  # documentation TEST-NET-2
        "203.0.113.0/24",  # documentation TEST-NET-3
        "224.0.0.0/4",  # multicast
        "240.0.0.0/4",  # reserved
        "255.255.255.255/32",  # limited broadcast
    )
)

_DENY_V6 = tuple(
    ipaddress.ip_network(cidr)
    for cidr in (
        "::/8",  # reserved / IPv4-compatible / IPv4-mapped superset
        "::/128",  # unspecified
        "::1/128",  # loopback
        "::ffff:0:0/96",  # IPv4-mapped
        "64:ff9b::/96",  # NAT64 well-known
        "64:ff9b:1::/48",  # local NAT64
        "100::/64",  # discard-only
        "2001::/23",  # IETF protocol assignments (full IANA block)
        "2001::/32",  # Teredo
        "2001:2::/48",  # benchmarking
        "2001:10::/28",  # ORCHID
        "2001:20::/28",  # ORCHIDv2
        "2001:30::/28",  # DETs (RFC 9374)
        "2001:db8::/32",  # documentation
        "2002::/16",  # 6to4
        "2620:4f:8000::/48",  # direct delegation AS112 service
        "3fff::/20",  # documentation (RFC 9637)
        "5f00::/16",  # SRv6 SIDs (special-purpose)
        "fc00::/7",  # unique local
        "fe80::/10",  # link-local
        "fec0::/10",  # site-local (deprecated)
        "ff00::/8",  # multicast
    )
)

_NUMERIC_LABEL_RE = re.compile(r"^(?:0[xX][0-9a-fA-F]+|[0-9]+)$")
_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")


def _fail(code: str) -> FetchError:
    return FetchError(code)


def _parse_and_validate_url(raw: str) -> _ParsedUrl:
    """Strict URL validation before any DNS or socket work."""
    if not isinstance(raw, str):
        raise _fail("invalid_url")
    url = raw
    if not url or len(url) > MAX_URL_LENGTH:
        raise _fail("invalid_url")
    # Backslash, whitespace, control chars and CRLF are rejected outright
    # (parser differentials / header injection).
    if "\\" in url:
        raise _fail("invalid_url")
    for ch in url:
        if ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F:
            raise _fail("invalid_url")
    try:
        parsed = urlsplit(url)
    except ValueError:
        raise _fail("invalid_url") from None
    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        raise _fail("invalid_url")
    # Userinfo / credentials / fragment handling: credentials rejected, fragment
    # stripped (never sent to the server).
    if "@" in parsed.netloc or parsed.username is not None or parsed.password is not None:
        raise _fail("invalid_url")
    if parsed.fragment:
        # Rebuild without fragment; no fragment bytes are ever sent.
        url = url.split("#", 1)[0]
        try:
            parsed = urlsplit(url)
        except ValueError:
            raise _fail("invalid_url") from None
    try:
        port = parsed.port
    except ValueError:
        raise _fail("invalid_url") from None
    expected_port = 80 if scheme == "http" else 443
    if port is None:
        port = expected_port
    elif port != expected_port:
        # Only scheme-default ports (80 for http, 443 for https).
        raise _fail("invalid_url")
    host = parsed.hostname
    if not host:
        raise _fail("invalid_url")
    if "[" in host or "]" in host:
        raise _fail("invalid_url")
    # IP literal?
    ip_literal: ipaddress.IPv4Address | ipaddress.IPv6Address | None
    try:
        ip_literal = ipaddress.ip_address(host)
    except ValueError:
        ip_literal = None
    if ip_literal is not None:
        _ensure_allowed_ip(ip_literal)
        ascii_host = str(ip_literal)
        is_ip = True
    else:
        ascii_host = _validate_hostname(host)
        is_ip = False
    path = parsed.path or "/"
    query = parsed.query
    if not (path.isascii() and query.isascii()):
        raise _fail("invalid_url")
    target = path + (f"?{query}" if query else "")
    # Reject raw spaces / control in target (already covered, defence in depth).
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F or ch.isspace() for ch in target):
        raise _fail("invalid_url")
    if is_ip:
        host_for_url = f"[{ascii_host}]" if ":" in ascii_host else ascii_host
    else:
        host_for_url = ascii_host
    normalized = f"{scheme}://{host_for_url}{target}"
    return _ParsedUrl(
        scheme=scheme,
        hostname=ascii_host,
        port=port,
        target=target,
        normalized=normalized,
    )


def _validate_hostname(host: str) -> str:
    """Validate a DNS hostname and return its IDNA ASCII form."""
    if "%" in host:
        raise _fail("invalid_url")  # zone ids
    try:
        ascii_host = host.encode("idna").decode("ascii").lower()
    except (UnicodeError, ValueError):
        raise _fail("invalid_url") from None
    if not ascii_host or len(ascii_host) > 253:
        raise _fail("invalid_url")
    if ascii_host == "localhost" or ascii_host.endswith(".localhost"):
        raise _fail("blocked_address")
    labels = ascii_host.split(".")
    if any(label == "" for label in labels):
        raise _fail("invalid_url")  # trailing dot / empty label
    if any("_" in label for label in labels):
        raise _fail("invalid_url")
    if all(_NUMERIC_LABEL_RE.match(label) for label in labels):
        # Non-canonical IPv4 forms: 2130706433, 0x7f000001, 127.1, 0177.0.0.1.
        raise _fail("blocked_address")
    for label in labels:
        if not _LABEL_RE.match(label):
            raise _fail("invalid_url")
    if "." not in ascii_host:
        # Single-label hosts are internal service names (db, redis, backend...).
        raise _fail("blocked_address")
    return ascii_host


def _ensure_allowed_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> None:
    """Reject any non-globally-routable address (explicit prefixes + is_global)."""
    if isinstance(ip, ipaddress.IPv6Address):
        if "%" in str(ip):
            raise _fail("blocked_address")
        if ip.ipv4_mapped is not None or ip.sixtofour is not None or ip.teredo is not None:
            raise _fail("blocked_address")
        if any(ip in net for net in _DENY_V6):
            raise _fail("blocked_address")
    else:
        if any(ip in net for net in _DENY_V4):
            raise _fail("blocked_address")
    if (
        not ip.is_global
        or ip.is_loopback
        or ip.is_private
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        raise _fail("blocked_address")
    if isinstance(ip, ipaddress.IPv6Address) and ip.is_site_local:
        raise _fail("blocked_address")


def _validate_address_string(value: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address:
    if not isinstance(value, str) or "%" in value:
        raise _fail("blocked_address")
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        raise _fail("blocked_address") from None
    _ensure_allowed_ip(ip)
    return ip


def _default_resolver(host: str, port: int) -> list[tuple[Any, ...]]:
    return list(socket.getaddrinfo(host, port, type=socket.SOCK_STREAM))


def _default_connector(
    family: int, socktype: int, proto: int, sockaddr: tuple[Any, ...], timeout: float
) -> socket.socket:
    sock = socket.socket(family, socktype, proto)
    try:
        sock.settimeout(timeout)
        sock.connect(sockaddr)
    except Exception:
        sock.close()
        raise
    return sock


def _remaining_or_raise(deadline: float, clock: Callable[[], float]) -> float:
    remaining = deadline - clock()
    if remaining <= 0:
        raise TimeoutError("import deadline exceeded")
    return remaining


def _resolve_with_deadline(
    host: str,
    port: int,
    resolver: Callable[[str, int], list[tuple[Any, ...]]],
    deadline: float,
    clock: Callable[[], float],
) -> list[tuple[Any, ...]]:
    """Run the resolver in a bounded daemon-thread pool.

    ``socket.getaddrinfo`` has no timeout parameter and cannot be cancelled.
    Each lookup acquires one of a small fixed number of process-wide slots and
    runs in a daemon thread; the caller waits at most the remaining deadline.
    On timeout the lookup is abandoned (result discarded) and holds its slot
    until libc returns, so at most ``MAX_CONCURRENT_DNS_LOOKUPS`` abandoned
    threads can exist per process. When all slots are busy, new lookups fail
    fast with ``timeout`` instead of spawning unbounded threads.

    Residual risk: an abandoned libc resolver call can still live until the
    operating system resolver gives up (bounded by this slot cap; worker
    process restart/limits remain the operator control). No task-queue hard
    time limit is assumed.
    """
    try:
        remaining = _remaining_or_raise(deadline, clock)
    except TimeoutError:
        raise _fail("timeout") from None
    if not _RESOLVER_SLOTS.acquire(blocking=False):
        raise _fail("timeout")
    box: dict[str, Any] = {}

    def run() -> None:
        try:
            box["infos"] = resolver(host, port)
        except Exception as exc:  # re-raised/mapped in the caller thread
            box["error"] = exc
        finally:
            _RESOLVER_SLOTS.release()

    thread = threading.Thread(target=run, name="imports-dns-lookup", daemon=True)
    try:
        thread.start()
    except BaseException:
        _RESOLVER_SLOTS.release()
        raise
    thread.join(timeout=remaining)
    if thread.is_alive():
        raise _fail("timeout")
    try:
        _remaining_or_raise(deadline, clock)
    except TimeoutError:
        raise _fail("timeout") from None
    if "error" in box:
        raise _fail("dns_failure") from None
    infos = box.get("infos")
    if not isinstance(infos, list):
        raise _fail("dns_failure")
    return infos


def _resolve_and_validate(
    parsed: _ParsedUrl,
    *,
    deadline: float,
    clock: Callable[[], float],
    resolver: Callable[[str, int], list[tuple[Any, ...]]],
) -> list[tuple[int, int, int, tuple[Any, ...]]]:
    """Resolve once, validate ALL addresses, return validated connect targets."""
    try:
        ip_literal = ipaddress.ip_address(parsed.hostname)
    except ValueError:
        ip_literal = None
    if ip_literal is not None:
        _ensure_allowed_ip(ip_literal)
        if isinstance(ip_literal, ipaddress.IPv6Address):
            sockaddr: tuple[Any, ...] = (str(ip_literal), parsed.port, 0, 0)
            return [(socket.AF_INET6, socket.SOCK_STREAM, 0, sockaddr)]
        return [
            (socket.AF_INET, socket.SOCK_STREAM, 0, (str(ip_literal), parsed.port)),
        ]
    infos = _resolve_with_deadline(parsed.hostname, parsed.port, resolver, deadline, clock)
    if not infos:
        raise _fail("dns_failure")
    targets: list[tuple[int, int, int, tuple[Any, ...]]] = []
    for info in infos:
        try:
            family, socktype, proto, _canonname, sockaddr = info
        except (TypeError, ValueError):
            raise _fail("dns_failure") from None
        if not isinstance(sockaddr, tuple) or not sockaddr:
            raise _fail("dns_failure")
        # Every resolved address must pass (mixed A-public + AAAA-private fails).
        _validate_address_string(str(sockaddr[0]))
        targets.append((int(family), int(socktype), int(proto), tuple(sockaddr)))
    if not targets:
        raise _fail("dns_failure")
    return targets


class _DeadlineReader(io.RawIOBase):
    """Raw reader that refreshes the socket timeout to the total deadline."""

    def __init__(
        self,
        sock: _DeadlineSocket,
        on_close: Callable[[], None],
    ) -> None:
        self._sock = sock
        self._on_close = on_close

    def readable(self) -> bool:
        return True

    def readinto(self, b: Any) -> int:
        try:
            return int(self._sock.recv_into(b))
        except TimeoutError:
            raise TimeoutError("import deadline exceeded") from None

    def close(self) -> None:
        if not self.closed:
            super().close()
            self._on_close()


class _DeadlineSocket:
    """Socket proxy enforcing one monotonic deadline on every I/O operation.

    Exposes exactly what http.client needs: makefile, sendall, close,
    settimeout, recv/recv_into and fileno. Like socket.makefile(), closing the
    proxy (which http.client does for `Connection: close`) defers closing the
    underlying socket until every makefile reader is closed, so the response
    body remains readable.
    """

    def __init__(
        self,
        sock: socket.socket,
        deadline: float,
        clock: Callable[[], float],
    ) -> None:
        self._sock = sock
        self._deadline = deadline
        self._clock = clock
        self._io_refs = 0
        self._closed = False

    def _remaining(self) -> float:
        remaining = self._deadline - self._clock()
        if remaining <= 0:
            raise TimeoutError("import deadline exceeded")
        return remaining

    def makefile(self, mode: str = "rb", buffering: int | None = None) -> Any:
        self._io_refs += 1
        raw = _DeadlineReader(self, self._release_ref)
        if "r" in mode:
            return io.BufferedReader(raw)
        return raw

    def _release_ref(self) -> None:
        if self._io_refs > 0:
            self._io_refs -= 1
        if self._closed and self._io_refs == 0:
            self._close_raw()

    def _close_raw(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass

    def sendall(self, data: bytes) -> None:
        remaining = self._remaining()
        self._sock.settimeout(remaining)
        self._sock.sendall(data)

    def settimeout(self, timeout: float | None) -> None:
        self._sock.settimeout(timeout)

    def recv(self, bufsize: int, flags: int = 0) -> bytes:
        remaining = self._remaining()
        self._sock.settimeout(remaining)
        return self._sock.recv(bufsize, flags)

    def recv_into(self, buffer: Any, nbytes: int = 0) -> int:
        remaining = self._remaining()
        self._sock.settimeout(remaining)
        if nbytes:
            return self._sock.recv_into(buffer, nbytes)
        return self._sock.recv_into(buffer)

    def fileno(self) -> int:
        return self._sock.fileno()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self._io_refs == 0:
            self._close_raw()


def _default_ssl_context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    context.check_hostname = True
    context.verify_mode = ssl.CERT_REQUIRED
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def _validate_ssl_context(context: ssl.SSLContext) -> None:
    """Reject an injected context that is not verifying (defence in depth)."""
    if (
        context.verify_mode != ssl.CERT_REQUIRED
        or context.check_hostname is not True
        or context.minimum_version < ssl.TLSVersion.TLSv1_2
    ):
        raise ValueError(
            "ssl_context must require certificate and hostname verification with TLS 1.2 or newer"
        )


def _wait_for_tls_io(
    sock: Any,
    *,
    deadline: float,
    clock: Callable[[], float],
    readable: bool,
) -> None:
    remaining = _remaining_or_raise(deadline, clock)
    if readable:
        ready, _, _ = select.select([sock], [], [], remaining)
    else:
        _, ready, _ = select.select([], [sock], [], remaining)
    if not ready:
        raise TimeoutError("import deadline exceeded")


def _wrap_default_tls(
    raw: Any,
    context: ssl.SSLContext,
    hostname: str,
    *,
    deadline: float,
    clock: Callable[[], float],
) -> Any:
    """Perform TLS with a deadline-driven, non-blocking handshake.

    ``do_handshake_on_connect=False`` plus an explicit non-blocking handshake
    loop means every handshake read/write waits for at most the *remaining*
    monotonic deadline, never a fresh full timeout. The resulting socket is
    wrapped in ``_DeadlineSocket`` by the caller for request/response I/O.
    """
    _remaining_or_raise(deadline, clock)
    # A zero timeout selects non-blocking mode for the SSLSocket handshake.
    raw.settimeout(0.0)
    ssl_sock = context.wrap_socket(
        raw,
        server_hostname=hostname,
        do_handshake_on_connect=False,
    )
    try:
        while True:
            _remaining_or_raise(deadline, clock)
            try:
                ssl_sock.do_handshake()
                break
            except ssl.SSLWantReadError:
                _wait_for_tls_io(ssl_sock, deadline=deadline, clock=clock, readable=True)
            except ssl.SSLWantWriteError:
                _wait_for_tls_io(ssl_sock, deadline=deadline, clock=clock, readable=False)
        ssl_sock.settimeout(_remaining_or_raise(deadline, clock))
    except Exception:
        _close_quietly(ssl_sock)
        raise
    return ssl_sock


class _PinnedConnection(http.client.HTTPConnection):
    """HTTPConnection whose connect() validates DNS inside the socket hook.

    The resolver runs once inside connect(); all addresses are validated; the
    connector receives the exact validated sockaddr and connects to it. There
    is no check-then-connect step and no second DNS lookup. One monotonic
    deadline covers resolver wait, connect, TLS handshake, send, headers and
    body reads.
    """

    def __init__(
        self,
        parsed: _ParsedUrl,
        *,
        deadline: float,
        clock: Callable[[], float],
        resolver: Callable[[str, int], list[tuple[Any, ...]]],
        connector: Callable[..., Any],
        ssl_context: ssl.SSLContext | None,
        tls_wrapper: Callable[..., Any] | None,
    ) -> None:
        super().__init__(parsed.hostname, parsed.port, timeout=DEFAULT_TIMEOUT_SECONDS)
        self._parsed = parsed
        self._deadline = deadline
        self._clock = clock
        self._resolver = resolver
        self._connector = connector
        self._ssl_context_obj = ssl_context
        self._tls_wrapper = tls_wrapper
        self._https = parsed.scheme == "https"
        self.connector_calls: list[dict[str, Any]] = []

    def _perform_tls(self, raw: Any) -> Any:
        hostname = self._parsed.hostname
        if self._tls_wrapper is not None:
            # Test seam only (documented in fetch). Hand it a deadline-aware
            # proxy so reads/writes during a simulated handshake cannot run
            # past the monotonic deadline; also re-check before/after.
            proxy = _DeadlineSocket(raw, self._deadline, self._clock)
            _remaining_or_raise(self._deadline, self._clock)
            wrapped = self._tls_wrapper(proxy, server_hostname=hostname)
            _remaining_or_raise(self._deadline, self._clock)
            if isinstance(wrapped, _DeadlineSocket):
                return wrapped
            if wrapped is proxy:
                return proxy
            return _DeadlineSocket(wrapped, self._deadline, self._clock)
        context = self._ssl_context_obj or _default_ssl_context()
        return _wrap_default_tls(
            raw,
            context,
            hostname,
            deadline=self._deadline,
            clock=self._clock,
        )

    def connect(self) -> None:
        targets = _resolve_and_validate(
            self._parsed,
            deadline=self._deadline,
            clock=self._clock,
            resolver=self._resolver,
        )
        # All targets validated; connect to exactly the first validated one.
        family, socktype, proto, sockaddr = targets[0]
        try:
            remaining = _remaining_or_raise(self._deadline, self._clock)
        except TimeoutError:
            raise _fail("timeout") from None
        self.connector_calls.append({"sockaddr": sockaddr, "family": family})
        try:
            raw = self._connector(family, socktype, proto, sockaddr, remaining)
        except FetchError:
            raise
        except TimeoutError:
            raise _fail("timeout") from None
        except (ssl.SSLError, ssl.CertificateError):
            raise _fail("tls_failure") from None
        except OSError:
            raise _fail("connect_failure") from None
        try:
            _remaining_or_raise(self._deadline, self._clock)
        except TimeoutError:
            _close_quietly(raw)
            raise _fail("timeout") from None
        if self._https:
            try:
                raw = self._perform_tls(raw)
                _remaining_or_raise(self._deadline, self._clock)
            except FetchError:
                _close_quietly(raw)
                raise
            except TimeoutError:
                _close_quietly(raw)
                raise _fail("timeout") from None
            except (ssl.SSLError, ssl.CertificateError, ssl.SSLCertVerificationError):
                _close_quietly(raw)
                raise _fail("tls_failure") from None
            except OSError:
                _close_quietly(raw)
                raise _fail("tls_failure") from None
        if isinstance(raw, _DeadlineSocket):
            self.sock = raw
        else:
            self.sock = _DeadlineSocket(raw, self._deadline, self._clock)


def _close_quietly(obj: Any) -> None:
    try:
        obj.close()
    except Exception:
        pass


def _read_header(headers: http.client.HTTPMessage, name: str) -> str:
    value = headers.get(name)
    return str(value).strip() if value is not None else ""


def _read_header_values(headers: http.client.HTTPMessage, name: str) -> list[str]:
    values = headers.get_all(name) or []
    return [str(value).strip() for value in values]


def _fetch_once(
    parsed: _ParsedUrl,
    *,
    max_bytes: int,
    deadline: float,
    clock: Callable[[], float],
    resolver: Callable[[str, int], list[tuple[Any, ...]]],
    connector: Callable[..., Any],
    ssl_context: ssl.SSLContext | None,
    tls_wrapper: Callable[..., Any] | None,
) -> tuple[int, str, bytes, str]:
    """Single hop. Returns (status, content_type, body, location_header)."""
    conn = _PinnedConnection(
        parsed,
        deadline=deadline,
        clock=clock,
        resolver=resolver,
        connector=connector,
        ssl_context=ssl_context,
        tls_wrapper=tls_wrapper,
    )
    try:
        try:
            conn.request(
                "GET",
                parsed.target,
                headers={
                    "Accept": "text/html, application/xhtml+xml;q=0.9",
                    "Accept-Encoding": "identity",
                    "Connection": "close",
                    "User-Agent": "RenovationManagerImports/1.0",
                },
            )
            response = conn.getresponse()
        except FetchError:
            raise
        except TimeoutError:
            raise _fail("timeout") from None
        except (ssl.SSLError, ssl.CertificateError):
            raise _fail("tls_failure") from None
        except http.client.HTTPException:
            raise _fail("invalid_response") from None
        except OSError:
            raise _fail("invalid_response") from None
        status = int(response.status)
        headers = response.msg
        location = _read_header(headers, "Location")
        if status in REDIRECT_STATUSES:
            response.close()
            return status, "", b"", location
        if status < 200 or status >= 300:
            response.close()
            raise _fail("http_status")
        raw_content_type = _read_header(headers, "Content-Type")
        if not raw_content_type:
            response.close()
            raise _fail("unsupported_content_type")
        media_type = raw_content_type.split(";", 1)[0].strip().lower()
        if media_type not in ALLOWED_CONTENT_TYPES:
            response.close()
            raise _fail("unsupported_content_type")
        # Every Content-Encoding header must be empty or identity; a duplicate
        # header with one non-identity value (e.g. identity + gzip) is rejected.
        encoding_values = _read_header_values(headers, "Content-Encoding")
        if any(value and value.lower() != "identity" for value in encoding_values):
            response.close()
            raise _fail("unsupported_encoding")
        declared_length = _read_header(headers, "Content-Length")
        if declared_length:
            try:
                if int(declared_length) > max_bytes:
                    response.close()
                    raise _fail("too_large")
            except ValueError:
                # Lying/malformed Content-Length: ignore and rely on streaming cap.
                pass
        chunks: list[bytes] = []
        total = 0
        try:
            while True:
                if deadline - clock() <= 0:
                    raise _fail("timeout")
                try:
                    chunk = response.read1(_CHUNK_SIZE)
                except TimeoutError:
                    raise _fail("timeout") from None
                except http.client.HTTPException:
                    raise _fail("invalid_response") from None
                except OSError:
                    raise _fail("invalid_response") from None
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise _fail("too_large")
                chunks.append(chunk)
        finally:
            response.close()
        return status, media_type, b"".join(chunks), location
    finally:
        try:
            conn.close()
        except Exception:
            pass


def validate_url(url: str) -> str:
    """Validate and normalise a URL without DNS or network I/O."""
    return _parse_and_validate_url(url).normalized


def fetch(
    url: str,
    *,
    max_bytes: int = DEFAULT_MAX_BYTES,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    resolver: Callable[[str, int], list[tuple[Any, ...]]] | None = None,
    connector: Callable[..., Any] | None = None,
    ssl_context: ssl.SSLContext | None = None,
    tls_wrapper: Callable[..., Any] | None = None,
    clock: Callable[[], float] | None = None,
) -> FetchResult:
    """Fetch an http(s) URL under the S25 absolute rules.

    ``resolver``, ``connector``, ``ssl_context``, ``tls_wrapper`` and ``clock``
    are keyword-only test seams (production uses the default verifying SSL
    context and real socket/DNS implementations). A supplied ``ssl_context``
    must require certificate + hostname verification and TLS 1.2 or newer.

    Raises FetchError(code) with a sanitised taxonomy code; never exposes
    response headers, exception text or DNS details.
    """
    import time

    if ssl_context is not None:
        _validate_ssl_context(ssl_context)
    now = clock or time.monotonic
    resolve = resolver or _default_resolver
    connect = connector or _default_connector
    deadline = now() + float(timeout_seconds)
    current_raw = url
    redirects = 0
    while True:
        parsed = _parse_and_validate_url(current_raw)
        try:
            _remaining_or_raise(deadline, now)
        except TimeoutError:
            raise _fail("timeout") from None
        status, content_type, body, location = _fetch_once(
            parsed,
            max_bytes=max_bytes,
            deadline=deadline,
            clock=now,
            resolver=resolve,
            connector=connect,
            ssl_context=ssl_context,
            tls_wrapper=tls_wrapper,
        )
        if status in REDIRECT_STATUSES:
            if redirects >= MAX_REDIRECTS:
                raise _fail("too_many_redirects")
            if not location:
                raise _fail("invalid_response")
            next_url = urljoin(parsed.normalized, location)
            next_parsed = _parse_and_validate_url(next_url)
            if parsed.scheme == "https" and next_parsed.scheme == "http":
                raise _fail("redirect_downgrade")
            redirects += 1
            current_raw = next_parsed.normalized
            continue
        return FetchResult(
            url=parsed.normalized,
            status_code=status,
            content_type=content_type,
            body=body,
        )
