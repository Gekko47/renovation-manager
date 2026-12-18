import hashlib
import logging
from datetime import timedelta
from typing import Any
from unittest import mock

import pytest
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.accounts.tests.helpers import PASSWORD, csrf_client, post
from apps.projects.models import Invitation, Membership, Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user


@pytest.fixture(autouse=True)
def _clear() -> Any:
    cache.clear()
    yield
    cache.clear()


def _invite(client: Any, pid: Any, email: str, role: str = "builder", **extra: Any) -> Any:
    return post(
        client,
        f"/api/v1/projects/{pid}/invitations/",
        {"email": email, "role": role, **extra},
    )


@pytest.mark.django_db
def test_invitation_token_shown_once_hashed_and_not_in_list() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    resp = _invite(client, project.id, "Builder@Example.com")
    assert resp.status_code == 201, resp.content
    body = resp.json()
    plain = body["invitation_token"]
    assert plain
    invitation = Invitation.objects.get(id=body["id"])
    assert invitation.email == "builder@example.com"
    assert invitation.token_hash == hashlib.sha256(plain.encode()).hexdigest()
    assert invitation.token_hash != plain
    listing = client.get(f"/api/v1/projects/{project.id}/invitations/")
    assert listing.status_code == 200
    assert plain.encode() not in listing.content
    assert invitation.token_hash.encode() not in listing.content
    assert b"invitation_token" not in listing.content


@pytest.mark.django_db
def test_s09_preview_masked_and_single_use_accept_new_user() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    plain = _invite(client, project.id, "newbuilder@example.com").json()["invitation_token"]

    anon = csrf_client()
    preview = anon.get(f"/api/v1/invitations/{plain}/")
    assert preview.status_code == 200, preview.content
    data = preview.json()
    assert data["project_name"] == "House"
    assert data["role"] == "builder"
    assert data["masked_email"].startswith("n***@")
    assert plain not in preview.content.decode()

    resp = post(
        anon,
        f"/api/v1/invitations/{plain}/accept/",
        {"display_name": "New Builder", "password": PASSWORD},
    )
    assert resp.status_code == 201, resp.content
    user = User.objects.get(email="newbuilder@example.com")
    assert user.can_create_projects is False
    assert Membership.objects.filter(project=project, user=user, role=Role.BUILDER).exists()
    # Single-use: second accept fails.
    anon2 = csrf_client()
    resp2 = post(
        anon2,
        f"/api/v1/invitations/{plain}/accept/",
        {"display_name": "Again", "password": PASSWORD},
    )
    assert resp2.status_code == 400


@pytest.mark.django_db
def test_s09_expired_and_revoked_tokens_fail() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    plain1 = _invite(client, project.id, "a@example.com").json()["invitation_token"]
    inv1 = Invitation.objects.get(token_hash=hashlib.sha256(plain1.encode()).hexdigest())
    Invitation.objects.filter(id=inv1.id).update(expires_at=timezone.now() - timedelta(days=1))
    assert csrf_client().get(f"/api/v1/invitations/{plain1}/").status_code == 400

    plain2 = _invite(client, project.id, "b@example.com").json()["invitation_token"]
    inv2 = Invitation.objects.get(token_hash=hashlib.sha256(plain2.encode()).hexdigest())
    resp = post(client, f"/api/v1/projects/{project.id}/invitations/{inv2.id}/revoke/", {})
    assert resp.status_code == 200
    assert csrf_client().get(f"/api/v1/invitations/{plain2}/").status_code == 400


@pytest.mark.django_db
def test_duplicate_invitation_revokes_prior_pending() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    first = _invite(client, project.id, "dup@example.com").json()["invitation_token"]
    second = _invite(client, project.id, "dup@example.com").json()["invitation_token"]
    assert csrf_client().get(f"/api/v1/invitations/{first}/").status_code == 400
    assert csrf_client().get(f"/api/v1/invitations/{second}/").status_code == 200


@pytest.mark.django_db
def test_accept_existing_user_requires_matching_login() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    existing = make_user("existing@example.com", can_create=False)
    other = make_user("other@example.com", can_create=False)
    plain = _invite(client_for(owner), project.id, "existing@example.com", role="editor").json()[
        "invitation_token"
    ]
    # Not logged in -> 401
    resp = post(csrf_client(), f"/api/v1/invitations/{plain}/accept/", {})
    assert resp.status_code == 401, resp.content
    # Wrong email logged in -> 403
    resp = post(client_for(other), f"/api/v1/invitations/{plain}/accept/", {})
    assert resp.status_code == 403
    # Correct login -> 201
    resp = post(client_for(existing), f"/api/v1/invitations/{plain}/accept/", {})
    assert resp.status_code == 201, resp.content
    assert Membership.objects.filter(project=project, user=existing, role=Role.EDITOR).exists()


@pytest.mark.django_db
def test_s06_accept_requires_csrf() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    plain = _invite(client_for(owner), project.id, "csrf@example.com").json()["invitation_token"]
    client = APIClient(enforce_csrf_checks=True)
    resp = client.post(
        f"/api/v1/invitations/{plain}/accept/",
        {"display_name": "X", "password": PASSWORD},
        format="json",
    )
    assert resp.status_code == 403
    assert not User.objects.filter(email="csrf@example.com").exists()


@pytest.mark.django_db
def test_accept_when_already_member_conflicts() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    existing = make_user("member@example.com", can_create=False)
    add_member(project, existing, Role.VIEWER)
    plain = _invite(client_for(owner), project.id, "member@example.com").json()["invitation_token"]
    resp = post(client_for(existing), f"/api/v1/invitations/{plain}/accept/", {})
    assert resp.status_code == 409


@pytest.mark.django_db
def test_invitation_email_sent_only_on_commit(
    django_capture_on_commit_callbacks: Any,
) -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    with override_settings(EMAIL_CONFIGURED=True):
        with mock.patch("apps.projects.tasks.send_invitation_email.delay") as delay:
            with django_capture_on_commit_callbacks(execute=False) as callbacks:
                resp = _invite(client, project.id, "commit@example.com")
            assert resp.status_code == 201, resp.content
            assert delay.call_count == 0
            assert callbacks
            for cb in callbacks:
                cb()
            assert delay.call_count == 1
            args = delay.call_args.args
            # Id-only payload: the plain token is never queued (ADR 0046).
            assert args == (str(resp.json()["id"]),)
            assert "invitation_token" not in delay.call_args.kwargs


@pytest.mark.django_db
def test_invitation_email_failure_does_not_roll_back(
    django_capture_on_commit_callbacks: Any,
) -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    with override_settings(EMAIL_CONFIGURED=True):
        with mock.patch(
            "apps.projects.tasks.send_invitation_email.delay",
            side_effect=RuntimeError("broker down"),
        ):
            with django_capture_on_commit_callbacks(execute=True):
                resp = _invite(client, project.id, "fail@example.com")
            assert resp.status_code == 201, resp.content
    assert Invitation.objects.filter(email="fail@example.com").exists()


@pytest.mark.django_db
def test_invitation_accept_throttled_after_10_bad(
    caplog: Any,
) -> None:
    cache.clear()
    anon = csrf_client()
    bad_token = "bad-token-value-for-throttle"
    statuses = []
    for _ in range(11):
        resp = post(
            anon,
            f"/api/v1/invitations/{bad_token}/accept/",
            {"display_name": "X", "password": PASSWORD},
        )
        statuses.append(resp.status_code)
    assert statuses[:10] == [400] * 10, statuses
    assert statuses[10] == 429, statuses
    # 11th response is throttled envelope
    resp = post(
        anon,
        f"/api/v1/invitations/{bad_token}/accept/",
        {"display_name": "X", "password": PASSWORD},
    )
    assert resp.status_code == 429
    assert resp.json()["error"]["code"] == "throttled"


@pytest.mark.django_db
def test_invitation_token_never_logged(caplog: Any) -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    plain = _invite(client_for(owner), project.id, "logcheck@example.com").json()[
        "invitation_token"
    ]
    token_hash = hashlib.sha256(plain.encode()).hexdigest()
    with caplog.at_level(logging.DEBUG):
        anon = csrf_client()
        assert anon.get(f"/api/v1/invitations/{plain}/").status_code == 200
        assert anon.get("/api/v1/invitations/not-a-real-token/").status_code == 400
        resp = post(
            anon,
            "/api/v1/invitations/not-a-real-token/accept/",
            {"display_name": "X", "password": PASSWORD},
        )
        assert resp.status_code == 400
    # App loggers must never emit the token/hash. Django's framework
    # ``django.request`` logger records the request path itself and is
    # governed by logging config, not app code, so exclude it here.
    logged = "\n".join(
        record.getMessage()
        for record in caplog.records
        if not record.name.startswith("django.request")
    )
    assert plain not in logged
    assert token_hash not in logged
    assert "not-a-real-token" not in logged


@pytest.mark.django_db
def test_invitation_flags_validation() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    resp = _invite(client, project.id, "f@example.com", role="builder", can_approve=True)
    assert resp.status_code == 400
    resp = _invite(client, project.id, "f@example.com", role="editor", can_approve=True)
    assert resp.status_code == 201, resp.content
    assert resp.json()["can_approve"] is True


@pytest.mark.django_db
def test_invitation_legacy_blank_nonce_rejected_preview_and_accept() -> None:
    owner = make_user("owner-legacy@example.com")
    project = make_project(owner)
    created = _invite(client_for(owner), project.id, "legacy@example.com")
    plain = created.json()["invitation_token"]
    invitation = Invitation.objects.get(id=created.json()["id"])
    Invitation.objects.filter(pk=invitation.pk).update(token_nonce="")
    anon = csrf_client()
    assert anon.get(f"/api/v1/invitations/{plain}/").status_code == 400
    resp = post(
        anon,
        f"/api/v1/invitations/{plain}/accept/",
        {"display_name": "Legacy", "password": PASSWORD},
    )
    assert resp.status_code == 400
    assert not User.objects.filter(email="legacy@example.com").exists()
    from apps.projects.tasks import send_invitation_email

    assert send_invitation_email.delay(str(invitation.id)) is False


@pytest.mark.django_db
def test_invitation_rotated_secret_key_invalidates_pending_link() -> None:
    owner = make_user("owner-rotate@example.com")
    project = make_project(owner)
    created = _invite(client_for(owner), project.id, "rotate@example.com")
    plain = created.json()["invitation_token"]
    invitation = Invitation.objects.get(id=created.json()["id"])
    from apps.projects.tasks import send_invitation_email

    assert send_invitation_email.delay(str(invitation.id)) is True
    with override_settings(SECRET_KEY="rotated-invite-secret-" + "z" * 40):
        anon = csrf_client()
        assert anon.get(f"/api/v1/invitations/{plain}/").status_code == 400
        resp = post(
            anon,
            f"/api/v1/invitations/{plain}/accept/",
            {"display_name": "Rotated", "password": PASSWORD},
        )
        assert resp.status_code == 400
        assert send_invitation_email.delay(str(invitation.id)) is False
    # Original key remains usable and was not consumed by rejected attempts.
    assert csrf_client().get(f"/api/v1/invitations/{plain}/").status_code == 200
    ok = post(
        csrf_client(),
        f"/api/v1/invitations/{plain}/accept/",
        {"display_name": "Original", "password": PASSWORD},
    )
    assert ok.status_code == 201, ok.content


@pytest.mark.django_db
def test_invitation_tampered_nonce_or_hash_rejected() -> None:
    owner = make_user("owner-tamper@example.com")
    project = make_project(owner)
    created = _invite(client_for(owner), project.id, "tamper@example.com")
    plain = created.json()["invitation_token"]
    invitation = Invitation.objects.get(id=created.json()["id"])
    original_nonce = invitation.token_nonce
    from apps.projects.tasks import send_invitation_email

    Invitation.objects.filter(pk=invitation.pk).update(token_nonce="tampered-nonce")
    anon = csrf_client()
    assert anon.get(f"/api/v1/invitations/{plain}/").status_code == 400
    resp = post(
        anon,
        f"/api/v1/invitations/{plain}/accept/",
        {"display_name": "Tamper", "password": PASSWORD},
    )
    assert resp.status_code == 400
    assert send_invitation_email.delay(str(invitation.id)) is False

    Invitation.objects.filter(pk=invitation.pk).update(
        token_nonce=original_nonce,
        token_hash=hashlib.sha256(b"different-invite-token").hexdigest(),
    )
    assert csrf_client().get(f"/api/v1/invitations/{plain}/").status_code == 400
    assert send_invitation_email.delay(str(invitation.id)) is False
    assert not User.objects.filter(email="tamper@example.com").exists()
