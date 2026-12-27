"""R6 account rules (ADR 0067): lockout, passwords, two-factor authentication, sessions."""

import ast
import gzip
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from django.contrib.auth.password_validation import validate_password
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ImproperlyConfigured, ValidationError
from django.core.management import call_command
from django.test import override_settings
from django_otp.plugins.otp_totp.models import TOTPDevice

from apps.accounts import breached_passwords, lockout, services
from apps.accounts.models import SecurityEvent, User
from apps.accounts.tests.helpers import PASSWORD, csrf_client, login, post, totp_code
from apps.projects.models import Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user

WRONG = "not-the-right-password"


@pytest.fixture(autouse=True)
def _clear() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def user() -> User:
    return make_user("alice@example.com")


def _end_lock(email: str) -> int:
    """Let the current lock run out; returns the seconds it had left."""
    key = services._throttle_key(lockout.LOCK_SCOPE, email)
    left = cache.ttl(key) or 0  # type: ignore[attr-defined]
    cache.delete(key)
    services.clear_throttle("login_ip", "127.0.0.1")
    return int(left)


# --- Lockout -------------------------------------------------------------


@pytest.mark.django_db
def test_lock_grows_and_a_right_password_ends_it(user: User) -> None:
    client = csrf_client()
    locks = []
    for attempt in range(1, 12):
        assert login(client, user.email, WRONG).status_code == 401, attempt
        if attempt >= 5:
            # The right password does not help while the lock lasts.
            blocked = login(client, user.email)
            assert blocked.status_code == 429
            # NOW() stands still inside the test's transaction, so the remaining
            # time can read too long by as much as the test has been running.
            assert 0 < int(blocked.headers["Retry-After"]) <= 16 * 60
            locks.append(round(_end_lock(user.email) / 60))
    assert locks == [1, 1, 1, 5, 5, 15, 15]
    assert login(client, user.email).status_code == 200
    # Starting over: four mistakes are free again.
    for _ in range(4):
        assert login(client, user.email, WRONG).status_code == 401
    assert login(client, user.email).status_code == 200


@pytest.mark.django_db
def test_lock_notice_is_sent_once_and_only_to_a_real_account(user: User) -> None:
    client = csrf_client()
    for email in (user.email, "ghost@example.com"):
        for _ in range(12):
            assert login(client, email, WRONG).status_code == 401
            _end_lock(email)
    assert [message.to for message in mail.outbox] == [[user.email]]
    assert WRONG not in mail.outbox[0].body
    assert SecurityEvent.objects.filter(event_type="login_locked", user=user).count() == 3
    assert SecurityEvent.objects.filter(event_type="login_locked", user=None).count() == 3


@pytest.mark.django_db
def test_operator_can_unlock(user: User) -> None:
    client = csrf_client()
    for _ in range(5):
        login(client, user.email, WRONG)
    assert login(client, user.email).status_code == 429
    call_command("unlock_account", "ALICE@example.com")
    assert login(client, user.email).status_code == 200


@pytest.mark.django_db
def test_password_reset_ends_a_lock(user: User, django_capture_on_commit_callbacks: Any) -> None:
    client = csrf_client()
    for _ in range(5):
        login(client, user.email, WRONG)
    post(client, "/api/v1/auth/password/reset/request/", {"email": user.email})
    token = mail.outbox[-1].body.split("token=")[1].split()[0]
    with django_capture_on_commit_callbacks(execute=True):
        reset = post(
            client,
            "/api/v1/auth/password/reset/confirm/",
            {"token": token, "new_password": "a-brand-new-passphrase"},
        )
    assert reset.status_code == 204, reset.content
    assert login(client, user.email, "a-brand-new-passphrase").status_code == 200


@pytest.mark.django_db
def test_sign_in_is_refused_when_the_counter_is_down(
    user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = csrf_client()

    def broken(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("cache down")

    monkeypatch.setattr(cache, "get", broken)
    assert login(client, user.email).status_code == 429


# --- Passwords -----------------------------------------------------------


@pytest.mark.parametrize(
    ("password", "ok"),
    [
        ("tile-worktop-lamp", True),
        ("short-pass1", False),  # 11
        ("tile-lamp-12", True),  # 12
        ("t" + "ile-worktop-" * 2 + "lampe", True),  # 30
        ("t" + "ile-worktop-" * 2 + "lampes", False),  # 31
        ("x" * 1_000_000, False),
        ("1qaz2wsx3edc", False),  # leaked
        ("1QAZ2wsx3EDC", False),  # leaked, other case
        ("１qaz2wsx3edc", False),  # leaked, full-width digit
        ("żółta-łazienka-ściana", True),
    ],
)
def test_password_rules(password: str, ok: bool) -> None:
    if ok:
        validate_password(password)
    else:
        with pytest.raises(ValidationError):
            validate_password(password)


@pytest.mark.django_db
def test_a_leaked_password_is_refused_with_a_clear_message(user: User) -> None:
    client = csrf_client()
    login(client, user.email)
    resp = post(
        client,
        "/api/v1/auth/password/change/",
        {"current_password": PASSWORD, "new_password": "1qaz2wsx3edc"},
    )
    assert resp.status_code == 400
    assert "leaked" in " ".join(resp.json()["error"]["details"]["new_password"])


def test_breached_list_lookup_is_fast() -> None:
    assert len(breached_passwords.breached_passwords()) > 40_000
    started = time.perf_counter()
    for number in range(10_000):
        breached_passwords.is_breached(f"nobody-uses-this-{number}")
    assert time.perf_counter() - started < 1


@pytest.mark.parametrize("problem", ["missing", "altered"])
def test_missing_or_altered_list_fails_closed(
    problem: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "list.gz"
    if problem == "altered":
        path.write_bytes(gzip.compress(b"nothing\n"))
    monkeypatch.setattr(breached_passwords, "LIST_PATH", path)
    breached_passwords.breached_passwords.cache_clear()
    try:
        with pytest.raises(ImproperlyConfigured):
            validate_password("tile-worktop-lamp")
        # The app does not start in production (S23 gate).
        assert [e.id for e in breached_passwords.breached_list_check()] == ["accounts.E001"]
    finally:
        breached_passwords.breached_passwords.cache_clear()


def test_breached_check_has_no_network_code() -> None:
    allowed = {
        "gzip",
        "hashlib",
        "unicodedata",
        "functools",
        "pathlib",
        "typing",
        "django.core.checks",
        "django.core.exceptions",
        "apps.accounts.breached_passwords",
    }
    for name in ("breached_passwords.py", "validators.py"):
        source = (Path(breached_passwords.__file__).parent / name).read_text(encoding="utf-8")
        imported = set()
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Import):
                imported |= {alias.name for alias in node.names}
            elif isinstance(node, ast.ImportFrom):
                imported.add(str(node.module))
        assert imported <= allowed, name


# --- Two-factor authentication ----------------------------------------------------


@pytest.mark.django_db
def test_admin_mfa_setting_restricts_until_set_up(user: User) -> None:
    make_project(user)
    client = client_for(user)
    assert client.get("/api/v1/auth/me/").json()["mfa_setup_required"] is False
    with override_settings(REQUIRE_ADMIN_MFA=True):
        assert client.get("/api/v1/auth/me/").json()["mfa_setup_required"] is True
        blocked = client.get("/api/v1/projects/")
        assert blocked.status_code == 403
        assert blocked.json()["error"]["code"] == "mfa_setup_required"
        assert post(client, "/api/v1/auth/mfa/totp/setup/", {}).status_code == 200
        device = TOTPDevice.objects.get(user=user)
        done = post(client, "/api/v1/auth/mfa/totp/confirm/", {"code": totp_code(device)})
        assert done.status_code == 200
        assert client.get("/api/v1/projects/").status_code == 200
        # An account that cannot create projects is not affected.
        guest = make_user("guest@example.com", can_create=False)
        assert client_for(guest).get("/api/v1/projects/").status_code == 200


# --- Sessions ------------------------------------------------------------


@pytest.mark.django_db
def test_guests_sign_in_again_after_14_days() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    builder = make_user("builder@example.com", can_create=False)
    editor = make_user("editor@example.com", can_create=False)
    add_member(project, builder, Role.BUILDER)
    add_member(project, editor, Role.EDITOR)
    day = 24 * 60 * 60

    def status(user: User, age_days: float) -> int:
        client = client_for(user)
        session = client.session
        session["login_at"] = int(time.time() - age_days * day)
        session.save()
        return int(client.get("/api/v1/projects/").status_code)

    assert status(builder, 13.9) == 200
    assert status(builder, 14.1) == 401
    assert status(editor, 14.1) == 200
    assert status(owner, 14.1) == 200
    assert status(owner, 30.1) == 401


@pytest.mark.django_db
def test_low_storage_is_only_told_to_admins(user: User) -> None:
    guest = make_user("guest@example.com", can_create=False)
    with override_settings(MEDIA_LOW_SPACE_MB=10**9):
        warning = client_for(user).get("/api/v1/auth/me/").json()["low_storage"]
        assert warning["free_bytes"] > 0
        assert client_for(guest).get("/api/v1/auth/me/").json()["low_storage"] is None
    with override_settings(MEDIA_LOW_SPACE_MB=0):
        assert client_for(user).get("/api/v1/auth/me/").json()["low_storage"] is None
