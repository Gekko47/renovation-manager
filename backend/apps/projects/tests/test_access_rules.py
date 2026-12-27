"""R6 project access rules (ADR 0067): archived projects and required MFA."""

from typing import Any

import pytest
from django.core.cache import cache
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.accounts.tests.helpers import PASSWORD, post
from apps.audit.models import AuditEvent
from apps.projects.models import Membership, Role
from apps.projects.tests.helpers import (
    add_member,
    anon_client,
    client_for,
    make_project,
    make_user,
    patch,
)


@pytest.fixture(autouse=True)
def _clear() -> Any:
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
@pytest.mark.parametrize("role", [Role.BUILDER, Role.VIEWER])
def test_archiving_closes_the_project_to_guests_until_restored(role: str) -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    guest = make_user("guest@example.com", can_create=False)
    editor = make_user("editor@example.com", can_create=False)
    member = add_member(project, guest, role, can_view_prices=True)
    add_member(project, editor, Role.EDITOR)
    base = f"/api/v1/projects/{project.id}/"
    guest_client, owner_client = client_for(guest), client_for(owner)
    assert guest_client.get(base).status_code == 200

    assert post(owner_client, f"{base}archive/", {}).status_code == 200
    for path in (base, f"{base}rooms/", f"{base}members/", f"{base}dashboard/"):
        assert guest_client.get(path).status_code == 404, path
    assert guest_client.get("/api/v1/projects/").json()["count"] == 0
    assert client_for(editor).get(f"{base}rooms/").status_code == 200
    # Nothing was deleted or revoked.
    member.refresh_from_db()
    assert member.revoked_at is None

    assert post(owner_client, f"{base}restore/", {}).status_code == 200
    assert guest_client.get(f"{base}rooms/").status_code == 200
    assert guest_client.get("/api/v1/projects/").json()["count"] == 1


@pytest.mark.django_db
def test_invited_person_must_set_up_mfa_for_this_project_only() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    owner_client = client_for(owner)
    invited = post(
        owner_client,
        f"/api/v1/projects/{project.id}/invitations/",
        {"email": "sam@example.com", "role": "builder", "require_mfa": True},  # type: ignore[dict-item]
    )
    assert invited.status_code == 201, invited.content
    token = invited.json()["invitation_token"]
    visitor = anon_client()
    assert visitor.get(f"/api/v1/invitations/{token}/").json()["require_mfa"] is True
    accepted = post(
        visitor,
        f"/api/v1/invitations/{token}/accept/",
        {"display_name": "Sam", "password": PASSWORD},
    )
    assert accepted.status_code == 201, accepted.content
    member = Membership.objects.get(project=project, role=Role.BUILDER)
    assert member.require_mfa is True
    # Guests are not told who else must use it.
    assert "require_mfa" not in accepted.json()

    other = make_project(owner, "Other house")
    add_member(other, member.user, Role.BUILDER)
    client = client_for(member.user)
    for path in ("", "rooms/", "dashboard/"):
        blocked = client.get(f"/api/v1/projects/{project.id}/{path}")
        assert blocked.status_code == 403
        assert blocked.json()["error"]["code"] == "mfa_setup_required"
    assert client.get(f"/api/v1/projects/{other.id}/rooms/").status_code == 200

    TOTPDevice.objects.create(user=member.user, name="totp", confirmed=True)
    assert client.get(f"/api/v1/projects/{project.id}/rooms/").status_code == 200


@pytest.mark.django_db
def test_owner_can_change_the_mfa_requirement_and_it_is_audited() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    editor = make_user("editor@example.com", can_create=False)
    member = add_member(project, editor, Role.EDITOR)
    url = f"/api/v1/projects/{project.id}/members/{member.id}/"
    assert patch(client_for(editor), url, {"require_mfa": False}).status_code == 403
    resp = patch(client_for(owner), url, {"require_mfa": True})
    assert resp.status_code == 200
    assert resp.json()["require_mfa"] is True
    event = AuditEvent.objects.get(event_type="membership.flags_changed")
    assert event.metadata == {"require_mfa": True}
    assert client_for(editor).get(f"/api/v1/projects/{project.id}/").status_code == 403
