"""Phase 12: expiry noting task + last-owner expiry invariant (ADR 0025)."""

import threading
from datetime import timedelta
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.tests.helpers import PASSWORD, csrf_client, post
from apps.audit.models import AuditEvent
from apps.projects import services
from apps.projects.models import Invitation, Membership, Project, Role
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


@pytest.mark.django_db
def test_revoke_last_non_expiring_owner_rejected() -> None:
    """MAJOR-3: revoking the last non-expiring owner is blocked (409)."""
    owner = make_user("owner@example.com")
    project = make_project(owner)
    second = make_user("second@example.com")
    second_m = add_member(project, second, Role.OWNER)
    own = Membership.objects.get(project=project, user=owner)
    client = client_for(owner)
    resp = patch(
        client,
        f"/api/v1/projects/{project.id}/members/{own.id}/",
        {"expires_at": (timezone.now() + timedelta(days=30)).isoformat()},
    )
    assert resp.status_code == 200, resp.content
    resp = post(client, f"/api/v1/projects/{project.id}/members/{second_m.id}/revoke/", {})
    assert resp.status_code == 409, resp.content
    second_m.refresh_from_db()
    assert second_m.revoked_at is None
    # Revoking the finite-expiry owner is allowed while the second owner stays.
    resp = post(client, f"/api/v1/projects/{project.id}/members/{own.id}/revoke/", {})
    assert resp.status_code == 200, resp.content


@pytest.mark.django_db
def test_accept_finite_owner_invitation_blocked_without_non_expiring_owner() -> None:
    """MAJOR-3: accepting a finite owner invitation needs a non-expiring owner."""
    owner = make_user("owner@example.com")
    project = make_project(owner)
    own = Membership.objects.get(project=project, user=owner)
    # Put the only existing owner on a finite expiry (bypassing the API guard
    # to construct the blocked state).
    Membership.objects.filter(id=own.id).update(expires_at=timezone.now() + timedelta(days=30))
    future = (timezone.now() + timedelta(days=10)).isoformat()
    resp = post(
        client_for(owner),
        f"/api/v1/projects/{project.id}/invitations/",
        {"email": "newowner@example.com", "role": "owner", "membership_expires_at": future},
    )
    assert resp.status_code == 201, resp.content
    plain = resp.json()["invitation_token"]
    invitation = Invitation.objects.get(id=resp.json()["id"])
    resp = post(
        csrf_client(),
        f"/api/v1/invitations/{plain}/accept/",
        {"display_name": "New Owner", "password": PASSWORD},
    )
    assert resp.status_code == 409, resp.content
    assert not User.objects.filter(email="newowner@example.com").exists()
    assert (
        not Membership.objects.filter(project=project, role=Role.OWNER).exclude(id=own.id).exists()
    )
    invitation.refresh_from_db()
    assert invitation.accepted_at is None


@pytest.mark.django_db
def test_accept_finite_owner_invitation_allowed_with_non_expiring_owner() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    future = (timezone.now() + timedelta(days=10)).isoformat()
    resp = post(
        client_for(owner),
        f"/api/v1/projects/{project.id}/invitations/",
        {"email": "newowner@example.com", "role": "owner", "membership_expires_at": future},
    )
    assert resp.status_code == 201, resp.content
    plain = resp.json()["invitation_token"]
    resp = post(
        csrf_client(),
        f"/api/v1/invitations/{plain}/accept/",
        {"display_name": "New Owner", "password": PASSWORD},
    )
    assert resp.status_code == 201, resp.content
    created = Membership.objects.get(
        project=project, user__email="newowner@example.com", role=Role.OWNER
    )
    assert created.expires_at is not None


def _change_in_thread(
    actor_id: Any,
    project_id: Any,
    target_id: Any,
    data: dict[str, Any],
    results: list[int],
    barrier: threading.Barrier,
) -> None:
    from django.db import connection as thread_connection

    try:
        barrier.wait(timeout=10)
        actor = User.objects.get(id=actor_id)
        project = Project.objects.get(id=project_id)
        target = Membership.objects.get(id=target_id)
        services.change_member(actor, project, target, data)
        results.append(200)
    except Exception as exc:  # noqa: BLE001 - recorded as its HTTP-ish code
        results.append(getattr(exc, "status_code", 500))
    finally:
        if thread_connection.vendor != "sqlite":
            thread_connection.close()


def _race_owner_change(
    project_id: Any,
    actor_id: Any,
    first: tuple[Any, dict[str, Any]],
    second: tuple[Any, dict[str, Any]],
) -> list[int]:
    results: list[int] = []
    barrier = threading.Barrier(2)
    threads = [
        threading.Thread(
            target=_change_in_thread,
            args=(actor_id, project_id, first[0], first[1], results, barrier),
        ),
        threading.Thread(
            target=_change_in_thread,
            args=(actor_id, project_id, second[0], second[1], results, barrier),
        ),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert not any(thread.is_alive() for thread in threads), results
    return results


@pytest.mark.django_db(transaction=True)
def test_s16_concurrent_owner_expiries_keep_non_expiring_owner() -> None:
    """MAJOR-1: two concurrent owner finite expiries cannot orphan the project.

    The project-row lock serializes the guard: one change commits and the
    second sees no remaining non-expiring owner and conflicts (409). Skipped
    on SQLite (no select_for_update); runs on PostgreSQL in CI.
    """
    if connection.vendor == "sqlite":
        pytest.skip(
            "row-lock serialization requires PostgreSQL (CI); SQLite has no select_for_update"
        )
    owner = make_user("owner@example.com")
    project = make_project(owner)
    second = make_user("second@example.com")
    second_m = add_member(project, second, Role.OWNER)
    own = Membership.objects.get(project=project, user=owner)
    # Service contract: expires_at is a datetime (serializer-parsed in views).
    results = _race_owner_change(
        project.id,
        owner.id,
        (own.id, {"expires_at": timezone.now() + timedelta(days=30)}),
        (second_m.id, {"expires_at": timezone.now() + timedelta(days=10)}),
    )
    assert sorted(results) == [200, 409], results
    assert Membership.objects.filter(
        project=project, role=Role.OWNER, revoked_at__isnull=True, expires_at__isnull=True
    ).exists(), "last non-expiring owner was lost"


@pytest.mark.django_db(transaction=True)
def test_s16_concurrent_owner_demote_and_expiry_keep_non_expiring_owner() -> None:
    if connection.vendor == "sqlite":
        pytest.skip(
            "row-lock serialization requires PostgreSQL (CI); SQLite has no select_for_update"
        )
    owner = make_user("owner@example.com")
    project = make_project(owner)
    second = make_user("second@example.com")
    second_m = add_member(project, second, Role.OWNER)
    own = Membership.objects.get(project=project, user=owner)
    results = _race_owner_change(
        project.id,
        owner.id,
        (own.id, {"role": "editor"}),
        (second_m.id, {"expires_at": timezone.now() + timedelta(days=10)}),
    )
    assert sorted(results) == [200, 409], results
    assert Membership.objects.filter(
        project=project, role=Role.OWNER, revoked_at__isnull=True, expires_at__isnull=True
    ).exists(), "last non-expiring owner was lost"
