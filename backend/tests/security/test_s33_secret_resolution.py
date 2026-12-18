"""S33 secret key resolution: env/_FILE validation/generated 0600/fail-closed."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest
from django.core.exceptions import ImproperlyConfigured

from apps.core.bootstrap_preflight import (
    PreflightError,
    ensure_dirs,
    ensure_media_marker,
    ensure_secret_key,
    validate_secret_file,
)
from config.env import clear_secret_cache, read_secret_file, resolve_secret

BACKEND_DIR = Path(__file__).resolve().parents[2]


def _secret_file(tmp_path: Path, name: str = "secret", value: str = "s" * 60) -> Path:
    path = tmp_path / name
    path.write_text(value + "\n", encoding="utf-8")
    os.chmod(path, 0o600)
    return path


@pytest.mark.parametrize("mode", ["missing", "empty", "insecure", "directory"])
def test_s33_read_secret_file_fail_closed(tmp_path: Path, mode: str) -> None:
    path = tmp_path / f"secret-{mode}"
    if mode == "empty":
        path.write_text("\n", encoding="utf-8")
        os.chmod(path, 0o600)
    elif mode == "insecure":
        path.write_text("secret-value", encoding="utf-8")
        os.chmod(path, 0o644)
    elif mode == "directory":
        path.mkdir()
    with pytest.raises(ImproperlyConfigured) as excinfo:
        read_secret_file("DJANGO_SECRET_KEY_FILE", str(path))
    message = str(excinfo.value)
    assert "DJANGO_SECRET_KEY_FILE" in message
    assert str(path) in message
    assert "secret-value" not in message


def test_s33_resolve_secret_precedence_and_caching(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clear_secret_cache()
    secret_file = _secret_file(tmp_path, value="file-secret-value-" + "x" * 50)
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    monkeypatch.delenv("DJANGO_SECRET_KEY_FILE", raising=False)
    assert resolve_secret("DJANGO_SECRET_KEY", "DJANGO_SECRET_KEY_FILE") is None
    clear_secret_cache()
    monkeypatch.setenv("DJANGO_SECRET_KEY_FILE", str(secret_file))
    assert (
        resolve_secret("DJANGO_SECRET_KEY", "DJANGO_SECRET_KEY_FILE")
        == secret_file.read_text().strip()
    )
    # Read once: later changes are not re-read until the cache is cleared.
    secret_file.write_text("changed-value-" + "y" * 50, encoding="utf-8")
    os.chmod(secret_file, 0o600)
    assert resolve_secret("DJANGO_SECRET_KEY", "DJANGO_SECRET_KEY_FILE") == (
        "file-secret-value-" + "x" * 50
    )
    clear_secret_cache()
    monkeypatch.setenv("DJANGO_SECRET_KEY", "env-secret-value-" + "z" * 50)
    assert resolve_secret("DJANGO_SECRET_KEY", "DJANGO_SECRET_KEY_FILE") == (
        "env-secret-value-" + "z" * 50
    )
    # Set-to-missing file fails closed even if env is absent.
    clear_secret_cache()
    monkeypatch.delenv("DJANGO_SECRET_KEY", raising=False)
    monkeypatch.setenv("DJANGO_SECRET_KEY_FILE", str(tmp_path / "missing"))
    with pytest.raises(ImproperlyConfigured) as excinfo:
        resolve_secret("DJANGO_SECRET_KEY", "DJANGO_SECRET_KEY_FILE")
    assert "missing" in str(excinfo.value)
    clear_secret_cache()


def test_s33_preflight_generates_key_and_marker_once(tmp_path: Path) -> None:
    data = tmp_path / "data"
    ensure_dirs(data)
    assert stat.S_IMODE((data / "secrets").stat().st_mode) == 0o700
    marker = ensure_media_marker(data / "media")
    assert marker.is_file()
    key_path = ensure_secret_key(data)
    assert key_path == data / "secrets" / "secret_key"
    assert stat.S_IMODE(key_path.stat().st_mode) == 0o600
    first_value = key_path.read_text(encoding="utf-8").strip()
    assert len(first_value) >= 50
    # Existing key is preserved (never overwritten/regenerated).
    assert ensure_secret_key(data) == key_path
    assert key_path.read_text(encoding="utf-8").strip() == first_value


def test_s33_preflight_rejects_insecure_existing_key(tmp_path: Path) -> None:
    data = tmp_path / "data"
    ensure_dirs(data)
    key_path = data / "secrets" / "secret_key"
    key_path.write_text("insecure-key-" + "k" * 50, encoding="utf-8")
    os.chmod(key_path, 0o644)
    with pytest.raises(PreflightError) as excinfo:
        validate_secret_file(str(key_path), "DJANGO_SECRET_KEY_FILE")
    assert "insecure" in str(excinfo.value)
    with pytest.raises(PreflightError):
        ensure_secret_key(data)


def test_s33_preflight_ownership_error_gives_exact_chown_command(tmp_path: Path) -> None:
    blocker = tmp_path / "data-not-a-dir"
    blocker.write_text("x", encoding="utf-8")
    with pytest.raises(PreflightError) as excinfo:
        ensure_dirs(blocker)
    message = str(excinfo.value)
    assert "chown -R 10001:10001" in message
    assert "DATA_LOCATION" in message


def test_s33_preflight_cli_env_and_file_behaviour(tmp_path: Path) -> None:
    data = tmp_path / "data"
    env = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": str(BACKEND_DIR),
        "DATA_DIR": str(data),
        "MEDIA_ROOT": str(data / "media"),
    }
    result = subprocess.run(
        [sys.executable, "-m", "apps.core.bootstrap_preflight"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    key_path = data / "secrets" / "secret_key"
    assert key_path.is_file()
    assert key_path.read_text().strip() not in result.stdout
    assert (data / "media" / ".renovation-media-ok").is_file()

    data2 = tmp_path / "data2"
    env2 = {**env, "DATA_DIR": str(data2), "MEDIA_ROOT": str(data2 / "media")}
    env2["DJANGO_SECRET_KEY_FILE"] = str(tmp_path / "does-not-exist")
    fail = subprocess.run(
        [sys.executable, "-m", "apps.core.bootstrap_preflight"],
        cwd=BACKEND_DIR,
        env=env2,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert fail.returncode != 0
    assert "DJANGO_SECRET_KEY_FILE" in fail.stderr
    assert not (data2 / "secrets" / "secret_key").exists()

    env3 = {**env, "DATA_DIR": str(data2), "MEDIA_ROOT": str(data2 / "media")}
    env3["DJANGO_SECRET_KEY"] = "env-secret-" + "e" * 50
    ok = subprocess.run(
        [sys.executable, "-m", "apps.core.bootstrap_preflight"],
        cwd=BACKEND_DIR,
        env=env3,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert ok.returncode == 0, ok.stderr
    assert not (data2 / "secrets" / "secret_key").exists()


def test_s33_base_settings_resolves_secret_key_file(tmp_path: Path) -> None:
    secret = "file-resolved-secret-" + "q" * 60
    secret_file = _secret_file(tmp_path, value=secret)
    code = (
        "import django; django.setup(); from django.conf import settings; "
        "print(settings.SECRET_KEY)"
    )
    env = {
        "PATH": os.environ.get("PATH", ""),
        "APP_ENV": "development",
        "DJANGO_SETTINGS_MODULE": "config.settings.base",
        "DJANGO_SECRET_KEY_FILE": str(secret_file),
    }
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == secret

    missing_env = {
        "PATH": os.environ.get("PATH", ""),
        "APP_ENV": "development",
        "DJANGO_SETTINGS_MODULE": "config.settings.base",
        "DJANGO_SECRET_KEY_FILE": str(tmp_path / "missing-key"),
    }
    failed = subprocess.run(
        [sys.executable, "-c", code],
        cwd=BACKEND_DIR,
        env=missing_env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert failed.returncode != 0
    assert "DJANGO_SECRET_KEY_FILE" in (failed.stdout + failed.stderr)


def test_s33_backup_secret_semantics_documented() -> None:
    # Phase 3B: generated key lives under /data/secrets/secret_key (so Phase 4
    # in-container bundles include it); operator env/store keys must be backed
    # up separately; the host scripts stay non-destructive and exclude it.
    root = BACKEND_DIR.parent
    backup_script = (root / "scripts" / "backup.sh").read_text()
    assert "secret_key" not in backup_script
    for doc in ("README.md", "docs/HANDOVER.md", "docs/BACKUP_AND_RECOVERY.md"):
        text = (root / doc).read_text()
        assert "/data/secrets/secret_key" in text, doc
        lowered = text.lower()
        assert "backed up separately" in lowered or "back up separately" in lowered, doc
    env_example = (root / ".env.example").read_text()
    assert "DJANGO_SECRET_KEY_FILE=" in env_example
    assert "/data/secrets/secret_key" in env_example
