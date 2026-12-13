from collections.abc import Iterator
from typing import Any

import pytest
from django.core.cache import cache
from django_otp.plugins.otp_totp.models import TOTPDevice
from rest_framework.test import APIClient

from apps.accounts.models import SecurityEvent, User
from apps.accounts.tests.helpers import PASSWORD, csrf_client, login, post, totp_code


@pytest.fixture(autouse=True)
def _clear_cache() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def user(db: Any) -> User:
    return User.objects.create_user(email="bob@example.com", display_name="Bob", password=PASSWORD)


def enable_mfa(client: APIClient, user: User) -> list[str]:
    setup = post(client, "/api/v1/auth/mfa/totp/setup/", {})
    assert setup.status_code == 200, setup.content
    device = TOTPDevice.objects.get(user=user)
    confirm = post(client, "/api/v1/auth/mfa/totp/confirm/", {"code": totp_code(device)})
    assert confirm.status_code == 200, confirm.content
    codes: list[str] = list(confirm.json()["recovery_codes"])
    return codes


@pytest.mark.django_db
def test_mfa_lifecycle_setup_confirm_recovery(user: User) -> None:
    client = csrf_client()
    assert login(client, "bob@example.com").status_code == 200
    setup = post(client, "/api/v1/auth/mfa/totp/setup/", {})
    assert setup.status_code == 200
    body = setup.json()
    assert body["secret"] and body["provisioning_uri"].startswith("otpauth://")
    device = TOTPDevice.objects.get(user=user)
    assert device.confirmed is False
    # Bad code does not confirm.
    bad = post(client, "/api/v1/auth/mfa/totp/confirm/", {"code": "000000"})
    assert bad.status_code == 400
    # Fresh setup replaces the (throttled) unconfirmed device.
    assert post(client, "/api/v1/auth/mfa/totp/setup/", {}).status_code == 200
    device = TOTPDevice.objects.get(user=user)
    confirm = post(client, "/api/v1/auth/mfa/totp/confirm/", {"code": totp_code(device)})
    assert confirm.status_code == 200
    codes = confirm.json()["recovery_codes"]
    assert len(codes) == 10 and len(set(codes)) == 10
    device.refresh_from_db()
    assert device.confirmed is True
    assert SecurityEvent.objects.filter(event_type="mfa_enabled", user=user).exists()
    # Setup again while confirmed -> 409.
    again = post(client, "/api/v1/auth/mfa/totp/setup/", {})
    assert again.status_code == 409
    me = client.get("/api/v1/auth/me/")
    assert me.json()["mfa_enabled"] is True


@pytest.mark.django_db
def test_mfa_login_totp_and_recovery_single_use(user: User) -> None:
    c1 = csrf_client()
    assert login(c1, "bob@example.com").status_code == 200
    codes = enable_mfa(c1, user)
    assert post(c1, "/api/v1/auth/logout/", {}).status_code == 204
    # Password login now requires MFA, no user payload, not authenticated.
    c2 = csrf_client()
    r = login(c2, "bob@example.com")
    assert r.status_code == 200
    assert r.json() == {"mfa_required": True}
    assert c2.get("/api/v1/auth/me/").status_code == 401
    device = TOTPDevice.objects.get(user=user, confirmed=True)
    v = post(c2, "/api/v1/auth/mfa/verify/", {"code": totp_code(device)})
    assert v.status_code == 200, v.content
    assert v.json()["mfa_enabled"] is True
    assert post(c2, "/api/v1/auth/logout/", {}).status_code == 204
    # Recovery code works once, then not again.
    c3 = csrf_client()
    assert login(c3, "bob@example.com").json() == {"mfa_required": True}
    v2 = post(c3, "/api/v1/auth/mfa/verify/", {"code": codes[0]})
    assert v2.status_code == 200, v2.content
    assert post(c3, "/api/v1/auth/logout/", {}).status_code == 204
    c4 = csrf_client()
    assert login(c4, "bob@example.com").json() == {"mfa_required": True}
    v3 = post(c4, "/api/v1/auth/mfa/verify/", {"code": codes[0]})
    assert v3.status_code == 401


@pytest.mark.django_db
def test_mfa_verify_throttle_expires_pending(user: User) -> None:
    c1 = csrf_client()
    assert login(c1, "bob@example.com").status_code == 200
    enable_mfa(c1, user)
    post(c1, "/api/v1/auth/logout/", {})
    c2 = csrf_client()
    assert login(c2, "bob@example.com").json() == {"mfa_required": True}
    for _ in range(5):
        r = post(c2, "/api/v1/auth/mfa/verify/", {"code": "000000"})
        assert r.status_code == 401
    # Pending expired by exhaustion: even correct code now fails.
    device = TOTPDevice.objects.get(user=user, confirmed=True)
    r = post(c2, "/api/v1/auth/mfa/verify/", {"code": totp_code(device)})
    assert r.status_code == 401


@pytest.mark.django_db
def test_mfa_disable_and_regenerate_require_password_and_totp(user: User) -> None:
    client = csrf_client()
    assert login(client, "bob@example.com").status_code == 200
    old_codes = enable_mfa(client, user)
    device = TOTPDevice.objects.get(user=user, confirmed=True)
    # Regenerate with wrong password fails.
    bad = post(
        client,
        "/api/v1/auth/mfa/totp/recovery-codes/regenerate/",
        {"password": "wrong-password-1", "code": totp_code(device)},
    )
    assert bad.status_code == 400
    regen = post(
        client,
        "/api/v1/auth/mfa/totp/recovery-codes/regenerate/",
        {"password": PASSWORD, "code": totp_code(device)},
    )
    assert regen.status_code == 200, regen.content
    new_codes = regen.json()["recovery_codes"]
    assert len(new_codes) == 10 and set(new_codes) != set(old_codes)
    # Old recovery code no longer works at next login; new one does.
    post(client, "/api/v1/auth/logout/", {})
    c2 = csrf_client()
    assert login(c2, "bob@example.com").json() == {"mfa_required": True}
    assert post(c2, "/api/v1/auth/mfa/verify/", {"code": new_codes[0]}).status_code == 200
    post(c2, "/api/v1/auth/logout/", {})
    c2b = csrf_client()
    assert login(c2b, "bob@example.com").json() == {"mfa_required": True}
    assert post(c2b, "/api/v1/auth/mfa/verify/", {"code": old_codes[0]}).status_code == 401
    # Disable requires password+TOTP (no recovery codes).
    c3 = csrf_client()
    assert login(c3, "bob@example.com").json() == {"mfa_required": True}
    assert post(c3, "/api/v1/auth/mfa/verify/", {"code": new_codes[1]}).status_code == 200
    device = TOTPDevice.objects.get(user=user, confirmed=True)
    dis = post(
        c3, "/api/v1/auth/mfa/totp/disable/", {"password": PASSWORD, "code": totp_code(device)}
    )
    assert dis.status_code == 204, dis.content
    assert not TOTPDevice.objects.filter(user=user).exists()
    assert SecurityEvent.objects.filter(event_type="mfa_disabled", user=user).exists()
    assert c3.get("/api/v1/auth/me/").json()["mfa_enabled"] is False


@pytest.mark.django_db
def test_mfa_disable_and_regenerate_reject_recovery_codes(user: User) -> None:
    """D5: disable/regenerate accept ONLY a current TOTP code.

    A valid (unused) recovery code with the correct password must be
    rejected (400 on `code`) for both endpoints, must not consume the
    recovery code, and must not disable MFA or rotate recovery codes.
    Complements the wrong-password test above.
    """
    client = csrf_client()
    assert login(client, "bob@example.com").status_code == 200
    codes = enable_mfa(client, user)
    recovery = codes[0]
    # Correct password + recovery code (not TOTP) -> rejected everywhere.
    for path in (
        "/api/v1/auth/mfa/totp/recovery-codes/regenerate/",
        "/api/v1/auth/mfa/totp/disable/",
    ):
        resp = post(client, path, {"password": PASSWORD, "code": recovery})
        assert resp.status_code == 400, path
        assert set(resp.json()["error"]["details"].keys()) == {"code"}
    # MFA still enabled; recovery code not consumed by the rejections.
    assert TOTPDevice.objects.filter(user=user, confirmed=True).exists()
    assert client.get("/api/v1/auth/me/").json()["mfa_enabled"] is True
    post(client, "/api/v1/auth/logout/", {})
    c2 = csrf_client()
    assert login(c2, "bob@example.com").json() == {"mfa_required": True}
    assert post(c2, "/api/v1/auth/mfa/verify/", {"code": recovery}).status_code == 200
    # And a genuine TOTP code still authorises disable (control).
    device = TOTPDevice.objects.get(user=user, confirmed=True)
    dis = post(
        c2, "/api/v1/auth/mfa/totp/disable/", {"password": PASSWORD, "code": totp_code(device)}
    )
    assert dis.status_code == 204, dis.content
    assert not TOTPDevice.objects.filter(user=user).exists()
