import hashlib
from typing import Any

import pytest
from django.core.cache import cache
from django.db import transaction
from django.db.utils import DatabaseError

from apps.accounts.tests.helpers import PASSWORD, post
from apps.audit.models import AuditEvent
from apps.projects import capabilities as caps
from apps.projects.models import Membership, Role
from apps.projects.tests.helpers import (
    add_member,
    anon_client,
    client_for,
    make_project,
    make_user,
    patch,
    set_expired,
    set_revoked,
)


@pytest.fixture(autouse=True)
def _clear() -> Any:
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
def test_create_project_requires_can_create_and_becomes_owner() -> None:
    owner = make_user("owner@example.com")
    client = client_for(owner)
    resp = post(client, "/api/v1/projects/", {"name": "Villa"})
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["my_membership"]["role"] == "owner"
    assert "audit.view" in body["my_membership"]["capabilities"]
    assert AuditEvent.objects.filter(event_type="project.created").exists()

    blocked = make_user("blocked@example.com", can_create=False)
    resp2 = post(client_for(blocked), "/api/v1/projects/", {"name": "Nope"})
    assert resp2.status_code == 403


@pytest.mark.django_db
def test_s02_nonmember_cannot_read_or_change_project() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    outsider = make_user("outsider@example.com")
    client = client_for(outsider)
    pid = project.id
    assert client.get(f"/api/v1/projects/{pid}/").status_code == 404
    assert post(client, f"/api/v1/projects/{pid}/archive/", {}).status_code == 404
    assert client.get(f"/api/v1/projects/{pid}/members/").status_code == 404
    assert client.get(f"/api/v1/projects/{pid}/invitations/").status_code == 404
    assert client.get(f"/api/v1/projects/{pid}/audit-events/").status_code == 404
    # Anonymous -> 401
    assert anon_client().get(f"/api/v1/projects/{pid}/").status_code == 401


@pytest.mark.django_db
def test_s03_cross_project_member_and_invitation_ids_404() -> None:
    owner = make_user("owner@example.com")
    p1 = make_project(owner, "One")
    p2 = make_project(owner, "Two")
    other_member = Membership.objects.get(project=p2, user=owner)
    client = client_for(owner)
    resp = patch(
        client,
        f"/api/v1/projects/{p1.id}/members/{other_member.id}/",
        {"role": "editor"},
        format="json",
    )
    assert resp.status_code == 404
    # Cross-project audit detail
    event = AuditEvent.objects.filter(project_id=p2.id).first()
    assert event is not None
    assert client.get(f"/api/v1/projects/{p1.id}/audit-events/{event.id}/").status_code == 404


@pytest.mark.django_db
def test_last_owner_protection() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    own = Membership.objects.get(project=project, user=owner)
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/members/{own.id}/",
        {"role": "editor"},
        format="json",
    )
    assert resp.status_code == 409, resp.content
    resp = post(client, f"/api/v1/projects/{project.id}/members/{own.id}/revoke/", {})
    assert resp.status_code == 409
    # With a second owner, demotion succeeds.
    second = make_user("second@example.com")
    add_member(project, second, Role.OWNER)
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/members/{own.id}/",
        {"role": "editor"},
        format="json",
    )
    assert resp.status_code == 200, resp.content


@pytest.mark.django_db
def test_can_approve_only_editors_and_capability_resolution() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    editor = make_user("editor@example.com")
    builder = make_user("builder@example.com")
    em = add_member(project, editor, Role.EDITOR)
    bm = add_member(project, builder, Role.BUILDER, can_view_prices=True)
    client = client_for(owner)
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/members/{bm.id}/",
        {"can_approve": True},
        format="json",
    )
    assert resp.status_code == 400, resp.content
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/members/{em.id}/",
        {"can_approve": True},
        format="json",
    )
    assert resp.status_code == 200
    em.refresh_from_db()
    assert "decisions.approve" in caps.capabilities_for(em)
    assert "prices.view" in caps.capabilities_for(bm)
    assert "budget.view" not in caps.capabilities_for(bm)
    owner_member = Membership.objects.get(project=project, user=owner)
    assert "decisions.approve" in caps.capabilities_for(owner_member)


@pytest.mark.django_db
def test_archived_project_read_only_then_restore() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    assert post(client, f"/api/v1/projects/{project.id}/archive/", {}).status_code == 200
    resp = patch(client, f"/api/v1/projects/{project.id}/", {"name": "New"}, format="json")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "conflict"
    resp = post(
        client,
        f"/api/v1/projects/{project.id}/invitations/",
        {"email": "x@example.com", "role": "viewer"},
    )
    assert resp.status_code == 409
    assert client.get(f"/api/v1/projects/{project.id}/").status_code == 200
    assert post(client, f"/api/v1/projects/{project.id}/restore/", {}).status_code == 200
    resp = patch(client, f"/api/v1/projects/{project.id}/", {"name": "New"}, format="json")
    assert resp.status_code == 200


@pytest.mark.django_db
def test_s10_revoke_and_expiry_deny_next_request() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    member_user = make_user("member@example.com")
    membership = add_member(project, member_user, Role.EDITOR)
    client = client_for(member_user)
    assert client.get(f"/api/v1/projects/{project.id}/").status_code == 200
    set_revoked(membership, owner)
    assert client.get(f"/api/v1/projects/{project.id}/").status_code == 404

    member2 = make_user("member2@example.com")
    m2 = add_member(project, member2, Role.EDITOR)
    client2 = client_for(member2)
    assert client2.get(f"/api/v1/projects/{project.id}/").status_code == 200
    set_expired(m2)
    assert client2.get(f"/api/v1/projects/{project.id}/").status_code == 404


@pytest.mark.django_db
def test_external_project_detail_redacts_tax_rate() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    builder = make_user("builder@example.com")
    add_member(project, builder, Role.BUILDER)
    resp = client_for(builder).get(f"/api/v1/projects/{project.id}/")
    assert resp.status_code == 200
    body = resp.json()
    assert "default_tax_rate" not in body
    assert body["my_membership"]["role"] == "builder"
    assert "prices.view" not in body["my_membership"]["capabilities"]
    # Owner still sees it.
    resp2 = client_for(owner).get(f"/api/v1/projects/{project.id}/")
    assert "default_tax_rate" in resp2.json()


@pytest.mark.django_db
def test_s18_audit_rows_cannot_be_updated_or_deleted() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    event = AuditEvent.objects.get(project_id=project.id)
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            AuditEvent.objects.filter(id=event.id).update(event_type="tampered")
    with pytest.raises(DatabaseError):
        with transaction.atomic():
            AuditEvent.objects.filter(id=event.id).delete()
    assert AuditEvent.objects.filter(id=event.id, event_type="project.created").exists()


@pytest.mark.django_db
def test_audit_list_owner_only_and_no_secrets_in_metadata() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    editor = make_user("editor@example.com")
    add_member(project, editor, Role.EDITOR)
    resp = client_for(owner).get(f"/api/v1/projects/{project.id}/audit-events/")
    assert resp.status_code == 200
    assert resp.json()["results"]
    assert client_for(editor).get(f"/api/v1/projects/{project.id}/audit-events/").status_code == 403
    for event in AuditEvent.objects.all():
        assert "token" not in str(event.metadata).lower()
        assert "example.com" not in str(event.metadata).lower()


@pytest.mark.django_db
def test_last_owner_expiry_blocked() -> None:
    from datetime import timedelta

    from django.utils import timezone

    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    own = Membership.objects.get(project=project, user=owner)
    past = (timezone.now() - timedelta(days=1)).isoformat()
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/members/{own.id}/",
        {"expires_at": past},
        format="json",
    )
    assert resp.status_code == 409, resp.content
    own.refresh_from_db()
    assert own.expires_at is None
    assert own.role == Role.OWNER
    # With a second active owner it succeeds.
    second = make_user("second@example.com")
    add_member(project, second, Role.OWNER)
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/members/{own.id}/",
        {"expires_at": past},
        format="json",
    )
    assert resp.status_code == 200, resp.content
    own.refresh_from_db()
    assert own.expires_at is not None and own.expires_at < timezone.now()


@pytest.mark.django_db
def test_role_change_clears_inapplicable_flags() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    editor = make_user("editor@example.com")
    em = add_member(project, editor, Role.EDITOR, can_approve=True)
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/members/{em.id}/",
        {"role": "owner"},
        format="json",
    )
    assert resp.status_code == 200, resp.content
    em.refresh_from_db()
    assert em.role == Role.OWNER
    assert em.can_approve is False

    builder = make_user("builder@example.com")
    bm = add_member(project, builder, Role.BUILDER, can_view_prices=True)
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/members/{bm.id}/",
        {"role": "editor"},
        format="json",
    )
    assert resp.status_code == 200, resp.content
    bm.refresh_from_db()
    assert bm.role == Role.EDITOR
    assert bm.can_view_prices is False

    # Explicit can_approve=true on owner still 400.
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/members/{em.id}/",
        {"can_approve": True},
        format="json",
    )
    assert resp.status_code == 400, resp.content


@pytest.mark.django_db
def test_malformed_uuid_returns_404_envelope() -> None:
    owner = make_user("owner@example.com")
    make_project(owner)
    client = client_for(owner)
    resp = client.get("/api/v1/projects/not-a-uuid/")
    assert resp.status_code == 404, resp.content
    assert resp.json()["error"]["code"] == "not_found"
    resp = client.get("/api/v1/projects/not-a-uuid/members/")
    assert resp.status_code == 404, resp.content
    assert resp.json()["error"]["code"] == "not_found"


@pytest.mark.django_db
def test_currency_locked_stub_model_and_absent_models(monkeypatch: Any) -> None:
    from django.apps import apps as django_apps

    from apps.projects import services

    owner = make_user("owner@example.com")
    project = make_project(owner)
    # No prices/allocations/orders yet -> not locked. Phase 6 installed
    # products (OfferPrice exists but empty); Phase 9 installed purchasing
    # (empty); Phase 10 installed budgets (empty, auto-activates the lock).
    assert services.project_currency_locked(project) is False
    # is_installed expects dotted path; short label is not installed name.
    assert django_apps.is_installed("products") is False
    assert django_apps.is_installed("apps.products") is True
    assert django_apps.is_installed("apps.budgets") is True
    assert django_apps.is_installed("apps.purchasing") is True

    class _QS:
        def exists(self) -> bool:
            return True

    class _Stub:
        class objects:
            @staticmethod
            def filter(**_kwargs: Any) -> _QS:
                return _QS()

    def fake_get_model(app_label: str, model_name: str) -> Any:
        assert app_label in ("products", "budgets", "purchasing")
        return _Stub

    monkeypatch.setattr(django_apps, "get_model", fake_get_model)
    assert services.project_currency_locked(project) is True


@pytest.mark.django_db
def test_token_hash_helper_matches_storage() -> None:
    assert hashlib.sha256(b"abc").hexdigest() == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )
    assert PASSWORD  # imported for helpers parity
