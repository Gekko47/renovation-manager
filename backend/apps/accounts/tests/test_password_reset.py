import re
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone

from apps.accounts.models import PasswordResetToken, SecurityEvent, User
from apps.accounts.services import purge_expired
from apps.accounts.tests.helpers import NEW_PASSWORD, PASSWORD, csrf_client, login, post


@pytest.fixture(autouse=True)
def _clear_cache() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def user(db: Any) -> User:
    return User.objects.create_user(
        email="carol@example.com", display_name="Carol", password=PASSWORD
    )


def extract_token(email_body: Any) -> str:
    m = re.search(r"token=([A-Za-z0-9_\-]+)", email_body)
    assert m, email_body
    return m.group(1)


@pytest.mark.django_db
def test_reset_request_always_204_and_token_hashed(user: User) -> None:
    client = csrf_client()
    for email in ["carol@example.com", "ghost@example.com"]:
        cache.clear()
        r = post(client, "/api/v1/auth/password/reset/request/", {"email": email})
        assert r.status_code == 204
    assert len(mail.outbox) == 1
    token_obj = PasswordResetToken.objects.get(user=user)
    assert len(token_obj.token_hash) == 64
    plain = extract_token(mail.outbox[0].body)
    assert plain not in token_obj.token_hash
    import hashlib

    assert token_obj.token_hash == hashlib.sha256(plain.encode()).hexdigest()
    assert token_obj.expires_at > timezone.now()


@pytest.mark.django_db
def test_reset_confirm_single_use_supersede_and_epoch(user: User) -> None:
    client = csrf_client()
    post(client, "/api/v1/auth/password/reset/request/", {"email": "carol@example.com"})
    first = extract_token(mail.outbox[-1].body)
    post(client, "/api/v1/auth/password/reset/request/", {"email": "carol@example.com"})
    second = extract_token(mail.outbox[-1].body)
    assert first != second
    # Superseded first token fails.
    r1 = post(
        client,
        "/api/v1/auth/password/reset/confirm/",
        {"token": first, "new_password": NEW_PASSWORD},
    )
    assert r1.status_code == 400
    # Weak password fails without consuming token.
    rweak = post(
        client, "/api/v1/auth/password/reset/confirm/", {"token": second, "new_password": "short"}
    )
    assert rweak.status_code == 400
    ok = post(
        client,
        "/api/v1/auth/password/reset/confirm/",
        {"token": second, "new_password": NEW_PASSWORD},
    )
    assert ok.status_code == 204, ok.content
    # Single-use.
    again = post(
        client,
        "/api/v1/auth/password/reset/confirm/",
        {"token": second, "new_password": NEW_PASSWORD},
    )
    assert again.status_code == 400
    user.refresh_from_db()
    assert user.session_epoch == 1
    assert SecurityEvent.objects.filter(event_type="password_reset", user=user).exists()
    c2 = csrf_client()
    assert login(c2, "carol@example.com", PASSWORD).status_code == 401
    assert login(c2, "carol@example.com", NEW_PASSWORD).status_code == 200


@pytest.mark.django_db
def test_reset_expired_token_fails(user: User) -> None:
    client = csrf_client()
    post(client, "/api/v1/auth/password/reset/request/", {"email": "carol@example.com"})
    plain = extract_token(mail.outbox[-1].body)
    PasswordResetToken.objects.update(expires_at=timezone.now() - timedelta(hours=2))
    r = post(
        client,
        "/api/v1/auth/password/reset/confirm/",
        {"token": plain, "new_password": NEW_PASSWORD},
    )
    assert r.status_code == 400


@pytest.mark.django_db
def test_reset_email_disabled_operator_fallback_identical(user: User) -> None:
    client = csrf_client()
    with override_settings(EMAIL_CONFIGURED=False):
        r = post(client, "/api/v1/auth/password/reset/request/", {"email": "carol@example.com"})
        assert r.status_code == 204
        assert PasswordResetToken.objects.filter(user=user).count() == 0
        assert len(mail.outbox) == 0


@pytest.mark.django_db
def test_reset_request_throttle(user: User) -> None:
    client = csrf_client()
    for _ in range(5):
        assert (
            post(
                client, "/api/v1/auth/password/reset/request/", {"email": "carol@example.com"}
            ).status_code
            == 204
        )
    r = post(client, "/api/v1/auth/password/reset/request/", {"email": "carol@example.com"})
    assert r.status_code == 429
    assert "Retry-After" in r.headers


@pytest.mark.django_db
def test_purge_expired(user: User) -> None:
    old_event = SecurityEvent.objects.create(user=user, event_type="login_success", email_hash="x")
    SecurityEvent.objects.filter(pk=old_event.pk).update(
        created_at=timezone.now() - timedelta(days=181)
    )
    tok = PasswordResetToken.objects.create(
        user=user, token_hash="a" * 64, expires_at=timezone.now() - timedelta(days=8)
    )
    result = purge_expired()
    assert result["security_events"] >= 1
    assert not SecurityEvent.objects.filter(pk=old_event.pk).exists()
    assert not PasswordResetToken.objects.filter(pk=tok.pk).exists()
