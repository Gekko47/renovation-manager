"""S23 production startup fail-closed tests (plan §11.2, ADR 0029)."""

from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from django.core.checks import Error
from django.core.checks.registry import run_checks
from django.test import override_settings
from rest_framework.test import APIClient

import config.checks as checks_module
from apps.core import views as core_views
from apps.projects.checks import capability_map_checks
from config.checks import (
    MEDIA_MARKER,
    PLACEHOLDERS,
    production_checks,
    trusted_proxy_checks,
)

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent
ENTRYPOINT = BACKEND_DIR / "entrypoint.sh"
PRODUCTION_EXAMPLE = ROOT_DIR / "deploy/examples/env.production.example"
VALID_SECRET = "Q7m2vN9xR4tK8pL3sW6yB1cF5hJ0dG2zA9eU4iO7rT3qX8nM6kC"


def _prod_settings(tmp_path: Path, **overrides: Any) -> dict[str, Any]:
    (tmp_path / MEDIA_MARKER).write_text("ok\n")
    values: dict[str, Any] = {
        "APP_ENV": "production",
        "APP_BIND": "127.0.0.1",
        "APP_PORT": 8080,
        "ALLOW_DIRECT_EXPOSURE": False,
        "TRUSTED_PROXY_CIDRS": [],
        "DEBUG": False,
        "SECRET_KEY": VALID_SECRET,
        "ALLOWED_HOSTS": ["app.invalid"],
        "PUBLIC_APP_URL": "https://app.invalid",
        "DATABASE_URL": "postgres://app:pw@db:5432/app",
        "CSRF_TRUSTED_ORIGINS": ["https://app.invalid"],
        "SESSION_COOKIE_SECURE": True,
        "CSRF_COOKIE_SECURE": True,
        "MEDIA_ROOT": str(tmp_path),
        "SCAN_BACKEND": "clamav",
        "CLAMAV_HOST": "scanner.example.invalid",
        "TASK_ALWAYS_EAGER": False,
    }
    values.update(overrides)
    return values


def _ids(tmp_path: Path, **overrides: Any) -> set[str]:
    with override_settings(**_prod_settings(tmp_path, **overrides)):
        return {error.id for error in production_checks() if error.id}


def _prod_env(
    tmp_path: Path,
    *,
    create_marker: bool = True,
    **overrides: str | None,
) -> dict[str, str]:
    if create_marker:
        (tmp_path / MEDIA_MARKER).write_text("ok\n")
    env = os.environ.copy()
    managed = (
        "APP_ENV",
        "APP_SERVICE_ROLE",
        "APP_BIND",
        "APP_PORT",
        "ALLOW_DIRECT_EXPOSURE",
        "TRUSTED_PROXY_CIDRS",
        "DJANGO_SETTINGS_MODULE",
        "DJANGO_SECRET_KEY",
        "DJANGO_SECRET_KEY_FILE",
        "IMPORTER_SECRET_KEY",
        "IMPORTER_SECRET_KEY_FILE",
        "DJANGO_ALLOWED_HOSTS",
        "PUBLIC_APP_URL",
        "CSRF_TRUSTED_ORIGINS",
        "DATABASE_URL",
        "MEDIA_ROOT",
        "SCAN_BACKEND",
        "CLAMAV_HOST",
        "DEBUG",
        "EMAIL_HOST",
        "SESSION_COOKIE_SECURE",
        "CSRF_COOKIE_SECURE",
        "ENABLE_HSTS",
        "FEATURE_URL_IMPORT",
        "TASK_ALWAYS_EAGER",
    )
    for key in managed:
        env.pop(key, None)
    env.update(
        {
            "APP_ENV": "production",
            "APP_SERVICE_ROLE": "backend",
            "APP_BIND": "127.0.0.1",
            "APP_PORT": "8080",
            "ALLOW_DIRECT_EXPOSURE": "false",
            "TRUSTED_PROXY_CIDRS": "",
            "DJANGO_SETTINGS_MODULE": "config.settings.production",
            "DJANGO_SECRET_KEY": VALID_SECRET,
            # Phase 7 S40: importer has its own separate key; valid by default
            # so role tests can exercise bad DJANGO/importer key overrides.
            "IMPORTER_SECRET_KEY": VALID_SECRET,
            "DJANGO_ALLOWED_HOSTS": "app.invalid,backend",
            "PUBLIC_APP_URL": "https://app.invalid",
            "DATABASE_URL": "postgres://app:pw@db:5432/app",
            "MEDIA_ROOT": str(tmp_path),
            "SCAN_BACKEND": "clamav",
            "CLAMAV_HOST": "scanner.example.invalid",
            "DEBUG": "false",
            "ENABLE_HSTS": "false",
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


def _run_entrypoint(
    tmp_path: Path,
    env: dict[str, str],
    *,
    marker_name: str = "wrapped-command-ran",
) -> tuple[subprocess.CompletedProcess[str], Path]:
    marker = tmp_path / marker_name
    script = f"from pathlib import Path; Path({str(marker)!r}).write_text('ran')"
    result = subprocess.run(
        ["/bin/sh", str(ENTRYPOINT), sys.executable, "-c", script],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    return result, marker


def _run_manage_entrypoint(env: dict[str, str], *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            "/bin/sh",
            str(ENTRYPOINT),
            sys.executable,
            str(BACKEND_DIR / "manage.py"),
            *args,
        ],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def _operator_env(tmp_path: Path) -> tuple[dict[str, str], Path]:
    data_dir = tmp_path / "operator-data"
    media_root = tmp_path / "operator-media"
    env = _prod_env(
        tmp_path,
        create_marker=False,
        DJANGO_SECRET_KEY=None,
        APP_SERVICE_ROLE="backend",
        RUN_BOOTSTRAP="true",
        DATA_DIR=str(data_dir),
        MEDIA_ROOT=str(media_root),
        BACKUP_DIR=str(data_dir / "backups"),
    )
    env.pop("DJANGO_SECRET_KEY_FILE", None)
    return env, data_dir


def test_s23_healthy_production_config_passes(tmp_path: Path) -> None:
    with override_settings(**_prod_settings(tmp_path)):
        errors = production_checks()
    assert errors == []


def test_s23_task_always_eager_rejected_in_production(tmp_path: Path) -> None:
    assert "core.E014" in _ids(tmp_path, TASK_ALWAYS_EAGER=True)
    assert "core.E014" not in _ids(tmp_path)
    env = _prod_env(tmp_path, TASK_ALWAYS_EAGER="true")
    result, marker = _run_entrypoint(tmp_path, env)
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert not marker.exists()
    assert "core.E014" in output
    with override_settings(**_prod_settings(tmp_path)):
        tagged = [e for e in run_checks(tags=["production"]) if e.is_serious()]
    assert tagged == []
    assert "production" in getattr(production_checks, "tags", ())
    assert "production" in getattr(capability_map_checks, "tags", ())


def test_s23_debug_on_rejected_and_production_settings_force_off(tmp_path: Path) -> None:
    assert "core.E001" in _ids(tmp_path, DEBUG=True)
    env = os.environ.copy()
    env.update(
        {
            "APP_ENV": "production",
            "DJANGO_SETTINGS_MODULE": "config.settings.production",
            "DEBUG": "true",
        }
    )
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import django; django.setup(); from django.conf import settings; "
            "print(settings.DEBUG)",
        ],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == "False"


@pytest.mark.parametrize(
    "secret",
    [
        "",
        "short-secret-ABC123",
        "x" * 49,
        "dev-only-change-me-placeholder-not-for-production-0000000000",
        "replace-with-at-least-50-random-characters-value-here-0000",
        "some-placeholder-value-with-50-plus-characters-0000000000",
    ],
)
def test_s23_secret_missing_short_or_placeholder_rejected(tmp_path: Path, secret: str) -> None:
    assert "core.E002" in _ids(tmp_path, SECRET_KEY=secret)


def test_s23_production_example_secret_placeholder_rejected(tmp_path: Path) -> None:
    lines = PRODUCTION_EXAMPLE.read_text().splitlines()
    secret = next(line.split("=", 1)[1] for line in lines if line.startswith("DJANGO_SECRET_KEY="))
    assert len(secret) >= 50
    assert secret in PLACEHOLDERS
    assert "core.E002" in _ids(tmp_path, SECRET_KEY=secret)


@pytest.mark.parametrize("hosts", [[], ["app.invalid", "*"], ["*"], ["app.invalid", " "]])
def test_s23_allowed_hosts_empty_or_wildcard_rejected(tmp_path: Path, hosts: list[str]) -> None:
    assert "core.E003" in _ids(tmp_path, ALLOWED_HOSTS=hosts)


@pytest.mark.parametrize(
    "public_url",
    ["", "http://app.invalid", "ftp://app.invalid"],
)
def test_s23_public_app_url_requires_https(tmp_path: Path, public_url: str) -> None:
    assert "core.E004" in _ids(tmp_path, PUBLIC_APP_URL=public_url)


@pytest.mark.parametrize("database_url", ["", "sqlite:///tmp/db.sqlite3", "mysql://u:p@db/app"])
def test_s23_database_url_missing_or_misconfigured_rejected(
    tmp_path: Path, database_url: str
) -> None:
    assert "core.E005" in _ids(tmp_path, DATABASE_URL=database_url)


def test_s23_redis_health_check_retired_without_redis_url(tmp_path: Path) -> None:
    # Phase 5 GO (ADR 0046): Redis is removed; core.E006 is retired and no
    # REDIS_URL is required or validated.
    assert "core.E006" not in _ids(tmp_path)
    assert "core.E006" not in _ids(tmp_path, REDIS_URL="")
    assert "core.E006" not in _ids(tmp_path, REDIS_URL="http://redis:6379/0")


@pytest.mark.parametrize(
    "origins",
    [[], ["http://app.invalid"], ["https://*"], ["https://app.invalid", "*"]],
)
def test_s23_csrf_trusted_origins_empty_or_wildcard_rejected(
    tmp_path: Path, origins: list[str]
) -> None:
    assert "core.E007" in _ids(tmp_path, CSRF_TRUSTED_ORIGINS=origins)


def test_s23_media_marker_missing_or_unwritable_rejected(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    values = _prod_settings(tmp_path)
    (tmp_path / MEDIA_MARKER).unlink()
    with override_settings(**values):
        ids = {error.id for error in production_checks()}
    assert "core.E010" in ids
    assert "core.E012" not in ids

    (tmp_path / MEDIA_MARKER).write_text("ok\n")

    def _deny_access(*_args: object, **_kwargs: object) -> bool:
        return False

    monkeypatch.setattr(checks_module.os, "access", _deny_access)
    with override_settings(**values):
        ids = {error.id for error in production_checks()}
    assert "core.E012" in ids
    assert "core.E010" not in ids

    monkeypatch.undo()
    with override_settings(**values):
        assert production_checks() == []


@pytest.mark.parametrize("backend", ["eicar_stub", "", "antivirus"])
def test_s23_stub_scanner_rejected(tmp_path: Path, backend: str) -> None:
    assert "core.E011" in _ids(tmp_path, SCAN_BACKEND=backend)


def test_s23_none_and_explicit_clamav_modes_accepted(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO):
        assert "core.E011" not in _ids(tmp_path, SCAN_BACKEND="none")
    assert "SCAN_BACKEND=none" in caplog.text
    assert "core.E011" not in _ids(
        tmp_path, SCAN_BACKEND="clamav", CLAMAV_HOST="scanner.example.invalid"
    )
    # clamav requires an explicit non-default host.
    assert "core.E011" in _ids(tmp_path, SCAN_BACKEND="clamav", CLAMAV_HOST="")
    assert "core.E011" in _ids(tmp_path, SCAN_BACKEND="clamav", CLAMAV_HOST="clamav")


def test_s23_check_production_target_exercises_both_accepted_scan_modes() -> None:
    makefile = (ROOT_DIR / "Makefile").read_text()
    target_start = makefile.index("check-production:")
    target_end = makefile.index("\n# Pinned scanner provisioning", target_start)
    target = makefile[target_start:target_end]
    assert "SCAN_BACKEND=none" in target
    assert "SCAN_BACKEND=clamav" in target
    assert "CLAMAV_HOST='scanner.invalid'" in target or "CLAMAV_HOST=scanner.invalid" in target
    assert "SCAN_BACKEND=eicar_stub" not in target  # stub must fail, not be the passing env
    assert "APP_BIND=127.0.0.1" in target
    assert "ALLOW_DIRECT_EXPOSURE=false" in target
    assert "TRUSTED_PROXY_CIDRS=" in target


def test_s23_insecure_cookie_checks_rejected(tmp_path: Path) -> None:
    ids = _ids(tmp_path, SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False)
    assert {"core.E008", "core.E009"} <= ids


@pytest.mark.parametrize(
    "app_bind",
    ["127.0.0.1", "127.1.2.3", "::1", "[::1]", "localhost"],
)
def test_s23_loopback_app_bind_passes_without_direct_exposure(
    tmp_path: Path, app_bind: str
) -> None:
    assert "core.E013" not in _ids(tmp_path, APP_BIND=app_bind)


@pytest.mark.parametrize(
    "app_bind",
    ["0.0.0.0", "::", "192.0.2.10", "app.invalid", ""],
)
def test_s23_non_loopback_app_bind_requires_explicit_direct_exposure(
    tmp_path: Path, app_bind: str
) -> None:
    assert "core.E013" in _ids(tmp_path, APP_BIND=app_bind, ALLOW_DIRECT_EXPOSURE=False)
    assert "core.E013" not in _ids(tmp_path, APP_BIND=app_bind, ALLOW_DIRECT_EXPOSURE=True)


def test_s23_entrypoint_refuses_non_loopback_bind_without_direct_exposure(
    tmp_path: Path,
) -> None:
    env = _prod_env(tmp_path, APP_BIND="0.0.0.0", ALLOW_DIRECT_EXPOSURE="false")
    result, marker = _run_entrypoint(tmp_path, env)
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert not marker.exists()
    assert "core.E013" in output

    allowed_env = _prod_env(
        tmp_path,
        APP_BIND="0.0.0.0",
        ALLOW_DIRECT_EXPOSURE="true",
        TRUSTED_PROXY_CIDRS="10.0.0.0/8",
    )
    allowed_result, allowed_marker = _run_entrypoint(
        tmp_path, allowed_env, marker_name="wrapped-command-ran-allowed"
    )
    assert allowed_result.returncode == 0, allowed_result.stderr
    assert allowed_marker.exists()


def test_s23_trusted_proxy_cidr_warning_for_malformed_and_wildcards() -> None:
    with override_settings(TRUSTED_PROXY_CIDRS=["10.0.0.0/8", "10.0.0.0/33", "0.0.0.0/0", "::/0"]):
        warnings = trusted_proxy_checks()
    assert [warning.id for warning in warnings] == ["core.W001"]
    assert "10.0.0.0/33" in warnings[0].msg
    assert "0.0.0.0/0" in warnings[0].msg
    assert "::/0" in warnings[0].msg
    with override_settings(TRUSTED_PROXY_CIDRS=["10.0.0.0/8", "::1/128"]):
        assert trusted_proxy_checks() == []


def test_s23_production_checks_gated_to_production(tmp_path: Path) -> None:
    with override_settings(
        APP_ENV="development",
        DEBUG=True,
        SECRET_KEY="short",
        ALLOWED_HOSTS=["*"],
        PUBLIC_APP_URL="http://localhost:3000",
        DATABASE_URL="",
        CSRF_TRUSTED_ORIGINS=[],
        SESSION_COOKIE_SECURE=False,
        CSRF_COOKIE_SECURE=False,
        MEDIA_ROOT=str(tmp_path / "missing"),
        SCAN_BACKEND="eicar_stub",
    ):
        assert production_checks() == []


def test_s23_capability_map_check_is_production_error_on_missing_map() -> None:
    class _MissingCapabilityView:
        capability_map: dict[str, str] = {}

    pattern = SimpleNamespace(
        callback=SimpleNamespace(cls=_MissingCapabilityView, actions={"list": "list"})
    )
    resolver = SimpleNamespace(url_patterns=[pattern])
    import apps.projects.checks as projects_checks

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(projects_checks, "get_resolver", lambda: resolver)
        errors = run_checks(tags=["production"])
    cap_errors = [e for e in errors if e.id == "projects.E001"]
    assert len(cap_errors) == 1
    assert isinstance(cap_errors[0], Error)
    assert cap_errors[0].is_serious()


@pytest.mark.django_db
def test_s23_health_ready_availability_probe_leaks_no_details(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = APIClient()
    with override_settings(APP_ENV="production", MEDIA_ROOT=str(tmp_path)):
        monkeypatch.setattr(core_views, "_db_ok", lambda: False)
        monkeypatch.setattr(core_views, "_migrations_ok", lambda: True)
        response = client.get("/api/v1/health/ready/")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable"}
        assert set(response.json()) == {"status"}

        monkeypatch.setattr(core_views, "_db_ok", lambda: True)
        monkeypatch.setattr(core_views, "_migrations_ok", lambda: False)
        response = client.get("/api/v1/health/ready/")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable"}

        monkeypatch.setattr(core_views, "_migrations_ok", lambda: True)
        response = client.get("/api/v1/health/ready/")
        assert response.status_code == 503
        assert response.json() == {"status": "unavailable"}

        (tmp_path / MEDIA_MARKER).write_text("ok\n")
        response = client.get("/api/v1/health/ready/")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


@pytest.mark.parametrize(
    ("hosts", "public_url", "expected"),
    [
        (None, "https://home.invalid", ["home.invalid", "app", "localhost"]),
        ("", "https://home.invalid:8443/x", ["home.invalid", "app", "localhost"]),
        ("", "https://[fd00::1]:8080", ["[fd00::1]", "app", "localhost"]),
        ("other.invalid", "https://home.invalid", ["other.invalid"]),
        ("*", "https://home.invalid", ["*"]),
        ("", "https://", []),
        ("", "https://[bad", []),
    ],
)
def test_s23_allowed_hosts_follow_public_url_only_when_unset(
    tmp_path: Path, hosts: str | None, public_url: str, expected: list[str]
) -> None:
    env = _prod_env(tmp_path, DJANGO_ALLOWED_HOSTS=hosts, PUBLIC_APP_URL=public_url)
    script = (
        "import json; from django.conf import settings; print(json.dumps(settings.ALLOWED_HOSTS))"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == expected


def test_s23_entrypoint_healthy_production_startup_passes(tmp_path: Path) -> None:
    env = _prod_env(tmp_path)
    result, marker = _run_entrypoint(tmp_path, env)
    assert result.returncode == 0, result.stderr
    assert marker.exists()
    assert "System check identified no issues" in result.stdout
    assert VALID_SECRET not in result.stdout
    assert VALID_SECRET not in result.stderr


@pytest.mark.parametrize(
    ("overrides", "create_marker", "expected"),
    [
        (
            {"DJANGO_SETTINGS_MODULE": "config.settings.base", "DEBUG": "true"},
            True,
            "DEBUG must be off in production.",
        ),
        ({"DJANGO_SECRET_KEY": "short-secret-ABC123"}, True, "core.E002"),
        (
            {"DJANGO_SECRET_KEY": ("replace-with-at-least-50-random-characters-value-here-0000")},
            True,
            "core.E002",
        ),
        ({"DJANGO_ALLOWED_HOSTS": "*"}, True, "core.E003"),
        # Unset hosts follow PUBLIC_APP_URL, so they are only empty or wildcard
        # when that URL is.
        ({"DJANGO_ALLOWED_HOSTS": "", "PUBLIC_APP_URL": "https://"}, True, "core.E003"),
        ({"DJANGO_ALLOWED_HOSTS": "", "PUBLIC_APP_URL": "https://*"}, True, "core.E003"),
        ({"PUBLIC_APP_URL": "http://app.invalid"}, True, "core.E004"),
        ({"CSRF_TRUSTED_ORIGINS": "https://*"}, True, "core.E007"),
        ({"SCAN_BACKEND": "eicar_stub"}, True, "core.E011"),
        ({"SCAN_BACKEND": "clamav", "CLAMAV_HOST": None}, True, "core.E011"),
        ({"SCAN_BACKEND": "clamav", "CLAMAV_HOST": "clamav"}, True, "core.E011"),
        ({}, False, "core.E010"),
        ({"DATABASE_URL": ""}, True, "core.E005"),
        ({"DATABASE_URL": "sqlite:///tmp/rm-prod-test.sqlite3"}, True, "core.E005"),
    ],
)
def test_s23_entrypoint_refuses_bad_production_startup(
    tmp_path: Path,
    overrides: dict[str, str],
    create_marker: bool,
    expected: str,
) -> None:
    env = _prod_env(tmp_path, create_marker=create_marker, **overrides)
    result, marker = _run_entrypoint(tmp_path, env)
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert not marker.exists(), "wrapped command must not start on failed check"
    assert expected in output
    assert VALID_SECRET not in output
    if "DJANGO_SECRET_KEY" in overrides:
        assert overrides["DJANGO_SECRET_KEY"] not in output


def test_s23_entrypoint_refuses_malformed_database_url(tmp_path: Path) -> None:
    env = _prod_env(tmp_path, DATABASE_URL="not-a-url")
    result, marker = _run_entrypoint(tmp_path, env)
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert not marker.exists()
    assert "DATABASE_URL is invalid" in output


@pytest.mark.parametrize(
    ("app_env", "settings_module"),
    [
        ("development", "config.settings.development"),
        ("test", "config.settings.test"),
    ],
)
def test_s23_entrypoint_leaves_dev_and_test_startup_unaffected(
    tmp_path: Path, app_env: str, settings_module: str
) -> None:
    env = _prod_env(
        tmp_path,
        create_marker=False,
        APP_ENV=app_env,
        DJANGO_SETTINGS_MODULE=settings_module,
        DEBUG="true",
        DJANGO_SECRET_KEY="short",
        PUBLIC_APP_URL="http://localhost:3000",
        DATABASE_URL="",
        SCAN_BACKEND="eicar_stub",
    )
    result, marker = _run_entrypoint(tmp_path, env)
    assert result.returncode == 0, result.stderr
    assert marker.exists()
    assert "System check identified" not in result.stdout
    assert "System check identified" not in result.stderr


def test_s23_dockerfile_uses_startup_entrypoint() -> None:
    # Phase 6B/7 (ADR 0048/0050): single root Dockerfile; the combined app
    # runner starts web + worker children through the entrypoint gate.
    dockerfile = (BACKEND_DIR.parent / "Dockerfile").read_text()
    assert "COPY backend/entrypoint.sh ./entrypoint.sh" in dockerfile
    assert 'ENTRYPOINT ["/app/entrypoint.sh"]' in dockerfile
    assert "COPY backend/runner.py ./runner.py" in dockerfile
    assert 'CMD ["python", "runner.py"]' in dockerfile
    assert "ghcr.io/astral-sh/uv:0.14.0" in dockerfile
    assert "gunicorn.conf.py" in dockerfile
    runner = (BACKEND_DIR / "runner.py").read_text()
    assert "--config" in runner
    assert "config.wsgi:application" in runner
    gunicorn = (BACKEND_DIR / "gunicorn.conf.py").read_text()
    assert "GUNICORN_WORKERS" in gunicorn
    assert os.access(ENTRYPOINT, os.X_OK)
    script = ENTRYPOINT.read_text()
    assert "APP_ENV:-" in script and "production" in script
    assert "SETTINGS_MODULE" in script and "config.settings.production" in script
    assert "manage.py" in script
    assert "check --tag production --fail-level ERROR" in script


@pytest.mark.parametrize("role", ["importer"])
def test_s23_media_exempt_roles_skip_only_media_checks(tmp_path: Path, role: str) -> None:
    missing_root = tmp_path / "no-media"
    values = _prod_settings(
        tmp_path,
        APP_SERVICE_ROLE=role,
        MEDIA_ROOT=str(missing_root),
        IMPORTER_SECRET_KEY=VALID_SECRET,
    )
    with override_settings(**values):
        assert production_checks() == []
    bad_values = _prod_settings(
        tmp_path,
        APP_SERVICE_ROLE=role,
        MEDIA_ROOT=str(missing_root),
        IMPORTER_SECRET_KEY="short",
        DEBUG=True,
        SECRET_KEY="short",
        ALLOWED_HOSTS=["*"],
        PUBLIC_APP_URL="http://app.invalid",
        DATABASE_URL="",
        CSRF_TRUSTED_ORIGINS=[],
        SESSION_COOKIE_SECURE=False,
        CSRF_COOKIE_SECURE=False,
        SCAN_BACKEND="eicar_stub",
    )
    with override_settings(**bad_values):
        ids = {error.id for error in production_checks()}
    assert {
        "core.E001",
        "core.E002",
        "core.E003",
        "core.E004",
        "core.E005",
        "core.E007",
        "core.E008",
        "core.E009",
        "core.E011",
    } <= ids
    assert "core.E010" not in ids and "core.E012" not in ids


@pytest.mark.parametrize("role", ["backend", "app", "worker", "", "unknown", "BACKEND", None])
def test_s23_non_exempt_or_unknown_role_requires_media_marker(
    tmp_path: Path, role: str | None
) -> None:
    values = _prod_settings(tmp_path, APP_SERVICE_ROLE=role)
    (tmp_path / MEDIA_MARKER).unlink()
    with override_settings(**values):
        assert "core.E010" in {error.id for error in production_checks()}
    (tmp_path / MEDIA_MARKER).write_text("ok\n")
    with override_settings(**values):
        assert production_checks() == []


@pytest.mark.parametrize(
    ("role", "marker_required"),
    [
        ("backend", True),
        ("app", True),
        ("worker", True),
        ("importer", False),
    ],
)
def test_s23_entrypoint_role_media_policy(tmp_path: Path, role: str, marker_required: bool) -> None:
    env = _prod_env(tmp_path, create_marker=marker_required, APP_SERVICE_ROLE=role)
    result, marker = _run_entrypoint(tmp_path, env)
    assert result.returncode == 0, result.stderr
    assert marker.exists()
    assert "System check identified no issues" in result.stdout
    assert (tmp_path / MEDIA_MARKER).exists() is marker_required


@pytest.mark.parametrize("role", ["importer"])
def test_s23_media_exempt_roles_still_refuse_bad_startup(tmp_path: Path, role: str) -> None:
    env = _prod_env(
        tmp_path,
        create_marker=False,
        APP_SERVICE_ROLE=role,
        DJANGO_SECRET_KEY="short-secret-ABC123",
        IMPORTER_SECRET_KEY="short-secret-ABC123",
        SCAN_BACKEND="eicar_stub",
    )
    result, marker = _run_entrypoint(tmp_path, env)
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert not marker.exists()
    assert "core.E002" in output
    assert "core.E011" in output


@pytest.mark.parametrize("role", [None, "", "unknown", "Worker", "imports"])
def test_s23_entrypoint_unset_or_invalid_role_cannot_bypass_media_check(
    tmp_path: Path, role: str | None
) -> None:
    env = _prod_env(tmp_path, create_marker=False, APP_SERVICE_ROLE=role)
    result, marker = _run_entrypoint(tmp_path, env)
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert not marker.exists()
    assert "core.E010" in output


@pytest.mark.parametrize("app_env", [None, "development"])
def test_s23_production_settings_force_production_semantics(
    tmp_path: Path, app_env: str | None
) -> None:
    env = _prod_env(tmp_path, create_marker=True, APP_ENV=app_env, EMAIL_HOST=None)
    code = (
        "import django; django.setup(); from django.conf import settings; "
        "print(settings.APP_ENV, settings.DEBUG, settings.MAILERS['default']['BACKEND'], "
        "settings.EMAIL_CONFIGURED)"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == (
        "production False django.core.mail.backends.locmem.EmailBackend False"
    )


def test_s23_production_smtp_settings_build_a_working_mailer(tmp_path: Path) -> None:
    env = _prod_env(
        tmp_path, create_marker=True, EMAIL_HOST="smtp.example.invalid", EMAIL_PORT="2525"
    )
    code = (
        "import django; django.setup(); from django.core.mail import mailers; "
        "m = mailers['default']; "
        "print(type(m).__module__, m.host, m.port, m.use_tls, m.timeout)"
    )
    result = subprocess.run(
        [sys.executable, "-W", "error::DeprecationWarning", "-c", code],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == (
        "django.core.mail.backends.smtp smtp.example.invalid 2525 True 20"
    )


@pytest.mark.parametrize("app_env", [None, "development"])
def test_s23_production_settings_fail_closed_without_production_app_env(
    tmp_path: Path, app_env: str | None
) -> None:
    env = _prod_env(
        tmp_path,
        create_marker=False,
        APP_ENV=app_env,
        DJANGO_SECRET_KEY="short-secret-ABC123",
        DJANGO_ALLOWED_HOSTS="*",
        PUBLIC_APP_URL="http://app.invalid",
        DATABASE_URL="",
        SCAN_BACKEND="eicar_stub",
    )
    result, marker = _run_entrypoint(tmp_path, env)
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert not marker.exists()
    for error_id in (
        "core.E002",
        "core.E003",
        "core.E004",
        "core.E005",
        "core.E010",
        "core.E011",
    ):
        assert error_id in output
    assert VALID_SECRET not in output


def test_s23_insecure_http_mode_is_explicit_and_noisy(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # Default: plain HTTP public URL and insecure cookies are rejected.
    assert "core.E004" in _ids(tmp_path, PUBLIC_APP_URL="http://localhost:18080")
    assert {"core.E008", "core.E009"} <= _ids(
        tmp_path, SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False
    )
    # Explicit ALLOW_INSECURE_HTTP=true accepts local HTTP and logs a warning.
    with caplog.at_level(logging.WARNING):
        ids = _ids(
            tmp_path,
            ALLOW_INSECURE_HTTP=True,
            PUBLIC_APP_URL="http://localhost:18080",
            CSRF_TRUSTED_ORIGINS=["http://localhost:18080"],
            TRUSTED_ORIGINS=["http://localhost:18080"],
            SESSION_COOKIE_SECURE=False,
            CSRF_COOKIE_SECURE=False,
        )
    assert ids == set()
    assert "ALLOW_INSECURE_HTTP=true" in caplog.text
    # HTTP origins rejected without the explicit flag.
    assert "core.E004" in _ids(tmp_path, PUBLIC_APP_URL="http://localhost:18080")
    assert "core.E007" in _ids(
        tmp_path, CSRF_TRUSTED_ORIGINS=["http://localhost:18080"], ALLOW_INSECURE_HTTP=False
    )
    # TRUSTED_ORIGINS entries without a scheme are always rejected.
    assert "core.E007" in _ids(tmp_path, TRUSTED_ORIGINS=["localhost:18080"])
    # Wildcard origins are rejected even in insecure mode.
    assert "core.E007" in _ids(
        tmp_path, ALLOW_INSECURE_HTTP=True, TRUSTED_ORIGINS=["http://*.localhost"]
    )


def test_s23_entrypoint_preflight_generates_secret_and_marker_before_checks(
    tmp_path: Path,
) -> None:
    import shutil
    import stat as stat_module

    data_dir = tmp_path / "data"
    env = _prod_env(tmp_path, create_marker=False, DJANGO_SECRET_KEY=None)
    env["DATA_DIR"] = str(data_dir)
    env["MEDIA_ROOT"] = str(data_dir / "media")
    env["RUN_BOOTSTRAP"] = "false"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "apps.core.bootstrap_preflight",
        ],
        cwd=BACKEND_DIR,
        env={**env, "PYTHONPATH": str(BACKEND_DIR)},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    key_path = data_dir / "secrets" / "secret_key"
    marker = data_dir / "media" / MEDIA_MARKER
    assert key_path.is_file()
    assert marker.is_file()
    assert stat_module.S_IMODE(key_path.stat().st_mode) == 0o600
    assert stat_module.S_IMODE((data_dir / "secrets").stat().st_mode) == 0o700
    assert "bootstrap-preflight" in result.stdout
    # The generated key is never printed.
    assert key_path.read_text().strip() not in result.stdout
    assert shutil.which("sh") is not None


def test_s23_entrypoint_only_backend_or_app_runs_bootstrap(tmp_path: Path) -> None:
    script = ENTRYPOINT.read_text()
    assert script.index("bootstrap_preflight") < script.index('manage.py" bootstrap')
    assert script.index('manage.py" bootstrap') < script.rindex("check --tag production")
    for role in ("worker", "importer"):
        env = _prod_env(
            tmp_path,
            create_marker=role in ("worker",) or True,
            APP_SERVICE_ROLE=role,
            RUN_BOOTSTRAP="true",
        )
        result, marker = _run_entrypoint(tmp_path, env, marker_name=f"wrapped-{role}-ran")
        assert result.returncode == 0, result.stderr
        assert marker.exists()
        assert "RUN_BOOTSTRAP ignored" in (result.stdout + result.stderr)
        assert "bootstrap: bootstrap admin created" not in result.stdout


def test_s23_entrypoint_operator_maintenance_skips_preflight_bootstrap_and_checks(
    tmp_path: Path,
) -> None:
    env, data_dir = _operator_env(tmp_path)
    result = _run_manage_entrypoint(env, "maintenance_mode", "--status")
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    assert json.loads(result.stdout)["enabled"] is False
    assert "skipping bootstrap preflight/bootstrap" in result.stderr
    assert "System check identified" not in output
    assert not (data_dir / "secrets").exists()
    assert not (data_dir / "backups").exists()
    assert not (Path(env["MEDIA_ROOT"]) / MEDIA_MARKER).exists()


def test_s23_entrypoint_operator_restore_skips_preflight_bootstrap_and_checks(
    tmp_path: Path,
) -> None:
    env, data_dir = _operator_env(tmp_path)
    result = _run_manage_entrypoint(
        env,
        "restore_bundle",
        str(tmp_path / "missing-bundle"),
        "--confirm",
    )
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert "skipping bootstrap preflight/bootstrap" in result.stderr
    assert "restore_bundle failed" in output
    assert "bundle directory not found" in output
    assert "System check identified" not in output
    assert not (data_dir / "secrets").exists()
    assert not (data_dir / "backups").exists()
    assert not (Path(env["MEDIA_ROOT"]) / MEDIA_MARKER).exists()


def test_s23_entrypoint_normal_startup_still_runs_production_checks(tmp_path: Path) -> None:
    env = _prod_env(
        tmp_path,
        create_marker=True,
        APP_SERVICE_ROLE="worker",
        RUN_BOOTSTRAP="true",
        SCAN_BACKEND="eicar_stub",
    )
    result, marker = _run_entrypoint(tmp_path, env)
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert not marker.exists()
    assert "core.E011" in output
    assert "skipping bootstrap preflight/bootstrap" not in output
