"""Verify size + sha256 for every ready asset; optional JSON manifest."""

import hashlib
import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.media.models import MediaAsset
from apps.media.storage import get_media_storage


class Command(BaseCommand):
    help = "Verify stored size and sha256 for all ready assets."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--write-manifest",
            action="store_true",
            help="Write media-manifest.json into MEDIA_ROOT.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        storage = get_media_storage()
        failures: list[str] = []
        manifest: list[dict[str, Any]] = []
        ready = MediaAsset.objects.filter(status="ready")
        for asset in ready:
            entry = {"id": str(asset.id), "sha256": asset.sha256, "size_bytes": asset.size_bytes}
            manifest.append(entry)
            if not asset.storage_key or not storage.exists(asset.storage_key):
                failures.append(f"{asset.id}: missing original")
                continue
            digest = hashlib.sha256()
            total = 0
            with storage.open(asset.storage_key, "rb") as handle:
                while True:
                    chunk = handle.read(64 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    digest.update(chunk)
            if total != asset.size_bytes:
                failures.append(f"{asset.id}: size {total} != {asset.size_bytes}")
            if digest.hexdigest() != asset.sha256:
                failures.append(f"{asset.id}: sha256 mismatch")
        if options.get("write_manifest"):
            payload = json.dumps({"assets": manifest}, indent=2, sort_keys=True).encode()
            with storage.open("media-manifest.json", "wb") as out:
                out.write(payload)
            self.stdout.write("verify_media: manifest written")
        for failure in failures:
            self.stdout.write(f"FAIL: {failure}")
        self.stdout.write(f"verify_media: {ready.count()} ready assets, {len(failures)} failures")
        if failures:
            raise CommandError("verify_media found mismatches")
