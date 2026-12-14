"""Create MEDIA_ROOT/.renovation-media-ok (S23)."""

from django.core.management.base import BaseCommand

from apps.media.storage import get_media_storage

MARKER = ".renovation-media-ok"


class Command(BaseCommand):
    help = "Create the media-root marker file required in production (S23)."

    def handle(self, *args: object, **options: object) -> None:
        storage = get_media_storage()
        with storage.open(MARKER, "wb") as out:
            out.write(b"ok\n")
        self.stdout.write(self.style.SUCCESS(f"media marker written: {MARKER}"))
