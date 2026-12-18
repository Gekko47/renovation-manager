"""S45 (Phase 4B): safety-gated automatic backup retention tests."""

from __future__ import annotations

import io
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from apps.core import backup, backup_retention
from apps.core.backup import BackupError
from tests.security.phase4_helpers import make_phase4_env, write_manual_bundle

OLD_TS = "20260101T030000Z"
NEW_TS = "20260115T030000Z"
NOW = datetime(2026, 1, 15, 12, 0, 0, tzinfo=UTC)


def _env(tmp_path: Path, **overrides: Any) -> Any:
    defaults: dict[str, Any] = {
        "BACKUP_KEEP_DAILY": 1,
        "BACKUP_KEEP_WEEKLY": 1,
        "BACKUP_KEEP_MONTHLY": 1,
        "secret_value": None,
    }
    defaults.update(overrides)
    return make_phase4_env(tmp_path, **defaults)


def _write_success_status(
    env: Any,
    *,
    run_id: str = "run-1",
    bundle_timestamp: str = NEW_TS,
    now: datetime = NOW,
    backup_ok: bool = True,
    verify_ok: bool = True,
    new_bundle_created: bool = True,
    completed_at: datetime | None = None,
    last_verify_ok: bool | None = None,
    last_verify_timestamp: str | None = None,
    last_backup_ok: bool | None = None,
    last_backup_timestamp: str | None = None,
) -> None:
    completed = completed_at or now
    with override_settings(**env.settings):
        backup.record_backup_status(
            timestamp=(
                bundle_timestamp if last_backup_timestamp is None else last_backup_timestamp
            ),
            ok=backup_ok if last_backup_ok is None else last_backup_ok,
        )
        backup.record_verify_status(
            bundle_timestamp=(
                bundle_timestamp if last_verify_timestamp is None else last_verify_timestamp
            ),
            ok=verify_ok if last_verify_ok is None else last_verify_ok,
            errors=[] if verify_ok else ["forced verify failure"],
        )
        backup.record_scheduled_run(
            {
                "run_id": run_id,
                "backup_timestamp": bundle_timestamp,
                "backup_ok": backup_ok,
                "verify_ok": verify_ok,
                "new_bundle_created": new_bundle_created,
                "started_at": backup.iso_utc(completed - timedelta(minutes=1)),
                "completed_at": backup.iso_utc(completed),
                "consumed": False,
                "errors": [],
            }
        )


def test_s45_prune_refuses_without_same_run_verified_bundle(tmp_path: Path) -> None:
    env = _env(tmp_path)
    write_manual_bundle(env.backup_dir, OLD_TS)
    write_manual_bundle(env.backup_dir, NEW_TS)
    with override_settings(**env.settings):
        with pytest.raises(BackupError, match="no verified same-run"):
            backup_retention.prune_backups(now=NOW)
        report = backup_retention.prune_backups(dry_run=True, now=NOW)
        out = io.StringIO()
        with pytest.raises(CommandError, match="refused"):
            call_command("backup_prune", stdout=out)
    assert report["ok"] is False
    assert report["gate_ok"] is False
    assert report["deleted_bundles"] == []
    assert (env.backup_dir / f"db-{OLD_TS}.dump").is_file()
    assert (env.backup_dir / f"manifest-{NEW_TS}.json").is_file()
    # Dry-run reports without deleting and can be invoked as status-only.
    with override_settings(**env.settings):
        out = io.StringIO()
        call_command("backup_prune", "--status-only", "--now", backup.iso_utc(NOW), stdout=out)
    assert json.loads(out.getvalue())["ok"] is False
    assert (env.backup_dir / f"db-{OLD_TS}.dump").is_file()


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        (
            {
                "backup_ok": False,
                "new_bundle_created": False,
                "verify_ok": False,
                "last_verify_ok": False,
                "last_backup_ok": False,
            },
            "scheduled backup failed",
        ),
        (
            {
                "backup_ok": True,
                "new_bundle_created": False,
                "verify_ok": True,
            },
            "did not create a new bundle",
        ),
        (
            {
                "backup_ok": True,
                "new_bundle_created": True,
                "verify_ok": False,
                "last_verify_ok": False,
            },
            "backup_verify failed",
        ),
        (
            {
                "backup_ok": True,
                "new_bundle_created": True,
                "verify_ok": True,
                "last_verify_timestamp": OLD_TS,
            },
            "verify status does not match",
        ),
        (
            {
                "backup_ok": True,
                "new_bundle_created": True,
                "verify_ok": True,
                "last_backup_timestamp": OLD_TS,
            },
            "backup status does not match",
        ),
    ],
)
def test_s45_prune_refuses_on_backup_verify_failure_or_no_new_bundle(
    tmp_path: Path, overrides: dict[str, Any], reason: str
) -> None:
    env = _env(tmp_path)
    write_manual_bundle(env.backup_dir, OLD_TS)
    write_manual_bundle(env.backup_dir, NEW_TS)
    _write_success_status(env, **overrides)
    with override_settings(**env.settings):
        with pytest.raises(BackupError, match=reason):
            backup_retention.prune_backups(now=NOW)
    assert (env.backup_dir / f"db-{OLD_TS}.dump").is_file()
    assert (env.backup_dir / f"manifest-{OLD_TS}.json").is_file()


def test_s45_prune_refuses_stale_and_replayed_status(tmp_path: Path) -> None:
    env = _env(tmp_path)
    write_manual_bundle(env.backup_dir, OLD_TS)
    write_manual_bundle(env.backup_dir, NEW_TS)
    stale_now = NOW + timedelta(hours=3)
    _write_success_status(env, completed_at=NOW)
    with override_settings(**env.settings):
        with pytest.raises(BackupError, match="stale"):
            backup_retention.prune_backups(now=stale_now)
    assert (env.backup_dir / f"db-{OLD_TS}.dump").is_file()

    # A fresh verified same-run status allows exactly one gated prune; a replay refuses.
    _write_success_status(env, run_id="run-replay", completed_at=NOW)
    with override_settings(**env.settings):
        with pytest.raises(BackupError, match="run id does not match"):
            backup_retention.prune_backups(now=NOW, run_id="other-run")
        report = backup_retention.prune_backups(now=NOW, run_id="run-replay")
        assert report["ok"] is True
        assert report["deleted_bundles"] == [OLD_TS]
        with pytest.raises(BackupError, match="replay"):
            backup_retention.prune_backups(now=NOW, run_id="run-replay")
    assert not (env.backup_dir / f"db-{OLD_TS}.dump").exists()
    assert not (env.backup_dir / f"manifest-{OLD_TS}.json").exists()
    assert (env.backup_dir / f"manifest-{NEW_TS}.json").is_file()


def test_s45_cli_now_cannot_refresh_stale_status_for_real_prune(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _env(tmp_path)
    write_manual_bundle(env.backup_dir, OLD_TS)
    write_manual_bundle(env.backup_dir, NEW_TS)
    _write_success_status(env, run_id="run-stale", completed_at=NOW)
    stale_now = NOW + timedelta(hours=3)
    with override_settings(**env.settings):
        # --now is a deterministic reporting seam only, never a real-deletion override.
        with pytest.raises(CommandError, match="--now is only allowed"):
            call_command(
                "backup_prune",
                "--now",
                backup.iso_utc(NOW),
                "--run-id",
                "run-stale",
                stdout=io.StringIO(),
            )
        assert (env.backup_dir / f"db-{OLD_TS}.dump").is_file()

        out = io.StringIO()
        call_command(
            "backup_prune",
            "--dry-run",
            "--now",
            backup.iso_utc(NOW),
            "--run-id",
            "run-stale",
            stdout=out,
        )
        assert json.loads(out.getvalue())["would_delete_bundles"] == [OLD_TS]
        assert (env.backup_dir / f"db-{OLD_TS}.dump").is_file()

        with pytest.raises(CommandError, match="invalid ISO timestamp"):
            call_command("backup_prune", "--dry-run", "--now", "not-a-date", stdout=io.StringIO())

        monkeypatch.setattr(backup, "utc_now", lambda: stale_now)
        with pytest.raises(CommandError, match="stale"):
            call_command("backup_prune", "--run-id", "run-stale", stdout=io.StringIO())
    assert (env.backup_dir / f"db-{OLD_TS}.dump").is_file()
    assert (env.backup_dir / f"manifest-{OLD_TS}.json").is_file()


def test_s45_prune_rejects_future_completion_beyond_clock_skew(tmp_path: Path) -> None:
    env = _env(tmp_path)
    write_manual_bundle(env.backup_dir, OLD_TS)
    write_manual_bundle(env.backup_dir, NEW_TS)
    _write_success_status(env, run_id="run-future", completed_at=NOW + timedelta(minutes=5))
    with override_settings(**env.settings):
        with pytest.raises(BackupError, match="future"):
            backup_retention.prune_backups(now=NOW, run_id="run-future")
    assert (env.backup_dir / f"db-{OLD_TS}.dump").is_file()

    _write_success_status(env, run_id="run-skew-ok", completed_at=NOW + timedelta(seconds=30))
    with override_settings(**env.settings):
        report = backup_retention.prune_backups(dry_run=True, now=NOW, run_id="run-skew-ok")
    assert report["ok"] is True
    assert report["would_delete_bundles"] == [OLD_TS]
    assert (env.backup_dir / f"db-{OLD_TS}.dump").is_file()


def test_s45_prune_daily_weekly_monthly_boundaries_delete_only_old_sets(
    tmp_path: Path,
) -> None:
    env = _env(
        tmp_path,
        BACKUP_KEEP_DAILY=2,
        BACKUP_KEEP_WEEKLY=2,
        BACKUP_KEEP_MONTHLY=2,
    )
    timestamps = [
        "20251110T030000Z",
        "20251210T030000Z",
        "20260101T030000Z",
        "20260108T030000Z",
        "20260114T030000Z",
        NEW_TS,
    ]
    for ts in timestamps:
        write_manual_bundle(env.backup_dir, ts)
    _write_success_status(env, run_id="run-boundaries")
    with override_settings(**env.settings):
        report = backup_retention.prune_backups(now=NOW, run_id="run-boundaries")
    assert report["ok"] is True
    assert report["deleted_bundles"] == ["20251110T030000Z", "20260101T030000Z"]
    for ts in ("20251110T030000Z", "20260101T030000Z"):
        assert not (env.backup_dir / f"db-{ts}.dump").exists()
        assert not (env.backup_dir / f"manifest-{ts}.json").exists()
    for ts in ("20251210T030000Z", "20260108T030000Z", "20260114T030000Z", NEW_TS):
        assert (env.backup_dir / f"db-{ts}.dump").is_file(), ts
        assert (env.backup_dir / f"manifest-{ts}.json").is_file(), ts
    reasons = {item["timestamp"]: item["reason"] for item in report["skipped"]}
    assert reasons[NEW_TS] == "newest_verified"
    assert reasons["20260114T030000Z"] == "daily"
    assert reasons["20260108T030000Z"] == "weekly"
    assert reasons["20251210T030000Z"] == "monthly"


def test_s45_prune_protects_newest_pre_migration_invalid_extra_path_symlink_outside(
    tmp_path: Path,
) -> None:
    env = _env(tmp_path)
    root = env.backup_dir
    write_manual_bundle(root, NEW_TS)
    write_manual_bundle(root, "20250101T000000Z", pre_migration=True)
    write_manual_bundle(root, "20250102T000000Z", tamper_file="db-20250102T000000Z.dump")
    stray = root / "db-20250103T000000Z.dump"
    root.mkdir(parents=True, exist_ok=True)
    stray.write_bytes(b"PGDMP-stray-without-manifest")
    write_manual_bundle(root, "20250105T000000Z")
    outside_target = tmp_path / "outside-target.bin"
    outside_target.write_bytes(b"outside-must-survive")
    symlink_bundle_ts = "20250106T000000Z"
    write_manual_bundle(root, symlink_bundle_ts)
    symlink_file = root / f"README-{symlink_bundle_ts}.txt"
    symlink_file.unlink()
    symlink_file.symlink_to(outside_target)
    outside_file = tmp_path / "outside-file.txt"
    outside_file.write_bytes(b"outside-must-survive-too")

    _write_success_status(env, run_id="run-protect")
    # BACKUP_EXTRA_PATH covering the backup root protects the otherwise eligible set.
    protect_all_settings = {**env.settings, "BACKUP_EXTRA_PATH": str(root)}
    with override_settings(**protect_all_settings):
        report = backup_retention.prune_backups(now=NOW, run_id="run-protect")
    assert report["deleted_bundles"] == []
    assert (root / "db-20250105T000000Z.dump").is_file()
    assert (root / "db-20250101T000000Z.dump").is_file()
    assert (root / "db-20250102T000000Z.dump").is_file()
    assert stray.is_file()
    assert symlink_file.is_symlink()
    reasons = {item["timestamp"]: item["reason"] for item in report["skipped"]}
    assert reasons["20250101T000000Z"] == "pre_migration"
    assert reasons["20250102T000000Z"] == "invalid_or_missing_manifest"
    assert reasons["20250103T000000Z"] == "invalid_or_missing_manifest"
    assert reasons[symlink_bundle_ts] == "invalid_or_missing_manifest"
    assert reasons["20250105T000000Z"] == "extra_path"
    assert outside_target.read_bytes() == b"outside-must-survive"
    assert outside_file.read_bytes() == b"outside-must-survive-too"

    # With no extra path configured, the safe eligible old set is deleted; invalid,
    # pre-migration, missing-manifest and symlinked sets are still never deleted.
    # Re-arm the same-run gate for the second (manual) prune.
    second_now = NOW + timedelta(minutes=1)
    _write_success_status(env, run_id="run-protect-2", completed_at=second_now)
    with override_settings(**env.settings):
        second = backup_retention.prune_backups(now=second_now, run_id="run-protect-2")
    assert second["deleted_bundles"] == ["20250105T000000Z"]
    assert (root / "db-20250101T000000Z.dump").is_file()
    assert (root / "db-20250102T000000Z.dump").is_file()
    assert stray.is_file()
    assert symlink_file.is_symlink()
    assert outside_target.read_bytes() == b"outside-must-survive"

    # Path traversal/invalid manifest entries are rejected by the safety check.
    reason = backup_retention._set_files_safe(
        root,
        {
            "manifest_path": root / f"manifest-{NEW_TS}.json",
            "files": {"../escape.txt": {}},
        },
        None,
    )
    assert reason == "unsafe_path"


def test_s45_prune_dry_run_and_retention_opt_out(tmp_path: Path) -> None:
    env = _env(tmp_path)
    write_manual_bundle(env.backup_dir, OLD_TS)
    write_manual_bundle(env.backup_dir, NEW_TS)
    _write_success_status(env, run_id="run-dry")
    with override_settings(**env.settings):
        dry = backup_retention.prune_backups(dry_run=True, now=NOW, run_id="run-dry")
        assert dry["ok"] is True
        assert dry["executed"] is False
        assert dry["would_delete_bundles"] == [OLD_TS]
        assert (env.backup_dir / f"db-{OLD_TS}.dump").is_file()
        status = backup.read_status(strict=True)
        assert status["last_scheduled_run"]["consumed"] is False

        out = io.StringIO()
        call_command(
            "backup_prune",
            "--dry-run",
            "--now",
            backup.iso_utc(NOW),
            "--run-id",
            "run-dry",
            stdout=out,
        )
        assert json.loads(out.getvalue())["would_delete_bundles"] == [OLD_TS]
        assert (env.backup_dir / f"db-{OLD_TS}.dump").is_file()

    opt_out_settings = {**env.settings, "BACKUP_RETENTION_ENABLED": False}
    with override_settings(**opt_out_settings):
        report = backup_retention.prune_backups(now=NOW, run_id="run-dry")
        assert report["ok"] is True
        assert report["enabled"] is False
        assert report["deleted_bundles"] == []
    assert (env.backup_dir / f"db-{OLD_TS}.dump").is_file()
    assert (env.backup_dir / f"manifest-{OLD_TS}.json").is_file()


@pytest.mark.django_db
def test_s45_scheduled_backup_runs_backup_verify_then_gated_prune(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _env(tmp_path)
    events: list[str] = []
    prune_calls: list[dict[str, Any]] = []

    def fake_create(timestamp: str | None = None, *, pre_migration: bool = False) -> dict[str, Any]:
        events.append("backup")
        return {
            "timestamp": timestamp or NEW_TS,
            "bundle_dir": str(env.backup_dir),
            "manifest": str(env.backup_dir / f"manifest-{NEW_TS}.json"),
            "secret_key_included": False,
            "pre_migration": pre_migration,
        }

    def fake_verify(bundle: str | Path, timestamp: str | None = None) -> dict[str, Any]:
        events.append("verify")
        with override_settings(**env.settings):
            backup.record_verify_status(
                bundle_timestamp=str(timestamp or NEW_TS), ok=True, errors=[]
            )
        return {"ok": True, "errors": [], "timestamp": str(timestamp or NEW_TS)}

    def fake_prune(**kwargs: Any) -> dict[str, Any]:
        events.append("prune")
        prune_calls.append(kwargs)
        return {"ok": True, "executed": True, "deleted_bundles": []}

    monkeypatch.setattr(backup, "create_backup_bundle", fake_create)
    monkeypatch.setattr(backup, "verify_and_record", fake_verify)
    monkeypatch.setattr(backup_retention, "prune_backups", fake_prune)
    with override_settings(**env.settings):
        result = backup_retention.run_scheduled_backup(now=NOW, timestamp=NEW_TS)
        status = backup.read_status(strict=True)
    assert result["ok"] is True
    assert result["backup_ok"] is True
    assert result["verify_ok"] is True
    assert result["new_bundle_created"] is True
    assert events == ["backup", "verify", "prune"]
    assert prune_calls and prune_calls[0]["run_id"] == result["run_id"]
    assert status["last_scheduled_run"]["run_id"] == result["run_id"]
    assert status["last_scheduled_run"]["backup_ok"] is True
    assert status["last_scheduled_run"]["verify_ok"] is True
    assert status["last_backup"]["ok"] is True
    assert status["last_verify"]["ok"] is True


@pytest.mark.django_db
def test_s45_scheduled_backup_prune_uses_completion_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _env(tmp_path)
    start = NOW
    completion = NOW + timedelta(minutes=5)
    clock = [start]
    prune_calls: list[dict[str, Any]] = []
    monkeypatch.setattr(backup, "utc_now", lambda: clock[0])

    def fake_create(timestamp: str | None = None, *, pre_migration: bool = False) -> dict[str, Any]:
        return {
            "timestamp": timestamp or NEW_TS,
            "bundle_dir": str(env.backup_dir),
            "manifest": str(env.backup_dir / f"manifest-{NEW_TS}.json"),
            "secret_key_included": False,
            "pre_migration": pre_migration,
        }

    def fake_verify(bundle: str | Path, timestamp: str | None = None) -> dict[str, Any]:
        clock[0] = completion
        return {"ok": True, "errors": [], "timestamp": str(timestamp or NEW_TS)}

    def fake_prune(**kwargs: Any) -> dict[str, Any]:
        prune_calls.append(kwargs)
        return {"ok": True, "executed": True, "deleted_bundles": []}

    monkeypatch.setattr(backup, "create_backup_bundle", fake_create)
    monkeypatch.setattr(backup, "verify_and_record", fake_verify)
    monkeypatch.setattr(backup_retention, "prune_backups", fake_prune)
    with override_settings(**env.settings):
        result = backup_retention.run_scheduled_backup(timestamp=NEW_TS)
        status = backup.read_status(strict=True)
    assert result["ok"] is True
    assert prune_calls == [{"now": completion, "run_id": result["run_id"]}]
    assert status["last_scheduled_run"]["started_at"] == backup.iso_utc(start)
    assert status["last_scheduled_run"]["completed_at"] == backup.iso_utc(completion)


@pytest.mark.django_db
def test_s45_scheduled_backup_records_failures_and_refuses_prune(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _env(tmp_path)
    monkeypatch.setattr(
        backup,
        "create_backup_bundle",
        lambda *_a, **_k: (_ for _ in ()).throw(BackupError("forced backup failure")),
    )
    with override_settings(**env.settings):
        result = backup_retention.run_scheduled_backup(now=NOW, timestamp=NEW_TS)
        status = backup.read_status(strict=True)
    assert result["backup_ok"] is False
    assert result["verify_ok"] is False
    assert result["new_bundle_created"] is False
    assert result["prune"]["refused_reason"] == "backup_failed"
    assert status["last_scheduled_run"]["backup_ok"] is False
    assert status["last_prune"]["refused_reason"] == "backup_failed"
    assert not list(env.backup_dir.glob("manifest-*.json"))

    env2 = _env(tmp_path / "verify-fail")
    monkeypatch.setattr(
        backup,
        "create_backup_bundle",
        lambda timestamp=None, **_k: {
            "timestamp": timestamp or NEW_TS,
            "bundle_dir": str(env2.backup_dir),
            "manifest": str(env2.backup_dir / f"manifest-{NEW_TS}.json"),
            "secret_key_included": False,
            "pre_migration": False,
        },
    )

    def failing_verify(bundle: str | Path, timestamp: str | None = None) -> dict[str, Any]:
        with override_settings(**env2.settings):
            backup.record_verify_status(
                bundle_timestamp=str(timestamp or NEW_TS),
                ok=False,
                errors=["forced verify failure"],
            )
        return {
            "ok": False,
            "errors": ["forced verify failure"],
            "timestamp": str(timestamp or NEW_TS),
        }

    prune_called: list[bool] = []
    monkeypatch.setattr(
        backup_retention, "prune_backups", lambda **_k: prune_called.append(True) or {}
    )
    monkeypatch.setattr(backup, "verify_and_record", failing_verify)
    with override_settings(**env2.settings):
        result2 = backup_retention.run_scheduled_backup(now=NOW, timestamp=NEW_TS)
        status2 = backup.read_status(strict=True)
    assert result2["backup_ok"] is True
    assert result2["verify_ok"] is False
    assert result2["new_bundle_created"] is True
    assert prune_called == []
    assert result2["prune"]["refused_reason"] == "verify_failed"
    assert status2["last_scheduled_run"]["verify_ok"] is False
    assert status2["last_prune"]["refused_reason"] == "verify_failed"

    env3 = _env(tmp_path / "disabled")
    disabled_settings = {**env3.settings, "BACKUP_RETENTION_ENABLED": False}
    monkeypatch.setattr(
        backup,
        "create_backup_bundle",
        lambda timestamp=None, **_k: {
            "timestamp": timestamp or NEW_TS,
            "bundle_dir": str(env3.backup_dir),
            "manifest": str(env3.backup_dir / f"manifest-{NEW_TS}.json"),
            "secret_key_included": False,
            "pre_migration": False,
        },
    )
    monkeypatch.setattr(
        backup,
        "verify_and_record",
        lambda bundle, timestamp=None: (
            {"ok": True, "errors": [], "timestamp": str(timestamp or NEW_TS)}
        ),
    )
    with override_settings(**disabled_settings):
        result3 = backup_retention.run_scheduled_backup(now=NOW, timestamp=NEW_TS)
    assert result3["prune"]["refused_reason"] == "retention_disabled"


def test_s45_partial_deletion_failure_is_recorded_and_consumes_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _env(tmp_path)
    write_manual_bundle(env.backup_dir, OLD_TS)
    write_manual_bundle(env.backup_dir, NEW_TS)
    _write_success_status(env, run_id="run-partial")
    real_unlink = Path.unlink
    target_name = f"db-{OLD_TS}.dump"

    def fail_one(self: Path, *args: Any, **kwargs: Any) -> None:
        if self.name == target_name:
            raise PermissionError("synthetic unlink failure")
        real_unlink(self, *args, **kwargs)

    with override_settings(**env.settings), pytest.MonkeyPatch.context() as mp:
        mp.setattr(Path, "unlink", fail_one)
        with pytest.raises(BackupError, match="1 deletion failure"):
            backup_retention.prune_backups(now=NOW, run_id="run-partial")
        status = backup.read_status(strict=True)
    assert status["last_prune"]["ok"] is False
    assert status["last_prune"]["executed"] is True
    assert status["last_prune"]["failures"] == [
        {"bundle": OLD_TS, "file": target_name, "error": "PermissionError"}
    ]
    assert status["last_scheduled_run"]["consumed"] is True
    assert (env.backup_dir / target_name).is_file()
    with override_settings(**env.settings):
        with pytest.raises(BackupError, match="already consumed"):
            backup_retention.prune_backups(now=NOW, run_id="run-partial")
    assert (env.backup_dir / target_name).is_file()


def test_s45_scheduled_backup_skips_when_advisory_lock_is_busy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    env = _env(tmp_path)
    statements: list[str] = []

    class _BusyCursor:
        def __enter__(self) -> _BusyCursor:
            return self

        def __exit__(self, *_exc: object) -> bool:
            return False

        def execute(self, sql: str, params: list[Any] | None = None) -> None:
            statements.append(sql)

        def fetchone(self) -> tuple[bool]:
            return (False,)

    class _BusyConnection:
        vendor = "postgresql"

        def cursor(self) -> _BusyCursor:
            return _BusyCursor()

    monkeypatch.setattr(backup_retention, "connection", _BusyConnection())
    result = backup_retention.run_scheduled_backup(now=NOW, timestamp=NEW_TS)
    assert result == {
        "ok": False,
        "skipped": True,
        "skipped_reason": "already_running",
    }
    assert statements and "pg_try_advisory_lock" in statements[0]
    assert not (env.backup_dir / ".backup-status.json").exists()
    assert not list(env.backup_dir.glob("manifest-*.json"))


def test_s45_symlinked_manifest_bundle_is_refused_and_never_deleted(
    tmp_path: Path,
) -> None:
    env = _env(tmp_path)
    root = env.backup_dir
    root.mkdir(parents=True, exist_ok=True)
    external = tmp_path / "external-bundle"
    write_manual_bundle(external, OLD_TS)
    link = root / f"manifest-{OLD_TS}.json"
    link.symlink_to(external / f"manifest-{OLD_TS}.json")
    write_manual_bundle(root, NEW_TS)
    _write_success_status(env, run_id="run-symlink-manifest")
    with override_settings(**env.settings):
        verified = backup.verify_bundle(link)
        assert verified["ok"] is False
        assert any("must not be a symlink" in error for error in verified["errors"])
        report = backup_retention.prune_backups(now=NOW, run_id="run-symlink-manifest")
    assert report["ok"] is True
    assert report["deleted_bundles"] == []
    assert any(
        item["timestamp"] == OLD_TS and item["reason"] == "invalid_or_missing_manifest"
        for item in report["skipped"]
    )
    assert link.is_symlink()
    assert (external / f"db-{OLD_TS}.dump").is_file()
    assert (external / f"manifest-{OLD_TS}.json").is_file()


@pytest.mark.django_db
def test_s45_verify_latest_backup_and_periodic_task_configuration(tmp_path: Path) -> None:
    from django.conf import settings as django_settings
    from django.core.exceptions import ImproperlyConfigured

    env = _env(tmp_path)
    with override_settings(**env.settings):
        missing = backup_retention.verify_latest_backup(now=NOW)
        assert missing["ok"] is False
        write_manual_bundle(env.backup_dir, NEW_TS)
        found = backup_retention.verify_latest_backup(now=NOW)
        status = backup.read_status(strict=True)
    assert found["ok"] is True
    assert status["last_verify"]["ok"] is True
    assert status["last_verify"]["bundle_timestamp"] == NEW_TS

    # Phase 5 (ADR 0046): periodic schedules live in the Procrastinate app
    # registry; the backup task keeps its default queue and cron; retention
    # stays on the default queue with bounded retries.
    from procrastinate import RetryStrategy
    from procrastinate.contrib.django import app as procrastinate_app

    from apps.core import tasks as core_tasks

    periodic = {
        (item.task.name, item.periodic_id): item
        for item in procrastinate_app.periodic_registry.periodic_tasks.values()
    }
    for key in (
        ("apps.core.tasks.scheduled_backup", "scheduled-backup"),
        ("apps.core.tasks.verify_latest_backup", "backup-verify-weekly"),
        ("apps.core.tasks.clear_sessions", "clearsessions-daily"),
        ("apps.media.tasks.verify_media_report", "verify-media-daily"),
        ("apps.media.tasks.media_audit_report", "media-audit-daily"),
        ("apps.media.tasks.storage_check_report", "storage-check-hourly"),
        ("apps.imports.tasks.apply_import_job_retention", "import-job-retention-daily"),
        ("apps.media.tasks.finalize_pending_assets", "finalize-pending-assets"),
    ):
        assert key in periodic, key
    scheduled = periodic[("apps.core.tasks.scheduled_backup", "scheduled-backup")]
    assert scheduled.cron == django_settings.BACKUP_SCHEDULE == "0 3 * * *"
    assert core_tasks.scheduled_backup.queue == "default"
    assert core_tasks.verify_latest_backup.queue == "default"
    assert core_tasks.clear_sessions.queue == "default"
    for task_obj in (
        core_tasks.scheduled_backup,
        core_tasks.verify_latest_backup,
        core_tasks.clear_sessions,
    ):
        assert isinstance(task_obj._raw.retry_strategy, RetryStrategy)
    retention_task = procrastinate_app.tasks["apps.imports.tasks.apply_import_job_retention"]
    assert retention_task.queue == "default"

    from config.settings import base as base_settings

    assert base_settings._validate_backup_cron("0 3 * * *") == "0 3 * * *"
    with pytest.raises(ImproperlyConfigured):
        base_settings._validate_backup_cron("not-a-cron")
    with pytest.raises(ImproperlyConfigured):
        base_settings._validate_backup_cron("61 3 * * *")
