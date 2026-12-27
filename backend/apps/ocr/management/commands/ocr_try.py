"""Try reading text on a folder of photos, without saving anything."""

import time
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.media import sandbox as media_sandbox
from apps.ocr import mapper, sandbox
from apps.ocr.models import OcrTarget


class Command(BaseCommand):
    help = "Print what would be suggested for each photo in a folder. Saves nothing."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("folder", type=Path)
        parser.add_argument("--target", choices=OcrTarget.values, default=OcrTarget.PRODUCT)
        parser.add_argument("--store", default="", help="The store, so its logo is not a product.")

    def handle(self, *args: Any, **options: Any) -> None:
        folder: Path = options["folder"]
        if not folder.is_dir():
            raise CommandError(f"{folder} is not a folder.")
        kinds = (".jpg", ".jpeg", ".png", ".webp")
        photos = sorted(path for path in folder.iterdir() if path.suffix.lower() in kinds)
        if not photos:
            raise CommandError("No JPEG, PNG or WebP photos in this folder.")
        for path in photos:
            self.stdout.write(f"\n{path.name}")
            started = time.monotonic()
            try:
                display = media_sandbox.decode_image(path.read_bytes()).display
                lines = mapper.read_lines(sandbox.read_text(display))
            except (media_sandbox.SandboxError, sandbox.OcrError) as exc:
                self.stdout.write(f"  not read: {getattr(exc, 'code', 'not a usable photo')}")
                continue
            for item in mapper.suggestions_for(options["target"], lines, [options["store"]]):
                values = ", ".join(f"{key}={value}" for key, value in item["values"].items())
                self.stdout.write(f"  {item['kind']}: {values} ({item['confidence']}%)")
            self.stdout.write(f"  {time.monotonic() - started:.1f} s")
