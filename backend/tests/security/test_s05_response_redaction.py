"""S05 response redaction: project LIST must redact like detail (fix 1)."""

from typing import Any

import pytest
from django.core.cache import cache

from apps.projects.models import Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user


@pytest.fixture(autouse=True)
def _clear() -> Any:
    cache.clear()
    yield
    cache.clear()


def _list_row(client: Any, project_id: Any) -> dict[str, Any]:
    resp = client.get("/api/v1/projects/")
    assert resp.status_code == 200, resp.content
    body = resp.json()
    results = body["results"] if isinstance(body, dict) and "results" in body else body
    rows = [r for r in results if str(r.get("id")) == str(project_id)]
    assert rows, f"project {project_id} not in list: {results!r}"
    return rows[0]


@pytest.mark.django_db
@pytest.mark.parametrize("role", [Role.BUILDER, Role.VIEWER])
def test_s05_project_list_redacts_external(role: str) -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    external = make_user(f"{role}@example.com")
    add_member(project, external, role)
    row = _list_row(client_for(external), project.id)
    assert "default_tax_rate" not in row, row
    assert "created_by" not in row, row
    assert row["name"] == project.name
    assert row["currency"] == project.currency
    assert row["price_basis"] == project.price_basis
    assert row["timezone"] == project.timezone
    assert row["my_role"] == role


@pytest.mark.django_db
def test_s05_project_list_owner_sees_tax_rate() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    row = _list_row(client_for(owner), project.id)
    assert "default_tax_rate" in row
    assert str(row["default_tax_rate"]) == "20.00"
    assert row["my_role"] == "owner"


@pytest.mark.django_db
def test_s05_project_list_role_is_the_callers_own() -> None:
    owner = make_user("owner@example.com")
    shared, own = make_project(owner, "Shared"), make_project(make_user("b@example.com"), "Own")
    builder = own.created_by
    add_member(shared, builder, "builder")
    client = client_for(builder)
    assert _list_row(client, shared.id)["my_role"] == "builder"
    assert _list_row(client, own.id)["my_role"] == "owner"
    assert _list_row(client_for(owner), shared.id)["my_role"] == "owner"
