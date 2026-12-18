"""Trusted-client-IP DRF throttles (ADR 0043, S27).

DRF's stock ``BaseThrottle.get_ident`` parses ``X-Forwarded-For`` using
``NUM_PROXIES``. The trusted-proxy middleware is the single source of truth,
so every default/scoped throttle reads ``request.client_ip`` (falling back to
``REMOTE_ADDR`` only when the middleware did not run).
"""

from __future__ import annotations

from typing import Any

from rest_framework.throttling import (
    AnonRateThrottle,
    ScopedRateThrottle,
    UserRateThrottle,
)

from apps.core.trusted_proxy import client_ip_for_request


class TrustedClientIPMixin:
    def get_ident(self, request: Any) -> str:
        return client_ip_for_request(request)


class TrustedAnonRateThrottle(TrustedClientIPMixin, AnonRateThrottle):
    pass


class TrustedUserRateThrottle(TrustedClientIPMixin, UserRateThrottle):
    pass


class TrustedScopedRateThrottle(TrustedClientIPMixin, ScopedRateThrottle):
    pass
