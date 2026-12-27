import logging
import time
from collections.abc import Iterator
from typing import Any

import pytest
from django.contrib.auth import SESSION_KEY
from django.core.cache import cache
from django.test import Client as DjangoClient
from django.urls import resolve
from rest_framework.permissions import AllowAny
from rest_framework.test import APIClient

from apps.accounts.models import SecurityEvent, User
from apps.accounts.tests.helpers import (
    NEW_PASSWORD,
    PASSWORD,
    csrf_client,
    force_login_with_markers,
    login,
    post,
)


@pytest.fixture(autouse=True)
def _clear_cache() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def user(db: Any) -> User:
    return User.objects.create_user(
        email="Alice@Example.COM", display_name="Alice", password=PASSWORD
    )


def test_s01_public_endpoint_set_exact() -> None:
    import re

    from django.urls import get_resolver

    declared_public = {
        "/api/v1/auth/csrf/",
        "/api/v1/auth/login/",
        "/api/v1/auth/mfa/verify/",
        "/api/v1/auth/password/reset/request/",
        "/api/v1/auth/password/reset/confirm/",
        "/api/v1/health/live",
        "/api/v1/health/ready",
        "/api/v1/invitations/{token}/",
        "/api/v1/invitations/{token}/accept/",
    }
    non_public = {
        "/api/v1/auth/logout/",
        "/api/v1/auth/me/",
        "/api/v1/auth/password/change/",
        "/api/v1/auth/mfa/totp/setup/",
        "/api/v1/auth/mfa/totp/confirm/",
        "/api/v1/auth/mfa/totp/disable/",
        "/api/v1/auth/mfa/totp/recovery-codes/regenerate/",
    }

    def _perms(callback: Any) -> list[Any]:
        found: list[Any] = []
        cls = getattr(callback, "cls", None) or getattr(callback, "view_class", None)
        if cls is not None:
            found.extend(getattr(cls, "permission_classes", []) or [])
        for source in (
            getattr(callback, "initkwargs", None),
            getattr(callback, "extra", None),
            getattr(callback, "kwargs", None),
        ):
            if isinstance(source, dict) and "permission_classes" in source:
                found.extend(source["permission_classes"] or [])
        direct = getattr(callback, "permission_classes", None)
        if direct:
            found.extend(direct)
        return found

    def _normalize(raw: str) -> str:
        route = raw.strip()
        route = re.sub(r"\(\?P<(\w+)>[^)]+\)", r"{\1}", route)
        route = re.sub(r"<(?:\w+:)?(\w+)>", r"{\1}", route)
        route = route.strip("^$")
        route = route.replace("{pk}", "{id}").replace("{project_id}", "{id}")
        path = "/" + route.lstrip("/")
        # Collapse health slash duplicates to the declared no-slash form.
        if path in ("/api/v1/health/live/", "/api/v1/health/ready/"):
            path = path.rstrip("/")
        return path

    discovered: set[str] = set()

    def walk(patterns: Any, prefix: str = "") -> None:
        for pattern in patterns:
            route = str(getattr(pattern, "pattern", ""))
            if hasattr(pattern, "url_patterns"):
                walk(pattern.url_patterns, prefix + route)
                continue
            callback = getattr(pattern, "callback", None)
            if callback is None:
                continue
            if AllowAny in _perms(callback):
                discovered.add(_normalize(prefix + route))

    walk(get_resolver().url_patterns)
    extras = discovered - declared_public
    missing = declared_public - discovered
    assert not extras, f"undeclared public (AllowAny) endpoints: {sorted(extras)}"
    assert not missing, f"declared public endpoints not AllowAny/discovered: {sorted(missing)}"
    assert discovered == declared_public
    # Concrete-path spot checks retained.
    for path in [
        "/api/v1/auth/csrf/",
        "/api/v1/auth/login/",
        "/api/v1/health/live",
        "/api/v1/invitations/test-token-value/",
        "/api/v1/invitations/test-token-value/accept/",
    ]:
        match = resolve(path)
        perms = match.func.cls.permission_classes  # type: ignore[attr-defined]
        assert AllowAny in perms, path
    for path in non_public:
        match = resolve(path)
        perms = match.func.cls.permission_classes  # type: ignore[attr-defined]
        assert AllowAny not in perms, path


@pytest.mark.django_db
def test_s01_anon_401_envelope_on_non_public(user: User) -> None:
    client = APIClient(enforce_csrf_checks=True)
    for method, path in [
        ("get", "/api/v1/auth/me/"),
        ("post", "/api/v1/auth/logout/"),
        ("post", "/api/v1/auth/password/change/"),
        ("post", "/api/v1/auth/mfa/totp/setup/"),
        ("post", "/api/v1/auth/sessions/revoke-all/"),
    ]:
        resp = (
            getattr(client, method)(path, {}, format="json")
            if method == "post"
            else getattr(client, method)(path)
        )
        assert resp.status_code == 401, path
        body = resp.json()
        assert body["error"]["code"] == "unauthenticated"
        assert body["error"]["request_id"] is not None


@pytest.mark.django_db
def test_user_manager_lowercases_and_defaults(user: User) -> None:
    assert user.email == "alice@example.com"
    assert user.can_create_projects is True
    assert user.is_superuser is False
    assert user.is_staff is False
    assert user.session_epoch == 0
    with pytest.raises(ValueError):
        User.objects.create_user(email="x@example.com", display_name="  ", password=PASSWORD)


@pytest.mark.django_db
def test_login_success_me_payload_exact(user: User) -> None:
    client = csrf_client()
    resp = login(client, "ALICE@EXAMPLE.COM")
    assert resp.status_code == 200
    body = resp.json()
    assert set(body.keys()) == {
        "id",
        "email",
        "display_name",
        "can_create_projects",
        "mfa_enabled",
        "must_change_password",
        "mfa_setup_required",
        "low_storage",
        "features",
    }
    assert body["email"] == "alice@example.com"
    assert body["display_name"] == "Alice"
    assert body["can_create_projects"] is True
    assert body["mfa_enabled"] is False
    assert body["must_change_password"] is False
    assert body["features"] == {"ocr_import": False}
    assert "session_epoch" not in body and "is_superuser" not in body
    me = client.get("/api/v1/auth/me/")
    assert me.status_code == 200
    assert SecurityEvent.objects.filter(event_type="login_success", user=user).exists()


@pytest.mark.django_db
def test_login_generic_error_unknown_inactive_anonymised(user: User) -> None:
    client = csrf_client()
    r1 = login(client, "nobody@example.com", "whatever-password-1")
    assert r1.status_code == 401
    assert r1.json()["error"]["message"] == "Invalid email or password"
    r2 = login(client, "alice@example.com", "wrong-password-123")
    assert r2.status_code == 401
    assert r2.json()["error"]["message"] == "Invalid email or password"
    user.is_active = False
    user.save()
    r3 = login(client, "alice@example.com", PASSWORD)
    assert r3.status_code == 401
    assert r3.json()["error"]["message"] == "Invalid email or password"
    # Unknown-email failure event: null user + HMAC hash, never raw email.
    ev = SecurityEvent.objects.filter(event_type="login_failure", user__isnull=True).first()
    assert ev is not None
    assert ev.email_hash and "nobody" not in ev.email_hash


@pytest.mark.django_db
def test_s06_csrf_forged_login_rejected(user: User) -> None:
    client = APIClient(enforce_csrf_checks=True)
    # No CSRF cookie/token at all.
    resp = client.post(
        "/api/v1/auth/login/", {"email": "alice@example.com", "password": PASSWORD}, format="json"
    )
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "permission_denied"
    # Forged token.
    client.get("/api/v1/auth/csrf/")
    resp2 = client.post(
        "/api/v1/auth/login/",
        {"email": "alice@example.com", "password": PASSWORD},
        HTTP_X_CSRFTOKEN="forged-token-value",
        format="json",
    )
    assert resp2.status_code == 403
    assert resp2.json()["error"]["code"] == "permission_denied"


@pytest.mark.django_db
def test_s06_csrf_forged_reset_and_mfa_rejected(user: User) -> None:
    client = csrf_client()
    for path, data in [
        ("/api/v1/auth/password/reset/request/", {"email": "alice@example.com"}),
        ("/api/v1/auth/password/reset/confirm/", {"token": "x", "new_password": NEW_PASSWORD}),
        ("/api/v1/auth/mfa/verify/", {"code": "123456"}),
    ]:
        resp = client.post(path, data, HTTP_X_CSRFTOKEN="forged", format="json")
        assert resp.status_code == 403, path
        assert resp.json()["error"]["code"] == "permission_denied"


@pytest.mark.django_db
def test_s06_csrf_missing_and_forged_on_authenticated_posts(user: User) -> None:
    """D3: forged-CSRF regression for authenticated POSTs.

    Enforcement is DRF session CSRF via
    [`SessionAuthentication401`](backend/apps/core/authentication.py:4):
    an authenticated session + missing/wrong token must yield the 403
    envelope (not silently succeed), forged attempts must not mutate
    state, and a valid token must still work for the same endpoints.
    """
    client = csrf_client()
    assert login(client, "alice@example.com").status_code == 200
    # Login rotates the session; re-establish a valid CSRF cookie.
    client.get("/api/v1/auth/csrf/")
    cases = [
        (
            "/api/v1/auth/password/change/",
            {"current_password": PASSWORD, "new_password": NEW_PASSWORD},
        ),
        ("/api/v1/auth/logout/", {}),
        ("/api/v1/auth/mfa/totp/setup/", {}),
        ("/api/v1/auth/sessions/revoke-all/", {}),
    ]
    # Missing token.
    for path, data in cases:
        resp = client.post(path, data, format="json")
        assert resp.status_code == 403, path
        assert resp.json()["error"]["code"] == "permission_denied"
    # Forged token.
    for path, data in cases:
        resp = client.post(path, data, HTTP_X_CSRFTOKEN="forged-token-value", format="json")
        assert resp.status_code == 403, path
        assert resp.json()["error"]["code"] == "permission_denied"
    # Forged attempts did not mutate anything: still authenticated, epoch
    # unchanged, and the original password still works below.
    assert client.get("/api/v1/auth/me/").status_code == 200
    user.refresh_from_db()
    assert user.session_epoch == 0
    # Valid token still works for the same endpoints.
    assert post(client, "/api/v1/auth/mfa/totp/setup/", {}).status_code == 200
    ok = post(
        client,
        "/api/v1/auth/password/change/",
        {"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert ok.status_code == 204


@pytest.mark.django_db
def test_s07_logout_invalidates(user: User) -> None:
    client = csrf_client()
    assert login(client, "alice@example.com").status_code == 200
    resp = post(client, "/api/v1/auth/logout/", {})
    assert resp.status_code == 204
    assert client.get("/api/v1/auth/me/").status_code == 401
    assert SecurityEvent.objects.filter(event_type="logout", user=user).exists()


@pytest.mark.django_db
def test_s07_password_change_epoch_semantics(user: User) -> None:
    c1 = csrf_client()
    assert login(c1, "alice@example.com").status_code == 200
    c2 = csrf_client()
    assert login(c2, "alice@example.com").status_code == 200
    # Wrong current -> 400 field detail only on current_password.
    bad = post(
        c1,
        "/api/v1/auth/password/change/",
        {"current_password": "nope-nope-nope", "new_password": NEW_PASSWORD},
    )
    assert bad.status_code == 400
    assert set(bad.json()["error"]["details"].keys()) == {"current_password"}
    ok = post(
        c1,
        "/api/v1/auth/password/change/",
        {"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert ok.status_code == 204
    # Current survives, other dies.
    assert c1.get("/api/v1/auth/me/").status_code == 200
    assert c2.get("/api/v1/auth/me/").status_code == 401
    user.refresh_from_db()
    assert user.session_epoch == 1
    assert SecurityEvent.objects.filter(event_type="password_changed", user=user).exists()
    # Old password no longer works, new does.
    c3 = csrf_client()
    assert login(c3, "alice@example.com", PASSWORD).status_code == 401
    assert login(c3, "alice@example.com", NEW_PASSWORD).status_code == 200


@pytest.mark.django_db
def test_s07_revoke_all_logs_caller_out(user: User) -> None:
    c1 = csrf_client()
    assert login(c1, "alice@example.com").status_code == 200
    c2 = csrf_client()
    assert login(c2, "alice@example.com").status_code == 200
    resp = post(c1, "/api/v1/auth/sessions/revoke-all/", {})
    assert resp.status_code == 204
    assert c1.get("/api/v1/auth/me/").status_code == 401
    assert c2.get("/api/v1/auth/me/").status_code == 401
    assert SecurityEvent.objects.filter(event_type="sessions_revoked", user=user).exists()


@pytest.mark.django_db
def test_s07_idle_and_absolute_expiry(user: User) -> None:
    client = csrf_client()
    assert login(client, "alice@example.com").status_code == 200
    session = client.session
    session["last_activity"] = int(time.time()) - 13 * 3600  # idle default 12h
    session.save()
    assert client.get("/api/v1/auth/me/").status_code == 401
    # Absolute: fresh login, backdate login_at beyond 30d but keep activity fresh.
    client2 = csrf_client()
    assert login(client2, "alice@example.com").status_code == 200
    s2 = client2.session
    s2["login_at"] = int(time.time()) - 31 * 86400
    s2["last_activity"] = int(time.time())
    s2.save()
    assert client2.get("/api/v1/auth/me/").status_code == 401


@pytest.mark.django_db
def test_s07_markerless_authenticated_session_rejected_and_flushed(user: User) -> None:
    """D2: authenticated session without login-service markers is flushed.

    Production middleware must never silently initialise
    login_at/last_activity/session_epoch for a session created outside
    the login service (bare `force_login` here stands in for any such
    out-of-band session creation): the request gets the 401 envelope,
    the session is flushed, and markers are not created as a side effect.
    """
    client = csrf_client()
    DjangoClient.force_login(client, user)
    session = client.session
    assert SESSION_KEY in session
    for marker in ("login_at", "last_activity", "session_epoch"):
        session.pop(marker, None)
    session.save()
    resp = client.get("/api/v1/auth/me/")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "unauthenticated"
    assert SESSION_KEY not in client.session
    assert client.session.get("login_at") is None


@pytest.mark.django_db
def test_s07_partial_markers_rejected(user: User) -> None:
    """D2: any missing marker (not just all three) rejects the session."""
    client = csrf_client()
    assert login(client, "alice@example.com").status_code == 200
    session = client.session
    session.pop("session_epoch", None)
    session.save()
    assert client.get("/api/v1/auth/me/").status_code == 401


@pytest.mark.django_db
def test_s07_force_login_with_markers_helper_works(user: User) -> None:
    """D2 helper: mimics login-service session setup for tests that
    cannot use the real login endpoint."""
    client = csrf_client()
    force_login_with_markers(client, user)
    assert client.get("/api/v1/auth/me/").status_code == 200
    assert post(client, "/api/v1/auth/logout/", {}).status_code == 204


@pytest.mark.django_db
def test_s08_login_throttle_parity_known_unknown(user: User) -> None:
    for email in ["alice@example.com", "ghost@example.com"]:
        cache.clear()
        client = csrf_client()
        # Five wrong passwords, then a one-minute lock (ADR 0067).
        for _ in range(5):
            r = login(client, email, "wrong-password-123")
            assert r.status_code == 401
        r = login(client, email, PASSWORD if email.startswith("alice") else "whatever-123456")
        assert r.status_code == 429, email
        assert r.json()["error"]["code"] == "throttled"
        assert "Retry-After" in r.headers


@pytest.mark.django_db
def test_s21_no_secrets_in_logs_or_errors(user: User, caplog: pytest.LogCaptureFixture) -> None:
    secret_pw = "super-secret-wrong-password-99"
    client = csrf_client()
    with caplog.at_level(logging.DEBUG):
        resp = login(client, "alice@example.com", secret_pw)
    assert resp.status_code == 401
    assert secret_pw not in resp.content.decode()
    assert secret_pw not in caplog.text
    assert PASSWORD not in caplog.text


def test_s23_settings_portion_and_prod_checks() -> None:
    # Argon2 ordering asserted against BASE settings explicitly (test overrides PBKDF2).
    import importlib

    import config.settings.base as base

    importlib.reload(base)
    assert base.PASSWORD_HASHERS[0].endswith("Argon2PasswordHasher")
    assert base.SESSION_ENGINE == "django.contrib.sessions.backends.db"
    assert base.AUTH_USER_MODEL == "accounts.User"
    # Production checks: Phase 1 items E007-E009 appended; Phase 5 retired E006.
    from django.test import override_settings

    from config.checks import production_checks

    with override_settings(
        APP_ENV="production",
        DEBUG=False,
        SECRET_KEY="x" * 60,
        ALLOWED_HOSTS=["example.com"],
        PUBLIC_APP_URL="https://example.com",
        DATABASE_URL="postgres://x",
        CSRF_TRUSTED_ORIGINS=["http://insecure.example.com"],
        SESSION_COOKIE_SECURE=False,
        CSRF_COOKIE_SECURE=False,
    ):
        ids = {e.id for e in production_checks()}
    assert {"core.E007", "core.E008", "core.E009"} <= ids
    assert not ({"core.E001", "core.E002", "core.E003", "core.E004", "core.E005"} & ids)
    assert "core.E006" not in ids
