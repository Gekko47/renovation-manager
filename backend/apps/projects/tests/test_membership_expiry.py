"""Phase 12: expiry noting task + last-owner expiry invariant (ADR 0025)."""

from datetime import timedelta
from typing import Any

import pytest
from django.core.cache import cache
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.projects import services
from apps.projects.models import Membership, Role
from apps.projects.tasks import note_expired_memberships
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user, patch


@pytest.fixture(autouse=True)
def _clear() -> Any:
    cache.clear()
    yield
    cache.clear()


def _expired(membership: Membership, *, days: int = 1) -> None:
    Membership.objects.filter(id=membership.id).update(
        expires_at=timezone.now() - timedelta(days=days)
    )


@pytest.mark.django_db
def test_task_notes_expired_membership_once_with_audit() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    builder = make_user("builder@example.com")
    bm = add_member(project, builder, Role.BUILDER)
    _expired(bm)
    assert note_expired_memberships() == 1
    bm.refresh_from_db()
    assert bm.expired_noted_at is not None
    events = AuditEvent.objects.filter(
        project_id=project.id, event_type="membership.expired_noted", target_id=bm.id
    )
    assert events.count() == 1
    first = events.first()
    assert first is not None and first.actor is None  # system event
    # Idempotent: second run notes nothing, no second audit row.
    assert note_expired_memberships() == 0
    assert (
        AuditEvent.objects.filter(
            project_id=project.id, event_type="membership.expired_noted"
        ).count()
        == 1
    )


@pytest.mark.django_db
def test_task_skips_revoked_future_and_active_memberships() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    revoked = add_member(project, make_user("r@example.com"), Role.BUILDER)
    _expired(revoked)
    Membership.objects.filter(id=revoked.id).update(revoked_at=timezone.now())
    future = add_member(project, make_user("f@example.com"), Role.BUILDER)
    Membership.objects.filter(id=future.id).update(expires_at=timezone.now() + timedelta(days=1))
    add_member(project, make_user("a@example.com"), Role.BUILDER)
    assert note_expired_memberships() == 0
    assert not AuditEvent.objects.filter(event_type="membership.expired_noted").exists()


@pytest.mark.django_db
def test_service_rechecks_and_handles_missing_id() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    bm = add_member(project, make_user("b@example.com"), Role.BUILDER)
    assert services.note_expired_membership(bm.id) is False  # not expired yet
    _expired(bm)
    assert services.note_expired_membership(bm.id) is True
    assert services.note_expired_membership(bm.id) is False  # already noted
    assert services.note_expired_membership("00000000-0000-0000-0000-000000000000") is False


@pytest.mark.django_db
def test_reextending_expiry_clears_marker_and_renotes() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    bm = add_member(project, make_user("b@example.com"), Role.BUILDER)
    _expired(bm)
    assert note_expired_memberships() == 1
    client = client_for(owner)
    future = (timezone.now() + timedelta(days=30)).isoformat()
    resp = patch(client, f"/api/v1/projects/{project.id}/members/{bm.id}/", {"expires_at": future})
    assert resp.status_code == 200, resp.content
    bm.refresh_from_db()
    assert bm.expired_noted_at is None
    _expired(bm)
    assert note_expired_memberships() == 1
    assert (
        AuditEvent.objects.filter(
            project_id=project.id, event_type="membership.expired_noted"
        ).count()
        == 2
    )


@pytest.mark.django_db
def test_sole_owner_future_expiry_rejected() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    own = Membership.objects.get(project=project, user=owner)
    client = client_for(owner)
    future = (timezone.now() + timedelta(days=30)).isoformat()
    resp = patch(client, f"/api/v1/projects/{project.id}/members/{own.id}/", {"expires_at": future})
    assert resp.status_code == 409, resp.content
    own.refresh_from_db()
    assert own.expires_at is None


@pytest.mark.django_db
def test_owner_expiry_allowed_with_other_non_expiring_owner() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    second = make_user("second@example.com")
    add_member(project, second, Role.OWNER)
    own = Membership.objects.get(project=project, user=owner)
    client = client_for(owner)
    future = (timezone.now() + timedelta(days=30)).isoformat()
    resp = patch(client, f"/api/v1/projects/{project.id}/members/{own.id}/", {"expires_at": future})
    assert resp.status_code == 200, resp.content


@pytest.mark.django_db
def test_staggered_owner_expiries_cannot_orphan_project() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    second = make_user("second@example.com")
    second_m = add_member(project, second, Role.OWNER)
    own = Membership.objects.get(project=project, user=owner)
    client = client_for(owner)
    # A gets a finite expiry (B is non-expiring) -> allowed.
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/members/{own.id}/",
        {"expires_at": (timezone.now() + timedelta(days=30)).isoformat()},
    )
    assert resp.status_code == 200, resp.content
    # B getting a finite expiry now would leave no non-expiring owner -> 409.
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/members/{second_m.id}/",
        {"expires_at": (timezone.now() + timedelta(days=10)).isoformat()},
    )
    assert resp.status_code == 409, resp.content
    # Demoting B (the last non-expiring owner) -> 409.
    resp = patch(
        client, f"/api/v1/projects/{project.id}/members/{second_m.id}/", {"role": "editor"}
    )
    assert resp.status_code == 409, resp.content
    second_m.refresh_from_db()
    assert second_m.role == Role.OWNER and second_m.expires_at is None


@pytest.mark.django_db
def test_expired_membership_denied_next_request_s10() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    bm = add_member(project, make_user("b@example.com"), Role.BUILDER)
    client = client_for(bm.user)
    assert client.get(f"/api/v1/projects/{project.id}/").status_code == 200
    _expired(bm)
    assert client.get(f"/api/v1/projects/{project.id}/").status_code == 404
