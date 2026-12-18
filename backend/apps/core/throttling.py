"""Trusted-client-IP DRF throttles (ADR 0043, S27, ADR 0046, S42).

DRF's stock ``BaseThrottle.get_ident`` parses ``X-Forwarded-For`` using
``NUM_PROXIES``. The trusted-proxy middleware is the single source of truth,
so every default/scoped throttle reads ``request.client_ip`` (falling back to
``REMOTE_ADDR`` only when the middleware did not run).

Throttle counting is an atomic fixed-window counter (``cache.add`` + the
atomic ``AtomicDatabaseCache.incr``) so concurrent requests on the shared
DatabaseCache cannot lose updates (S42).
"""

from __future__ import annotations

from typing import Any

from rest_framework.throttling import (
    AnonRateThrottle,
    ScopedRateThrottle,
    UserRateThrottle,
)

from apps.core.trusted_proxy import client_ip_for_request


class AtomicTrustedThrottleMixin:
    rate: str | None
    key: str | None
    now: float
    cache: Any
    duration: int | None
    num_requests: int | None

    def get_ident(self, request: Any) -> str:
        return client_ip_for_request(request)

    def allow_request(self, request: Any, view: Any) -> bool:
        if self.rate is None or self.duration is None:
            return True
        self.key = self.get_cache_key(request, view)  # type: ignore[attr-defined]
        if self.key is None:
            return True
        self.now = self.timer()  # type: ignore[attr-defined]
        self.cache.add(self.key, 0, self.duration)
        try:
            count = int(self.cache.incr(self.key))
        except (TypeError, ValueError):
            # Key expired between add and incr (or legacy non-integer value).
            self.cache.set(self.key, 1, self.duration)
            count = 1
        if self.num_requests is not None and count > self.num_requests:
            return bool(self.throttle_failure())  # type: ignore[attr-defined]
        return True

    def wait(self) -> float | None:
        ttl_fn = getattr(self.cache, "ttl", None)
        if callable(ttl_fn) and self.key is not None:
            try:
                ttl = ttl_fn(self.key)
                if ttl is not None and ttl > 0:
                    return float(ttl)
            except Exception:
                pass
        return float(self.duration) if self.duration else None


class TrustedAnonRateThrottle(AtomicTrustedThrottleMixin, AnonRateThrottle):
    pass


class TrustedUserRateThrottle(AtomicTrustedThrottleMixin, UserRateThrottle):
    pass


class TrustedScopedRateThrottle(AtomicTrustedThrottleMixin, ScopedRateThrottle):
    def allow_request(self, request: Any, view: Any) -> bool:
        # Preserve ScopedRateThrottle's scope/rate resolution before the
        # atomic fixed-window check.
        self.scope = getattr(view, self.scope_attr, None)
        if not self.scope:
            return True
        self.rate = self.get_rate()
        self.num_requests, self.duration = self.parse_rate(self.rate)
        return AtomicTrustedThrottleMixin.allow_request(self, request, view)
