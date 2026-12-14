"""Verify the private media storage is writable (probe file round-trip)."""

import uuid

from django.core.management.base import BaseCommand, CommandError

from apps.media.storage import delete_quietly, get_media_storage


class Command(BaseCommand):
    help = "Check MEDIA_ROOT storage is writable via the storage API."

    def handle(self, *args: object, **options: object) -> None:
        storage = get_media_storage()
        key = f".storage-check-{uuid.uuid4().hex}"
        try:
            with storage.open(key, "wb") as out:
                out.write(b"ok")
            with storage.open(key, "rb") as handle:
                if handle.read() != b"ok":
                    raise CommandError("storage_check: probe read-back mismatch")
        except OSError as exc:
            raise CommandError(f"storage_check: MEDIA_ROOT not writable: {exc}") from exc
        finally:
            delete_quietly(storage, key)
        self.stdout.write(self.style.SUCCESS("storage_check: MEDIA_ROOT writable"))
