"""Report-only audit: orphaned files and missing files (never fixes)."""

from typing import Any

from django.core.management.base import BaseCommand

from apps.media.models import MediaAsset
from apps.media.storage import get_media_storage


class Command(BaseCommand):
    help = "Report orphaned and missing media files (report-only)."

    def handle(self, *args: Any, **options: Any) -> None:
        storage = get_media_storage()
        referenced: set[str] = set()
        deleted_referenced: set[str] = set()
        missing: list[str] = []
        for asset in MediaAsset.objects.all():
            for key in (asset.storage_key, asset.display_key, asset.thumb_key):
                if not key:
                    continue
                if asset.status == "deleted":
                    # Soft-deleted but not yet purged: bytes are expected to
                    # remain until purge; label separately, never as orphans.
                    deleted_referenced.add(key)
                    continue
                referenced.add(key)
                if not storage.exists(key):
                    missing.append(f"{asset.id}:{key}")
        orphans: list[str] = []
        deleted_pending: list[str] = []
        # storage.listdir(path) -> (dirs, files). Guard a missing assets/
        # directory (fresh install) instead of crashing.
        stack: list[str] = []
        try:
            storage.listdir("assets")
            stack = ["assets"]
        except (FileNotFoundError, OSError):
            self.stdout.write("media_audit: assets/ directory missing; no files to audit")
        while stack:
            current = stack.pop()
            try:
                subdirs, subfiles = storage.listdir(current)
            except (FileNotFoundError, OSError):
                continue
            for name in subfiles:
                key = f"{current}/{name}" if current else name
                if key in deleted_referenced:
                    deleted_pending.append(key)
                elif key not in referenced:
                    orphans.append(key)
            for sub in subdirs:
                stack.append(f"{current}/{sub}" if current else sub)
        for item in missing:
            self.stdout.write(f"missing: {item}")
        for item in orphans:
            self.stdout.write(f"orphan: {item}")
        for item in deleted_pending:
            self.stdout.write(f"deleted-pending-purge: {item}")
        self.stdout.write(
            f"media_audit: {len(missing)} missing, {len(orphans)} orphaned, "
            f"{len(deleted_pending)} deleted-pending-purge"
        )
