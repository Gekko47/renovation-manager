"""Signature-based type detection and header pixel check (plan 7, ADR-4)."""

import warnings
from dataclasses import dataclass
from io import BytesIO
from typing import BinaryIO

from django.conf import settings
from PIL import Image, UnidentifiedImageError

JPEG_MAGIC = b"\xff\xd8\xff"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
PDF_MAGIC = b"%PDF-"

IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}


@dataclass(frozen=True)
class DetectedType:
    format: str  # JPEG | PNG | WEBP | PDF
    content_type: str
    extension: str

    @property
    def is_image(self) -> bool:
        return self.format in IMAGE_FORMATS

    @property
    def is_pdf(self) -> bool:
        return self.format == "PDF"


def detect_signature(prefix: bytes) -> DetectedType | None:
    """Detect type from magic bytes only — never extension/client type."""
    if prefix[:3] == JPEG_MAGIC:
        return DetectedType("JPEG", "image/jpeg", "jpg")
    if prefix[:8] == PNG_MAGIC:
        return DetectedType("PNG", "image/png", "png")
    if len(prefix) >= 12 and prefix[:4] == b"RIFF" and prefix[8:12] == b"WEBP":
        return DetectedType("WEBP", "image/webp", "webp")
    if prefix[:5] == PDF_MAGIC:
        return DetectedType("PDF", "application/pdf", "pdf")
    return None


class PixelLimitExceeded(ValueError):
    pass


def image_dimensions(stream: BinaryIO) -> tuple[int, int]:
    """Read (width, height) from the header without fully decoding.

    Raises PixelLimitExceeded for decompression bombs / oversize images and
    UnidentifiedImageError/OSError for unreadable headers.
    """
    max_pixels = int(getattr(settings, "UPLOAD_MAX_PIXELS", 50_000_000))
    Image.MAX_IMAGE_PIXELS = max_pixels
    data = stream.read()
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        try:
            with Image.open(BytesIO(data)) as img:
                width, height = img.size
        except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
            raise PixelLimitExceeded("Image dimensions exceed the pixel limit.") from exc
    if width * height > max_pixels:
        raise PixelLimitExceeded("Image dimensions exceed the pixel limit.")
    return width, height


# Kind -> allowed detected formats (ADR-4). schedule_export is system-only.
KIND_ALLOWED_FORMATS: dict[str, set[str]] = {
    "photo": {"JPEG", "PNG", "WEBP"},
    "technical_sheet": {"JPEG", "PNG", "WEBP", "PDF"},
    "quotation": {"JPEG", "PNG", "WEBP", "PDF"},
    "receipt": {"JPEG", "PNG", "WEBP", "PDF"},
    "business_card": {"JPEG", "PNG", "WEBP", "PDF"},
    "other": {"JPEG", "PNG", "WEBP", "PDF"},
}


def kind_allows_format(kind: str, detected: DetectedType) -> bool:
    if kind == "schedule_export":
        return False
    allowed = KIND_ALLOWED_FORMATS.get(kind)
    return allowed is not None and detected.format in allowed


__all__ = [
    "DetectedType",
    "KIND_ALLOWED_FORMATS",
    "PixelLimitExceeded",
    "UnidentifiedImageError",
    "detect_signature",
    "image_dimensions",
    "kind_allows_format",
]
