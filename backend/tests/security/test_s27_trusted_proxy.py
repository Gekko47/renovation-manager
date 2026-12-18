"""S27 trusted-proxy model tests (ADR 0041 decisions 3/5, ADR 0043).

Covers the CIDR unit matrix, header stripping, scheme/``is_secure()`` trust,
throttle/audit client-IP source, and real-socket IPv4/IPv6 spoof and bucket
tests. Test throttle rates are explicitly lowered per test so spoof
resistance is non-vacuous (test.py otherwise raises rates to 6000/min).
"""

from __future__ import annotations

import contextlib
import http.client
import socket
import threading
from collections.abc import Iterator
from typing import Any
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer

import pytest
from django.conf import settings as django_settings
from django.core.cache import cache
from django.core.wsgi import get_wsgi_application
from django.http import HttpResponse
from django.test import RequestFactory, override_settings

from apps.accounts import services as accounts_services
from apps.core.throttling import (
    TrustedAnonRateThrottle,
    TrustedScopedRateThrottle,
    TrustedUserRateThrottle,
)
from apps.core.trusted_proxy import (
    TrustedProxyMiddleware,
    is_loopback_bind,
    parse_trusted_proxy_cidrs,
)
from config.checks import trusted_proxy_checks

# The real-socket tests drive the WSGI app from worker threads, so the test
# must not wrap the cache DB alias in a main-thread transaction (Phase 5,
# ADR 0046).
pytestmark = pytest.mark.django_db(transaction=True)

FORWARDED_HEADERS = {
    "HTTP_X_FORWARDED_FOR": "198.51.100.2",
    "HTTP_X_FORWARDED_PROTO": "https",
    "HTTP_X_FORWARDED_HOST": "evil.example",
    "HTTP_X_FORWARDED_PORT": "443",
    "HTTP_X_FORWARDED_PREFIX": "/evil",
    "HTTP_FORWARDED": "for=198.51.100.2;proto=https",
    "HTTP_X_REAL_IP": "198.51.100.2",
}


def _call_middleware(remote_addr: str, headers: dict[str, str] | None = None) -> tuple[Any, Any]:
    request = RequestFactory().get("/", REMOTE_ADDR=remote_addr)
    if headers:
        request.META.update(headers)
    seen: list[Any] = []

    def view(req: Any) -> Any:
        seen.append(req)
        return HttpResponse("ok")

    response = TrustedProxyMiddleware(view)(request)
    return response, seen[0]


def _assert_no_forwarded_headers(request: Any) -> None:
    for header in FORWARDED_HEADERS:
        assert header not in request.META, header
    for name in (
        "X-Forwarded-For",
        "X-Forwarded-Proto",
        "X-Forwarded-Host",
        "X-Forwarded-Port",
        "X-Forwarded-Prefix",
        "Forwarded",
        "X-Real-IP",
    ):
        assert request.headers.get(name) is None, name


def test_s27_untrusted_peer_spoofed_headers_stripped_and_not_secure() -> None:
    with override_settings(
        TRUSTED_PROXY_CIDRS=["10.0.0.0/8"],
        ALLOW_DIRECT_EXPOSURE=False,
        SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    ):
        _response, request = _call_middleware("203.0.113.5", FORWARDED_HEADERS)
        assert request.is_secure() is False
    assert request.client_ip == "203.0.113.5"
    _assert_no_forwarded_headers(request)


def test_s27_trusted_peer_multihop_walk_skips_trusted_cidrs() -> None:
    with override_settings(
        TRUSTED_PROXY_CIDRS=["10.0.0.0/8", "192.0.2.0/24"],
        ALLOW_DIRECT_EXPOSURE=False,
        SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    ):
        _response, request = _call_middleware(
            "10.0.0.2",
            {
                "HTTP_X_FORWARDED_FOR": "203.0.113.9, 192.0.2.7, 10.0.0.8",
                "HTTP_X_FORWARDED_PROTO": "https",
                "HTTP_X_FORWARDED_HOST": "evil.example",
            },
        )
        assert request.is_secure() is True
    assert request.client_ip == "203.0.113.9"
    assert request.META["HTTP_X_FORWARDED_FOR"] == "203.0.113.9"
    assert "HTTP_X_FORWARDED_HOST" not in request.META


def test_s27_trusted_peer_ignores_spoofed_leftmost_xff() -> None:
    with override_settings(TRUSTED_PROXY_CIDRS=["10.0.0.0/8"]):
        _response, request = _call_middleware(
            "10.0.0.2", {"HTTP_X_FORWARDED_FOR": "198.51.100.1, 203.0.113.9"}
        )
    assert request.client_ip == "203.0.113.9"
    assert request.META["HTTP_X_FORWARDED_FOR"] == "203.0.113.9"


@pytest.mark.parametrize(
    "xff",
    ["not-an-ip", "203.0.113.9, not-an-ip", "203.0.113.9,", ", 203.0.113.9", " , "],
)
def test_s27_trusted_peer_malformed_xff_falls_back_to_peer(xff: str) -> None:
    with override_settings(TRUSTED_PROXY_CIDRS=["10.0.0.0/8"]):
        _response, request = _call_middleware("10.0.0.2", {"HTTP_X_FORWARDED_FOR": xff})
    assert request.client_ip == "10.0.0.2"
    assert "HTTP_X_FORWARDED_FOR" not in request.META


@pytest.mark.parametrize(
    ("proto", "expected_secure", "kept"),
    [
        ("https", True, "https"),
        ("HTTPS", True, "https"),
        ("http", False, "http"),
        ("ftp", False, None),
        ("https,http", False, None),
        ("", False, None),
    ],
)
def test_s27_trusted_peer_forwarded_proto_is_validated(
    proto: str, expected_secure: bool, kept: str | None
) -> None:
    with override_settings(
        TRUSTED_PROXY_CIDRS=["10.0.0.0/8"],
        SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    ):
        _response, request = _call_middleware("10.0.0.2", {"HTTP_X_FORWARDED_PROTO": proto})
        assert request.is_secure() is expected_secure
    if kept is None:
        assert "HTTP_X_FORWARDED_PROTO" not in request.META
    else:
        assert request.META["HTTP_X_FORWARDED_PROTO"] == kept


def test_s27_trusted_peer_always_strips_unused_forwarded_headers() -> None:
    with override_settings(TRUSTED_PROXY_CIDRS=["10.0.0.0/8"]):
        _response, request = _call_middleware("10.0.0.2", FORWARDED_HEADERS)
    assert "HTTP_X_FORWARDED_HOST" not in request.META
    assert "HTTP_X_FORWARDED_PORT" not in request.META
    assert "HTTP_X_FORWARDED_PREFIX" not in request.META
    assert "HTTP_FORWARDED" not in request.META
    assert "HTTP_X_REAL_IP" not in request.META
    assert request.headers.get("X-Forwarded-Host") is None


def test_s27_empty_cidrs_mean_trust_nothing() -> None:
    with override_settings(TRUSTED_PROXY_CIDRS=[], ALLOW_DIRECT_EXPOSURE=False):
        _response, request = _call_middleware(
            "10.0.0.2",
            {
                "HTTP_X_FORWARDED_FOR": "203.0.113.9",
                "HTTP_X_FORWARDED_PROTO": "https",
            },
        )
    assert request.client_ip == "10.0.0.2"
    assert "HTTP_X_FORWARDED_FOR" not in request.META
    assert "HTTP_X_FORWARDED_PROTO" not in request.META


def test_s27_allow_direct_exposure_forces_trust_nothing_even_with_cidrs() -> None:
    with override_settings(
        TRUSTED_PROXY_CIDRS=["10.0.0.0/8"],
        ALLOW_DIRECT_EXPOSURE=True,
        SECURE_PROXY_SSL_HEADER=("HTTP_X_FORWARDED_PROTO", "https"),
    ):
        _response, request = _call_middleware(
            "10.0.0.2",
            {
                "HTTP_X_FORWARDED_FOR": "203.0.113.9",
                "HTTP_X_FORWARDED_PROTO": "https",
            },
        )
        assert request.is_secure() is False
    assert request.client_ip == "10.0.0.2"
    _assert_no_forwarded_headers(request)


def test_s27_ipv4_mapped_ipv6_and_native_ipv6_peers_match_cidrs() -> None:
    with override_settings(TRUSTED_PROXY_CIDRS=["10.0.0.0/8"]):
        _response, mapped = _call_middleware(
            "::ffff:10.0.0.2", {"HTTP_X_FORWARDED_FOR": "203.0.113.90"}
        )
    assert mapped.client_ip == "203.0.113.90"

    with override_settings(TRUSTED_PROXY_CIDRS=["2001:db8:1::/48"]):
        _response, v6 = _call_middleware(
            "2001:db8:1::2", {"HTTP_X_FORWARDED_FOR": "2001:db8:ffff::9"}
        )
    assert v6.client_ip == "2001:db8:ffff::9"
    assert v6.META["HTTP_X_FORWARDED_FOR"] == "2001:db8:ffff::9"


def test_s27_malformed_and_wildcard_cidrs_are_ignored_and_warn() -> None:
    networks, problems = parse_trusted_proxy_cidrs(
        ["10.0.0.0/8", "10.0.0.0/33", "0.0.0.0/0", "::/0", "::ffff:0:0/96"]
    )
    assert [str(network) for network in networks] == ["10.0.0.0/8"]
    assert set(problems) == {
        "10.0.0.0/33",
        "0.0.0.0/0",
        "::/0",
        "::ffff:0:0/96",
    }
    with override_settings(TRUSTED_PROXY_CIDRS=["0.0.0.0/0", "::/0", "bad-cidr"]):
        warnings = trusted_proxy_checks()
        assert [warning.id for warning in warnings] == ["core.W001"]
        _response, request = _call_middleware(
            "203.0.113.5", {"HTTP_X_FORWARDED_FOR": "198.51.100.2"}
        )
    assert request.client_ip == "203.0.113.5"
    assert "HTTP_X_FORWARDED_FOR" not in request.META


def test_s27_loopback_bind_and_exposure_setting_helpers() -> None:
    for value in ("127.0.0.1", "127.9.8.7", "::1", "[::1]", "localhost"):
        assert is_loopback_bind(value) is True, value
    for value in ("0.0.0.0", "::", "192.0.2.10", "app.example.invalid", "", "localhost.example"):
        assert is_loopback_bind(value) is False, value


def test_s27_throttle_and_account_helpers_use_middleware_client_ip() -> None:
    with override_settings(TRUSTED_PROXY_CIDRS=["10.0.0.0/8"]):
        _response, request = _call_middleware(
            "10.0.0.2",
            {
                "HTTP_X_FORWARDED_FOR": "203.0.113.9",
                "HTTP_X_FORWARDED_PROTO": "https",
            },
        )
    assert request.client_ip == "203.0.113.9"
    assert accounts_services.get_client_ip(request) == "203.0.113.9"
    for throttle in (
        TrustedAnonRateThrottle(),
        TrustedUserRateThrottle(),
        TrustedScopedRateThrottle(),
    ):
        assert throttle.get_ident(request) == "203.0.113.9"
    default_classes = django_settings.REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"]
    assert "apps.core.throttling.TrustedAnonRateThrottle" in default_classes
    assert "apps.core.throttling.TrustedUserRateThrottle" in default_classes
    assert "NUM_PROXIES" not in django_settings.REST_FRAMEWORK


class _QuietHandler(WSGIRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return


@contextlib.contextmanager
def _live_wsgi_server(host: str, *, ipv6: bool = False) -> Iterator[int]:
    application = get_wsgi_application()
    family = socket.AF_INET6 if ipv6 else socket.AF_INET

    class _Server(WSGIServer):
        address_family = family
        allow_reuse_address = True

    try:
        server = _Server((host, 0), _QuietHandler)
    except OSError as exc:
        pytest.skip(f"cannot bind real-socket test server on {host}: {exc}")
    server.set_app(application)
    thread = threading.Thread(
        target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True
    )
    thread.start()
    try:
        yield int(server.server_address[1])
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def _http_get(port: int, host: str, headers: dict[str, str], *, ipv6: bool = False) -> int:
    connection = http.client.HTTPConnection(host, port, timeout=5)
    host_header = f"[{host}]:{port}" if ipv6 else f"{host}:{port}"
    try:
        connection.request(
            "GET",
            # Public, default-throttled endpoint; health probes are deliberately
            # unthrottled (ADR 0053) and cannot exercise anonymous buckets.
            "/api/v1/auth/csrf/",
            headers={"Host": host_header, **headers},
        )
        response = connection.getresponse()
        response.read()
        return int(response.status)
    finally:
        connection.close()


def _low_anon_rate(monkeypatch: pytest.MonkeyPatch) -> None:
    # Explicitly override the test-only 6000/min rates (ADR 0037/0039) so the
    # spoof/bucket assertions cannot pass vacuously.
    monkeypatch.setattr(
        TrustedAnonRateThrottle,
        "THROTTLE_RATES",
        {
            "anon": "2/min",
            "user": "6000/min",
            "uploads": "60/hour",
            "exports": "30/hour",
            "imports": "20/hour",
        },
    )


def test_s27_real_socket_trusted_peer_two_clients_get_distinct_buckets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _low_anon_rate(monkeypatch)
    cache.clear()
    try:
        with (
            override_settings(
                TRUSTED_PROXY_CIDRS=["127.0.0.1/32"],
                ALLOW_DIRECT_EXPOSURE=False,
                ALLOWED_HOSTS=["127.0.0.1", "localhost"],
            ),
            _live_wsgi_server("127.0.0.1") as port,
        ):
            assert _http_get(port, "127.0.0.1", {"X-Forwarded-For": "203.0.113.10"}) == 204
            # Spoofed leftmost entry must not create a separate bucket.
            assert (
                _http_get(
                    port,
                    "127.0.0.1",
                    {"X-Forwarded-For": "198.51.100.99, 203.0.113.10"},
                )
                == 204
            )
            assert _http_get(port, "127.0.0.1", {"X-Forwarded-For": "203.0.113.10"}) == 429
            # A second real client behind the same trusted peer gets its own bucket.
            assert _http_get(port, "127.0.0.1", {"X-Forwarded-For": "203.0.113.11"}) == 204
    finally:
        cache.clear()


def test_s27_real_socket_untrusted_and_empty_cidrs_prevent_spoof_buckets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _low_anon_rate(monkeypatch)
    cache.clear()
    try:
        with (
            override_settings(
                TRUSTED_PROXY_CIDRS=[],
                ALLOW_DIRECT_EXPOSURE=False,
                ALLOWED_HOSTS=["127.0.0.1", "localhost"],
            ),
            _live_wsgi_server("127.0.0.1") as port,
        ):
            assert _http_get(port, "127.0.0.1", {"X-Forwarded-For": "203.0.113.10"}) == 204
            assert _http_get(port, "127.0.0.1", {"X-Forwarded-For": "203.0.113.11"}) == 204
            # Changing the spoofed XFF cannot escape the single real-peer bucket.
            assert _http_get(port, "127.0.0.1", {"X-Forwarded-For": "203.0.113.12"}) == 429
            assert _http_get(port, "127.0.0.1", {"X-Forwarded-Proto": "https"}) == 429
    finally:
        cache.clear()


def test_s27_real_socket_malformed_xff_falls_back_to_real_peer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _low_anon_rate(monkeypatch)
    cache.clear()
    try:
        with (
            override_settings(
                TRUSTED_PROXY_CIDRS=["127.0.0.1/32"],
                ALLOW_DIRECT_EXPOSURE=False,
                ALLOWED_HOSTS=["127.0.0.1", "localhost"],
            ),
            _live_wsgi_server("127.0.0.1") as port,
        ):
            assert _http_get(port, "127.0.0.1", {"X-Forwarded-For": "not-an-ip"}) == 204
            assert _http_get(port, "127.0.0.1", {"X-Forwarded-For": "203.0.113.9,"}) == 204
            assert _http_get(port, "127.0.0.1", {"X-Forwarded-For": "still-bad"}) == 429
            # A valid client address is a distinct bucket from the malformed fallback.
            assert _http_get(port, "127.0.0.1", {"X-Forwarded-For": "203.0.113.9"}) == 204
    finally:
        cache.clear()


def test_s27_real_socket_ipv6_trusted_and_untrusted_paths(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _low_anon_rate(monkeypatch)
    cache.clear()
    try:
        with _live_wsgi_server("::1", ipv6=True) as port:
            with override_settings(
                TRUSTED_PROXY_CIDRS=["::1/128"],
                ALLOW_DIRECT_EXPOSURE=False,
                ALLOWED_HOSTS=["[::1]", "::1", "localhost"],
            ):
                assert (
                    _http_get(
                        port,
                        "::1",
                        {"X-Forwarded-For": "2001:db8::10"},
                        ipv6=True,
                    )
                    == 204
                )
                assert (
                    _http_get(
                        port,
                        "::1",
                        {"X-Forwarded-For": "2001:db8::10"},
                        ipv6=True,
                    )
                    == 204
                )
                assert (
                    _http_get(
                        port,
                        "::1",
                        {"X-Forwarded-For": "2001:db8::10"},
                        ipv6=True,
                    )
                    == 429
                )
                assert (
                    _http_get(
                        port,
                        "::1",
                        {"X-Forwarded-For": "2001:db8::11"},
                        ipv6=True,
                    )
                    == 204
                )
            cache.clear()
            with override_settings(
                TRUSTED_PROXY_CIDRS=["2001:db8::/32"],
                ALLOW_DIRECT_EXPOSURE=False,
                ALLOWED_HOSTS=["[::1]", "::1", "localhost"],
            ):
                assert (
                    _http_get(
                        port,
                        "::1",
                        {"X-Forwarded-For": "2001:db8::10"},
                        ipv6=True,
                    )
                    == 204
                )
                assert (
                    _http_get(
                        port,
                        "::1",
                        {"X-Forwarded-For": "2001:db8::11"},
                        ipv6=True,
                    )
                    == 204
                )
                assert (
                    _http_get(
                        port,
                        "::1",
                        {"X-Forwarded-For": "2001:db8::12"},
                        ipv6=True,
                    )
                    == 429
                )
    finally:
        cache.clear()
