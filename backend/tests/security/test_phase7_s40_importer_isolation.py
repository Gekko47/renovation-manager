"""S40 (Phase 7, ADR 0050): importer isolation and separate secret key."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import yaml
from django.test import override_settings

from config.checks import production_checks

ROOT = Path(__file__).resolve().parents[3]
BACKEND_DIR = ROOT / "backend"
VALID_SECRET = hashlib.sha256(b"renovation-manager-s40-main-test-only").hexdigest()
IMPORTER_SECRET = hashlib.sha256(b"renovation-manager-s40-importer-test-only").hexdigest()


def _compose() -> dict[str, Any]:
    data = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def _env(**overrides: str | None) -> dict[str, str]:
    env = os.environ.copy()
    for key in (
        "APP_ENV",
        "APP_SERVICE_ROLE",
        "APP_BIND",
        "ALLOW_DIRECT_EXPOSURE",
        "DJANGO_SETTINGS_MODULE",
        "DJANGO_SECRET_KEY",
        "DJANGO_SECRET_KEY_FILE",
        "IMPORTER_SECRET_KEY",
        "IMPORTER_SECRET_KEY_FILE",
        "DJANGO_ALLOWED_HOSTS",
        "PUBLIC_APP_URL",
        "CSRF_TRUSTED_ORIGINS",
        "TRUSTED_ORIGINS",
        "DATABASE_URL",
        "MEDIA_ROOT",
        "DATA_DIR",
        "SCAN_BACKEND",
        "CLAMAV_HOST",
        "DEBUG",
        "ALLOW_INSECURE_HTTP",
        "ENABLE_HSTS",
        "TASK_ALWAYS_EAGER",
        "FEATURE_URL_IMPORT",
        "PYTHONPATH",
        "PATH",
    ):
        env.pop(key, None)
    env.update(
        {
            "APP_ENV": "production",
            "APP_SERVICE_ROLE": "importer",
            "APP_BIND": "127.0.0.1",
            "ALLOW_DIRECT_EXPOSURE": "false",
            "DJANGO_SETTINGS_MODULE": "config.settings.production",
            "DJANGO_SECRET_KEY": VALID_SECRET,
            "IMPORTER_SECRET_KEY": IMPORTER_SECRET,
            "DJANGO_ALLOWED_HOSTS": "app.invalid",
            "PUBLIC_APP_URL": "https://app.invalid",
            "CSRF_TRUSTED_ORIGINS": "https://app.invalid",
            "TRUSTED_ORIGINS": "",
            "DATABASE_URL": "postgres://app:pw@db:5432/app",
            "MEDIA_ROOT": "/tmp/does-not-exist-importer-has-no-media",
            "DATA_DIR": "/tmp/does-not-exist-importer-no-data",
            "SCAN_BACKEND": "none",
            "CLAMAV_HOST": "",
            "DEBUG": "false",
            "ALLOW_INSECURE_HTTP": "false",
            "ENABLE_HSTS": "false",
            "TASK_ALWAYS_EAGER": "false",
            "FEATURE_URL_IMPORT": "false",
            "PYTHONPATH": str(BACKEND_DIR),
            "PATH": str(Path(sys.executable).parent) + os.pathsep + env.get("PATH", ""),
        }
    )
    for key, value in overrides.items():
        if value is None:
            env.pop(key, None)
        else:
            env[key] = value
    return env


def _run_python(code: str, **overrides: str | None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND_DIR,
        env=_env(**overrides),
        capture_output=True,
        text=True,
        timeout=60,
    )


def _run_check(**overrides: str | None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            str(BACKEND_DIR / "manage.py"),
            "check",
            "--tag",
            "production",
            "--fail-level",
            "ERROR",
        ],
        cwd=BACKEND_DIR,
        env=_env(**overrides),
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_s40_importer_profile_off_render_and_isolation() -> None:
    compose = _compose()
    services = compose["services"]
    assert set(services) == {"db", "app", "importer"}
    importer = services["importer"]
    assert importer.get("profiles") == ["imports"]
    assert importer.get("command") == [
        "python",
        "manage.py",
        "worker",
        "--queue",
        "imports",
        "--concurrency",
        "1",
        "--name",
        "importer",
    ]
    assert importer.get("networks") == ["private", "egress"]
    assert importer.get("volumes") is None
    assert "ports" not in importer
    assert importer.get("user") == "10001:10001"
    assert importer.get("read_only") is True
    assert importer.get("cap_drop") == ["ALL"]
    assert "no-new-privileges:true" in importer.get("security_opt", [])
    assert importer.get("init") is True
    assert importer.get("stop_grace_period") == "60s"
    health = " ".join(str(part) for part in importer["healthcheck"]["test"])
    assert "worker_heartbeat" in health
    assert "--queue imports" in health
    env = importer["environment"]
    assert env["APP_SERVICE_ROLE"] == "importer"
    assert env["FEATURE_URL_IMPORT"] == "${FEATURE_URL_IMPORT:-false}"
    # S40: the shared anchor must not leak the importer key into `app`, and the
    # importer must not inherit the main app signing key from the anchor.
    app_env = services["app"]["environment"]
    assert "IMPORTER_SECRET_KEY" not in app_env
    assert "IMPORTER_SECRET_KEY_FILE" not in app_env
    assert env.get("DJANGO_SECRET_KEY", "") == ""
    assert env.get("DJANGO_SECRET_KEY_FILE", "") == ""
    # Optional interpolation only: profile-off rendering without an importer key
    # must never fail Compose interpolation.
    assert env["IMPORTER_SECRET_KEY"] == "${IMPORTER_SECRET_KEY:-}"
    assert env["IMPORTER_SECRET_KEY_FILE"] == "${IMPORTER_SECRET_KEY_FILE:-}"
    compose_text = (ROOT / "compose.yaml").read_text(encoding="utf-8")
    assert "IMPORTER_SECRET_KEY:?" not in compose_text
    assert "IMPORTER_SECRET_KEY_FILE:?" not in compose_text
    assert env["IMPORTER_SECRET_KEY"] != "${DJANGO_SECRET_KEY:-}"
    # Profile-off service list excludes the importer and there is no bundled
    # Redis/Celery beat/frontend/worker service.
    assert "redis" not in services and "beat" not in services
    assert "worker" not in services and "frontend" not in services
    for example in (".env.example", "deploy/examples/env.production.example"):
        text = (ROOT / example).read_text(encoding="utf-8")
        assert "IMPORTER_SECRET_KEY=" in text, example
        assert "IMPORTER_SECRET_KEY_FILE=" in text, example
        assert "FEATURE_URL_IMPORT=false" in text, example


def test_s40_importer_profile_off_docker_compose_config() -> None:
    # Static proof always runs; when Docker is available also prove a real
    # profile-off render succeeds without any importer key and never gives the
    # importer key to `app`.
    compose = _compose()
    app_env = compose["services"]["app"]["environment"]
    assert "IMPORTER_SECRET_KEY" not in app_env
    assert "IMPORTER_SECRET_KEY_FILE" not in app_env
    docker = shutil.which("docker")
    if docker is None:
        return
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".s40-env-") as tmp:
        env_file = Path(tmp) / "compose.env"
        env_file.write_text(
            "POSTGRES_PASSWORD=placeholder-password\nPUBLIC_APP_URL=https://example.invalid\n",
            encoding="utf-8",
        )
        result = subprocess.run(
            [
                docker,
                "compose",
                "--env-file",
                str(env_file),
                "-f",
                str(ROOT / "compose.yaml"),
                "config",
                "--format",
                "json",
            ],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=60,
        )
    assert result.returncode == 0, result.stderr
    services = json.loads(result.stdout)["services"]
    assert "app" in services
    rendered_app_env = services["app"]["environment"]
    assert "IMPORTER_SECRET_KEY" not in rendered_app_env
    assert "IMPORTER_SECRET_KEY_FILE" not in rendered_app_env
    assert rendered_app_env.get("DJANGO_SECRET_KEY") == ""
    # The importer is profile-gated; if a Compose version includes it in this
    # render, it must still never receive the main app key.
    if "importer" in services:
        importer_env = services["importer"]["environment"]
        assert importer_env.get("DJANGO_SECRET_KEY", "") == ""
        assert importer_env.get("DJANGO_SECRET_KEY_FILE", "") == ""
        assert "IMPORTER_SECRET_KEY" in importer_env


def test_s40_secret_resolution_is_role_scoped(tmp_path: Path) -> None:
    missing = tmp_path / "missing_secret_file"
    # Non-importer role never resolves IMPORTER_SECRET_KEY_FILE, so a bad
    # importer key path cannot break the app role.
    app_result = _run_python(
        "import django; django.setup(); from django.conf import settings; "
        "print(settings.SECRET_KEY); print(settings.IMPORTER_SECRET_KEY)",
        APP_SERVICE_ROLE="app",
        IMPORTER_SECRET_KEY=None,
        IMPORTER_SECRET_KEY_FILE=str(missing),
    )
    assert app_result.returncode == 0, app_result.stderr
    assert app_result.stdout.splitlines() == [VALID_SECRET, ""]
    # Importer role never resolves the main DJANGO_*_FILE, so a bad main key
    # path cannot break the importer role.
    importer_result = _run_python(
        "import django; django.setup(); from django.conf import settings; "
        "print(settings.SECRET_KEY); print(settings.IMPORTER_SECRET_KEY)",
        APP_SERVICE_ROLE="importer",
        DJANGO_SECRET_KEY=None,
        DJANGO_SECRET_KEY_FILE=str(missing),
    )
    assert importer_result.returncode == 0, importer_result.stderr
    assert importer_result.stdout.splitlines() == [IMPORTER_SECRET, IMPORTER_SECRET]


def test_s40_importer_separate_secret_settings_and_e002() -> None:
    # Settings derive the importer SECRET_KEY from IMPORTER_SECRET_KEY only; the
    # main key is never reused as a fallback.
    result = _run_python(
        "import django; django.setup(); from django.conf import settings; "
        "print(settings.SECRET_KEY); print(settings.IMPORTER_SECRET_KEY)"
    )
    assert result.returncode == 0, result.stderr
    lines = result.stdout.strip().splitlines()
    assert lines == [IMPORTER_SECRET, IMPORTER_SECRET]
    assert VALID_SECRET not in result.stdout

    missing = _run_check(IMPORTER_SECRET_KEY=None)
    assert missing.returncode != 0
    output = missing.stdout + missing.stderr
    assert "core.E002" in output
    assert "IMPORTER_SECRET_KEY" in output
    assert VALID_SECRET not in output
    assert IMPORTER_SECRET not in output

    for bad in ("", "short-importer-key", "placeholder-importer-key-" + "x" * 40):
        result = _run_check(IMPORTER_SECRET_KEY=bad)
        assert result.returncode != 0, bad
        assert "core.E002" in (result.stdout + result.stderr), bad

    valid = _run_check()
    assert valid.returncode == 0, valid.stderr
    assert VALID_SECRET not in valid.stdout + valid.stderr
    assert IMPORTER_SECRET not in valid.stdout + valid.stderr


def test_s40_importer_secret_file_precedence_and_fail_closed(tmp_path: Path) -> None:
    key_path = tmp_path / "importer_key"
    key_path.write_text(IMPORTER_SECRET + "\n", encoding="utf-8")
    key_path.chmod(0o600)
    env_result = _run_check(IMPORTER_SECRET_KEY=None, IMPORTER_SECRET_KEY_FILE=str(key_path))
    assert env_result.returncode == 0, env_result.stderr
    assert IMPORTER_SECRET not in env_result.stdout + env_result.stderr

    # Env wins over _FILE when both are present.
    precedence = _run_python(
        "import django; django.setup(); "
        "from django.conf import settings; print(settings.SECRET_KEY)",
        IMPORTER_SECRET_KEY=IMPORTER_SECRET,
        IMPORTER_SECRET_KEY_FILE=str(key_path),
    )
    assert precedence.returncode == 0, precedence.stderr
    assert precedence.stdout.strip() == IMPORTER_SECRET

    insecure = tmp_path / "insecure_key"
    insecure.write_text(IMPORTER_SECRET + "\n", encoding="utf-8")
    insecure.chmod(0o644)
    empty = tmp_path / "empty_key"
    empty.write_text("", encoding="utf-8")
    empty.chmod(0o600)
    missing = tmp_path / "missing_key"
    for path, expected in (
        (insecure, "insecure file"),
        (empty, "empty file"),
        (missing, "missing or unreadable file"),
    ):
        result = _run_check(IMPORTER_SECRET_KEY=None, IMPORTER_SECRET_KEY_FILE=str(path))
        assert result.returncode != 0, path
        output = result.stdout + result.stderr
        assert "IMPORTER_SECRET_KEY_FILE" in output
        assert expected in output
        assert str(path) in output
        assert IMPORTER_SECRET not in output
    assert stat.S_IMODE(key_path.stat().st_mode) == 0o600


def test_s40_importer_role_production_checks_require_importer_key(tmp_path: Path) -> None:
    base = {
        "APP_ENV": "production",
        "APP_SERVICE_ROLE": "importer",
        "APP_BIND": "127.0.0.1",
        "APP_PORT": 8080,
        "ALLOW_DIRECT_EXPOSURE": False,
        "TRUSTED_PROXY_CIDRS": [],
        "TRUSTED_ORIGINS": [],
        "DEBUG": False,
        "ALLOW_INSECURE_HTTP": False,
        "SECRET_KEY": VALID_SECRET,
        "ALLOWED_HOSTS": ["app.invalid"],
        "PUBLIC_APP_URL": "https://app.invalid",
        "DATABASE_URL": "postgres://app:pw@db:5432/app",
        "CSRF_TRUSTED_ORIGINS": ["https://app.invalid"],
        "SESSION_COOKIE_SECURE": True,
        "CSRF_COOKIE_SECURE": True,
        "MEDIA_ROOT": str(tmp_path / "no-media"),
        "SCAN_BACKEND": "none",
        "CLAMAV_HOST": "",
        "TASK_ALWAYS_EAGER": False,
    }
    with override_settings(**base, IMPORTER_SECRET_KEY=""):
        errors = [error for error in production_checks() if error.id == "core.E002"]
    assert errors
    assert "IMPORTER_SECRET_KEY" in errors[0].msg
    with override_settings(**base, IMPORTER_SECRET_KEY=IMPORTER_SECRET):
        assert production_checks() == []

    # Non-importer roles do not require an importer key.
    with override_settings(**{**base, "APP_SERVICE_ROLE": "app"}, IMPORTER_SECRET_KEY=""):
        errors = [error for error in production_checks() if error.id == "core.E002"]
    assert errors == []


def test_s40_importer_role_does_not_register_periodic_tasks() -> None:
    from types import SimpleNamespace

    from apps.core.tasking import configure_procrastinate_app

    app = SimpleNamespace(
        periodic_registry=SimpleNamespace(periodic_tasks={"a": object(), "b": object()})
    )
    with override_settings(APP_SERVICE_ROLE="importer"):
        configure_procrastinate_app(app)
    assert app.periodic_registry.periodic_tasks == {}
