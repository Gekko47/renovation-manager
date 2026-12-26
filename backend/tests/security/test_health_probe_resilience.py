"""Public health probes fail closed instead of 500 when tables are missing (ADR 0053)."""

from __future__ import annotations

import re
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from django.contrib.sessions.backends.db import SessionStore
from django.db import OperationalError, ProgrammingError
from rest_framework.test import APIClient

from apps.core import views as core_views
from apps.core.cache import AtomicDatabaseCache
from apps.core.middleware import is_public_health_path


class _MissingSchemaExecutor:
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        raise ProgrammingError('relation "django_migrations" does not exist')


def test_public_health_path_helper_matches_exact_routes_only() -> None:
    for path in (
        "/healthz",
        "/api/v1/health/live",
        "/api/v1/health/live/",
        "/api/v1/health/ready",
        "/api/v1/health/ready/",
    ):
        assert is_public_health_path(path) is True, path
    for path in (
        "",
        "/healthz/",
        "/api/v1/health",
        "/api/v1/health/live/extra",
        "/api/v1/auth/me/",
    ):
        assert is_public_health_path(path) is False, path


def test_health_views_disable_authentication_and_default_throttling() -> None:
    for view in (
        core_views.health_live,
        core_views.health_live_slash,
        core_views.health_ready,
        core_views.health_ready_slash,
    ):
        assert list(view.cls.authentication_classes) == []
        assert list(view.cls.throttle_classes) == []


@pytest.mark.django_db
def test_health_probes_answer_with_missing_session_cache_and_schema(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = APIClient()
    client.cookies["sessionid"] = "stale-session-cookie"
    session_loads: list[str] = []
    cache_calls: list[str] = []

    def _missing_session(self: Any, *args: Any, **kwargs: Any) -> Any:
        session_loads.append("load")
        raise OperationalError('relation "django_session" does not exist')

    def _missing_cache(method: str) -> Any:
        def _fail(self: Any, *args: Any, **kwargs: Any) -> Any:
            cache_calls.append(method)
            raise OperationalError('relation "renovation_cache" does not exist')

        return _fail

    monkeypatch.setattr(SessionStore, "load", _missing_session)
    for method in ("get", "set", "add", "incr", "delete", "has_key", "ttl"):
        monkeypatch.setattr(AtomicDatabaseCache, method, _missing_cache(method))
    monkeypatch.setattr(core_views, "MigrationExecutor", _MissingSchemaExecutor)

    cases = [
        ("/healthz", 200, {"status": "ok"}),
        ("/api/v1/health/live", 200, {"status": "ok"}),
        ("/api/v1/health/live/", 200, {"status": "ok"}),
        ("/api/v1/health/ready", 503, {"status": "unavailable"}),
        ("/api/v1/health/ready/", 503, {"status": "unavailable"}),
    ]
    for path, expected_status, expected_body in cases:
        response = client.get(path)
        assert response.status_code == expected_status, (path, response.content)
        assert response.json() == expected_body, path
    assert session_loads == []
    assert cache_calls == []


@pytest.mark.django_db
def test_health_ready_returns_503_when_database_connection_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = APIClient()

    def _fail() -> None:
        raise OperationalError("connection refused")

    monkeypatch.setattr(core_views, "connection", SimpleNamespace(ensure_connection=_fail))
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json() == {"status": "unavailable"}
    assert client.get("/api/v1/health/live").status_code == 200
    assert client.get("/healthz").status_code == 200


@pytest.mark.django_db
def test_prod_boot_health_greps_match_the_real_responses() -> None:
    """/healthz (JsonResponse) spaces its JSON differently from the DRF probes."""
    script = (Path(__file__).resolve().parents[3] / "scripts" / "prod_boot.sh").read_text()
    checks = re.findall(r"""curl -fsS "\$ORIGIN(\S+)" \| grep -E?q '([^']+)'""", script)
    assert [path for path, _ in checks] == ["/api/v1/health/ready", "/healthz"]
    client = APIClient()
    for path, pattern in checks:
        assert re.search(pattern, client.get(path).content.decode()), path
