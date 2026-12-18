"""S25 (Phase 14): SSRF-safe URL fetch hostile-input table + limits (ADR 0027).

No real DNS or network is used: every test injects a resolver spy and either a
connector spy (asserted never called on blocked inputs) or an in-memory
`socket.socketpair()` server. TLS tests inject a recording wrapper/context so
the TLS-vs-original-hostname contract is provable without a certificate.
"""

from __future__ import annotations

import select
import socket
import ssl
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import pytest

from apps.imports import safe_http
from apps.imports.safe_http import FetchError, fetch

PUBLIC_V4 = "93.184.216.34"
PUBLIC_V4_B = "8.8.8.8"
PUBLIC_V6 = "2001:4860:4860::8888"


# --------------------------------------------------------------------------- helpers


def _addr_info(ip: str, port: int) -> tuple[Any, ...]:
    if ":" in ip:
        return (socket.AF_INET6, socket.SOCK_STREAM, 6, "", (ip, port, 0, 0))
    return (socket.AF_INET, socket.SOCK_STREAM, 6, "", (ip, port))


class ResolverSpy:
    def __init__(
        self,
        answers: list[str] | Callable[[str, int], list[str]] | Exception,
    ) -> None:
        self.answers = answers
        self.calls: list[tuple[str, int]] = []

    def __call__(self, host: str, port: int) -> list[tuple[Any, ...]]:
        self.calls.append((host, port))
        answers = self.answers
        if isinstance(answers, Exception):
            raise answers
        if callable(answers):
            answers = answers(host, port)
        return [_addr_info(ip, port) for ip in answers]


class ConnectorSpy:
    def __init__(self) -> None:
        self.calls: list[tuple[Any, ...]] = []

    def __call__(self, *args: Any) -> Any:
        self.calls.append(args)
        raise AssertionError("connector must not be called")


def _http_response(
    status: int = 200,
    *,
    reason: str = "OK",
    headers: dict[str, str] | None = None,
    body: bytes = b"<html><head><title>Hi</title></head><body>ok</body></html>",
) -> bytes:
    lines = [f"HTTP/1.1 {status} {reason}"]
    headers = headers or {}
    for key, value in headers.items():
        lines.append(f"{key}: {value}")
    lines.append("Connection: close")
    lines.append("")
    return "\r\n".join(lines).encode("ascii") + b"\r\n" + body


def _html_200(headers: dict[str, str] | None = None, body: bytes | None = None) -> bytes:
    base = {"Content-Type": "text/html; charset=utf-8"}
    if headers:
        base.update(headers)
    if body is None:
        return _http_response(200, headers=base)
    return _http_response(200, headers=base, body=body)


@dataclass
class ResponseSpec:
    parts: list[tuple[float, bytes]] = field(default_factory=list)


@dataclass
class FakeServer:
    """In-memory HTTP server over socketpair; one response spec per hop."""

    responses: list[bytes | ResponseSpec]
    requests: list[bytes] = field(default_factory=list)
    connector_calls: list[dict[str, Any]] = field(default_factory=list)
    errors: list[Exception] = field(default_factory=list)
    _threads: list[threading.Thread] = field(default_factory=list)

    def connector(
        self,
        family: int,
        socktype: int,
        proto: int,
        sockaddr: tuple[Any, ...],
        timeout: float,
    ) -> socket.socket:
        index = len(self.connector_calls)
        self.connector_calls.append({"sockaddr": sockaddr, "family": family, "timeout": timeout})
        spec = self.responses[min(index, len(self.responses) - 1)]
        client, server = socket.socketpair()
        thread = threading.Thread(
            target=self._serve,
            args=(server, spec, index),
            daemon=True,
        )
        self._threads.append(thread)
        thread.start()
        return client

    def _serve(self, server: socket.socket, spec: bytes | ResponseSpec, index: int) -> None:
        try:
            server.settimeout(2.0)
            data = b""
            while b"\r\n\r\n" not in data:
                chunk = server.recv(4096)
                if not chunk:
                    break
                data += chunk
            if index < len(self.requests):
                self.requests[index] = data
            else:
                while len(self.requests) <= index:
                    self.requests.append(b"")
                self.requests[index] = data
            parts = spec.parts if isinstance(spec, ResponseSpec) else [(0.0, spec)]
            for delay, payload in parts:
                if delay:
                    time.sleep(delay)
                server.sendall(payload)
        except Exception as exc:  # pragma: no cover - diagnostic only
            self.errors.append(exc)
        finally:
            try:
                server.close()
            except OSError:
                pass


class TLSSpy:
    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.server_hostnames: list[str] = []

    def __call__(self, sock: socket.socket, *, server_hostname: str) -> socket.socket:
        self.server_hostnames.append(server_hostname)
        if self.error is not None:
            raise self.error
        return sock


class FixedClock:
    """Controllable monotonic clock for deterministic deadline tests."""

    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, delta: float) -> None:
        self.now += delta


class ClockSpy:
    """Monotonic clock advancing one step per call (deterministic deadlines)."""

    def __init__(self, start: float = 0.0, step: float = 0.0) -> None:
        self.now = start
        self.step = step

    def __call__(self) -> float:
        value = self.now
        self.now += self.step
        return value


class FakeSSLSocket:
    """Minimal TLS socket stand-in for default-path tests (no real handshake)."""

    def __init__(self, raw: socket.socket) -> None:
        self.raw = raw
        self.handshakes = 0

    def do_handshake(self) -> None:
        self.handshakes += 1

    def settimeout(self, timeout: float | None) -> None:
        self.raw.settimeout(timeout)

    def sendall(self, data: bytes) -> None:
        self.raw.sendall(data)

    def recv(self, bufsize: int, flags: int = 0) -> bytes:
        return self.raw.recv(bufsize, flags)

    def recv_into(self, buffer: Any, nbytes: int = 0) -> int:
        if nbytes:
            return self.raw.recv_into(buffer, nbytes)
        return self.raw.recv_into(buffer)

    def fileno(self) -> int:
        return self.raw.fileno()

    def close(self) -> None:
        self.raw.close()


class FakeSSLContext:
    """Verifying-context stand-in recording wrap_socket calls."""

    def __init__(
        self,
        *,
        verify_mode: int = ssl.CERT_REQUIRED,
        check_hostname: bool = True,
        minimum_version: ssl.TLSVersion = ssl.TLSVersion.TLSv1_2,
    ) -> None:
        self.verify_mode = verify_mode
        self.check_hostname = check_hostname
        self.minimum_version = minimum_version
        self.hostnames: list[str | None] = []
        self.do_handshake_on_connect_flags: list[bool] = []
        self.sockets: list[FakeSSLSocket] = []

    def wrap_socket(
        self,
        sock: socket.socket,
        *,
        server_hostname: str | None = None,
        do_handshake_on_connect: bool = True,
    ) -> FakeSSLSocket:
        self.hostnames.append(server_hostname)
        self.do_handshake_on_connect_flags.append(do_handshake_on_connect)
        wrapped = FakeSSLSocket(sock)
        self.sockets.append(wrapped)
        return wrapped


def _expect_error(
    url: str,
    code: str,
    *,
    resolver: ResolverSpy,
    connector: Any,
    **kwargs: Any,
) -> None:
    with pytest.raises(FetchError) as exc_info:
        fetch(url, resolver=resolver, connector=connector, **kwargs)
    assert exc_info.value.code == code


# ------------------------------------------------------------ S25: hostile inputs


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        # loopback / unspecified / localhost
        ("http://127.0.0.1/", "blocked_address"),
        ("http://[::1]/", "blocked_address"),
        ("http://0.0.0.0/", "blocked_address"),
        ("http://[::]/", "blocked_address"),
        ("http://localhost/", "blocked_address"),
        ("http://LOCALHOST/", "blocked_address"),
        ("http://foo.localhost/", "blocked_address"),
        # IPv4-mapped IPv6
        ("http://[::ffff:127.0.0.1]/", "blocked_address"),
        ("http://[::ffff:7f00:1]/", "blocked_address"),
        ("http://[::ffff:169.254.169.254]/", "blocked_address"),
        # cloud metadata / link-local
        ("http://169.254.169.254/latest/meta-data/", "blocked_address"),
        ("http://[fe80::1]/", "blocked_address"),
        ("http://[fe80::1%25eth0]/", "blocked_address"),
        # RFC1918 / CGNAT / multicast / reserved / documentation / benchmarking
        ("http://10.0.0.5/", "blocked_address"),
        ("http://172.16.0.1/", "blocked_address"),
        ("http://192.168.1.1/", "blocked_address"),
        ("http://100.64.0.1/", "blocked_address"),
        ("http://224.0.0.1/", "blocked_address"),
        ("http://[ff02::1]/", "blocked_address"),
        ("http://240.0.0.1/", "blocked_address"),
        ("http://255.255.255.255/", "blocked_address"),
        ("http://192.0.2.1/", "blocked_address"),
        ("http://198.51.100.1/", "blocked_address"),
        ("http://203.0.113.1/", "blocked_address"),
        ("http://198.18.0.1/", "blocked_address"),
        ("http://[2001:db8::1]/", "blocked_address"),
        ("http://[2001:2::1]/", "blocked_address"),
        ("http://[100::1]/", "blocked_address"),
        ("http://[3fff::1]/", "blocked_address"),
        ("http://[2001:20::1]/", "blocked_address"),  # ORCHIDv2 (IANA special)
        ("http://[2001:30::1]/", "blocked_address"),  # DETs (IANA special)
        ("http://[2001:1::1]/", "blocked_address"),  # IETF protocol assignments
        ("http://[2001:3::1]/", "blocked_address"),  # AMT under 2001::/23
        ("http://[2001:4:112::1]/", "blocked_address"),  # AS112 under 2001::/23
        ("http://[5f00::1]/", "blocked_address"),  # SRv6 SIDs special-purpose
        ("http://[2620:4f:8000::1]/", "blocked_address"),  # AS112 direct delegation
        ("http://[fc00::1]/", "blocked_address"),
        ("http://[fec0::1]/", "blocked_address"),
        ("http://[2002:7f00:1::1]/", "blocked_address"),  # 6to4 embedding loopback
        ("http://[64:ff9b::7f00:1]/", "blocked_address"),  # NAT64 embedding loopback
        ("http://[2001::1]/", "blocked_address"),  # Teredo range
        ("http://192.31.196.1/", "blocked_address"),  # AS112-v4
        ("http://192.52.193.1/", "blocked_address"),  # AMT
        ("http://192.175.48.1/", "blocked_address"),  # AS112 direct delegation
        # non-canonical IP forms: decimal / hex / octal / shorthand
        ("http://2130706433/", "blocked_address"),
        ("http://0x7f000001/", "blocked_address"),
        ("http://0177.0.0.1/", "blocked_address"),
        ("http://127.1/", "blocked_address"),
        ("http://0x7f.0.0.1/", "blocked_address"),
        ("http://0/", "blocked_address"),
        # internal service names (single label)
        ("http://db/", "blocked_address"),
        ("http://redis/", "blocked_address"),
        ("http://backend/", "blocked_address"),
        # non-http(s) schemes / relative / backslash
        ("ftp://example.com/", "invalid_url"),
        ("file:///etc/passwd", "invalid_url"),
        ("javascript:alert(1)", "invalid_url"),
        ("gopher://example.com/", "invalid_url"),
        ("//example.com/", "invalid_url"),
        ("example.com", "invalid_url"),
        ("http://example.com\\@127.0.0.1/", "invalid_url"),
        ("http:\\\\example.com/", "invalid_url"),
        # userinfo / credentials
        ("http://user:pass@example.com/", "invalid_url"),
        ("http://user@example.com/", "invalid_url"),
        ("http://@example.com/", "invalid_url"),
        # unusual / out-of-range ports
        ("http://example.com:8080/", "invalid_url"),
        ("http://example.com:443/", "invalid_url"),
        ("https://example.com:80/", "invalid_url"),
        ("http://example.com:99999/", "invalid_url"),
        ("http://example.com:abc/", "invalid_url"),
        ("http://example.com:-1/", "invalid_url"),
        ("http://redis:6379/", "invalid_url"),
        # whitespace / control / CRLF
        ("http://example.com/a b", "invalid_url"),
        (" http://example.com/", "invalid_url"),
        ("http://example.com/\r\nX-Evil: 1", "invalid_url"),
        ("http://example.com/\x00", "invalid_url"),
        ("http://example.com/\x7f", "invalid_url"),
        # trailing dot / localhost variants / empty labels / underscores / IDNA edge
        ("http://example.com./", "invalid_url"),
        ("http://localhost./", "invalid_url"),
        ("http://example..com/", "invalid_url"),
        ("http://.example.com/", "invalid_url"),
        ("http://foo_bar.example.com/", "invalid_url"),
        ("http://xn--/", "invalid_url"),
        # non-ASCII path (host IDNA handled separately)
        ("http://example.com/\u00fc", "invalid_url"),
        # empty / malformed
        ("", "invalid_url"),
        ("http:///path", "invalid_url"),
    ],
)
def test_s25_hostile_url_rejected_before_dns(url: str, expected: str) -> None:
    resolver = ResolverSpy([PUBLIC_V4])
    connector = ConnectorSpy()
    _expect_error(url, expected, resolver=resolver, connector=connector)
    assert connector.calls == []
    # Pre-DNS rejections (syntax) never call the resolver; address blocks don't
    # need to either (they are rejected before lookup).
    if expected == "blocked_address":
        assert resolver.calls == []


@pytest.mark.parametrize(
    ("hostname", "answers", "expected"),
    [
        # public name resolving to private/loopback (CNAME-to-private shape)
        ("shop.example.com", ["10.0.0.1"], "blocked_address"),
        ("shop.example.com", ["127.0.0.1"], "blocked_address"),
        ("shop.example.com", ["169.254.169.254"], "blocked_address"),
        ("shop.example.com", ["::1"], "blocked_address"),
        ("shop.example.com", ["::ffff:127.0.0.1"], "blocked_address"),
        ("shop.example.com", ["100.64.1.1"], "blocked_address"),
        ("shop.example.com", ["0.0.0.0"], "blocked_address"),
        ("metadata.google.internal", ["169.254.169.254"], "blocked_address"),
        # mixed A-public + AAAA-private: ALL must pass -> blocked
        ("shop.example.com", [PUBLIC_V4, "10.0.0.1"], "blocked_address"),
        ("shop.example.com", [PUBLIC_V4, "::1"], "blocked_address"),
        ("shop.example.com", ["::ffff:192.168.1.1"], "blocked_address"),
        # empty answer / resolver failure
        ("shop.example.com", [], "dns_failure"),
    ],
)
def test_s25_resolved_addresses_all_must_be_global(
    hostname: str, answers: list[str], expected: str
) -> None:
    resolver = ResolverSpy(answers)
    connector = ConnectorSpy()
    _expect_error(
        f"https://{hostname}/product",
        expected,
        resolver=resolver,
        connector=connector,
    )
    assert connector.calls == []
    assert resolver.calls == [(hostname, 443)]


def test_s25_dns_lookup_failure_is_sanitised() -> None:
    resolver = ResolverSpy(socket.gaierror("nope"))
    connector = ConnectorSpy()
    _expect_error(
        "https://shop.example.com/",
        "dns_failure",
        resolver=resolver,
        connector=connector,
    )
    assert connector.calls == []


def test_s25_rebinding_resolver_second_answer_never_used() -> None:
    """Resolver has one chance inside connect(); second answer is never fetched."""
    calls = {"n": 0}

    def answers(host: str, port: int) -> list[str]:
        calls["n"] += 1
        return [PUBLIC_V4] if calls["n"] == 1 else ["127.0.0.1"]

    server = FakeServer([_html_200()])
    result = fetch(
        "https://shop.example.com/item",
        resolver=ResolverSpy(answers),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )
    assert result.status_code == 200
    assert calls["n"] == 1  # single lookup; no check-then-connect window
    assert len(server.connector_calls) == 1
    assert server.connector_calls[0]["sockaddr"][0] == PUBLIC_V4


def test_s25_validated_ip_first_answer_used_even_with_multiple_public() -> None:
    resolver = ResolverSpy([PUBLIC_V4, PUBLIC_V4_B])
    server = FakeServer([_html_200()])
    fetch(
        "http://shop.example.com/",
        resolver=resolver,
        connector=server.connector,
    )
    assert resolver.calls == [("shop.example.com", 80)]
    assert server.connector_calls[0]["sockaddr"] == (PUBLIC_V4, 80)


def test_s25_direct_public_ip_literal_allowed_without_dns() -> None:
    resolver = ResolverSpy(["127.0.0.1"])
    server = FakeServer([_html_200()])
    result = fetch(
        f"http://{PUBLIC_V4}/path",
        resolver=resolver,
        connector=server.connector,
    )
    assert result.status_code == 200
    assert resolver.calls == []
    assert server.connector_calls[0]["sockaddr"] == (PUBLIC_V4, 80)


def test_s25_public_ipv6_literal_allowed_without_dns() -> None:
    resolver = ResolverSpy(["127.0.0.1"])
    server = FakeServer([_html_200()])
    fetch(
        f"http://[{PUBLIC_V6}]/",
        resolver=resolver,
        connector=server.connector,
    )
    assert resolver.calls == []
    assert server.connector_calls[0]["sockaddr"][0] == PUBLIC_V6
    assert server.connector_calls[0]["family"] == socket.AF_INET6


def test_s25_idna_host_encoded_before_dns_and_tls() -> None:
    resolver = ResolverSpy([PUBLIC_V4])
    server = FakeServer([_html_200()])
    tls = TLSSpy()
    fetch(
        "https://b\u00fccher.example/",
        resolver=resolver,
        connector=server.connector,
        tls_wrapper=tls,
    )
    assert resolver.calls == [("xn--bcher-kva.example", 443)]
    assert tls.server_hostnames == ["xn--bcher-kva.example"]
    assert server.connector_calls[0]["sockaddr"][0] == PUBLIC_V4


# --------------------------------------------------------------------------- TLS


def test_s25_tls_verified_against_original_hostname_not_ip() -> None:
    resolver = ResolverSpy([PUBLIC_V4])
    server = FakeServer([_html_200()])
    tls = TLSSpy()
    result = fetch(
        "https://shop.example.com/item",
        resolver=resolver,
        connector=server.connector,
        tls_wrapper=tls,
    )
    assert result.status_code == 200
    assert tls.server_hostnames == ["shop.example.com"]
    assert server.connector_calls[0]["sockaddr"] == (PUBLIC_V4, 443)


def test_s25_tls_hostname_mismatch_is_tls_failure() -> None:
    resolver = ResolverSpy([PUBLIC_V4])
    server = FakeServer([_html_200()])
    tls = TLSSpy(error=ssl.SSLCertVerificationError("hostname mismatch"))
    _expect_error(
        "https://shop.example.com/",
        "tls_failure",
        resolver=resolver,
        connector=server.connector,
        tls_wrapper=tls,
    )
    assert tls.server_hostnames == ["shop.example.com"]


def test_s25_default_ssl_context_enforces_cert_and_hostname(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_create = ssl.create_default_context
    created: list[ssl.SSLContext] = []

    def create_spy(*args: Any, **kwargs: Any) -> ssl.SSLContext:
        context = real_create(*args, **kwargs)
        created.append(context)
        return context

    monkeypatch.setattr(ssl, "create_default_context", create_spy)
    context = safe_http._default_ssl_context()
    assert created == [context]
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert context.minimum_version >= ssl.TLSVersion.TLSv1_2


def test_s25_default_https_path_uses_verifying_context_and_original_hostname(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    context = FakeSSLContext()
    factory_calls: list[bool] = []

    def default_context() -> FakeSSLContext:
        factory_calls.append(True)
        return context

    monkeypatch.setattr(safe_http, "_default_ssl_context", default_context)
    resolver = ResolverSpy([PUBLIC_V4])
    server = FakeServer([_html_200()])
    result = fetch(
        "https://b\u00fccher.example/item",
        resolver=resolver,
        connector=server.connector,
    )
    assert result.status_code == 200
    assert factory_calls == [True]
    # Default HTTPS path (no ssl_context / tls_wrapper seams) wraps with the
    # verifying factory context and the original IDNA hostname; the handshake
    # is driven manually so the monotonic deadline covers every step.
    assert context.hostnames == ["xn--bcher-kva.example"]
    assert context.do_handshake_on_connect_flags == [False]
    assert context.sockets and context.sockets[0].handshakes == 1
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert context.minimum_version >= ssl.TLSVersion.TLSv1_2
    assert server.connector_calls[0]["sockaddr"] == (PUBLIC_V4, 443)


def test_s25_ssl_context_wrap_socket_used_when_no_wrapper_seam() -> None:
    resolver = ResolverSpy([PUBLIC_V4])
    server = FakeServer([_html_200()])
    context = FakeSSLContext()
    result = fetch(
        "https://shop.example.com/",
        resolver=resolver,
        connector=server.connector,
        ssl_context=context,  # type: ignore[arg-type]
    )
    assert result.status_code == 200
    assert context.hostnames == ["shop.example.com"]
    assert context.do_handshake_on_connect_flags == [False]
    assert server.connector_calls[0]["sockaddr"] == (PUBLIC_V4, 443)


def test_s25_default_tls_nonblocking_handshake_deadline_aborts_and_closes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The production TLS path (no tls_wrapper seam) must honour the deadline.

    A verifying injected context whose ``wrap_socket`` returns a socket stuck
    in ``SSLWantWriteError``/``SSLWantReadError`` must drive the non-blocking
    ``do_handshake()`` loop through ``select`` bounded by the remaining
    monotonic deadline; expiry aborts the fetch as ``timeout`` and closes both
    the wrapped TLS socket and the raw connector socket. No real network I/O.
    """
    clock = FixedClock()
    select_calls: list[tuple[list[Any], list[Any], list[Any], float]] = []

    class StuckHandshakeSocket(FakeSSLSocket):
        def __init__(self, raw: socket.socket, errors: list[Exception]) -> None:
            super().__init__(raw)
            self._errors = errors
            self.closed = False

        def do_handshake(self) -> None:
            self.handshakes += 1
            raise self._errors[self.handshakes - 1]

        def close(self) -> None:
            self.closed = True
            super().close()

    class StuckHandshakeContext(FakeSSLContext):
        def __init__(self, errors: list[Exception]) -> None:
            super().__init__()
            self._errors = errors
            self.timeouts_at_wrap: list[float | None] = []

        def wrap_socket(
            self,
            sock: socket.socket,
            *,
            server_hostname: str | None = None,
            do_handshake_on_connect: bool = True,
        ) -> FakeSSLSocket:
            self.timeouts_at_wrap.append(sock.gettimeout())
            self.hostnames.append(server_hostname)
            self.do_handshake_on_connect_flags.append(do_handshake_on_connect)
            wrapped = StuckHandshakeSocket(sock, self._errors)
            self.sockets.append(wrapped)
            return wrapped

    context = StuckHandshakeContext(
        [ssl.SSLWantWriteError("want write"), ssl.SSLWantReadError("want read")]
    )
    client, server = socket.socketpair()
    raw_sockets: list[socket.socket] = []

    def connector(*args: Any) -> socket.socket:
        raw_sockets.append(client)
        return client

    def fake_select(
        readable: list[Any],
        writable: list[Any],
        exceptional: list[Any],
        timeout: float,
    ) -> tuple[list[Any], list[Any], list[Any]]:
        select_calls.append((list(readable), list(writable), list(exceptional), timeout))
        if readable:
            # Second wait: the clock crosses the deadline before do_handshake.
            clock.advance(7.0)
            return list(readable), [], []
        # First wait (write side): advance 4 s of the 10 s deadline.
        clock.advance(4.0)
        return [], list(writable), []

    monkeypatch.setattr(select, "select", fake_select)
    try:
        with pytest.raises(FetchError) as exc_info:
            fetch(
                "https://shop.example.com/slow-default-tls",
                resolver=ResolverSpy([PUBLIC_V4]),
                connector=connector,
                ssl_context=context,  # type: ignore[arg-type]
                timeout_seconds=10,
                clock=clock,
            )
    finally:
        server.close()

    assert exc_info.value.code == "timeout"
    # The injected context is a verifying context (validated by the seam) and
    # the default path wrapped the raw socket non-blockingly with the original
    # hostname.
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert context.minimum_version >= ssl.TLSVersion.TLSv1_2
    assert context.hostnames == ["shop.example.com"]
    assert context.do_handshake_on_connect_flags == [False]
    assert context.timeouts_at_wrap == [0.0]
    assert len(context.sockets) == 1
    handshake_sock = context.sockets[0]
    assert isinstance(handshake_sock, StuckHandshakeSocket)
    assert handshake_sock.handshakes == 2
    assert handshake_sock.closed is True
    # Both the raw connector socket and the TLS wrapper were closed on abort.
    assert raw_sockets == [client]
    assert client.fileno() == -1
    # Wait sequence: write-ready wait (deadline 10 s), then read-ready wait
    # with the remaining 6 s; the next loop iteration sees the expired clock.
    assert len(select_calls) == 2
    first_read, first_write, _, first_timeout = select_calls[0]
    second_read, second_write, _, second_timeout = select_calls[1]
    assert first_read == []
    assert first_write == [handshake_sock]
    assert first_timeout == pytest.approx(10.0)
    assert second_read == [handshake_sock]
    assert second_write == []
    assert second_timeout == pytest.approx(6.0)


@pytest.mark.parametrize(
    "bad_context",
    [
        FakeSSLContext(verify_mode=ssl.CERT_NONE, check_hostname=False),
        FakeSSLContext(check_hostname=False),
        FakeSSLContext(minimum_version=ssl.TLSVersion.TLSv1),
    ],
)
def test_s25_insecure_ssl_context_seam_rejected(bad_context: FakeSSLContext) -> None:
    resolver = ResolverSpy([PUBLIC_V4])
    connector = ConnectorSpy()
    with pytest.raises(ValueError):
        fetch(
            "https://shop.example.com/",
            resolver=resolver,
            connector=connector,
            ssl_context=bad_context,  # type: ignore[arg-type]
        )
    assert resolver.calls == []
    assert connector.calls == []


def test_s25_slow_tls_handshake_deadline_enforced_and_aborted() -> None:
    clock = FixedClock()
    server = FakeServer([_html_200()])
    created: list[socket.socket] = []

    def connector(*args: Any) -> socket.socket:
        sock = server.connector(*args)
        created.append(sock)
        return sock

    class SlowTLS:
        def __init__(self) -> None:
            self.server_hostnames: list[str] = []

        def __call__(self, sock: Any, *, server_hostname: str) -> Any:
            self.server_hostnames.append(server_hostname)
            # Simulates a handshake that runs past the 10 s monotonic deadline.
            clock.advance(11.0)
            return sock

    slow_tls = SlowTLS()
    with pytest.raises(FetchError) as exc_info:
        fetch(
            "https://shop.example.com/slow-tls",
            resolver=ResolverSpy([PUBLIC_V4]),
            connector=connector,
            tls_wrapper=slow_tls,
            timeout_seconds=10,
            clock=clock,
        )
    assert exc_info.value.code == "timeout"
    assert slow_tls.server_hostnames == ["shop.example.com"]
    assert len(created) == 1
    assert created[0].fileno() == -1  # aborted raw socket was closed


def test_s25_slow_dns_resolver_clock_deadline_enforced() -> None:
    clock = FixedClock()
    calls: list[tuple[str, int]] = []

    def slow_resolver(host: str, port: int) -> list[tuple[Any, ...]]:
        calls.append((host, port))
        clock.advance(11.0)
        return [_addr_info(PUBLIC_V4, port)]

    connector = ConnectorSpy()
    with pytest.raises(FetchError) as exc_info:
        fetch(
            "https://shop.example.com/",
            resolver=slow_resolver,
            connector=connector,
            tls_wrapper=TLSSpy(),
            timeout_seconds=10,
            clock=clock,
        )
    assert exc_info.value.code == "timeout"
    assert calls == [("shop.example.com", 443)]
    assert connector.calls == []


def test_s25_slow_dns_resolver_wall_clock_wait_bounded() -> None:
    release = threading.Event()
    calls: list[tuple[str, int]] = []

    def blocking_resolver(host: str, port: int) -> list[tuple[Any, ...]]:
        calls.append((host, port))
        release.wait(timeout=5.0)
        return [_addr_info(PUBLIC_V4, port)]

    connector = ConnectorSpy()
    started = time.monotonic()
    try:
        with pytest.raises(FetchError) as exc_info:
            fetch(
                "https://shop.example.com/",
                resolver=blocking_resolver,
                connector=connector,
                timeout_seconds=0.05,
            )
    finally:
        release.set()
    elapsed = time.monotonic() - started
    assert exc_info.value.code == "timeout"
    assert elapsed < 0.5
    assert calls == [("shop.example.com", 443)]
    assert connector.calls == []


def test_s25_repeated_dns_timeouts_cannot_accumulate_unbounded_threads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    release = threading.Event()
    calls: list[tuple[str, int]] = []

    def blocking_resolver(host: str, port: int) -> list[tuple[Any, ...]]:
        calls.append((host, port))
        release.wait(timeout=5.0)
        return [_addr_info(PUBLIC_V4, port)]

    slots = threading.BoundedSemaphore(2)
    monkeypatch.setattr(safe_http, "_RESOLVER_SLOTS", slots)
    before = [thread for thread in threading.enumerate() if thread.name == "imports-dns-lookup"]
    try:
        for _ in range(12):
            with pytest.raises(FetchError) as exc_info:
                fetch(
                    "https://shop.example.com/",
                    resolver=blocking_resolver,
                    connector=ConnectorSpy(),
                    timeout_seconds=0.05,
                )
            assert exc_info.value.code == "timeout"
        live = [thread for thread in threading.enumerate() if thread.name == "imports-dns-lookup"]
        assert len(live) - len(before) <= 2
        assert len(calls) == 2
        # Release abandoned lookups and confirm slots are reusable.
        release.set()
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            if not any(
                thread.name == "imports-dns-lookup" and thread.is_alive()
                for thread in threading.enumerate()
            ):
                break
            time.sleep(0.05)
        infos = safe_http._resolve_with_deadline(
            "shop.example.com",
            443,
            lambda host, port: [_addr_info(PUBLIC_V4, port)],
            time.monotonic() + 1.0,
            time.monotonic,
        )
        assert infos == [_addr_info(PUBLIC_V4, 443)]
    finally:
        release.set()


# --------------------------------------------------------------------------- redirects


def test_s25_redirect_to_private_blocked() -> None:
    resolver = ResolverSpy([PUBLIC_V4])
    server = FakeServer(
        [
            _http_response(302, reason="Found", headers={"Location": "http://127.0.0.1/admin"}),
        ]
    )
    _expect_error(
        "https://shop.example.com/",
        "blocked_address",
        resolver=resolver,
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )
    # Only the first (public) hop connected; the private target never did.
    assert len(server.connector_calls) == 1


def test_s25_redirect_to_hostname_resolving_private_blocked() -> None:
    def resolver(host: str, port: int) -> list[str]:
        if host == "internal.example.com":
            return ["10.0.0.5"]
        return [PUBLIC_V4]

    resolver_spy = ResolverSpy(resolver)
    server = FakeServer(
        [
            _http_response(
                302,
                reason="Found",
                headers={"Location": "https://internal.example.com/admin"},
            ),
        ]
    )
    _expect_error(
        "https://shop.example.com/",
        "blocked_address",
        resolver=resolver_spy,
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )
    assert resolver_spy.calls == [
        ("shop.example.com", 443),
        ("internal.example.com", 443),
    ]
    # Only the first (public) hop connected; the private-resolving redirect
    # host was blocked during validation and never connected.
    assert len(server.connector_calls) == 1


def test_s25_redirect_to_file_scheme_rejected() -> None:
    resolver = ResolverSpy([PUBLIC_V4])
    server = FakeServer(
        [_http_response(302, reason="Found", headers={"Location": "file:///etc/passwd"})]
    )
    _expect_error(
        "https://shop.example.com/",
        "invalid_url",
        resolver=resolver,
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )
    assert len(server.connector_calls) == 1


def test_s25_redirect_https_to_http_downgrade_blocked() -> None:
    resolver = ResolverSpy([PUBLIC_V4])
    server = FakeServer(
        [_http_response(302, reason="Found", headers={"Location": "http://shop.example.com/x"})]
    )
    _expect_error(
        "https://shop.example.com/",
        "redirect_downgrade",
        resolver=resolver,
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )
    assert len(server.connector_calls) == 1


def test_s25_relative_redirect_resolved_and_revalidated() -> None:
    resolver = ResolverSpy([PUBLIC_V4])
    server = FakeServer(
        [
            _http_response(302, reason="Found", headers={"Location": "/next?x=1"}),
            _html_200(),
        ]
    )
    result = fetch(
        "https://shop.example.com/start",
        resolver=resolver,
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )
    assert result.status_code == 200
    assert result.url == "https://shop.example.com/next?x=1"
    assert len(server.connector_calls) == 2
    assert server.requests[1].startswith(b"GET /next?x=1 HTTP/1.1")
    assert server.requests[1].split(b"\r\n", 1)[0].find(b"#") == -1
    assert resolver.calls == [("shop.example.com", 443), ("shop.example.com", 443)]


def test_s25_redirect_chain_three_allowed_four_blocked() -> None:
    redirects = [
        _http_response(301, reason="Moved", headers={"Location": f"/r{i}"}) for i in range(3)
    ]
    server_ok = FakeServer([*redirects, _html_200()])
    result = fetch(
        "https://shop.example.com/start",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server_ok.connector,
        tls_wrapper=TLSSpy(),
    )
    assert result.status_code == 200
    assert len(server_ok.connector_calls) == 4  # 3 redirects + final

    four = [_http_response(307, reason="Temp", headers={"Location": f"/r{i}"}) for i in range(4)]
    server_bad = FakeServer([*four, _html_200()])
    _expect_error(
        "https://shop.example.com/start",
        "too_many_redirects",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server_bad.connector,
        tls_wrapper=TLSSpy(),
    )
    assert len(server_bad.connector_calls) == 4  # 4th redirect response not followed


def test_s25_redirect_without_location_is_invalid_response() -> None:
    resolver = ResolverSpy([PUBLIC_V4])
    server = FakeServer([_http_response(302, reason="Found")])
    _expect_error(
        "https://shop.example.com/",
        "invalid_response",
        resolver=resolver,
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )


def test_s25_meta_refresh_never_followed() -> None:
    resolver = ResolverSpy([PUBLIC_V4])
    body = (
        b'<html><head><meta http-equiv="refresh" content="0;url=http://127.0.0.1/"></head>'
        b"<body>ok</body></html>"
    )
    server = FakeServer([_html_200(body=body)])
    result = fetch(
        "https://shop.example.com/",
        resolver=resolver,
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )
    assert result.body == body
    assert len(server.connector_calls) == 1
    assert len(resolver.calls) == 1


# ------------------------------------------ content type / encoding / size / deadlines


def test_s25_content_type_allowlist_and_no_sniffing() -> None:
    resolver = ResolverSpy([PUBLIC_V4])
    server = FakeServer(
        [
            _html_200(),
            _http_response(200, headers={"Content-Type": "application/xhtml+xml; charset=utf-8"}),
        ]
    )
    ok1 = fetch(
        "https://shop.example.com/1",
        resolver=resolver,
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )
    assert ok1.content_type == "text/html"
    ok2 = fetch(
        "https://shop.example.com/2",
        resolver=resolver,
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )
    assert ok2.content_type == "application/xhtml+xml"

    bad_cases: list[dict[str, str]] = [
        {"Content-Type": "text/plain"},
        {"Content-Type": "application/json"},
        {"Content-Type": "image/png"},
        {},  # missing Content-Type -> never sniffed
    ]
    for index, headers in enumerate(bad_cases):
        bad = FakeServer(
            [_http_response(200, headers=headers, body=b"<html><body>looks html</body></html>")]
        )
        _expect_error(
            f"https://shop.example.com/bad{index}",
            "unsupported_content_type",
            resolver=ResolverSpy([PUBLIC_V4]),
            connector=bad.connector,
            tls_wrapper=TLSSpy(),
        )


def test_s25_gzip_content_encoding_refused_no_decompression_bomb() -> None:
    import gzip

    bomb = gzip.compress(b"<html>" + b"A" * 1_000_000 + b"</html>")
    server = FakeServer(
        [
            _http_response(
                200,
                headers={
                    "Content-Type": "text/html",
                    "Content-Encoding": "gzip",
                    "Content-Length": str(len(bomb)),
                },
                body=bomb,
            )
        ]
    )
    _expect_error(
        "https://shop.example.com/bomb",
        "unsupported_encoding",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )


def test_s25_identity_encoding_allowed() -> None:
    server = FakeServer([_html_200(headers={"Content-Encoding": "identity"})])
    result = fetch(
        "https://shop.example.com/",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )
    assert result.status_code == 200


def test_s25_duplicate_content_encoding_any_non_identity_rejected() -> None:
    raw = (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: text/html\r\n"
        b"Content-Encoding: identity\r\n"
        b"Content-Encoding: gzip\r\n"
        b"Connection: close\r\n\r\n"
        b"<html><body>ok</body></html>"
    )
    server = FakeServer([raw])
    _expect_error(
        "https://shop.example.com/",
        "unsupported_encoding",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )

    dup_identity = (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: text/html\r\n"
        b"Content-Encoding: identity\r\n"
        b"Content-Encoding: identity\r\n"
        b"Connection: close\r\n\r\n"
        b"<html><body>ok</body></html>"
    )
    ok_server = FakeServer([dup_identity])
    result = fetch(
        "https://shop.example.com/",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=ok_server.connector,
        tls_wrapper=TLSSpy(),
    )
    assert result.status_code == 200


def test_s25_body_cap_streaming_abort_default_2mib() -> None:
    body = b"<html>" + b"A" * (2 * 1024 * 1024) + b"</html>"
    server = FakeServer([_html_200(body=body)])
    _expect_error(
        "https://shop.example.com/huge",
        "too_large",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )


def test_s25_body_without_content_length_streaming_cap_small() -> None:
    body = b"<html>" + b"A" * 2000 + b"</html>"
    server = FakeServer([_html_200(body=body)])
    _expect_error(
        "https://shop.example.com/huge",
        "too_large",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
        max_bytes=100,
    )


def test_s25_lying_content_length_huge_declared_rejected_early() -> None:
    body = b"<html>small</html>"
    server = FakeServer(
        [
            _http_response(
                200, headers={"Content-Type": "text/html", "Content-Length": "999999999"}, body=body
            )
        ]
    )
    _expect_error(
        "https://shop.example.com/liar",
        "too_large",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
        max_bytes=50,
    )


def test_s25_lying_content_length_small_truncated_cannot_bypass_cap() -> None:
    # Declared length is treated as an upper bound: the response body is cut at
    # the declared size (never exceeding the cap) even if more bytes are sent.
    body = b"<html>" + b"A" * 200 + b"</html>"
    server = FakeServer(
        [
            _http_response(
                200, headers={"Content-Type": "text/html", "Content-Length": "10"}, body=body
            )
        ]
    )
    result = fetch(
        "https://shop.example.com/liar",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
        max_bytes=50,
    )
    assert len(result.body) == 10
    assert len(result.body) <= 50


def test_s25_non_2xx_status_is_http_status() -> None:
    server = FakeServer(
        [_http_response(500, reason="Error", headers={"Content-Type": "text/html"})]
    )
    _expect_error(
        "https://shop.example.com/",
        "http_status",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )


def test_s25_oversized_headers_rejected() -> None:
    many = {f"X-H{i}": "v" for i in range(150)}
    headers = {"Content-Type": "text/html", **many}
    server = FakeServer([_http_response(200, headers=headers)])
    _expect_error(
        "https://shop.example.com/",
        "invalid_response",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )


def test_s25_slow_headers_total_deadline_timeout() -> None:
    headers_only = _http_response(200, headers={"Content-Type": "text/html", "Content-Length": "2"})
    spec = ResponseSpec(parts=[(0.2, headers_only), (0.0, b"ok")])
    server = FakeServer([spec])
    _expect_error(
        "https://shop.example.com/slow",
        "timeout",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
        timeout_seconds=0.05,
    )


def test_s25_slow_drip_body_total_deadline_timeout() -> None:
    header = (
        b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n"
        b"Content-Length: 6\r\nConnection: close\r\n\r\n"
    )
    parts: list[tuple[float, bytes]] = [(0.0, header)]
    for _ in range(6):
        parts.append((0.08, b"a"))
    server = FakeServer([ResponseSpec(parts=parts)])
    _expect_error(
        "https://shop.example.com/drip",
        "timeout",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
        timeout_seconds=0.15,
    )


def test_s25_chunked_slow_drip_total_deadline_timeout() -> None:
    header = (
        b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\n"
        b"Transfer-Encoding: chunked\r\nConnection: close\r\n\r\n"
    )
    parts: list[tuple[float, bytes]] = [(0.0, header), (0.0, b"1\r\na\r\n")]
    for _ in range(6):
        parts.append((0.08, b"1\r\nb\r\n"))
    parts.append((0.0, b"0\r\n\r\n"))
    server = FakeServer([ResponseSpec(parts=parts)])
    _expect_error(
        "https://shop.example.com/chunked",
        "timeout",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
        timeout_seconds=0.15,
    )


def test_s25_clock_driven_deadline_enforced_inside_read_loop() -> None:
    # Even with an immediate server, a monotonic clock that passes the deadline
    # mid-response aborts the fetch (slow-drip enforcement independent of lenience).
    clock = ClockSpy(step=0.06)
    server = FakeServer([_html_200()])
    with pytest.raises(FetchError) as exc_info:
        fetch(
            "https://shop.example.com/",
            resolver=ResolverSpy([PUBLIC_V4]),
            connector=server.connector,
            tls_wrapper=TLSSpy(),
            timeout_seconds=0.12,
            clock=clock,
        )
    assert exc_info.value.code == "timeout"


def test_s25_connector_timeout_and_connect_failure_codes() -> None:
    def timeout_connector(*args: Any) -> Any:
        raise TimeoutError("timed out")

    with pytest.raises(FetchError) as exc_info:
        fetch(
            "https://shop.example.com/",
            resolver=ResolverSpy([PUBLIC_V4]),
            connector=timeout_connector,
            tls_wrapper=TLSSpy(),
        )
    assert exc_info.value.code == "timeout"

    def refused_connector(*args: Any) -> Any:
        raise ConnectionRefusedError("refused")

    with pytest.raises(FetchError) as exc_info:
        fetch(
            "https://shop.example.com/",
            resolver=ResolverSpy([PUBLIC_V4]),
            connector=refused_connector,
            tls_wrapper=TLSSpy(),
        )
    assert exc_info.value.code == "connect_failure"


# -------------------------------------------- request hygiene / URL details


def test_s25_no_cookies_auth_proxy_or_fragment_sent() -> None:
    server = FakeServer([_html_200()])
    result = fetch(
        "https://shop.example.com/item?x=1#frag",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )
    assert result.url == "https://shop.example.com/item?x=1"
    request = server.requests[0].decode("ascii")
    first_line = request.split("\r\n", 1)[0]
    assert first_line == "GET /item?x=1 HTTP/1.1"
    assert "frag" not in request
    lowered = request.lower()
    assert "cookie" not in lowered
    assert "authorization" not in lowered
    assert "proxy" not in lowered
    assert "referer" not in lowered
    assert "accept-encoding: identity" in lowered


def test_s25_default_ports_only() -> None:
    resolver = ResolverSpy([PUBLIC_V4])
    server = FakeServer([_html_200(), _html_200()])
    fetch("http://shop.example.com:80/", resolver=resolver, connector=server.connector)
    fetch(
        "https://shop.example.com:443/",
        resolver=resolver,
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )
    assert server.connector_calls[0]["sockaddr"] == (PUBLIC_V4, 80)
    assert server.connector_calls[1]["sockaddr"] == (PUBLIC_V4, 443)


def test_s25_redirect_to_userinfo_rejected() -> None:
    server = FakeServer(
        [
            _http_response(
                302,
                reason="Found",
                headers={"Location": "http://user:pass@shop.example.com/next"},
            )
        ]
    )
    _expect_error(
        "https://shop.example.com/",
        "invalid_url",
        resolver=ResolverSpy([PUBLIC_V4]),
        connector=server.connector,
        tls_wrapper=TLSSpy(),
    )
