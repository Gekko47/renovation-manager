"""Read-only restore verification and row-count summary (ADR 0030/0035)."""

import hashlib
import json
import re
from datetime import UTC
from pathlib import Path
from typing import Any

from django.apps import apps
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

LOCAL_APP_PREFIX = "apps."
OTP_APP_LABELS = {"otp_totp", "otp_static"}
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
CHUNK_SIZE = 64 * 1024


def _utc_now_iso() -> str:
    return timezone.now().astimezone(UTC).isoformat().replace("+00:00", "Z")


def _summary_models() -> list[Any]:
    models: list[Any] = []
    for config in apps.get_app_configs():
        if config.name.startswith(LOCAL_APP_PREFIX) or config.label in OTP_APP_LABELS:
            models.extend(list(config.get_models()))
    return models


def _current_counts() -> tuple[dict[str, int], list[str]]:
    """Row counts, and the models whose table this database does not have.

    Before an upgrade the new code already knows tables that only the pending
    migrations will create.
    """
    tables = set(connection.introspection.table_names())
    counts: dict[str, int] = {}
    missing: list[str] = []
    for model in _summary_models():
        key = f"{model._meta.app_label}.{model.__name__}"
        if model._meta.db_table in tables:
            counts[key] = int(model._default_manager.count())
        else:
            missing.append(key)
    return {key: counts[key] for key in sorted(counts)}, sorted(missing)


def _pending_migrations() -> list[str]:
    executor = MigrationExecutor(connection)
    targets = executor.loader.graph.leaf_nodes()
    plan = executor.migration_plan(targets)
    return [
        f"{migration.app_label}.{migration.name}" for migration, backwards in plan if not backwards
    ]


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except OSError as exc:
        raise CommandError(f"Could not write file '{path}': {exc}") from exc


def _load_json(path: Path, label: str) -> dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise CommandError(f"Could not read {label} file '{path}': {exc}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise CommandError(f"{label} file is not valid JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise CommandError(f"{label} JSON root must be an object.")
    return data


def _validate_summary(data: dict[str, Any]) -> dict[str, int]:
    schema_version = data.get("schema_version")
    if isinstance(schema_version, bool) or schema_version != 1:
        raise CommandError("Unsupported or missing summary schema_version (expected 1).")
    counts = data.get("counts")
    if not isinstance(counts, dict):
        raise CommandError("Summary 'counts' must be an object.")
    cleaned: dict[str, int] = {}
    for key, value in counts.items():
        if not isinstance(key, str) or not key:
            raise CommandError("Summary count keys must be non-empty strings.")
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise CommandError(f"Summary count for '{key}' must be a non-negative integer.")
        cleaned[key] = value
    return cleaned


def _validate_manifest(data: dict[str, Any]) -> list[dict[str, Any]]:
    schema_version = data.get("schema_version")
    if isinstance(schema_version, bool) or schema_version != 1:
        raise CommandError("Unsupported or missing manifest schema_version (expected 1).")
    assets = data.get("assets")
    if not isinstance(assets, list):
        raise CommandError("Manifest 'assets' must be a list.")
    entries: list[dict[str, Any]] = []
    for index, entry in enumerate(assets):
        if not isinstance(entry, dict):
            raise CommandError(f"Manifest asset #{index} must be an object.")
        asset_id = entry.get("id")
        rel_path = entry.get("path")
        size_bytes = entry.get("size_bytes")
        sha256 = entry.get("sha256")
        if not isinstance(asset_id, str) or not asset_id:
            raise CommandError(f"Manifest asset #{index} has an invalid id.")
        if not isinstance(rel_path, str) or not rel_path:
            raise CommandError(f"Manifest asset '{asset_id}' has an invalid path.")
        if isinstance(size_bytes, bool) or not isinstance(size_bytes, int) or size_bytes < 0:
            raise CommandError(f"Manifest asset '{asset_id}' has an invalid size_bytes.")
        if not isinstance(sha256, str) or not SHA256_RE.fullmatch(sha256):
            raise CommandError(f"Manifest asset '{asset_id}' has an invalid sha256.")
        entries.append(entry)
    return entries


def _verify_media(entries: list[dict[str, Any]], media_dir: Path) -> list[str]:
    errors: list[str] = []
    root = media_dir.resolve()
    if not root.is_dir():
        return [f"media directory not found: {media_dir}"]
    for entry in entries:
        asset_id = str(entry["id"])
        rel_path = str(entry["path"])
        expected_size = int(entry["size_bytes"])
        expected_sha = str(entry["sha256"])
        relative = Path(rel_path)
        if relative.is_absolute() or ".." in relative.parts:
            errors.append(f"{asset_id}: unsafe manifest path {rel_path!r}")
            continue
        try:
            resolved = (root / relative).resolve(strict=False)
        except OSError:
            errors.append(f"{asset_id}: cannot resolve path {rel_path!r}")
            continue
        if not resolved.is_relative_to(root):
            errors.append(f"{asset_id}: path escapes media directory: {rel_path!r}")
            continue
        if not resolved.is_file():
            errors.append(f"{asset_id}: missing {rel_path}")
            continue
        try:
            size = resolved.stat().st_size
            digest = hashlib.sha256()
            with resolved.open("rb") as handle:
                while True:
                    chunk = handle.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    digest.update(chunk)
        except OSError:
            errors.append(f"{asset_id}: unreadable {rel_path}")
            continue
        if size != expected_size:
            errors.append(f"{asset_id}: size mismatch for {rel_path} ({size} != {expected_size})")
        if digest.hexdigest() != expected_sha:
            errors.append(f"{asset_id}: sha256 mismatch for {rel_path}")
    return errors


class Command(BaseCommand):
    help = "Verify a restored database/media set against a recorded summary/manifest."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--summary",
            default=None,
            metavar="FILE",
            help="Row-count summary JSON to verify against.",
        )
        parser.add_argument(
            "--manifest",
            default=None,
            metavar="FILE",
            help="Media manifest JSON (used with --media-dir).",
        )
        parser.add_argument(
            "--media-dir",
            default=None,
            metavar="DIR",
            help="Media directory to check manifest paths/sizes/sha256 against.",
        )
        parser.add_argument(
            "--write-summary",
            default=None,
            metavar="FILE",
            help="Write the current row-count summary JSON (read-only against the DB).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        write_summary = options.get("write_summary")
        summary_file = options.get("summary")
        manifest_file = options.get("manifest")
        media_dir_raw = options.get("media_dir")

        if write_summary and (summary_file or manifest_file or media_dir_raw):
            raise CommandError(
                "--write-summary cannot be combined with --summary, --manifest or --media-dir."
            )
        if write_summary:
            counts, missing = _current_counts()
            if missing and not _pending_migrations():
                raise CommandError(f"tables missing from database: {', '.join(missing)}")
            payload = {
                "schema_version": 1,
                "generated_at": _utc_now_iso(),
                "counts": counts,
            }
            _write_json(Path(str(write_summary)), payload)
            self.stdout.write(
                self.style.SUCCESS(f"verify_restore: summary written ({len(counts)} models)")
            )
            return

        if not summary_file:
            raise CommandError(
                "Verification requires --summary FILE (or use --write-summary FILE)."
            )
        if media_dir_raw and not manifest_file:
            raise CommandError("--media-dir requires --manifest FILE.")

        failures: list[str] = []
        pending: list[str]
        try:
            pending = _pending_migrations()
        except Exception as exc:
            failures.append(f"could not check migrations: {type(exc).__name__}")
            pending = []
        if pending:
            failures.append(f"pending migrations: {', '.join(pending)}")

        summary_data = _load_json(Path(str(summary_file)), "summary")
        expected_counts = _validate_summary(summary_data)
        current_counts, missing = _current_counts()
        failures.extend(f"table missing from database: {key}" for key in missing)
        expected_keys = set(expected_counts)
        current_keys = set(current_counts)
        for key in sorted(expected_keys - current_keys):
            failures.append(f"summary key missing from database: {key}")
        for key in sorted(current_keys - expected_keys):
            failures.append(f"summary missing expected key: {key}")
        for key in sorted(expected_keys & current_keys):
            if expected_counts[key] != current_counts[key]:
                failures.append(
                    f"row count mismatch for {key}: "
                    f"summary={expected_counts[key]} current={current_counts[key]}"
                )

        media_checked = 0
        if media_dir_raw and manifest_file:
            manifest_data = _load_json(Path(str(manifest_file)), "manifest")
            entries = _validate_manifest(manifest_data)
            failures.extend(_verify_media(entries, Path(str(media_dir_raw))))
            media_checked = len(entries)
        elif manifest_file:
            self.stdout.write(
                "verify_restore: media verification skipped (no --media-dir supplied)"
            )
        else:
            self.stdout.write(
                "verify_restore: media verification skipped (no manifest/media-dir supplied)"
            )

        for failure in failures:
            self.stdout.write(self.style.ERROR(f"FAIL: {failure}"))
        if failures:
            self.stdout.write(
                self.style.ERROR(f"verify_restore: FAILED ({len(failures)} failures)")
            )
            raise CommandError("verify_restore failed")
        self.stdout.write(
            self.style.SUCCESS(
                f"verify_restore: PASS ({len(current_counts)} row counts, "
                f"{media_checked} media files)"
            )
        )
