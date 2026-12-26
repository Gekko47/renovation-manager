"""Dev-stack entrypoint auto-migrate contract (ADR 0053).

The development Compose stack runs the combined runner (`python runner.py`).
A provisioned development DB needs the stdlib preflight and `manage.py migrate`
before the runner starts web/worker; explicit manage.py/operator commands,
the importer role and test settings keep their existing startup path.
"""

from __future__ import annotations

import os
import re
import shlex
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from django.core.management import get_commands, load_command_class

BACKEND_DIR = Path(__file__).resolve().parents[2]
ENTRYPOINT = BACKEND_DIR / "entrypoint.sh"
MANAGE_PY = BACKEND_DIR / "manage.py"


def _install_python_shim(tmp_path: Path) -> tuple[Path, Path]:
    shim_dir = tmp_path / "shim-bin"
    shim_dir.mkdir(parents=True)
    log_path = tmp_path / "python-invocations.log"
    shim = shim_dir / "python"
    shim.write_text(
        "#!/bin/sh\n"
        'printf "%s\\n" "$*" >> "$FAKE_PYTHON_LOG"\n'
        'if [ -n "${FAKE_PYTHON_FAIL_ON:-}" ]; then\n'
        '    case "$*" in\n'
        '        *"$FAKE_PYTHON_FAIL_ON"*) exit 7 ;;\n'
        "    esac\n"
        "fi\n"
        "exit 0\n",
        encoding="utf-8",
    )
    shim.chmod(shim.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return shim_dir, log_path


def _base_env(tmp_path: Path, shim_dir: Path, log_path: Path, **overrides: str) -> dict[str, str]:
    env = os.environ.copy()
    for key in (
        "APP_ENV",
        "APP_SERVICE_ROLE",
        "APP_BIND",
        "APP_PORT",
        "ALLOW_DIRECT_EXPOSURE",
        "TRUSTED_PROXY_CIDRS",
        "DJANGO_SETTINGS_MODULE",
        "DJANGO_SECRET_KEY",
        "DJANGO_SECRET_KEY_FILE",
        "DJANGO_ALLOWED_HOSTS",
        "PUBLIC_APP_URL",
        "CSRF_TRUSTED_ORIGINS",
        "DATABASE_URL",
        "DATA_DIR",
        "MEDIA_ROOT",
        "RUN_BOOTSTRAP",
        "PYTHONPATH",
        "FAKE_PYTHON_FAIL_ON",
    ):
        env.pop(key, None)
    env.update(
        {
            "PATH": f"{shim_dir}{os.pathsep}{env.get('PATH', '')}",
            "FAKE_PYTHON_LOG": str(log_path),
            "APP_ENV": "development",
            "APP_SERVICE_ROLE": "app",
            "DJANGO_SETTINGS_MODULE": "config.settings.development",
            "RUN_BOOTSTRAP": "true",
            "DATA_DIR": str(tmp_path / "data"),
            "MEDIA_ROOT": str(tmp_path / "media"),
        }
    )
    env.update(overrides)
    return env


def _run(tmp_path: Path, **overrides: str) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    shim_dir, log_path = _install_python_shim(tmp_path)
    env = _base_env(tmp_path, shim_dir, log_path, **overrides)
    result = subprocess.run(
        ["/bin/sh", str(ENTRYPOINT), "python", "runner.py"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    lines = log_path.read_text(encoding="utf-8").splitlines() if log_path.exists() else []
    return result, lines


def _run_argv(
    tmp_path: Path, argv: list[str], **overrides: str
) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    shim_dir, log_path = _install_python_shim(tmp_path)
    env = _base_env(tmp_path, shim_dir, log_path, **overrides)
    result = subprocess.run(
        ["/bin/sh", str(ENTRYPOINT), *argv],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    lines = log_path.read_text(encoding="utf-8").splitlines() if log_path.exists() else []
    return result, lines


@pytest.mark.parametrize("role", ["app", "backend"])
@pytest.mark.parametrize(
    ("app_env", "settings_module"),
    [
        ("development", "config.settings.development"),
        ("", "config.settings.development"),
    ],
)
def test_dev_entrypoint_runs_preflight_and_migrate_before_runner(
    tmp_path: Path, role: str, app_env: str, settings_module: str
) -> None:
    result, lines = _run(
        tmp_path,
        APP_SERVICE_ROLE=role,
        APP_ENV=app_env,
        DJANGO_SETTINGS_MODULE=settings_module,
    )
    assert result.returncode == 0, result.stderr
    assert lines == [
        "-m apps.core.bootstrap_preflight",
        f"{MANAGE_PY} migrate --noinput",
        "runner.py",
    ]
    assert "development startup; running bootstrap preflight and migrations" in result.stderr


def test_dev_entrypoint_skips_auto_migrate_for_explicit_commands(tmp_path: Path) -> None:
    result, lines = _run_argv(tmp_path / "migrate", ["python", "manage.py", "migrate", "--noinput"])
    assert result.returncode == 0, result.stderr
    assert lines == ["manage.py migrate --noinput"]

    operator_result, operator_lines = _run_argv(
        tmp_path / "operator",
        ["python", "manage.py", "maintenance_mode", "--status"],
    )
    assert operator_result.returncode == 0, operator_result.stderr
    assert operator_lines == ["manage.py maintenance_mode --status"]

    other_result, other_lines = _run_argv(tmp_path / "other", ["python", "-c", "pass"])
    assert other_result.returncode == 0, other_result.stderr
    assert other_lines == ["-c pass"]


def test_dev_entrypoint_skips_auto_migrate_for_importer_role(tmp_path: Path) -> None:
    result, lines = _run(tmp_path, APP_SERVICE_ROLE="importer")
    assert result.returncode == 0, result.stderr
    assert lines == ["runner.py"]
    assert "RUN_BOOTSTRAP ignored for role 'importer'" in result.stderr


def test_test_env_entrypoint_skips_auto_migrate(tmp_path: Path) -> None:
    result, lines = _run(
        tmp_path,
        APP_ENV="test",
        DJANGO_SETTINGS_MODULE="config.settings.test",
    )
    assert result.returncode == 0, result.stderr
    assert lines == ["runner.py"]


def test_dev_entrypoint_skips_auto_migrate_when_run_bootstrap_false(tmp_path: Path) -> None:
    result, lines = _run(tmp_path, RUN_BOOTSTRAP="false")
    assert result.returncode == 0, result.stderr
    assert lines == ["runner.py"]


@pytest.mark.parametrize(
    ("fail_on", "expected_lines"),
    [
        (
            "-m apps.core.bootstrap_preflight",
            ["-m apps.core.bootstrap_preflight"],
        ),
        (
            "migrate --noinput",
            [
                "-m apps.core.bootstrap_preflight",
                f"{MANAGE_PY} migrate --noinput",
            ],
        ),
    ],
)
def test_dev_entrypoint_aborts_before_runner_on_failure(
    tmp_path: Path, fail_on: str, expected_lines: list[str]
) -> None:
    result, lines = _run(tmp_path, FAKE_PYTHON_FAIL_ON=fail_on)
    assert result.returncode != 0
    assert lines == expected_lines
    assert "runner.py" not in lines


def test_production_entrypoint_does_not_run_dev_auto_migrate(tmp_path: Path) -> None:
    result, lines = _run(
        tmp_path,
        APP_ENV="production",
        APP_SERVICE_ROLE="app",
        DJANGO_SETTINGS_MODULE="config.settings.production",
        RUN_BOOTSTRAP="false",
    )
    assert result.returncode == 0, result.stderr
    # Production uses the fail-closed production check gate, not dev migrate.
    assert lines == [
        f"{MANAGE_PY} check --tag production --fail-level ERROR",
        "runner.py",
    ]
    assert "-m apps.core.bootstrap_preflight" not in lines
    assert f"{MANAGE_PY} migrate --noinput" not in lines


def test_entrypoint_script_declares_dev_guard_before_exec() -> None:
    script = ENTRYPOINT.read_text(encoding="utf-8")
    guard = 'if [ "$PRODUCTION" != "1" ] && [ "$DEVELOPMENT" = "1" ] && is_runner_command "$@"'
    assert guard in script
    assert script.index("development startup; running bootstrap preflight and migrations") < (
        script.rindex('exec "$@"')
    )
    assert "is_runner_command()" in script
    assert "python -m apps.core.bootstrap_preflight" in script
    assert 'python "$SCRIPT_DIR/manage.py" migrate --noinput' in script


def test_entrypoint_manage_py_calls_parse_with_the_real_commands() -> None:
    """Stubbed-python tests above cannot catch a flag the command rejects."""
    script = ENTRYPOINT.read_text(encoding="utf-8")
    calls = re.findall(r'^\s*python "\$SCRIPT_DIR/manage\.py" (\S+)(.*)$', script, re.M)
    assert {name for name, _ in calls} == {"bootstrap", "check", "migrate"}
    for name, args in calls:
        command = load_command_class(get_commands()[name], name)
        command.create_parser("manage.py", name).parse_args(shlex.split(args))


@pytest.mark.parametrize(
    ("extra", "expected"),
    [
        ({}, "generated-key-value"),
        ({"DJANGO_SECRET_KEY": "from-env"}, "from-env"),
        ({"APP_SERVICE_ROLE": "importer", "IMPORTER_SECRET_KEY": "importer-key"}, "importer-key"),
    ],
)
def test_settings_find_the_generated_secret_key_without_the_entrypoint(
    tmp_path: Path, extra: dict[str, str], expected: str
) -> None:
    """Healthchecks and `compose exec` do not inherit the entrypoint's exports."""
    key_file = tmp_path / "secrets" / "secret_key"
    key_file.parent.mkdir()
    key_file.write_text("generated-key-value\n", encoding="utf-8")
    key_file.chmod(0o600)
    env = {"PATH": os.environ["PATH"], "DATA_DIR": str(tmp_path), **extra}
    env["DATABASE_URL"] = os.environ["DATABASE_URL"]
    result = subprocess.run(
        [sys.executable, "-c", "from config.settings import base; print(base.SECRET_KEY)"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == expected
