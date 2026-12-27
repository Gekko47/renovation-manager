"""S42 (Phase 5 GO, ADR 0046/0047): DatabaseCache throttle semantics/concurrency.

The adopted shared cache (``AtomicDatabaseCache``) must preserve DRF throttle
scopes/rates and trusted-client-IP buckets on real PostgreSQL, keep throttle
writes outside rolled-back business transactions, keep cache row volume
bounded, and have its cache table created for fresh/test databases without a
manual operator step.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from typing import Any

import pytest
from django.contrib.auth.models import AnonymousUser
from django.core.cache import cache, caches
from django.core.management import call_command
from django.db import connections, router, transaction
from django.http import HttpResponse
from django.test import RequestFactory, override_settings
from rest_framework.exceptions import AuthenticationFailed, Throttled
from rest_framework.exceptions import ValidationError as DRFValidationError

from apps.accounts import services as accounts_services
from apps.accounts.models import User
from apps.accounts.services import _throttle_key, clear_throttle, increment_throttle
from apps.core.cache import AtomicDatabaseCache
from apps.core.cache_router import CACHE_DB_ALIAS, CacheRouter
from apps.core.throttling import (
    AtomicTrustedThrottleMixin,
    TrustedAnonRateThrottle,
    TrustedScopedRateThrottle,
    TrustedUserRateThrottle,
)
from apps.core.trusted_proxy import TrustedProxyMiddleware
from apps.imports.views import ImportJobViewSet
from apps.projects import services as projects_services
from config.settings import base as base_settings

pytestmark = pytest.mark.django_db(transaction=True)


def _run_concurrent(count: int, func: Any) -> list[str]:
    barrier = threading.Barrier(count)

    def worker(index: int) -> str:
        try:
            barrier.wait(timeout=20)
            return str(func(index))
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=count) as pool:
        return list(pool.map(worker, range(count)))


def _throttle_for(limit: int, period_seconds: int) -> TrustedAnonRateThrottle:
    throttle = TrustedAnonRateThrottle()
    throttle.rate = f"{limit}/{period_seconds}"
    throttle.num_requests = limit
    throttle.duration = period_seconds
    return throttle


def _request(client_ip: str, forwarded: str = "") -> Any:
    headers: dict[str, str] = {}
    if forwarded:
        headers["x-forwarded-for"] = forwarded
    return SimpleNamespace(
        client_ip=client_ip,
        user=AnonymousUser(),
        method="POST",
        META={"REMOTE_ADDR": "198.51.100.1", "HTTP_X_FORWARDED_FOR": forwarded},
        headers=headers,
    )


def test_s42_database_cache_settings_and_router() -> None:
    assert base_settings.CACHES == {
        "default": {
            "BACKEND": "apps.core.cache.AtomicDatabaseCache",
            "LOCATION": "renovation_cache",
            "OPTIONS": {
                "MAX_ENTRIES": base_settings.CACHE_MAX_ENTRIES,
                "CULL_FREQUENCY": base_settings.CACHE_CULL_FREQUENCY,
            },
        }
    }
    assert base_settings.CACHE_MAX_ENTRIES == 10000
    assert base_settings.CACHE_CULL_FREQUENCY == 3
    assert isinstance(caches["default"], AtomicDatabaseCache)
    assert not hasattr(base_settings, "REDIS_URL")
    assert not hasattr(base_settings, "REDIS_HEALTH_REQUIRED")
    assert base_settings.DATABASES["cache"]["TEST"]["MIRROR"] == "default"
    assert "apps.core.cache_router.CacheRouter" in base_settings.DATABASE_ROUTERS
    assert base_settings.REST_FRAMEWORK["DEFAULT_THROTTLE_CLASSES"] == [
        "apps.core.throttling.TrustedAnonRateThrottle",
        "apps.core.throttling.TrustedUserRateThrottle",
    ]
    router_instance = CacheRouter()
    model = cache.cache_model_class  # type: ignore[attr-defined]
    assert router_instance.db_for_read(model) == CACHE_DB_ALIAS
    assert router_instance.db_for_write(model) == CACHE_DB_ALIAS
    assert router_instance.allow_migrate(CACHE_DB_ALIAS, "django_cache") is False
    assert router_instance.allow_migrate("default", "django_cache") is None
    assert router.db_for_write(model) == CACHE_DB_ALIAS


def test_s42_cache_table_created_for_test_database_and_createcachetable_idempotent() -> None:
    tables = set(connections["default"].introspection.table_names())
    assert "renovation_cache" in tables
    # Procrastinate's queue schema is also present in the Django test DB.
    assert {
        "procrastinate_jobs",
        "procrastinate_events",
        "procrastinate_periodic_defers",
        "procrastinate_workers",
    } <= tables
    # createcachetable remains an idempotent repair/no-op command with the
    # router allowing default-DB schema operations.
    call_command("createcachetable", verbosity=0)
    call_command("createcachetable", verbosity=0)
    cache.clear()
    cache.set("s42:table", "ok", timeout=30)
    assert cache.get("s42:table") == "ok"
    assert cache.delete("s42:table") is True
    assert cache.get("s42:table") is None


def test_s42_cache_ttl_add_and_non_integer_incr() -> None:
    cache.clear()
    key = "s42:atomic:basic"
    assert cache.add(key, 0, 60) is True
    assert cache.add(key, 5, 60) is False
    assert cache.incr(key) == 1
    assert cache.incr(key, delta=4) == 5
    ttl_fn = cache.ttl
    ttl = ttl_fn(key)
    assert isinstance(ttl, int) and 0 < ttl <= 60
    cache.set("s42:nonint", "text", 60)
    with pytest.raises(ValueError):
        cache.incr("s42:nonint")
    cache.delete(key)
    with pytest.raises(ValueError):
        cache.incr(key)
    # A missing key expires; ttl reports None rather than raising.
    assert ttl_fn(key) is None


def test_s42_atomic_incr_is_exact_under_concurrency_on_postgresql() -> None:
    assert connections["default"].vendor == "postgresql"
    cache.clear()
    key = "s42:concurrent:incr"
    assert cache.add(key, 0, 120) is True
    threads = 8
    per_thread = 25
    barrier = threading.Barrier(threads)

    def worker() -> None:
        try:
            barrier.wait(timeout=10)
            for _ in range(per_thread):
                cache.incr(key)
        finally:
            connections[CACHE_DB_ALIAS].close()

    with ThreadPoolExecutor(max_workers=threads) as pool:
        list(pool.map(lambda _: worker(), range(threads)))
    assert cache.get(key) == threads * per_thread


def test_s42_atomic_add_has_single_winner_under_concurrency() -> None:
    cache.clear()
    key = "s42:concurrent:add"
    threads = 16
    barrier = threading.Barrier(threads)

    def worker() -> bool:
        try:
            barrier.wait(timeout=10)
            return bool(cache.add(key, "winner", 60))
        finally:
            connections[CACHE_DB_ALIAS].close()

    with ThreadPoolExecutor(max_workers=threads) as pool:
        results = list(pool.map(lambda _: worker(), range(threads)))
    assert results.count(True) == 1
    assert cache.get(key) == "winner"


def test_s42_drf_throttle_limit_exact_under_concurrency() -> None:
    cache.clear()
    ip = "203.0.113.77"
    limit = 5
    requests = 20
    barrier = threading.Barrier(requests)

    def worker() -> bool:
        try:
            barrier.wait(timeout=10)
            throttle = _throttle_for(limit, 60)
            return bool(throttle.allow_request(_request(ip), view=None))
        finally:
            connections[CACHE_DB_ALIAS].close()

    with ThreadPoolExecutor(max_workers=requests) as pool:
        allowed = list(pool.map(lambda _: worker(), range(requests)))
    assert allowed.count(True) == limit
    assert allowed.count(False) == requests - limit


def test_s42_trusted_ip_buckets_scopes_and_rates_preserved(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache.clear()
    # Distinct trusted client IPs get independent fixed-window buckets even
    # when the spoofable X-Forwarded-For header is identical.
    for ip in ("203.0.113.10", "203.0.113.11"):
        for _ in range(3):
            assert _throttle_for(3, 60).allow_request(
                _request(ip, forwarded="198.51.100.99"), view=None
            )
        throttle = _throttle_for(3, 60)
        assert throttle.allow_request(_request(ip, forwarded="198.51.100.99"), view=None) is False
        assert throttle.wait() is not None and throttle.wait() > 0

    rates = base_settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    assert rates == {
        "anon": "60/min",
        "user": "600/min",
        "uploads": "300/hour",
        "exports": "30/hour",
        "imports": "20/hour",
        "ocr": "60/hour",
        "sorting": "300/hour",
    }
    assert issubclass(TrustedUserRateThrottle, AtomicTrustedThrottleMixin)
    assert issubclass(TrustedAnonRateThrottle, AtomicTrustedThrottleMixin)
    assert issubclass(TrustedScopedRateThrottle, AtomicTrustedThrottleMixin)

    # Real scoped view: the imports create viewset's throttle is a scoped
    # throttle reading the `imports` rate on the middleware-resolved IP.
    monkeypatch.setattr(
        TrustedScopedRateThrottle,
        "THROTTLE_RATES",
        {**rates, "imports": "2/min"},
    )
    view = ImportJobViewSet()
    view.action = "create"
    throttles = view.get_throttles()
    assert len(throttles) == 1
    assert isinstance(throttles[0], TrustedScopedRateThrottle)
    assert view.throttle_scope == "imports"
    results: list[bool] = []
    factory = RequestFactory()

    def endpoint(req: Any) -> HttpResponse:
        throttle = TrustedScopedRateThrottle()
        results.append(bool(throttle.allow_request(req, view)))
        return HttpResponse("ok")

    wrapped = TrustedProxyMiddleware(endpoint)
    with override_settings(TRUSTED_PROXY_CIDRS=[], ALLOW_DIRECT_EXPOSURE=False):
        for spoof in ("198.51.100.1", "198.51.100.2", "198.51.100.3"):
            request = factory.post(
                "/",
                REMOTE_ADDR="203.0.113.60",
                HTTP_X_FORWARDED_FOR=spoof,
            )
            request.user = AnonymousUser()
            wrapped(request)
    # Spoofed X-Forwarded-For headers from an untrusted peer collapse into the
    # single real-peer bucket: 2 allowed, third denied by the real scoped view.
    assert results == [True, True, False]


def test_s42_trusted_ip_spoof_bound_by_middleware_buckets() -> None:
    cache.clear()
    factory = RequestFactory()
    decisions: list[bool] = []

    def endpoint(req: Any) -> HttpResponse:
        decisions.append(bool(_throttle_for(2, 60).allow_request(req, view=None)))
        return HttpResponse("ok")

    wrapped = TrustedProxyMiddleware(endpoint)
    with override_settings(
        TRUSTED_PROXY_CIDRS=["10.0.0.0/8"],
        ALLOW_DIRECT_EXPOSURE=False,
    ):
        # Trusted proxy peer; leftmost spoof must be ignored for the effective
        # client IP, and a second real client gets a distinct bucket.
        for xff in (
            "198.51.100.10, 203.0.113.20",
            "198.51.100.11, 203.0.113.20",
            "198.51.100.12, 203.0.113.20",
        ):
            request = factory.post(
                "/",
                REMOTE_ADDR="10.0.0.2",
                HTTP_X_FORWARDED_FOR=xff,
            )
            request.user = AnonymousUser()
            wrapped(request)
        # Untrusted peer with spoofed XFF uses REMOTE_ADDR only.
        for spoof in ("198.51.100.30", "198.51.100.31", "198.51.100.32"):
            request = factory.post(
                "/",
                REMOTE_ADDR="203.0.113.50",
                HTTP_X_FORWARDED_FOR=spoof,
            )
            request.user = AnonymousUser()
            wrapped(request)
    assert decisions == [True, True, False, True, True, False]


def test_s42_cache_volume_bounded_by_max_entries_under_adds_and_increments() -> None:
    cache.clear()
    original_max = cache._max_entries  # type: ignore[attr-defined]
    original_cull = cache._cull_frequency  # type: ignore[attr-defined]
    cache._max_entries = 40  # type: ignore[attr-defined]
    cache._cull_frequency = 3  # type: ignore[attr-defined]
    try:
        # Expired rows are inserted first; exceeding max entries triggers
        # Django's culling (expired rows deleted, oldest keys reduced).
        for index in range(10):
            assert cache.add(f"s42:vol:expired:{index:03d}", index, timeout=0)
        for index in range(160):
            assert cache.add(f"s42:vol:{index:04d}", index, timeout=300)

        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM renovation_cache")
            assert int(cursor.fetchone()[0]) <= 40
            cursor.execute("SELECT COUNT(*) FROM renovation_cache WHERE expires <= NOW()")
            assert int(cursor.fetchone()[0]) == 0

        # Concurrent increments on existing keys must stay exact and must not
        # grow the table; subsequent unique adds remain bounded by culling.
        assert cache.add("s42:zzzz:counter", 0, timeout=300)
        increments_per_thread = 20
        threads = 4

        def increment_worker(_index: int) -> None:
            try:
                for _ in range(increments_per_thread):
                    cache.incr("s42:zzzz:counter")
            finally:
                connections[CACHE_DB_ALIAS].close()

        with ThreadPoolExecutor(max_workers=threads) as pool:
            futures = [pool.submit(increment_worker, i) for i in range(threads)]
            for future in futures:
                future.result()

        for index in range(120):
            assert cache.add(f"s42:vol:after:{index:04d}", index, timeout=300)

        with connections["default"].cursor() as cursor:
            cursor.execute("SELECT COUNT(*) FROM renovation_cache")
            total = int(cursor.fetchone()[0])
            cursor.execute("SELECT COUNT(*) FROM renovation_cache WHERE expires <= NOW()")
            expired = int(cursor.fetchone()[0])
        assert total <= 40
        assert expired == 0
        assert cache.get("s42:zzzz:counter") == threads * increments_per_thread
    finally:
        cache._max_entries = original_max  # type: ignore[attr-defined]
        cache._cull_frequency = original_cull  # type: ignore[attr-defined]
        cache.clear()


def test_s42_throttle_writes_survive_business_transaction_rollback() -> None:
    cache.clear()
    key = "s42:rollback"
    assert cache.add(key, 0, 60) is True
    with pytest.raises(RuntimeError):
        with transaction.atomic():
            cache.incr(key)
            raise RuntimeError("business failure")
    # The cache/throttle increment used the separate cache connection and was
    # not rolled back with the business transaction.
    assert cache.get(key) == 1


def test_s42_accounts_throttle_increment_is_atomic_under_concurrency() -> None:
    cache.clear()
    scope = "s42_conc"
    identifier = "account@example.invalid"
    clear_throttle(scope, identifier)
    threads = 8
    per_thread = 25
    barrier = threading.Barrier(threads)

    def worker() -> None:
        try:
            barrier.wait(timeout=10)
            for _ in range(per_thread):
                increment_throttle(scope, identifier, 3600)
        finally:
            connections[CACHE_DB_ALIAS].close()

    with ThreadPoolExecutor(max_workers=threads) as pool:
        list(pool.map(lambda _: worker(), range(threads)))
    assert cache.get(_throttle_key(scope, identifier)) == threads * per_thread


@override_settings(REST_FRAMEWORK={**base_settings.REST_FRAMEWORK})
def test_s42_throttle_failure_retry_after_uses_remaining_ttl() -> None:
    cache.clear()
    throttle = _throttle_for(1, 120)
    request = _request("203.0.113.12")
    assert throttle.allow_request(request, view=None) is True
    denied = _throttle_for(1, 120)
    assert denied.allow_request(request, view=None) is False
    wait = denied.wait()
    assert wait is not None and 0 < wait <= 120


def test_s42_account_login_email_throttle_concurrency_exact(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache.clear()
    accounts_services.clear_login_lock("s42-login-email@example.invalid")
    accounts_services.clear_throttle("login_ip", "203.0.113.70")
    user = User.objects.create_user(
        email="s42-login-email@example.invalid",
        display_name="S42 Login",
        password="strong-password-12345",
    )
    monkeypatch.setattr(accounts_services, "record_event", lambda *a, **k: None)
    attempts = 14

    def attempt(_index: int) -> str:
        request = SimpleNamespace(client_ip="203.0.113.70", META={}, request_id="")
        try:
            accounts_services.attempt_login(
                request, "s42-login-email@example.invalid", "wrong-password-12345"
            )
        except AuthenticationFailed:
            return "allowed"
        except Throttled:
            return "throttled"
        return "unexpected"

    try:
        results = _run_concurrent(attempts, attempt)
    finally:
        accounts_services.clear_login_lock("s42-login-email@example.invalid")
        accounts_services.clear_throttle("login_ip", "203.0.113.70")
        user.delete()
    # Four free attempts plus the one that took the lock (ADR 0067).
    assert results.count("allowed") == 5
    assert results.count("throttled") == attempts - 5


def test_s42_account_login_ip_throttle_concurrency_exact(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache.clear()
    accounts_services.clear_throttle("login_ip", "203.0.113.71")
    attempts = 32
    monkeypatch.setattr(accounts_services, "record_event", lambda *a, **k: None)
    emails = [f"s42-login-ip-{i}@example.invalid" for i in range(attempts)]
    for email in emails:
        accounts_services.clear_login_lock(email)

    def attempt(index: int) -> str:
        request = SimpleNamespace(client_ip="203.0.113.71", META={}, request_id="")
        try:
            accounts_services.attempt_login(request, emails[index], "wrong-password-12345")
        except AuthenticationFailed:
            return "allowed"
        except Throttled:
            return "throttled"
        return "unexpected"

    try:
        results = _run_concurrent(attempts, attempt)
    finally:
        accounts_services.clear_throttle("login_ip", "203.0.113.71")
        for email in emails:
            accounts_services.clear_login_lock(email)
    assert results.count("allowed") == 30
    assert results.count("throttled") == attempts - 30


def test_s42_account_reset_request_throttle_concurrency_exact() -> None:
    cache.clear()
    email = "s42-reset@example.invalid"
    ip = "203.0.113.72"
    accounts_services.clear_throttle("reset_req_email", email)
    accounts_services.clear_throttle("reset_req_ip", ip)
    attempts = 10

    def attempt(_index: int) -> str:
        request = SimpleNamespace(client_ip=ip, META={}, request_id="")
        try:
            accounts_services.request_password_reset(request, email)
        except Throttled:
            return "throttled"
        return "allowed"

    try:
        with override_settings(EMAIL_CONFIGURED=False):
            results = _run_concurrent(attempts, attempt)
    finally:
        accounts_services.clear_throttle("reset_req_email", email)
        accounts_services.clear_throttle("reset_req_ip", ip)
    assert results.count("allowed") == 5
    assert results.count("throttled") == attempts - 5


def test_s42_account_mfa_verify_throttle_concurrency_exact(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache.clear()
    user = User.objects.create_user(
        email="s42-mfa@example.invalid",
        display_name="S42 MFA",
        password="strong-password-12345",
    )
    scope_id = str(user.id)
    accounts_services.clear_throttle("mfa_verify", scope_id)
    monkeypatch.setattr(accounts_services, "record_event", lambda *a, **k: None)
    attempts = 12

    def attempt(_index: int) -> str:
        session = {
            accounts_services.MFA_PENDING_KEY: {
                "user_id": scope_id,
                "expires_at": int(time.time()) + 300,
            }
        }
        request = SimpleNamespace(session=session, request_id="", META={})
        try:
            accounts_services.verify_mfa(request, "000000")
        except AuthenticationFailed:
            return "allowed"
        except Throttled:
            return "throttled"
        return "unexpected"

    try:
        results = _run_concurrent(attempts, attempt)
    finally:
        accounts_services.clear_throttle("mfa_verify", scope_id)
        user.delete()
    assert results.count("allowed") == 5
    assert results.count("throttled") == attempts - 5


def test_s42_invitation_accept_throttle_concurrency_exact() -> None:
    cache.clear()
    ip = "203.0.113.73"
    accounts_services.clear_throttle("invite_accept_ip", ip)
    attempts = 14

    def attempt(_index: int) -> str:
        request = SimpleNamespace(client_ip=ip, user=None, request_id="", META={})
        try:
            projects_services.accept_invitation(request, "s42-invalid-token")
        except DRFValidationError:
            return "allowed"
        except Throttled:
            return "throttled"
        return "unexpected"

    try:
        results = _run_concurrent(attempts, attempt)
    finally:
        accounts_services.clear_throttle("invite_accept_ip", ip)
    assert results.count("allowed") == 10
    assert results.count("throttled") == attempts - 10
