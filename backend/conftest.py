"""Pytest harness glue for Phase 5 (ADR 0046).

Every API request touches the shared DatabaseCache (DRF/account throttles),
which uses the ``cache`` DB alias (its own connection/transaction so failed
business transactions cannot roll throttle writes back). Allow that alias on
every DB-backed pytest-django test and keep the default alias available.
"""

from __future__ import annotations

from typing import Any

import pytest

CACHE_DB = "cache"


@pytest.fixture(scope="session", autouse=True)
def _close_cache_db_connection(django_db_setup: Any, django_db_blocker: Any) -> Any:
    """Close cache/thread connections before pytest-django drops test DBs."""
    yield
    from django.db import connections

    connections[CACHE_DB].close()
    try:
        with django_db_blocker.unblock():
            connection = connections["default"]
            test_name = str(connection.settings_dict.get("NAME") or "")
            if test_name.startswith("test_"):
                connection.ensure_connection()
                with connection.cursor() as cursor:
                    cursor.execute(
                        "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                        "WHERE datname = current_database() AND pid <> pg_backend_pid()"
                    )
                connection.close()
    except Exception:
        # Teardown cleanup must never mask test results.
        pass


_DB_FIXTURES = {"db", "transactional_db", "live_server"}


def _with_cache(databases: Any) -> Any:
    if databases == "__all__":
        return "__all__"
    if databases is None:
        return ["default", CACHE_DB]
    result = list(databases)
    if CACHE_DB not in result:
        result.append(CACHE_DB)
    if "default" not in result:
        result.insert(0, "default")
    return result


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        marker = item.get_closest_marker("django_db")
        if marker is None:
            item.add_marker(pytest.mark.django_db(databases=["default", CACHE_DB]))
            continue
        kwargs = dict(marker.kwargs)
        kwargs["databases"] = _with_cache(kwargs.get("databases"))
        item.own_markers = [m for m in item.own_markers if m.name != "django_db"]
        item.add_marker(pytest.mark.django_db(*marker.args, **kwargs))
