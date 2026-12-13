from collections.abc import Iterator

import pytest
from django.core.cache import cache
from django.core.management import call_command

from apps.accounts.models import SecurityEvent, User
from apps.accounts.tests.helpers import PASSWORD, csrf_client, login


@pytest.fixture(autouse=True)
def _clear_cache() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


@pytest.mark.django_db
def test_create_user_command(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_PW", PASSWORD)
    call_command("create_user", "Dave@Example.com", "Dave", "--password-env", "TEST_PW")
    user = User.objects.get(email="dave@example.com")
    assert user.display_name == "Dave"
    assert user.can_create_projects is True
    assert user.is_superuser is False


@pytest.mark.django_db
def test_set_password_and_revoke_sessions_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    user = User.objects.create_user(
        email="erin@example.com", display_name="Erin", password=PASSWORD
    )
    client = csrf_client()
    assert login(client, "erin@example.com").status_code == 200
    monkeypatch.setenv("TEST_PW2", "brand-new-password-123")
    call_command("set_password", "erin@example.com", "--password-env", "TEST_PW2")
    user.refresh_from_db()
    assert user.session_epoch == 1
    assert client.get("/api/v1/auth/me/").status_code == 401
    # New login works, then revoke_sessions kills it.
    client2 = csrf_client()
    assert login(client2, "erin@example.com", "brand-new-password-123").status_code == 200
    call_command("revoke_sessions", "erin@example.com")
    assert client2.get("/api/v1/auth/me/").status_code == 401
    assert SecurityEvent.objects.filter(event_type="sessions_revoked", user=user).exists()
