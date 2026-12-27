"""S43 (Phase 4A/4B): pre-migration backup + in-container restore verification."""

from __future__ import annotations

import hashlib
import io
import json
import os
import stat
import tarfile
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.test import override_settings

from apps.core import backup
from apps.core.backup import BackupError
from apps.media.models import MediaAsset
from apps.projects.tests.helpers import make_project, make_user
from tests.security.phase4_helpers import make_phase4_env, sha256_bytes, write_manual_bundle

TS = "20260102T030405Z"


def _real_pg_restores(env: Any) -> list[dict[str, Any]]:
    if not env.pg_log.exists():
        return []
    rows = [json.loads(line) for line in env.pg_log.read_text().splitlines() if line]
    return [
        row
        for row in rows
        if row.get("tool") == "pg_restore" and "--list" not in row.get("args", [])
    ]


def _add_ready_asset(media_root: Path, payload: bytes) -> None:
    owner = make_user("s43-owner@example.com")
    project = make_project(owner)
    storage_key = "assets/aa/original.png"
    target = media_root / storage_key
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(payload)
    MediaAsset.objects.create(
        project=project,
        uploaded_by=owner,
        kind="photo",
        status="ready",
        storage_key=storage_key,
        content_type="image/png",
        size_bytes=len(payload),
        sha256=sha256_bytes(payload),
    )


@pytest.mark.django_db
def test_s43_media_archive_leaves_project_exports_out(tmp_path: Path) -> None:
    env = make_phase4_env(tmp_path)
    _add_ready_asset(env.media_root, b"fictional-png-image-bytes")
    (env.media_root / "exports").mkdir()
    (env.media_root / "exports" / "big.zip").write_bytes(b"copy")
    with override_settings(**env.settings):
        backup.create_backup_bundle(TS, pre_migration=False)
    with tarfile.open(env.backup_dir / f"media-{TS}.tar") as archive:
        names = archive.getnames()
    assert any(name.startswith("assets/") for name in names)
    assert not any(name.startswith("exports") for name in names)


@pytest.mark.django_db
def test_s43_backup_bundle_flat_layout_verify_and_media_checksum(tmp_path: Path) -> None:
    payload = b"fictional-png-image-bytes"
    env = make_phase4_env(tmp_path)
    _add_ready_asset(env.media_root, payload)
    with override_settings(**env.settings):
        created = backup.create_backup_bundle(TS, pre_migration=False)
        assert created["timestamp"] == TS
        assert stat.S_IMODE(env.backup_dir.stat().st_mode) == 0o700
        for name in (
            f"db-{TS}.dump",
            f"media-manifest-{TS}.json",
            f"row-counts-{TS}.json",
            f"media-{TS}.tar",
            f"secret-key-{TS}",
            f"README-{TS}.txt",
            f"manifest-{TS}.json",
        ):
            path = env.backup_dir / name
            assert path.is_file(), name
            assert stat.S_IMODE(path.stat().st_mode) == 0o600, name
        manifest = json.loads((env.backup_dir / f"manifest-{TS}.json").read_text())
        assert manifest["schema_version"] == 1
        assert manifest["backup_timestamp"] == TS
        assert manifest["secret_key_included"] is True
        assert manifest["secret_key_mode"] == "0600"
        assert manifest["pre_migration"] is False
        result = backup.verify_bundle(env.backup_dir, TS)
    assert result["ok"] is True, result["errors"]
    assert result["files_verified"] >= 6
    assert result["row_counts_checked"] >= 1
    assert result["sample_media_checked"] == 1
    assert result["secret_key_included"] is True


def test_s43_backup_verify_detects_tampering_and_pg_restore_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_phase4_env(tmp_path)
    write_manual_bundle(env.backup_dir, TS)
    with override_settings(**env.settings):
        ok = backup.verify_bundle(env.backup_dir, TS)
        assert ok["ok"] is True, ok["errors"]

        dump = env.backup_dir / f"db-{TS}.dump"
        dump.write_bytes(dump.read_bytes() + b"-tampered")
        bad = backup.verify_bundle(env.backup_dir, TS)
        assert bad["ok"] is False
        assert any(
            "sha256 mismatch" in error or "size mismatch" in error for error in bad["errors"]
        )
        bad_status = backup.verify_and_record(str(env.backup_dir), TS)
        assert bad_status["ok"] is False
        status = backup.read_status(strict=True)
        assert status["last_verify"]["ok"] is False
        assert status["last_verify"]["bundle_timestamp"] == TS

    env2 = make_phase4_env(tmp_path / "second")
    write_manual_bundle(env2.backup_dir, TS)
    monkeypatch.setenv("PHASE4_PG_RESTORE_LIST_FAIL", "1")
    with override_settings(**env2.settings):
        failed = backup.verify_bundle(env2.backup_dir, TS)
    assert failed["ok"] is False
    assert any("pg_restore --list failed" in error for error in failed["errors"])


@pytest.mark.django_db
def test_s43_restore_bundle_fresh_target_verifies_and_clears_maintenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_phase4_env(tmp_path)
    with override_settings(**env.settings):
        backup.create_backup_bundle(TS)
        monkeypatch.setattr(backup, "_database_tables", lambda: [])
        target_media = tmp_path / "restored-media"
        target_secret = tmp_path / "restored-secrets" / "secret_key"
        monkeypatch.setenv("PHASE4_PG_LOG", str(env.pg_log))

        with pytest.raises(BackupError, match="--confirm"):
            backup.restore_bundle(env.backup_dir, timestamp=TS, confirm=False)

        with override_settings(
            MEDIA_ROOT=str(target_media), BACKUP_SECRET_KEY_FILE=str(target_secret)
        ):
            result = backup.restore_bundle(env.backup_dir, timestamp=TS, confirm=True)
        assert result["verified"] is True
        assert result["media_restored"] is True
        assert result["secret_restored"] is False
        assert result["timestamp"] == TS
        assert not (env.data_dir / "maintenance").exists()
        entries = [json.loads(line) for line in env.pg_log.read_text().splitlines() if line]
        restores = [
            entry
            for entry in entries
            if entry["tool"] == "pg_restore" and "--list" not in entry["args"]
        ]
        assert len(restores) == 1
        args = restores[0]["args"]
        assert "--exit-on-error" in args
        assert "--no-owner" in args
        assert "--no-privileges" in args
        assert "--clean" not in args


@pytest.mark.django_db
def test_s43_restore_bundle_refuses_nonempty_and_failure_leaves_maintenance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_phase4_env(tmp_path)
    with override_settings(**env.settings):
        backup.create_backup_bundle(TS)
        monkeypatch.setenv("PHASE4_PG_LOG", str(env.pg_log))
        monkeypatch.setattr(backup, "_database_tables", lambda: ["existing_table"])
        with pytest.raises(BackupError, match="not empty"):
            backup.restore_bundle(env.backup_dir, timestamp=TS, confirm=True)
        assert _real_pg_restores(env) == []
        flag = env.data_dir / "maintenance"
        assert flag.is_file()
        assert stat.S_IMODE(flag.stat().st_mode) == 0o600

        # Failure during restore keeps maintenance mode on.
        monkeypatch.setattr(backup, "_database_tables", lambda: [])
        monkeypatch.setenv("PHASE4_PG_RESTORE_FAIL", "1")
        with pytest.raises(BackupError, match="pg_restore failed"):
            backup.restore_bundle(env.backup_dir, timestamp=TS, confirm=True)
        assert flag.is_file()
        assert len(_real_pg_restores(env)) == 1
        env.pg_log.write_text("", encoding="utf-8")

        # --force without --confirm-force is refused; with both it cleans and restores.
        monkeypatch.delenv("PHASE4_PG_RESTORE_FAIL", raising=False)
        monkeypatch.setattr(backup, "_database_tables", lambda: ["existing_table"])
        with pytest.raises(BackupError, match="--confirm-force"):
            backup.restore_bundle(env.backup_dir, timestamp=TS, confirm=True, force=True)
        assert _real_pg_restores(env) == []
        target_media = tmp_path / "force-media"
        with override_settings(MEDIA_ROOT=str(target_media)):
            backup.restore_bundle(
                env.backup_dir,
                timestamp=TS,
                confirm=True,
                force=True,
                confirm_force=True,
            )
        entries = [json.loads(line) for line in env.pg_log.read_text().splitlines() if line]
        restores = [
            entry
            for entry in entries
            if entry["tool"] == "pg_restore" and "--list" not in entry["args"]
        ]
        assert "--clean" in restores[-1]["args"]
        assert "--if-exists" in restores[-1]["args"]


@pytest.mark.django_db
def test_s43_pre_migration_backup_is_tagged_and_verified_by_bootstrap(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from apps.accounts.management.commands import bootstrap as bootstrap_module

    env = make_phase4_env(tmp_path)
    with override_settings(**env.settings):
        out = io.StringIO()
        bootstrap_module._run_pre_migration_backup(out)
        manifests = list(env.backup_dir.glob("manifest-*.json"))
        assert len(manifests) == 1
        data = json.loads(manifests[0].read_text())
        assert data["pre_migration"] is True
        status = backup.read_status(strict=True)
        assert status["last_backup"]["ok"] is True
        assert status["last_backup"]["pre_migration"] is True
        assert status["last_verify"]["ok"] is True
        assert "pre-migration backup verified" in out.getvalue()

    # Bootstrap ordering: backup hook runs before migrate and finalize runs after.
    events: list[str] = []
    env2 = make_phase4_env(tmp_path / "bootstrap")
    bootstrap_settings = {
        **env2.settings,
        "BOOTSTRAP_ADMIN_EMAIL": "",
        "BOOTSTRAP_ADMIN_DISPLAY_NAME": "",
        "BOOTSTRAP_ADMIN_PASSWORD_FILE": "",
        "BOOTSTRAP_ADMIN_CREDENTIALS_FILE": str(
            env2.data_dir / "secrets" / "bootstrap" / "admin-credentials.txt"
        ),
        "BOOTSTRAP_PREMIGRATE_BACKUP": True,
    }
    with override_settings(**bootstrap_settings), pytest.MonkeyPatch.context() as mp:
        mp.setattr(bootstrap_module, "_pending_migrations", lambda: 1)
        mp.setattr(bootstrap_module, "_database_has_tables", lambda: True)
        mp.setattr(
            bootstrap_module,
            "_run_pre_migration_backup",
            lambda _stdout: events.append("backup"),
        )

        def fake_call(command: str, *args: Any, **kwargs: Any) -> None:
            events.append(f"command:{command}")

        mp.setattr(bootstrap_module, "call_command", fake_call)
        call_command("bootstrap", stdout=io.StringIO())
    assert events.index("backup") < events.index("command:migrate")
    assert "command:finalize_pending_assets" in events

    # A failed pre-migration backup refuses to migrate.
    env3 = make_phase4_env(tmp_path / "bootstrap-fail")
    fail_settings = {**bootstrap_settings, **env3.settings}
    events.clear()
    with override_settings(**fail_settings), pytest.MonkeyPatch.context() as mp:
        mp.setattr(bootstrap_module, "_pending_migrations", lambda: 1)
        mp.setattr(bootstrap_module, "_database_has_tables", lambda: True)

        def fail_backup(_stdout: Any) -> None:
            raise CommandError("bootstrap: pre-migration backup failed")

        mp.setattr(bootstrap_module, "_run_pre_migration_backup", fail_backup)
        mp.setattr(bootstrap_module, "call_command", lambda *a, **k: events.append("command"))
        with pytest.raises(CommandError, match="pre-migration backup failed"):
            call_command("bootstrap", stdout=io.StringIO())
    assert "command" not in events


def test_s43_ci_job_and_scripts_cover_in_container_restore() -> None:
    root = Path(__file__).resolve().parents[3]
    ci = (root / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    makefile = (root / "Makefile").read_text(encoding="utf-8")
    script_path = root / "scripts/in_container_backup_restore_test.sh"
    script = script_path.read_text(encoding="utf-8")
    assert "make ci-backup-restore-container" in ci
    assert "ci-backup-restore-container:" in makefile
    assert os.access(script_path, os.X_OK)
    for needle in (
        "backup_bundle",
        "backup_verify",
        "restore_bundle",
        "--restore-secret",
        "audit_event_no_update",
        "audit_event_no_delete",
        "DROP DATABASE IF EXISTS",
        'export BACKUP_DIR="$tmpdir/backups"',
        'export DATA_DIR="$tmpdir/data"',
        "failed to drop scratch database",
        'if [ "$status" -eq 0 ]',
    ):
        assert needle in script, needle
    assert "PRIVILEGED" not in script.upper()
    assert "--privileged" not in script


@pytest.mark.django_db
def test_s43_audit_append_only_triggers_exist_after_migrate() -> None:
    assert connection.vendor == "postgresql"
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT tgname FROM pg_trigger WHERE tgname IN "
            "('audit_event_no_update','audit_event_no_delete') ORDER BY tgname"
        )
        names = [row[0] for row in cursor.fetchall()]
    assert names == ["audit_event_no_delete", "audit_event_no_update"]


def test_s43_manual_bundle_payload_checksum_for_restore_helpers(tmp_path: Path) -> None:
    # Sanity: helper bundles used above pass full verification with fake tools.
    env = make_phase4_env(tmp_path)
    write_manual_bundle(env.backup_dir, TS)
    with override_settings(**env.settings):
        result = backup.verify_bundle(env.backup_dir, TS)
    assert result["ok"] is True, result["errors"]
    digest = hashlib.sha256((env.backup_dir / f"db-{TS}.dump").read_bytes()).hexdigest()
    assert result["loaded"]["files"][f"db-{TS}.dump"]["sha256"] == digest


@pytest.mark.django_db
def test_s43_restore_validates_media_preconditions_before_pg_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_phase4_env(tmp_path)
    with override_settings(**env.settings):
        backup.create_backup_bundle(TS)
        monkeypatch.setattr(backup, "_database_tables", lambda: [])
        monkeypatch.setenv("PHASE4_PG_LOG", str(env.pg_log))

        nonempty_media = tmp_path / "nonempty-media"
        nonempty_media.mkdir()
        kept = nonempty_media / "keep.txt"
        kept.write_text("keep\n", encoding="utf-8")
        target_secret = tmp_path / "target-secrets" / "secret_key"
        with override_settings(
            MEDIA_ROOT=str(nonempty_media), BACKUP_SECRET_KEY_FILE=str(target_secret)
        ):
            with pytest.raises(BackupError, match="media directory is not empty"):
                backup.restore_bundle(env.backup_dir, timestamp=TS, confirm=True)
        assert kept.read_text(encoding="utf-8") == "keep\n"

        real_media = tmp_path / "real-media"
        real_media.mkdir()
        symlink_media = tmp_path / "symlink-media"
        symlink_media.symlink_to(real_media, target_is_directory=True)
        with override_settings(
            MEDIA_ROOT=str(symlink_media), BACKUP_SECRET_KEY_FILE=str(target_secret)
        ):
            with pytest.raises(BackupError, match="MEDIA_ROOT must not be a symlink"):
                backup.restore_bundle(env.backup_dir, timestamp=TS, confirm=True)
        assert symlink_media.is_symlink()
        assert real_media.is_dir()
        assert _real_pg_restores(env) == []


@pytest.mark.django_db
def test_s43_restore_refuses_nonempty_media_without_media_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_phase4_env(tmp_path)
    with override_settings(**{**env.settings, "BACKUP_INCLUDE_MEDIA": False}):
        backup.create_backup_bundle(TS)
        manifest = json.loads((env.backup_dir / f"manifest-{TS}.json").read_text())
        assert manifest["media_archive"] is None
        monkeypatch.setattr(backup, "_database_tables", lambda: [])
        monkeypatch.setenv("PHASE4_PG_LOG", str(env.pg_log))

        nonempty_media = tmp_path / "no-archive-nonempty-media"
        nonempty_media.mkdir()
        kept = nonempty_media / "keep.txt"
        kept.write_text("keep\n", encoding="utf-8")
        with override_settings(MEDIA_ROOT=str(nonempty_media)):
            with pytest.raises(BackupError, match="media directory is not empty"):
                backup.restore_bundle(env.backup_dir, timestamp=TS, confirm=True)
        assert kept.read_text(encoding="utf-8") == "keep\n"
        assert _real_pg_restores(env) == []


@pytest.mark.django_db
def test_s43_restore_validates_secret_preconditions_before_pg_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = make_phase4_env(tmp_path)
    with override_settings(**env.settings):
        backup.create_backup_bundle(TS)
        monkeypatch.setattr(backup, "_database_tables", lambda: [])
        monkeypatch.setenv("PHASE4_PG_LOG", str(env.pg_log))

        existing_dir = tmp_path / "existing-secrets"
        existing_dir.mkdir(mode=0o700)
        existing_secret = existing_dir / "secret_key"
        existing_secret.write_text("existing-key\n", encoding="utf-8")
        os.chmod(existing_secret, 0o600)
        target_media = tmp_path / "target-media"
        with override_settings(
            MEDIA_ROOT=str(target_media), BACKUP_SECRET_KEY_FILE=str(existing_secret)
        ):
            with pytest.raises(BackupError, match="--force-secret"):
                backup.restore_bundle(
                    env.backup_dir,
                    timestamp=TS,
                    confirm=True,
                    restore_secret=True,
                )
        assert existing_secret.read_text(encoding="utf-8") == "existing-key\n"

        real_secrets = tmp_path / "real-secrets"
        real_secrets.mkdir(mode=0o700)
        linked_parent = tmp_path / "linked-secrets"
        linked_parent.symlink_to(real_secrets, target_is_directory=True)
        linked_target = linked_parent / "secret_key"
        target_media2 = tmp_path / "target-media-2"
        with override_settings(
            MEDIA_ROOT=str(target_media2), BACKUP_SECRET_KEY_FILE=str(linked_target)
        ):
            with pytest.raises(BackupError, match="secret key directory must not be a symlink"):
                backup.restore_bundle(
                    env.backup_dir,
                    timestamp=TS,
                    confirm=True,
                    restore_secret=True,
                )
        assert linked_parent.is_symlink()
        assert not (real_secrets / "secret_key").exists()
        assert _real_pg_restores(env) == []

    env_no_secret = make_phase4_env(tmp_path / "no-secret", secret_value=None)
    with override_settings(**env_no_secret.settings):
        backup.create_backup_bundle(TS)
        monkeypatch.setattr(backup, "_database_tables", lambda: [])
        monkeypatch.setenv("PHASE4_PG_LOG", str(env_no_secret.pg_log))
        target_secret = tmp_path / "no-secret-target" / "secret_key"
        with override_settings(
            MEDIA_ROOT=str(tmp_path / "no-secret-media"),
            BACKUP_SECRET_KEY_FILE=str(target_secret),
        ):
            with pytest.raises(BackupError, match="does not include a secret key"):
                backup.restore_bundle(
                    env_no_secret.backup_dir,
                    timestamp=TS,
                    confirm=True,
                    restore_secret=True,
                )
        assert not target_secret.exists()
        assert _real_pg_restores(env_no_secret) == []


@pytest.mark.django_db
def test_s43_restore_command_wraps_maintenance_error_as_command_error(
    tmp_path: Path,
) -> None:
    env = make_phase4_env(tmp_path)
    with override_settings(**env.settings):
        backup.create_backup_bundle(TS)
        flag = env.data_dir / "maintenance"
        flag.symlink_to(tmp_path / "maintenance-target")
        with pytest.raises(CommandError, match="maintenance flag must not be a symlink"):
            call_command(
                "restore_bundle",
                str(env.backup_dir),
                "--timestamp",
                TS,
                "--confirm",
            )
    assert flag.is_symlink()
