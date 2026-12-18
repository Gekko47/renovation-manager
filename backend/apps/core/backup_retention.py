"""Scheduled backup orchestration and safety-gated retention (Phase 4B, ADR 0045).

Retention deletes only complete, integrity-verified bundle sets under the
configured backup root and ONLY after the same scheduled run created a new
bundle AND ``backup_verify`` succeeded for that new bundle. The gate is keyed
by run id and bundle timestamp in the durable status file; stale, replayed
(consumed) or missing same-run evidence refuses deletion. Pre-migration
bundles, the newest verified bundle, invalid/missing-manifest bundles, the
BACKUP_EXTRA_PATH tree, symlinks and paths outside the backup root are never
deleted (reported instead).
"""

from __future__ import annotations

import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import connection

from apps.core import backup
from apps.core.backup import BackupError

logger = logging.getLogger(__name__)

ADVISORY_LOCK_KEY = 0x52454E50  # "RENP"
RUN_ERROR_SANITIZERS = ("://",)
# Allow small clock skew between completion timestamp writes and gate checks,
# but reject negative ages (future completed_at) beyond this tolerance.
CLOCK_SKEW_TOLERANCE_SECONDS = 60


def _safe_error(exc: Exception) -> str:
    message = str(exc)
    if any(marker in message for marker in RUN_ERROR_SANITIZERS):
        return type(exc).__name__
    return message[:300] or type(exc).__name__


@contextmanager
def advisory_lock(key: int) -> Iterator[bool]:
    """Non-blocking PostgreSQL advisory lock (returns False when busy)."""
    if connection.vendor != "postgresql":
        yield True
        return
    acquired = False
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_try_advisory_lock(%s)", [key])
            row = cursor.fetchone()
            acquired = bool(row[0]) if row else False
        yield acquired
    finally:
        if acquired:
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SELECT pg_advisory_unlock(%s)", [key])
            except Exception:  # pragma: no cover - connection teardown
                logger.warning("backup advisory unlock failed")


def _int_setting(name: str, default: int) -> int:
    try:
        value = int(getattr(settings, name, default))
    except (TypeError, ValueError):
        return default
    return max(0, value)


def _bundle_entries(root: Path) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    timestamps_with_manifest: set[str] = set()
    for path in sorted(root.glob("manifest-*.json")):
        stem = path.name[len("manifest-") : -len(".json")]
        if not backup.TIMESTAMP_RE.fullmatch(stem):
            continue
        timestamps_with_manifest.add(stem)
        if path.is_symlink():
            entries.append(
                {
                    "timestamp": stem,
                    "valid": False,
                    "errors": ["manifest is a symlink"],
                    "manifest_path": path,
                }
            )
            continue
        result = backup.verify_bundle(path)
        if not result["ok"]:
            entries.append(
                {
                    "timestamp": stem,
                    "valid": False,
                    "errors": list(result["errors"]),
                    "manifest_path": path,
                }
            )
            continue
        loaded = result["loaded"]
        assert loaded is not None
        entries.append(
            {
                "timestamp": stem,
                "valid": True,
                "errors": [],
                "manifest_path": path,
                "manifest": loaded["manifest"],
                "files": loaded["files"],
                "pre_migration": bool(loaded["pre_migration"]),
            }
        )
    for path in sorted(root.glob("db-*.dump")):
        stem = path.name[len("db-") : -len(".dump")]
        if not backup.TIMESTAMP_RE.fullmatch(stem):
            continue
        if stem not in timestamps_with_manifest:
            entries.append(
                {
                    "timestamp": stem,
                    "valid": False,
                    "errors": ["missing manifest"],
                    "manifest_path": None,
                }
            )
    entries.sort(key=lambda item: str(item["timestamp"]))
    return entries


def select_retention(
    entries: list[dict[str, Any]],
    *,
    keep_daily: int,
    keep_weekly: int,
    keep_monthly: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (eligible_for_deletion, retained_with_reasons)."""
    retained: list[dict[str, Any]] = []
    retained_timestamps: set[str] = set()

    def _retain(entry: dict[str, Any], reason: str) -> None:
        retained_timestamps.add(str(entry["timestamp"]))
        retained.append({"timestamp": entry["timestamp"], "reason": reason})

    valid = [entry for entry in entries if entry["valid"]]
    for entry in entries:
        if not entry["valid"]:
            _retain(entry, "invalid_or_missing_manifest")
    if valid:
        newest = max(valid, key=lambda item: str(item["timestamp"]))
        _retain(newest, "newest_verified")
    for entry in valid:
        if entry["pre_migration"]:
            _retain(entry, "pre_migration")

    pool = [entry for entry in valid if not entry["pre_migration"]]
    parsed = sorted(
        (
            (
                backup.timestamp_to_datetime(str(entry["timestamp"])),
                entry,
            )
            for entry in pool
        ),
        key=lambda pair: pair[0],
        reverse=True,
    )

    def _keep_tier(
        count: int,
        key_fn: Any,
        reason: str,
    ) -> None:
        if count <= 0:
            return
        seen_keys: list[Any] = []
        representatives: dict[Any, dict[str, Any]] = {}
        for moment, entry in parsed:
            key = key_fn(moment)
            if key not in representatives:
                representatives[key] = entry
                seen_keys.append(key)
        for key in seen_keys[:count]:
            entry = representatives[key]
            if str(entry["timestamp"]) not in retained_timestamps:
                _retain(entry, reason)

    def _daily_key(moment: datetime) -> Any:
        return moment.date()

    def _weekly_key(moment: datetime) -> Any:
        iso = moment.isocalendar()
        return (iso.year, iso.week)

    def _monthly_key(moment: datetime) -> Any:
        return (moment.year, moment.month)

    _keep_tier(keep_daily, _daily_key, "daily")
    _keep_tier(keep_weekly, _weekly_key, "weekly")
    _keep_tier(keep_monthly, _monthly_key, "monthly")

    eligible = sorted(
        (
            entry
            for entry in valid
            if str(entry["timestamp"]) not in retained_timestamps and not entry["pre_migration"]
        ),
        key=lambda item: str(item["timestamp"]),
    )
    return eligible, retained


def _extra_path() -> Path | None:
    raw = str(getattr(settings, "BACKUP_EXTRA_PATH", "") or "").strip()
    if not raw:
        return None
    return Path(raw).expanduser()


def _is_under(path: Path, parent: Path) -> bool:
    try:
        resolved = path.resolve(strict=False)
        root = parent.resolve(strict=False)
    except OSError:
        return True
    return resolved == root or resolved.is_relative_to(root)


def _set_files_safe(root: Path, entry: dict[str, Any], extra: Path | None) -> str | None:
    """Pre-validate every path for a set; returns a refusal reason or None."""
    root_resolved = root.resolve()
    manifest_path = entry.get("manifest_path")
    if not isinstance(manifest_path, Path):
        return "missing_manifest"
    if manifest_path.is_symlink():
        return "symlink_path"
    if manifest_path.parent.resolve() != root_resolved:
        return "outside_backup_root"
    if extra is not None and _is_under(manifest_path, extra):
        return "extra_path"
    files = entry.get("files")
    if not isinstance(files, dict):
        return "missing_manifest_files"
    for name in files:
        if not isinstance(name, str) or not backup.NAME_RE.fullmatch(name):
            return "unsafe_path"
        path = root / name
        if path.is_symlink():
            return "symlink_path"
        if path.parent.resolve() != root_resolved:
            return "outside_backup_root"
        if not path.resolve(strict=False).is_relative_to(root_resolved):
            return "outside_backup_root"
        if extra is not None and _is_under(path, extra):
            return "extra_path"
    return None


def _gate_failure(status: dict[str, Any], *, now: datetime, run_id: str | None) -> str | None:
    scheduled = status.get("last_scheduled_run")
    if not isinstance(scheduled, dict):
        return "no verified same-run scheduled backup status"
    if run_id and scheduled.get("run_id") != run_id:
        return "run id does not match the last scheduled backup"
    if scheduled.get("consumed") is True:
        return "scheduled run already consumed (replay refused)"
    if scheduled.get("backup_ok") is not True:
        return "scheduled backup failed"
    if scheduled.get("new_bundle_created") is not True:
        return "scheduled run did not create a new bundle"
    bundle_timestamp = scheduled.get("backup_timestamp")
    if not isinstance(bundle_timestamp, str) or not backup.TIMESTAMP_RE.fullmatch(bundle_timestamp):
        return "scheduled run has no bundle timestamp"
    if scheduled.get("verify_ok") is not True:
        return "backup_verify failed for the new bundle"
    completed_raw = scheduled.get("completed_at")
    if not isinstance(completed_raw, str):
        return "scheduled run has no completion timestamp"
    try:
        completed = backup.parse_iso_datetime(completed_raw)
    except BackupError:
        return "scheduled run completion timestamp is invalid"
    max_age = _int_setting("BACKUP_RUN_MAX_AGE_SECONDS", 3600)
    age = (now - completed).total_seconds()
    if age < -CLOCK_SKEW_TOLERANCE_SECONDS:
        return "scheduled run completion timestamp is in the future"
    if age > max_age:
        return "scheduled run status is stale"
    last_verify = status.get("last_verify")
    if (
        not isinstance(last_verify, dict)
        or last_verify.get("ok") is not True
        or last_verify.get("bundle_timestamp") != bundle_timestamp
    ):
        return "verify status does not match the new bundle"
    last_backup = status.get("last_backup")
    if (
        not isinstance(last_backup, dict)
        or last_backup.get("ok") is not True
        or last_backup.get("bundle_timestamp") != bundle_timestamp
    ):
        return "backup status does not match the new bundle"
    return None


def _record_prune(payload: dict[str, Any], *, strict_existing: bool = True) -> None:
    try:
        backup.record_prune_status(payload, strict_existing=strict_existing)
    except BackupError:
        if strict_existing:
            raise


def prune_backups(
    *,
    dry_run: bool = False,
    now: datetime | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    current = (now or backup.utc_now()).astimezone(UTC)
    root = backup.backup_root(create=False)
    if not bool(getattr(settings, "BACKUP_RETENTION_ENABLED", True)):
        report = {
            "ok": True,
            "executed": False,
            "dry_run": dry_run,
            "enabled": False,
            "refused_reason": "retention_disabled",
            "deleted_bundles": [],
            "deleted_files": [],
            "skipped": [],
            "failures": [],
        }
        _record_prune(
            {
                **report,
                "timestamp": backup.iso_utc(current),
            }
        )
        return report

    status = backup.read_status(strict=True)
    gate_error = _gate_failure(status, now=current, run_id=run_id)
    if gate_error is not None:
        report = {
            "ok": False,
            "executed": False,
            "dry_run": dry_run,
            "enabled": True,
            "gate_ok": False,
            "refused_reason": gate_error,
            "deleted_bundles": [],
            "deleted_files": [],
            "skipped": [],
            "failures": [],
        }
        _record_prune(
            {
                **report,
                "timestamp": backup.iso_utc(current),
            }
        )
        if dry_run:
            return report
        raise BackupError(f"backup prune refused: {gate_error}")

    scheduled = status["last_scheduled_run"]
    new_bundle_timestamp = str(scheduled["backup_timestamp"])
    entries = _bundle_entries(root)
    valid_timestamps = {str(entry["timestamp"]) for entry in entries if entry["valid"]}
    if new_bundle_timestamp not in valid_timestamps:
        reason = "new bundle is missing or failed verification"
        report = {
            "ok": False,
            "executed": False,
            "dry_run": dry_run,
            "enabled": True,
            "gate_ok": False,
            "refused_reason": reason,
            "deleted_bundles": [],
            "deleted_files": [],
            "skipped": [],
            "failures": [],
        }
        _record_prune({**report, "timestamp": backup.iso_utc(current)})
        if dry_run:
            return report
        raise BackupError(f"backup prune refused: {reason}")

    keep_daily = _int_setting("BACKUP_KEEP_DAILY", 7)
    keep_weekly = _int_setting("BACKUP_KEEP_WEEKLY", 4)
    keep_monthly = _int_setting("BACKUP_KEEP_MONTHLY", 3)
    eligible, retained = select_retention(
        entries,
        keep_daily=keep_daily,
        keep_weekly=keep_weekly,
        keep_monthly=keep_monthly,
    )
    extra = _extra_path()
    deleted_bundles: list[str] = []
    deleted_files: list[str] = []
    skipped: list[dict[str, Any]] = [
        {"timestamp": item["timestamp"], "reason": item["reason"]} for item in retained
    ]
    failures: list[dict[str, str]] = []
    plan: list[tuple[dict[str, Any], list[Path]]] = []
    for entry in eligible:
        refusal = _set_files_safe(root, entry, extra)
        if refusal is not None:
            skipped.append({"timestamp": entry["timestamp"], "reason": refusal})
            continue
        file_paths = [root / name for name in entry["files"]]
        manifest_path = entry["manifest_path"]
        if isinstance(manifest_path, Path):
            file_paths.append(manifest_path)
        plan.append((entry, file_paths))

    if dry_run:
        report = {
            "ok": True,
            "executed": False,
            "dry_run": True,
            "enabled": True,
            "gate_ok": True,
            "run_id": scheduled.get("run_id"),
            "new_bundle_timestamp": new_bundle_timestamp,
            "would_delete_bundles": [entry["timestamp"] for entry, _ in plan],
            "would_delete_files": sorted(path.name for _, paths in plan for path in paths),
            "deleted_bundles": [],
            "deleted_files": [],
            "skipped": skipped,
            "failures": [],
        }
        _record_prune({**report, "timestamp": backup.iso_utc(current)})
        return report

    for entry, file_paths in plan:
        bundle_deleted: list[str] = []
        bundle_failed = False
        for path in file_paths:
            try:
                path.unlink()
            except FileNotFoundError:
                failures.append(
                    {"bundle": str(entry["timestamp"]), "file": path.name, "error": "missing"}
                )
                bundle_failed = True
            except OSError as exc:
                failures.append(
                    {
                        "bundle": str(entry["timestamp"]),
                        "file": path.name,
                        "error": type(exc).__name__,
                    }
                )
                bundle_failed = True
            else:
                bundle_deleted.append(path.name)
                deleted_files.append(path.name)
        if not bundle_failed:
            deleted_bundles.append(str(entry["timestamp"]))

    ok = not failures
    report = {
        "ok": ok,
        "executed": True,
        "dry_run": False,
        "enabled": True,
        "gate_ok": True,
        "run_id": scheduled.get("run_id"),
        "new_bundle_timestamp": new_bundle_timestamp,
        "deleted_bundles": deleted_bundles,
        "deleted_files": sorted(deleted_files),
        "skipped": skipped,
        "failures": failures,
    }
    backup.update_status(
        lambda status_obj: _apply_prune_result(
            status_obj,
            report=report,
            current=current,
            scheduled_run_id=str(scheduled.get("run_id") or ""),
            consume=True,
        ),
        strict_existing=True,
    )
    if failures:
        raise BackupError(f"backup prune completed with {len(failures)} deletion failure(s)")
    return report


def _apply_prune_result(
    status: dict[str, Any],
    *,
    report: dict[str, Any],
    current: datetime,
    scheduled_run_id: str,
    consume: bool,
) -> None:
    status["last_prune"] = {**report, "timestamp": backup.iso_utc(current)}
    if consume and scheduled_run_id:
        scheduled = status.get("last_scheduled_run")
        if isinstance(scheduled, dict) and scheduled.get("run_id") == scheduled_run_id:
            scheduled = dict(scheduled)
            scheduled["consumed"] = True
            scheduled["consumed_at"] = backup.iso_utc(current)
            status["last_scheduled_run"] = scheduled


def run_scheduled_backup(
    *, now: datetime | None = None, timestamp: str | None = None
) -> dict[str, Any]:
    current = (now or backup.utc_now()).astimezone(UTC)
    with advisory_lock(ADVISORY_LOCK_KEY) as acquired:
        if not acquired:
            return {
                "ok": False,
                "skipped": True,
                "skipped_reason": "already_running",
            }
        run_id = uuid.uuid4().hex
        started_at = backup.iso_utc(current)
        ts = (
            backup.validate_timestamp(timestamp)
            if timestamp
            else current.strftime("%Y%m%dT%H%M%SZ")
        )
        backup_ok = False
        verify_ok = False
        new_bundle_created = False
        errors: list[str] = []
        try:
            created = backup.create_backup_bundle(ts)
            backup_ok = True
            new_bundle_created = True
            backup.record_backup_status(
                timestamp=ts,
                ok=True,
                secret_key_included=bool(created["secret_key_included"]),
            )
            verify_result = backup.verify_and_record(created["bundle_dir"], ts)
            verify_ok = bool(verify_result["ok"])
            if not verify_ok:
                errors.extend(str(item) for item in verify_result["errors"])
        except Exception as exc:  # backup/verify failure is recorded, never silent
            message = _safe_error(exc)
            if backup_ok:
                backup.record_verify_status(bundle_timestamp=ts, ok=False, errors=[message])
            else:
                backup.record_backup_status(timestamp=ts, ok=False, error=message)
            errors.append(message)

        completed = (now or backup.utc_now()).astimezone(UTC)
        completed_at = backup.iso_utc(completed)
        scheduled_payload = {
            "run_id": run_id,
            "backup_timestamp": ts,
            "backup_ok": backup_ok,
            "verify_ok": verify_ok,
            "new_bundle_created": new_bundle_created,
            "started_at": started_at,
            "completed_at": completed_at,
            "consumed": False,
            "errors": errors,
        }
        backup.record_scheduled_run(scheduled_payload)

        retention_enabled = bool(getattr(settings, "BACKUP_RETENTION_ENABLED", True))
        prune_report: dict[str, Any] | None = None
        if backup_ok and verify_ok and retention_enabled:
            try:
                prune_report = prune_backups(now=completed, run_id=run_id)
            except BackupError as exc:
                prune_report = {
                    "ok": False,
                    "executed": False,
                    "refused_reason": _safe_error(exc),
                    "deleted_bundles": [],
                }
        else:
            if not backup_ok:
                reason = "backup_failed"
            elif not verify_ok:
                reason = "verify_failed"
            else:
                reason = "retention_disabled"
            skip_report = {
                "ok": False,
                "executed": False,
                "dry_run": False,
                "enabled": retention_enabled,
                "gate_ok": False,
                "run_id": run_id,
                "refused_reason": reason,
                "deleted_bundles": [],
                "deleted_files": [],
                "skipped": [],
                "failures": [],
            }
            backup.record_prune_status(
                {**skip_report, "timestamp": backup.iso_utc(completed)}, strict_existing=False
            )
            prune_report = skip_report
            if reason != "retention_disabled":
                logger.error("scheduled_backup_failed: %s", reason)

        return {
            "ok": backup_ok and verify_ok and (prune_report or {}).get("ok", True),
            "run_id": run_id,
            "bundle_timestamp": ts,
            "backup_ok": backup_ok,
            "verify_ok": verify_ok,
            "new_bundle_created": new_bundle_created,
            "prune": prune_report,
            "errors": errors,
        }


def verify_latest_backup(*, now: datetime | None = None) -> dict[str, Any]:
    current = (now or backup.utc_now()).astimezone(UTC)
    try:
        root = backup.backup_root(create=False)
        manifest = backup.resolve_bundle_manifest(root)
    except BackupError as exc:
        message = _safe_error(exc)
        logger.error("backup_verify_failed: %s", message)
        return {
            "ok": False,
            "errors": [message],
            "timestamp": "",
            "checked_at": backup.iso_utc(current),
        }
    result = backup.verify_and_record(manifest)
    if not result["ok"]:
        logger.error("backup_verify_failed: %s", "; ".join(result["errors"]))
    result["checked_at"] = backup.iso_utc(current)
    return result
