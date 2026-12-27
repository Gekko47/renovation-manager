"""Verify size + sha256 for every ready asset; optional JSON manifest (ADR 0030/0035)."""

import hashlib
import json
from datetime import UTC
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone

from apps.media.models import MediaAsset
from apps.media.storage import get_media_storage

CHUNK_SIZE = 64 * 1024


def _utc_now_iso() -> str:
    return timezone.now().astimezone(UTC).isoformat().replace("+00:00", "Z")


def _validated_manifest_path(raw: str) -> Path:
    value = raw.strip()
    if not value:
        raise CommandError("verify_media: --write-manifest requires a non-empty path.")
    target = Path(value).expanduser()
    try:
        resolved = target.resolve(strict=False)
    except OSError as exc:
        raise CommandError(f"verify_media: invalid manifest path: {exc}") from exc
    media_root_raw = str(getattr(settings, "MEDIA_ROOT", "") or "")
    if media_root_raw:
        media_root = Path(media_root_raw).expanduser().resolve(strict=False)
        if resolved == media_root or resolved.is_relative_to(media_root):
            raise CommandError("verify_media: manifest path must be outside MEDIA_ROOT.")
    return resolved


def _write_manifest(path: Path, assets: list[dict[str, Any]]) -> None:
    payload = {
        "schema_version": 1,
        "generated_at": _utc_now_iso(),
        "assets": assets,
    }
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    except OSError as exc:
        raise CommandError(f"verify_media: could not write manifest: {exc}") from exc


class Command(BaseCommand):
    help = "Verify stored size and sha256 for all ready assets."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--write-manifest",
            metavar="PATH",
            default=None,
            help="Write a schema_version 1 manifest JSON to PATH (must be outside MEDIA_ROOT).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        manifest_path: Path | None = None
        raw_manifest_path = options.get("write_manifest")
        if raw_manifest_path is not None:
            manifest_path = _validated_manifest_path(str(raw_manifest_path))

        storage = get_media_storage()
        failures: list[str] = []
        manifest: list[dict[str, Any]] = []
        # Only these columns: the backup before an upgrade runs on the old schema.
        ready = (
            MediaAsset.objects.filter(status="ready", deleted_at__isnull=True)
            .only("id", "storage_key", "size_bytes", "sha256")
            .order_by("id")
        )
        asset_count = 0
        for asset in ready:
            asset_count += 1
            entry = {
                "id": str(asset.id),
                "path": asset.storage_key,
                "size_bytes": asset.size_bytes,
                "sha256": asset.sha256,
            }
            manifest.append(entry)
            if not asset.storage_key:
                failures.append(f"{asset.id}: missing original")
                continue
            try:
                exists = bool(storage.exists(asset.storage_key))
            except OSError:
                exists = False
            if not exists:
                failures.append(f"{asset.id}: missing original")
                continue
            digest = hashlib.sha256()
            total = 0
            try:
                with storage.open(asset.storage_key, "rb") as handle:
                    while True:
                        chunk = handle.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        total += len(chunk)
                        digest.update(chunk)
            except OSError:
                failures.append(f"{asset.id}: unreadable original")
                continue
            if total != asset.size_bytes:
                failures.append(f"{asset.id}: size {total} != {asset.size_bytes}")
            if digest.hexdigest() != asset.sha256:
                failures.append(f"{asset.id}: sha256 mismatch")

        for failure in failures:
            self.stdout.write(f"FAIL: {failure}")
        self.stdout.write(f"verify_media: {asset_count} ready assets, {len(failures)} failures")
        if failures:
            raise CommandError("verify_media found mismatches")
        if manifest_path is not None:
            _write_manifest(manifest_path, manifest)
            self.stdout.write("verify_media: manifest written")
