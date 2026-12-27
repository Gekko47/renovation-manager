"""S32 bootstrap admin credentials and forced first-login password change."""

from __future__ import annotations

import io
import json
import os
import stat
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings
from django.urls import get_resolver

from apps.accounts.management.commands.bootstrap import (
    _generate_valid_password,
    _unique_bootstrap_email,
)
from apps.accounts.models import SecurityEvent, User
from apps.accounts.tests.helpers import (
    NEW_PASSWORD,
    PASSWORD,
    csrf_client,
    force_login_with_markers,
    login,
    post,
)
from apps.audit.models import AuditEvent
from apps.projects.models import Project
from apps.projects.tests.helpers import make_project, make_user

pytestmark = pytest.mark.django_db


def _default_bootstrap_settings(tmp_path: Path, **overrides: Any) -> dict[str, Any]:
    data = tmp_path / "data"
    return {
        "DATA_DIR": str(data),
        "MEDIA_ROOT": str(data / "media"),
        "BOOTSTRAP_ADMIN_EMAIL": "",
        "BOOTSTRAP_ADMIN_DISPLAY_NAME": "",
        "BOOTSTRAP_ADMIN_PASSWORD_FILE": "",
        "BOOTSTRAP_ADMIN_CREDENTIALS_FILE": str(
            data / "secrets" / "bootstrap" / "admin-credentials.txt"
        ),
        "BOOTSTRAP_PREMIGRATE_BACKUP": False,
        **overrides,
    }


def test_s32_bootstrap_creates_unique_admin_and_credentials_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    env = _default_bootstrap_settings(tmp_path)
    credentials = Path(env["BOOTSTRAP_ADMIN_CREDENTIALS_FILE"])
    with override_settings(**env):
        call_command("bootstrap")
    out = capsys.readouterr()
    users = list(User.objects.all())
    assert len(users) == 1
    admin = users[0]
    assert admin.email.startswith("owner-") and admin.email.endswith("@bootstrap.invalid")
    assert admin.display_name == "Owner"
    assert admin.can_create_projects is True
    assert admin.must_change_password is True
    assert credentials.is_file()
    assert stat.S_IMODE(credentials.stat().st_mode) == 0o600
    assert stat.S_IMODE(credentials.parent.stat().st_mode) == 0o700
    assert stat.S_IMODE((Path(env["DATA_DIR"]) / "secrets").stat().st_mode) == 0o700
    assert (Path(env["MEDIA_ROOT"]) / ".renovation-media-ok").is_file()
    data = json.loads(credentials.read_text(encoding="utf-8"))
    assert set(data) >= {"email", "display_name", "password", "created_at", "notice"}
    assert data["email"] == admin.email
    assert admin.check_password(data["password"])
    # 22 random bytes; 30 characters is also the longest password allowed (ADR 0067).
    assert len(data["password"]) == 30
    assert data["password"] not in out.out
    assert data["password"] not in out.err
    event = SecurityEvent.objects.get(event_type="bootstrap_admin_created")
    assert event.user_id == admin.id
    assert event.email_hash and admin.email not in event.email_hash
    assert AuditEvent.objects.count() == 0
    # Second run is idempotent: no regeneration/overwrite, no second admin.
    before = credentials.read_text(encoding="utf-8")
    with override_settings(**env):
        call_command("bootstrap")
    assert User.objects.count() == 1
    assert credentials.read_text(encoding="utf-8") == before
    assert SecurityEvent.objects.filter(event_type="bootstrap_admin_created").count() == 1


def test_s32_generated_credentials_are_unique_across_deployments() -> None:
    emails = {_unique_bootstrap_email() for _ in range(5)}
    assert len(emails) == 5
    passwords = {_generate_valid_password() for _ in range(5)}
    assert len(passwords) == 5
    assert all(len(password) == 30 for password in passwords)


def test_s32_bootstrap_operator_overrides_and_password_file(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    password_file = tmp_path / "admin-password.txt"
    password_file.write_text(NEW_PASSWORD + "\n", encoding="utf-8")
    os.chmod(password_file, 0o600)
    env = _default_bootstrap_settings(
        tmp_path,
        BOOTSTRAP_ADMIN_EMAIL="Operator@Example.com",
        BOOTSTRAP_ADMIN_DISPLAY_NAME="Operator",
        BOOTSTRAP_ADMIN_PASSWORD_FILE=str(password_file),
    )
    with override_settings(**env):
        call_command("bootstrap")
    out = capsys.readouterr()
    admin = User.objects.get()
    assert admin.email == "operator@example.com"
    assert admin.display_name == "Operator"
    assert admin.must_change_password is True
    assert admin.check_password(NEW_PASSWORD)
    assert not Path(env["BOOTSTRAP_ADMIN_CREDENTIALS_FILE"]).exists()
    assert NEW_PASSWORD not in out.out and NEW_PASSWORD not in out.err


@pytest.mark.parametrize("mode", ["missing", "empty", "insecure"])
def test_s32_bootstrap_operator_password_file_fail_closed(tmp_path: Path, mode: str) -> None:
    password_file = tmp_path / f"pw-{mode}.txt"
    if mode == "empty":
        password_file.write_text("\n", encoding="utf-8")
        os.chmod(password_file, 0o600)
    elif mode == "insecure":
        password_file.write_text(NEW_PASSWORD, encoding="utf-8")
        os.chmod(password_file, 0o644)
    env = _default_bootstrap_settings(tmp_path, BOOTSTRAP_ADMIN_PASSWORD_FILE=str(password_file))
    with override_settings(**env), pytest.raises(CommandError) as excinfo:
        call_command("bootstrap")
    message = str(excinfo.value)
    assert "BOOTSTRAP_ADMIN_PASSWORD_FILE" in message
    assert str(password_file) in message
    assert NEW_PASSWORD not in message
    assert User.objects.count() == 0


def test_s32_bootstrap_refuses_to_overwrite_existing_credentials_file(tmp_path: Path) -> None:
    env = _default_bootstrap_settings(tmp_path)
    credentials = Path(env["BOOTSTRAP_ADMIN_CREDENTIALS_FILE"])
    credentials.parent.mkdir(parents=True, mode=0o700)
    credentials.write_text('{"email": "existing@example.com"}\n', encoding="utf-8")
    os.chmod(credentials, 0o600)
    with override_settings(**env), pytest.raises(CommandError) as excinfo:
        call_command("bootstrap")
    assert "already exists" in str(excinfo.value)
    assert User.objects.count() == 0
    assert json.loads(credentials.read_text())["email"] == "existing@example.com"


def test_s32_bootstrap_premigrate_backup_flag_fails_closed(tmp_path: Path) -> None:
    env = _default_bootstrap_settings(tmp_path, BOOTSTRAP_PREMIGRATE_BACKUP=True)
    with override_settings(**env), pytest.MonkeyPatch.context() as mp:
        from apps.accounts.management.commands import bootstrap as bootstrap_module

        mp.setattr(bootstrap_module, "_pending_migrations", lambda: 1)

        def fail_backup(_stdout: object) -> None:
            raise CommandError(
                "bootstrap: pre-migration backup verification failed; refusing to migrate"
            )

        mp.setattr(bootstrap_module, "_run_pre_migration_backup", fail_backup)
        with pytest.raises(CommandError) as excinfo:
            call_command("bootstrap")
    assert "pre-migration backup" in str(excinfo.value)
    assert User.objects.count() == 0


def test_s32_bootstrap_is_idempotent_when_users_exist(tmp_path: Path) -> None:
    make_user("existing@example.com")
    env = _default_bootstrap_settings(tmp_path)
    with override_settings(**env):
        call_command("bootstrap")
    assert list(User.objects.values_list("email", flat=True)) == ["existing@example.com"]
    assert not Path(env["BOOTSTRAP_ADMIN_CREDENTIALS_FILE"]).exists()


def test_s32_no_unauthenticated_bootstrap_or_setup_endpoint() -> None:
    names: set[str] = set()

    def walk(patterns: Any) -> None:
        for pattern in patterns:
            if hasattr(pattern, "url_patterns"):
                walk(pattern.url_patterns)
            else:
                names.add(str(getattr(pattern, "name", "")))

    walk(get_resolver().url_patterns)
    assert not any(
        "bootstrap" in name or name in {"setup", "initialize", "install"} for name in names
    )


def test_s32_forced_password_change_restriction_and_lift(tmp_path: Path) -> None:
    env = _default_bootstrap_settings(tmp_path)
    credentials = Path(env["BOOTSTRAP_ADMIN_CREDENTIALS_FILE"])
    with override_settings(**env):
        call_command("bootstrap", stdout=io.StringIO())
        admin = User.objects.get()
        data = json.loads(credentials.read_text(encoding="utf-8"))
        owner = make_user("other-owner@example.com")
        project = make_project(owner)
        project_id = project.id

        client = csrf_client()
        response = login(client, admin.email, data["password"])
        assert response.status_code == 200
        assert response.json()["must_change_password"] is True
        me = client.get("/api/v1/auth/me/")
        assert me.status_code == 200
        assert me.json()["must_change_password"] is True

        # Every project/media/audit route is blocked with the 403 envelope.
        for path in (
            "/api/v1/projects/",
            f"/api/v1/projects/{project_id}/",
            f"/api/v1/projects/{project_id}/assets/",
            f"/api/v1/projects/{project_id}/audit-events/",
            f"/api/v1/projects/{project_id}/budget/",
        ):
            blocked = client.get(path)
            assert blocked.status_code == 403, path
            body = blocked.json()
            assert set(body) == {"error"}
            assert body["error"]["code"] == "password_change_required"
            assert body["error"]["details"] == {}
            assert "results" not in body and "id" not in body

        # Allowed endpoints remain usable: wrong current password is a normal 400.
        wrong = post(
            client,
            "/api/v1/auth/password/change/",
            {"current_password": "wrong", "new_password": NEW_PASSWORD},
        )
        assert wrong.status_code == 400
        assert wrong.json()["error"]["code"] == "validation_error"

        # A second session is invalidated by the epoch increment on change.
        second = csrf_client()
        assert login(second, admin.email, data["password"]).status_code == 200
        changed = post(
            client,
            "/api/v1/auth/password/change/",
            {"current_password": data["password"], "new_password": NEW_PASSWORD},
        )
        assert changed.status_code == 204
        assert not credentials.exists()
        me_after = client.get("/api/v1/auth/me/")
        assert me_after.status_code == 200
        assert me_after.json()["must_change_password"] is False
        assert client.get("/api/v1/projects/").status_code == 200
        assert second.get("/api/v1/auth/me/").status_code == 401
        assert SecurityEvent.objects.filter(event_type="password_changed", user=admin).exists()
        # Flag persists as cleared across logout/login and the old password fails.
        post(client, "/api/v1/auth/logout/", {})
        assert login(client, admin.email, data["password"]).status_code == 401
        fresh = csrf_client()
        assert login(fresh, admin.email, NEW_PASSWORD).status_code == 200
        assert fresh.get("/api/v1/auth/me/").json()["must_change_password"] is False
        assert fresh.get("/api/v1/projects/").status_code == 200
        # The other user's normal session and role are unaffected.
        other_client = force_login_with_markers(csrf_client(), owner)
        assert other_client.get(f"/api/v1/projects/{project_id}/").status_code == 200
        assert other_client.get("/api/v1/auth/me/").json()["must_change_password"] is False


def test_s32_credentials_file_not_consumed_for_other_user(tmp_path: Path) -> None:
    env = _default_bootstrap_settings(tmp_path)
    credentials = Path(env["BOOTSTRAP_ADMIN_CREDENTIALS_FILE"])
    with override_settings(**env):
        call_command("bootstrap", stdout=io.StringIO())
    other = make_user("normal@example.com", password=PASSWORD)
    client = force_login_with_markers(csrf_client(), other)
    post(
        client,
        "/api/v1/auth/password/change/",
        {"current_password": PASSWORD, "new_password": NEW_PASSWORD},
    )
    assert credentials.exists()


def test_s32_logout_and_revoke_all_allowed_while_restricted(tmp_path: Path) -> None:
    env = _default_bootstrap_settings(tmp_path)
    credentials = Path(env["BOOTSTRAP_ADMIN_CREDENTIALS_FILE"])
    with override_settings(**env):
        call_command("bootstrap", stdout=io.StringIO())
    admin = User.objects.get()
    data = json.loads(credentials.read_text(encoding="utf-8"))
    client = csrf_client()
    assert login(client, admin.email, data["password"]).status_code == 200
    assert post(client, "/api/v1/auth/logout/", {}).status_code == 204
    client2 = csrf_client()
    assert login(client2, admin.email, data["password"]).status_code == 200
    assert post(client2, "/api/v1/auth/sessions/revoke-all/", {}).status_code == 204
    assert credentials.exists()
    assert Project.objects.count() == 0
