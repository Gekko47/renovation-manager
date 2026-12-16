"""Verify private media storage marker, writability and free space (ADR 0030/0035)."""

import shutil
import uuid
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.media.storage import delete_quietly, get_media_storage

MEDIA_MARKER = ".renovation-media-ok"
DEFAULT_MIN_FREE_MB = 1024


class Command(BaseCommand):
    help = "Check the media marker, MEDIA_ROOT writability and minimum free space."

    def handle(self, *args: Any, **options: Any) -> None:
        storage = get_media_storage()
        failures: list[str] = []

        try:
            marker_present = bool(storage.exists(MEDIA_MARKER))
            if marker_present:
                with storage.open(MEDIA_MARKER, "rb") as marker_file:
                    marker_file.read(1)
        except OSError:
            marker_present = False
        if marker_present:
            self.stdout.write(self.style.SUCCESS(f"OK: media marker present ({MEDIA_MARKER})"))
        else:
            message = f"media marker missing ({MEDIA_MARKER}); run init_media_marker"
            failures.append(message)
            self.stdout.write(self.style.ERROR(f"FAIL: {message}"))

        key = f".storage-check-{uuid.uuid4().hex}"
        writable = False
        try:
            with storage.open(key, "wb") as out:
                out.write(b"ok")
            with storage.open(key, "rb") as handle:
                if handle.read() != b"ok":
                    raise CommandError("storage_check: probe read-back mismatch")
            writable = True
        except OSError as exc:
            message = f"MEDIA_ROOT not writable: {exc}"
            failures.append(message)
            self.stdout.write(self.style.ERROR(f"FAIL: {message}"))
        finally:
            delete_quietly(storage, key)
        if writable:
            self.stdout.write(self.style.SUCCESS("OK: MEDIA_ROOT writable"))

        min_free_raw = getattr(settings, "MEDIA_MIN_FREE_MB", DEFAULT_MIN_FREE_MB)
        try:
            min_free_mb = max(
                0, int(min_free_raw if min_free_raw is not None else DEFAULT_MIN_FREE_MB)
            )
        except (TypeError, ValueError):
            min_free_mb = DEFAULT_MIN_FREE_MB
        location_raw = str(
            getattr(storage, "location", "") or getattr(settings, "MEDIA_ROOT", "") or ""
        )
        try:
            if not location_raw:
                raise OSError("MEDIA_ROOT is not configured")
            location = Path(location_raw)
            free_bytes = shutil.disk_usage(str(location)).free
            free_mb = int(free_bytes // (1024 * 1024))
        except OSError as exc:
            message = f"could not determine free space for MEDIA_ROOT: {exc}"
            failures.append(message)
            self.stdout.write(self.style.ERROR(f"FAIL: {message}"))
        else:
            if free_mb < min_free_mb:
                message = f"free space {free_mb} MiB is below MEDIA_MIN_FREE_MB={min_free_mb} MiB"
                failures.append(message)
                self.stdout.write(self.style.ERROR(f"FAIL: {message}"))
            else:
                self.stdout.write(
                    self.style.SUCCESS(
                        f"OK: free space {free_mb} MiB >= {min_free_mb} MiB (MEDIA_MIN_FREE_MB)"
                    )
                )

        if failures:
            raise CommandError("storage_check failed: " + "; ".join(failures))
        self.stdout.write(self.style.SUCCESS("storage_check: OK"))
