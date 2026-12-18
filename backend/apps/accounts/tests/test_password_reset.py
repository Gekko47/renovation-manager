import logging
import re
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.accounts.models import PasswordResetToken, SecurityEvent, User
from apps.accounts.services import purge_expired
from apps.accounts.tests.helpers import (
    NEW_PASSWORD,
    PASSWORD,
    csrf_client,
    login,
    post,
    totp_code,
)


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


@pytest.mark.django_db
def test_s21_mfa_verify_secrets_not_in_logs_or_errors(
    user: User, caplog: pytest.LogCaptureFixture
) -> None:
    """D4: MFA verify path — submitted codes never in logs or error bodies."""
    c1 = csrf_client()
    assert login(c1, "carol@example.com").status_code == 200
    setup = post(c1, "/api/v1/auth/mfa/totp/setup/", {})
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    device = TOTPDevice.objects.get(user=user)
    confirm = post(c1, "/api/v1/auth/mfa/totp/confirm/", {"code": totp_code(device)})
    assert confirm.status_code == 200, confirm.content
    recovery_codes = confirm.json()["recovery_codes"]
    post(c1, "/api/v1/auth/logout/", {})
    # Wrong-code verify: neither the submitted code, nor the genuine code,
    # nor any recovery code / TOTP secret may appear in logs or the body.
    c2 = csrf_client()
    assert login(c2, "carol@example.com").json() == {"mfa_required": True}
    device = TOTPDevice.objects.get(user=user, confirmed=True)
    wrong_code = "987654"
    good_code = totp_code(device)
    with caplog.at_level(logging.DEBUG):
        bad = post(c2, "/api/v1/auth/mfa/verify/", {"code": wrong_code})
    assert bad.status_code == 401
    body = bad.content.decode()
    assert wrong_code not in body
    assert "987654" not in caplog.text
    assert good_code not in caplog.text
    assert secret not in caplog.text
    assert PASSWORD not in caplog.text
    for code in recovery_codes:
        assert code not in caplog.text
        assert code not in body
    # Successful verify with a recovery code: code + password stay out too.
    with caplog.at_level(logging.DEBUG):
        ok = post(c2, "/api/v1/auth/mfa/verify/", {"code": recovery_codes[0]})
    assert ok.status_code == 200, ok.content
    assert recovery_codes[0] not in caplog.text
    assert PASSWORD not in caplog.text
    assert recovery_codes[0] not in ok.content.decode()


@pytest.mark.django_db
def test_s21_password_reset_secrets_not_in_logs_or_errors(
    user: User, caplog: pytest.LogCaptureFixture
) -> None:
    """D4: reset request/confirm — passwords and plain token never logged
    nor echoed in error bodies (plain token lives only in the email)."""
    client = csrf_client()
    with caplog.at_level(logging.DEBUG):
        r_req = post(client, "/api/v1/auth/password/reset/request/", {"email": "carol@example.com"})
    assert r_req.status_code == 204
    assert len(mail.outbox) >= 1
    plain = extract_token(mail.outbox[-1].body)
    token_obj = PasswordResetToken.objects.get(user=user)
    assert plain not in token_obj.token_hash
    assert plain not in caplog.text
    assert plain not in r_req.content.decode()
    assert PASSWORD not in caplog.text
    # Failed confirm (weak password): new password + token must stay secret,
    # and the token must not be consumed (validators run first). (The
    # literal weak value "short" is not asserted absent from the body: the
    # validator message legitimately contains the word "short".)
    weak_pw = "weak-reset-password-9"
    with caplog.at_level(logging.DEBUG):
        r_bad = post(
            client,
            "/api/v1/auth/password/reset/confirm/",
            {"token": plain, "new_password": "short"},
        )
    assert r_bad.status_code == 400
    assert weak_pw not in r_bad.content.decode()
    assert plain not in r_bad.content.decode()
    assert plain not in caplog.text
    assert weak_pw not in caplog.text
    assert NEW_PASSWORD not in caplog.text
    # Successful confirm: new password must not appear in logs/body.
    with caplog.at_level(logging.DEBUG):
        r_ok = post(
            client,
            "/api/v1/auth/password/reset/confirm/",
            {"token": plain, "new_password": NEW_PASSWORD},
        )
    assert r_ok.status_code == 204, r_ok.content
    assert plain not in caplog.text
    assert NEW_PASSWORD not in caplog.text
    assert NEW_PASSWORD not in r_ok.content.decode()
    # Invalid-token confirm: submitted token value must not be echoed/logged.
    bogus = "bogus-reset-token-value-12345"
    with caplog.at_level(logging.DEBUG):
        r_inv = post(
            client,
            "/api/v1/auth/password/reset/confirm/",
            {"token": bogus, "new_password": NEW_PASSWORD},
        )
    assert r_inv.status_code == 400
    assert bogus not in r_inv.content.decode()
    assert bogus not in caplog.text
    assert NEW_PASSWORD not in r_inv.content.decode()


@pytest.mark.django_db
def test_reset_legacy_blank_nonce_rejected_at_consumption(user: User) -> None:
    client = csrf_client()
    post(client, "/api/v1/auth/password/reset/request/", {"email": "carol@example.com"})
    plain = extract_token(mail.outbox[-1].body)
    token = PasswordResetToken.objects.get(user=user)
    PasswordResetToken.objects.filter(pk=token.pk).update(token_nonce="")
    resp = post(
        client,
        "/api/v1/auth/password/reset/confirm/",
        {"token": plain, "new_password": NEW_PASSWORD},
    )
    assert resp.status_code == 400
    user.refresh_from_db()
    assert user.check_password(PASSWORD)
    from apps.accounts.tasks import send_email

    assert send_email.delay(str(token.id)) is False


@pytest.mark.django_db
def test_reset_rotated_secret_key_invalidates_pending_link(user: User) -> None:
    client = csrf_client()
    post(client, "/api/v1/auth/password/reset/request/", {"email": "carol@example.com"})
    plain = extract_token(mail.outbox[-1].body)
    token = PasswordResetToken.objects.get(user=user)
    from apps.accounts.tasks import send_email

    assert send_email.delay(str(token.id)) is True
    mail.outbox.clear()
    rotated = "rotated-secret-key-" + "k" * 50
    with override_settings(SECRET_KEY=rotated):
        resp = post(
            client,
            "/api/v1/auth/password/reset/confirm/",
            {"token": plain, "new_password": NEW_PASSWORD},
        )
        assert resp.status_code == 400
        assert send_email.delay(str(token.id)) is False
        assert len(mail.outbox) == 0
    # The original key still matches the row; the link was not consumed.
    ok = post(
        client,
        "/api/v1/auth/password/reset/confirm/",
        {"token": plain, "new_password": NEW_PASSWORD},
    )
    assert ok.status_code == 204


@pytest.mark.django_db
def test_reset_tampered_nonce_or_hash_rejected(user: User) -> None:
    import hashlib

    client = csrf_client()
    post(client, "/api/v1/auth/password/reset/request/", {"email": "carol@example.com"})
    plain = extract_token(mail.outbox[-1].body)
    token = PasswordResetToken.objects.get(user=user)
    original_nonce = token.token_nonce
    from apps.accounts.tasks import send_email

    PasswordResetToken.objects.filter(pk=token.pk).update(token_nonce="tampered-nonce")
    resp = post(
        client,
        "/api/v1/auth/password/reset/confirm/",
        {"token": plain, "new_password": NEW_PASSWORD},
    )
    assert resp.status_code == 400
    assert send_email.delay(str(token.id)) is False

    PasswordResetToken.objects.filter(pk=token.pk).update(
        token_nonce=original_nonce,
        token_hash=hashlib.sha256(b"different-token").hexdigest(),
    )
    resp2 = post(
        client,
        "/api/v1/auth/password/reset/confirm/",
        {"token": plain, "new_password": NEW_PASSWORD},
    )
    assert resp2.status_code == 400
    assert send_email.delay(str(token.id)) is False
    user.refresh_from_db()
    assert user.check_password(PASSWORD)
