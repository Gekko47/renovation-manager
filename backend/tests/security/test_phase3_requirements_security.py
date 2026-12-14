"""Phase 3 security: S03 cross-project, S05 external redaction, S15 XSS inert."""

from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache

from apps.accounts.tests.helpers import post
from apps.projects.models import Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user, patch
from apps.requirements.models import Requirement
from apps.requirements.tests.helpers import first_category, make_requirement, make_room


@pytest.fixture(autouse=True)
def _clear() -> Any:
    cache.clear()
    yield
    cache.clear()


def _external(project: Any, role: str = Role.BUILDER, **flags: Any) -> Any:
    user = make_user(f"{role}-{id(project)}@example.com", can_create=False)
    add_member(project, user, role, **flags)
    return user


@pytest.mark.django_db
def test_s03_cross_project_detail_404_and_fk_rejected():
    owner = make_user("owner@example.com")
    project = make_project(owner)
    other_owner = make_user("other@example.com")
    other = make_project(other_owner, name="Other")
    other_room = make_room(other, name="OtherRoom")
    other_cat = first_category(other)
    req = make_requirement(project)
    client = client_for(owner)
    assert client.get(f"/api/v1/projects/{project.id}/requirements/{req.id}/").status_code == 200
    # Cross-project detail under this project id -> 404 (object not in qs)
    other_req = make_requirement(other, name="OtherReq")
    assert (
        client.get(f"/api/v1/projects/{project.id}/requirements/{other_req.id}/").status_code == 404
    )
    assert client.get(f"/api/v1/projects/{project.id}/rooms/{other_room.id}/").status_code == 404
    # Cross-project FK on create -> 400
    cat = first_category(project)
    resp = post(
        client,
        f"/api/v1/projects/{project.id}/requirements/",
        {"room": str(other_room.id), "category": str(cat.id), "name": "X", "quantity": "1"},
    )
    assert resp.status_code == 400, resp.content
    resp = post(
        client,
        f"/api/v1/projects/{project.id}/requirements/",
        {"category": str(other_cat.id), "name": "X", "quantity": "1"},
    )
    assert resp.status_code == 400, resp.content
    # Cross-project FK on PATCH -> 400
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/requirements/{req.id}/",
        {"room": str(other_room.id)},
        format="json",
    )
    assert resp.status_code == 400, resp.content


@pytest.mark.django_db
@pytest.mark.parametrize("role", [Role.BUILDER, Role.VIEWER])
def test_s05_external_never_gets_internal_notes_or_estimated_cost(role: str):
    owner = make_user("owner@example.com")
    project = make_project(owner)
    # Even with prices.view granted, estimated_unit_cost is stripped (ADR-4).
    external = _external(project, role, can_view_prices=True)
    room = make_room(project, internal_notes="room secret")
    req = make_requirement(
        project,
        name="Visible",
        room=room,
        status="approved",
        internal_notes="req secret",
        estimated_unit_cost=Decimal("12.5000"),
        description="shareable",
        installation_notes="install shareable",
    )
    client = client_for(external)
    detail = client.get(f"/api/v1/projects/{project.id}/requirements/{req.id}/")
    assert detail.status_code == 200, detail.content
    body = detail.json()
    assert "internal_notes" not in body
    assert "estimated_unit_cost" not in body
    assert body["installation_notes"] == "install shareable"
    listing = client.get(f"/api/v1/projects/{project.id}/requirements/").json()
    assert listing["count"] == 1
    assert "internal_notes" not in listing["results"][0]
    assert "estimated_unit_cost" not in listing["results"][0]
    room_detail = client.get(f"/api/v1/projects/{project.id}/rooms/{room.id}/")
    assert room_detail.status_code == 200
    assert "internal_notes" not in room_detail.json()


@pytest.mark.django_db
def test_s05_external_invisible_absent_and_404_on_hold_follows_before_pause():
    owner = make_user("owner@example.com")
    project = make_project(owner)
    external = _external(project, Role.BUILDER)
    hidden = make_requirement(project, name="Hidden", status="to_research")
    visible = make_requirement(project, name="Visible", status="approved")
    on_hold_visible = make_requirement(
        project, name="HoldVis", status="on_hold", status_before_pause="approved"
    )
    on_hold_hidden = make_requirement(
        project, name="HoldHid", status="on_hold", status_before_pause="researching"
    )
    client = client_for(external)
    names = {
        r["name"]
        for r in client.get(f"/api/v1/projects/{project.id}/requirements/").json()["results"]
    }
    assert names == {"Visible", "HoldVis"}
    assert client.get(f"/api/v1/projects/{project.id}/requirements/{hidden.id}/").status_code == 404
    assert (
        client.get(f"/api/v1/projects/{project.id}/requirements/{on_hold_hidden.id}/").status_code
        == 404
    )
    assert (
        client.get(f"/api/v1/projects/{project.id}/requirements/{on_hold_visible.id}/").status_code
        == 200
    )
    assert (
        client.get(f"/api/v1/projects/{project.id}/requirements/{visible.id}/").status_code == 200
    )


@pytest.mark.django_db
def test_s05_dashboard_external_reduction():
    owner = make_user("owner@example.com")
    project = make_project(owner)
    external = _external(project, Role.VIEWER)
    make_requirement(project, name="Hidden", status="to_research")
    make_requirement(project, name="Visible", status="approved")
    client = client_for(external)
    resp = client.get(f"/api/v1/projects/{project.id}/dashboard/")
    assert resp.status_code == 200, resp.content
    data = resp.json()
    assert data["by_status"]["approved"] == 1
    assert data["by_status"]["to_research"] == 0
    assert "recent_audit_events" not in data


@pytest.mark.django_db
def test_s15_xss_payloads_inert_as_json_text():
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    payload = "<script>alert(1)</script>"
    room_resp = post(
        client,
        f"/api/v1/projects/{project.id}/rooms/",
        {
            "name": payload,
            "room_type": "kitchen",
            "level": "<b>x</b>",
            "description": payload,
            "internal_notes": payload,
        },
    )
    assert room_resp.status_code == 201, room_resp.content
    assert room_resp.json()["name"] == payload
    assert "text/html" not in room_resp.headers.get("Content-Type", "")
    cat = first_category(project)
    req_resp = post(
        client,
        f"/api/v1/projects/{project.id}/requirements/",
        {
            "category": str(cat.id),
            "name": payload,
            "description": payload,
            "internal_notes": payload,
            "quantity": "1",
        },
    )
    assert req_resp.status_code == 201, req_resp.content
    assert req_resp.json()["name"] == payload
    trans = post(
        client,
        f"/api/v1/projects/{project.id}/requirements/{req_resp.json()['id']}/transition/",
        {"to": "researching", "reason": payload},
    )
    assert trans.status_code == 200, trans.content
    event = Requirement.objects.get(id=req_resp.json()["id"]).status_events.first()
    assert event.reason == payload
