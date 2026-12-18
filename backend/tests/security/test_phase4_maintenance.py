"""Phase 4A maintenance-mode flag, middleware, command and restore integration."""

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
from django.test import Client, override_settings

from apps.core import maintenance

pytestmark = pytest.mark.django_db


def _maintenance_settings(tmp_path: Path) -> dict[str, Any]:
    return {"MAINTENANCE_FLAG_PATH": str(tmp_path / "data" / "maintenance")}


def test_maintenance_flag_shape_command_and_middleware_503_envelope(tmp_path: Path) -> None:
    settings = _maintenance_settings(tmp_path)
    client = Client()
    with override_settings(**settings):
        out = io.StringIO()
        call_command("maintenance_mode", "--enable", stdout=out)
        state = json.loads(out.getvalue())
        assert state["enabled"] is True
        flag = Path(str(settings["MAINTENANCE_FLAG_PATH"]))
        assert flag.is_file()
        assert stat.S_IMODE(flag.stat().st_mode) == 0o600

        live = client.get("/api/v1/health/live")
        assert live.status_code == 200
        live_slash = client.get("/api/v1/health/live/")
        assert live_slash.status_code == 200
        ready = client.get("/api/v1/health/ready")
        assert ready.status_code == 200
        blocked = client.get("/api/v1/projects/", HTTP_X_REQUEST_ID="maint-req-1")
        assert blocked.status_code == 503
        assert blocked["X-Request-ID"] == "maint-req-1"
        assert blocked["Retry-After"] == "120"
        body = blocked.json()
        assert body["error"]["code"] == "maintenance_mode"
        assert body["error"]["details"] == {}
        assert body["error"]["request_id"] == "maint-req-1"
        assert body["error"]["message"] == "Service is in maintenance mode."
        # Non-health public paths are blocked too; S01 public set unchanged.
        blocked_invite = client.get("/api/v1/invitations/example/")
        assert blocked_invite.status_code == 503

        out = io.StringIO()
        call_command("maintenance_mode", "--disable", stdout=out)
        assert json.loads(out.getvalue())["enabled"] is False
        assert not flag.exists()
        normal = client.get("/api/v1/projects/")
        assert normal.status_code == 401
        assert normal.json()["error"]["code"] == "unauthenticated"

        out = io.StringIO()
        call_command("maintenance_mode", "--status", stdout=out)
        assert json.loads(out.getvalue())["enabled"] is False
        with pytest.raises(CommandError, match="choose only one"):
            call_command("maintenance_mode", "--enable", "--disable")


def test_maintenance_flag_symlink_fails_closed_and_is_never_followed(tmp_path: Path) -> None:
    settings = _maintenance_settings(tmp_path)
    flag = Path(str(settings["MAINTENANCE_FLAG_PATH"]))
    flag.parent.mkdir(parents=True, exist_ok=True)
    target = tmp_path / "real-target"
    target.write_text("not-the-flag\n", encoding="utf-8")
    flag.symlink_to(target)
    with override_settings(**settings):
        assert maintenance.is_enabled() is True
        assert maintenance.describe()["enabled"] is True
        with pytest.raises(maintenance.MaintenanceError):
            maintenance.enable()
        with pytest.raises(maintenance.MaintenanceError):
            maintenance.disable()
        with pytest.raises(CommandError, match="maintenance_mode failed"):
            call_command("maintenance_mode", "--disable")
        response = Client().get("/api/v1/projects/")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "maintenance_mode"
    assert target.read_text(encoding="utf-8") == "not-the-flag\n"
    assert os.readlink(flag) == str(target)
