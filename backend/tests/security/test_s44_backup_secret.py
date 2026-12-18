"""S44 (Phase 4A): backup secret-key inclusion, permissions and explicit opt-in."""

from __future__ import annotations

import io
import json
import os
import stat
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.test import override_settings

from apps.core import backup
from apps.core.backup import BackupError
from tests.security.phase4_helpers import make_phase4_env, write_manual_bundle

TS = "20260102T030405Z"
SECRET_VALUE = "phase4-super-fictional-generated-secret-value"


def _capture_command(name: str, *args: str, settings: dict[str, Any]) -> tuple[str, str]:
    out = io.StringIO()
    err = io.StringIO()
    with override_settings(**settings):
        call_command(name, *args, stdout=out, stderr=err)
    return out.getvalue(), err.getvalue()


@pytest.mark.django_db
def test_s44_secret_key_included_when_generated_file_present(tmp_path: Path) -> None:
    env = make_phase4_env(tmp_path, secret_value=SECRET_VALUE)
    backup_out, backup_err = _capture_command(
        "backup_bundle", "--timestamp", TS, settings=env.settings
    )
    with override_settings(**env.settings):
        secret_entry = env.backup_dir / f"secret-key-{TS}"
        assert secret_entry.is_file()
        assert stat.S_IMODE(secret_entry.stat().st_mode) == 0o600
        assert secret_entry.read_text(encoding="utf-8").strip() == SECRET_VALUE
        manifest = json.loads((env.backup_dir / f"manifest-{TS}.json").read_text())
        assert manifest["secret_key_included"] is True
        assert manifest["secret_key"] == f"secret-key-{TS}"
        assert manifest["secret_key_mode"] == "0600"
        entry = next(item for item in manifest["files"] if item["kind"] == "secret_key")
        assert entry["mode"] == "0600"
        assert entry["sha256"] == backup._sha256_file(secret_entry)[1]
        verified = backup.verify_bundle(env.backup_dir, TS)
        out, err = _capture_command("backup_verify", str(env.backup_dir), settings=env.settings)
        status_text = (env.backup_dir / ".backup-status.json").read_text()
        manifest_text = (env.backup_dir / f"manifest-{TS}.json").read_text()
        notes_text = (env.backup_dir / f"README-{TS}.txt").read_text()
    assert verified["ok"] is True, verified["errors"]
    assert 'secret_key_included": true' in manifest_text
    assert 'secret_key_included": true' in status_text
    for text in (status_text, manifest_text, notes_text, out, err, backup_out, backup_err):
        assert SECRET_VALUE not in text


@pytest.mark.django_db
def test_s44_env_only_key_not_included_and_manifest_states_false(tmp_path: Path) -> None:
    env = make_phase4_env(tmp_path, secret_value=None)
    with override_settings(**env.settings):
        created = backup.create_backup_bundle(TS)
        manifest = json.loads((env.backup_dir / f"manifest-{TS}.json").read_text())
        notes = (env.backup_dir / f"README-{TS}.txt").read_text()
        verified = backup.verify_bundle(env.backup_dir, TS)
    assert created["secret_key_included"] is False
    assert manifest["secret_key_included"] is False
    assert manifest["secret_key"] is None
    assert not list(env.backup_dir.glob("secret-key-*"))
    assert "NOT included" in notes
    assert verified["ok"] is True, verified["errors"]


def test_s44_host_backup_script_non_destructive_and_excludes_secret_key() -> None:
    root = Path(__file__).resolve().parents[3]
    backup_sh = (root / "scripts/backup.sh").read_text(encoding="utf-8")
    common_sh = (root / "scripts/_backup_common.sh").read_text(encoding="utf-8")
    assert "never deletes" in backup_sh
    assert "never include the secret key" in backup_sh or "secret key" in backup_sh.lower()
    assert "secret-key-" not in backup_sh
    assert "secret_key_included" not in backup_sh
    assert not any(
        line.strip().startswith(("rm ", "find ")) and "-delete" in line
        for line in backup_sh.splitlines()
    )
    assert '"secret_key_included": False' in common_sh
    assert '"pre_migration": False' in common_sh
    # Host script never copies secret-key material.
    assert "BACKUP_SECRET_KEY" not in backup_sh
    assert "BACKUP_SECRET_KEY" not in common_sh


@pytest.mark.django_db
def test_s44_restore_secret_requires_explicit_opt_in_and_refuses_overwrite(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_phase4_env(tmp_path, secret_value=SECRET_VALUE)
    target_secret = tmp_path / "target-secrets" / "secret_key"
    target_media = tmp_path / "restored-media"
    with override_settings(**env.settings):
        backup.create_backup_bundle(TS)
        monkeypatch.setattr(backup, "_database_tables", lambda: [])

        # No --restore-secret: bundle secret is not written.
        with override_settings(
            MEDIA_ROOT=str(target_media), BACKUP_SECRET_KEY_FILE=str(target_secret)
        ):
            default_result = backup.restore_bundle(env.backup_dir, timestamp=TS, confirm=True)
            assert default_result["secret_restored"] is False
            assert not target_secret.exists()

            # Explicit opt-in writes the key at 0600 in a 0700 directory.
            target_media2 = tmp_path / "restored-media-2"
        with override_settings(
            MEDIA_ROOT=str(target_media2), BACKUP_SECRET_KEY_FILE=str(target_secret)
        ):
            restored = backup.restore_bundle(
                env.backup_dir, timestamp=TS, confirm=True, restore_secret=True
            )
        assert restored["secret_restored"] is True
        assert target_secret.read_text(encoding="utf-8").strip() == SECRET_VALUE
        assert stat.S_IMODE(target_secret.stat().st_mode) == 0o600
        assert stat.S_IMODE(target_secret.parent.stat().st_mode) == 0o700

        # Existing key: overwrite refused without --force-secret.
        target_secret.write_text("existing-operator-key\n", encoding="utf-8")
        os.chmod(target_secret, 0o600)
        target_media3 = tmp_path / "restored-media-3"
        with override_settings(
            MEDIA_ROOT=str(target_media3), BACKUP_SECRET_KEY_FILE=str(target_secret)
        ):
            with pytest.raises(BackupError, match="--force-secret"):
                backup.restore_bundle(
                    env.backup_dir, timestamp=TS, confirm=True, restore_secret=True
                )
            assert target_secret.read_text(encoding="utf-8").strip() == "existing-operator-key"
            forced = backup.restore_bundle(
                env.backup_dir,
                timestamp=TS,
                confirm=True,
                restore_secret=True,
                force_secret=True,
            )
        assert forced["secret_restored"] is True
        assert target_secret.read_text(encoding="utf-8").strip() == SECRET_VALUE

        # A bundle without a secret key refuses --restore-secret.
    env_no_secret = make_phase4_env(tmp_path / "nokey", secret_value=None)
    with override_settings(**env_no_secret.settings):
        backup.create_backup_bundle(TS)
        monkeypatch.setattr(backup, "_database_tables", lambda: [])
        with override_settings(
            MEDIA_ROOT=str(tmp_path / "media-nokey"),
            BACKUP_SECRET_KEY_FILE=str(tmp_path / "target-nokey" / "secret_key"),
        ):
            with pytest.raises(BackupError, match="does not include a secret key"):
                backup.restore_bundle(
                    env_no_secret.backup_dir,
                    timestamp=TS,
                    confirm=True,
                    restore_secret=True,
                )


@pytest.mark.django_db
def test_s44_verify_rejects_insecure_secret_mode_tampering_and_symlink_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_phase4_env(tmp_path)
    write_manual_bundle(env.backup_dir, TS, secret_value=SECRET_VALUE)
    secret = env.backup_dir / f"secret-key-{TS}"
    os.chmod(secret, 0o644)
    with override_settings(**env.settings):
        result = backup.verify_bundle(env.backup_dir, TS)
    assert result["ok"] is False
    assert any("mode 0600" in error for error in result["errors"])

    env2 = make_phase4_env(tmp_path / "tamper")
    write_manual_bundle(env2.backup_dir, TS, tamper_file=f"db-{TS}.dump")
    with override_settings(**env2.settings):
        tampered = backup.verify_bundle(env2.backup_dir, TS)
    assert tampered["ok"] is False
    assert any("mismatch" in error for error in tampered["errors"])

    # Insecure source secret file (0644) and symlink source fail closed.
    env3 = make_phase4_env(tmp_path / "insecure", secret_value=SECRET_VALUE)
    os.chmod(env3.secret_file, 0o644)
    with override_settings(**env3.settings):
        with pytest.raises(BackupError, match="0600"):
            backup.create_backup_bundle(TS)
        assert not list(env3.backup_dir.glob("manifest-*.json"))

    env4 = make_phase4_env(tmp_path / "symlink", secret_value=None)
    real = tmp_path / "real-key"
    real.write_text(SECRET_VALUE + "\n", encoding="utf-8")
    os.chmod(real, 0o600)
    env4.secret_file.symlink_to(real)
    with override_settings(**env4.settings):
        with pytest.raises(BackupError, match="symlink"):
            backup.create_backup_bundle(TS)

    # Zero-length bundle secret entries are rejected before restore.
    empty_secret = tmp_path / "empty-secret"
    empty_secret.write_bytes(b"")
    os.chmod(empty_secret, 0o600)
    with pytest.raises(BackupError, match="empty"):
        backup._validate_secret_restore_source(empty_secret)


@pytest.mark.django_db
def test_s44_backup_bundle_and_status_permissions_durable_across_restarts(
    tmp_path: Path,
) -> None:
    env = make_phase4_env(tmp_path, secret_value=SECRET_VALUE)
    out, err = _capture_command("backup_bundle", "--timestamp", TS, settings=env.settings)
    assert "backup_bundle: OK" in out
    assert SECRET_VALUE not in out + err
    status_file = env.backup_dir / ".backup-status.json"
    assert status_file.is_file()
    assert stat.S_IMODE(status_file.stat().st_mode) == 0o600
    assert stat.S_IMODE(env.backup_dir.stat().st_mode) == 0o700
    raw = status_file.read_text(encoding="utf-8")
    assert SECRET_VALUE not in raw
    assert "://" not in raw
    # Simulated restart: a fresh settings/context reads the same durable file.
    with override_settings(**env.settings):
        status = backup.read_status(strict=True)
        status_out, _ = _capture_command("backup_status", settings=env.settings)
    assert status["last_backup"]["ok"] is True
    assert status["last_backup"]["bundle_timestamp"] == TS
    assert status["last_backup"]["secret_key_included"] is True
    assert json.loads(status_out)["last_backup"]["bundle_timestamp"] == TS
    assert not list(env.backup_dir.glob("*.tmp-*"))
