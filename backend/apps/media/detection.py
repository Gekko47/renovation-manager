"""Signature-based type detection and header pixel check (plan 7, ADR-4, ADR 0042)."""

import warnings
from dataclasses import dataclass
from io import BytesIO
from typing import BinaryIO

from django.conf import settings
from PIL import Image, UnidentifiedImageError

JPEG_MAGIC = b"\xff\xd8\xff"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"

IMAGE_FORMATS = {"JPEG", "PNG", "WEBP"}
# Phase 1A/1B (ADR 0041 decision 1, ADR 0042): image-only uploads. PDFs,
# SVG, HEIC, HTML and archives are rejected by magic-byte detection.
SUPPORTED_IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")
DEFAULT_ALLOWED_UPLOAD_TYPES = "image/jpeg,image/png,image/webp"


@dataclass(frozen=True)
class DetectedType:
    format: str  # JPEG | PNG | WEBP
    content_type: str
    extension: str

    @property
    def is_image(self) -> bool:
        return self.format in IMAGE_FORMATS


def detect_signature(prefix: bytes) -> DetectedType | None:
    """Detect type from magic bytes only — never extension/client type."""
    if prefix[:3] == JPEG_MAGIC:
        return DetectedType("JPEG", "image/jpeg", "jpg")
    if prefix[:8] == PNG_MAGIC:
        return DetectedType("PNG", "image/png", "png")
    if len(prefix) >= 12 and prefix[:4] == b"RIFF" and prefix[8:12] == b"WEBP":
        return DetectedType("WEBP", "image/webp", "webp")
    return None


class PixelLimitExceeded(ValueError):
    pass


class ImageHeaderInvalid(ValueError):
    pass


def _max_pixels() -> int:
    return int(getattr(settings, "UPLOAD_MAX_PIXELS", 50_000_000))


def inspect_image(stream: BinaryIO) -> tuple[int, int, int]:
    """Return (width, height, frame_count) after header + integrity checks.

    Raises PixelLimitExceeded for decompression bombs / oversize images and
    ImageHeaderInvalid for malformed, corrupt or truncated images.
    """
    max_pixels = _max_pixels()
    Image.MAX_IMAGE_PIXELS = max_pixels
    data = stream.read()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(data)) as probe:
                width, height = probe.size
                frames = int(getattr(probe, "n_frames", 1) or 1)
            with Image.open(BytesIO(data)) as verifier:
                verifier.verify()
    except (Image.DecompressionBombWarning, Image.DecompressionBombError) as exc:
        raise PixelLimitExceeded("Image dimensions exceed the pixel limit.") from exc
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as exc:
        raise ImageHeaderInvalid("Image file is malformed.") from exc
    if width * height > max_pixels:
        raise PixelLimitExceeded("Image dimensions exceed the pixel limit.")
    return width, height, frames


def image_dimensions(stream: BinaryIO) -> tuple[int, int]:
    """Read (width, height) plus a full header/integrity check."""
    width, height, _frames = inspect_image(stream)
    return width, height


def jpeg_end_offset(data: bytes) -> int | None:
    """Return the byte offset just after the first real JPEG EOI marker.

    Walks marker segments so an EXIF thumbnail's embedded EOI is not mistaken
    for the end of the image; entropy-coded scan data is skipped correctly.
    """
    if data[:2] != b"\xff\xd8":
        return None
    index = 2
    length = len(data)
    while index < length:
        if data[index] != 0xFF:
            index += 1
            continue
        while index < length and data[index] == 0xFF:
            index += 1
        if index >= length:
            return None
        marker = data[index]
        index += 1
        if marker == 0xD9:  # EOI
            return index
        if marker == 0xDA:  # SOS: skip header then entropy-coded data
            if index + 2 > length:
                return None
            segment_length = int.from_bytes(data[index : index + 2], "big")
            if segment_length < 2:
                return None
            index += segment_length
            while index < length:
                if data[index] != 0xFF:
                    index += 1
                    continue
                next_index = index + 1
                while next_index < length and data[next_index] == 0xFF:
                    next_index += 1
                if next_index >= length:
                    return None
                next_marker = data[next_index]
                if next_marker == 0x00 or 0xD0 <= next_marker <= 0xD7:
                    index = next_index + 1
                    continue
                index = next_index - 1
                break
            continue
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            continue
        if index + 2 > length:
            return None
        segment_length = int.from_bytes(data[index : index + 2], "big")
        if segment_length < 2:
            return None
        index += segment_length
    return None


def has_trailing_data(data: bytes, fmt: str) -> bool:
    """True when a JPEG carries non-whitespace bytes after its EOI marker."""
    if fmt != "JPEG":
        return False
    end = jpeg_end_offset(data)
    if end is None:
        return True
    return bool(data[end:].strip())


# Kind -> allowed detected formats (ADR-4, image-only from Phase 1A ADR 0042).
KIND_ALLOWED_FORMATS: dict[str, set[str]] = {
    "photo": {"JPEG", "PNG", "WEBP"},
    "technical_sheet": {"JPEG", "PNG", "WEBP"},
    "quotation": {"JPEG", "PNG", "WEBP"},
    "receipt": {"JPEG", "PNG", "WEBP"},
    "business_card": {"JPEG", "PNG", "WEBP"},
    "other": {"JPEG", "PNG", "WEBP"},
}


def kind_allows_format(kind: str, detected: DetectedType) -> bool:
    if kind == "schedule_export":
        return False
    allowed = KIND_ALLOWED_FORMATS.get(kind)
    return allowed is not None and detected.format in allowed


__all__ = [
    "DEFAULT_ALLOWED_UPLOAD_TYPES",
    "DetectedType",
    "ImageHeaderInvalid",
    "KIND_ALLOWED_FORMATS",
    "PixelLimitExceeded",
    "SUPPORTED_IMAGE_TYPES",
    "UnidentifiedImageError",
    "detect_signature",
    "has_trailing_data",
    "image_dimensions",
    "inspect_image",
    "jpeg_end_offset",
    "kind_allows_format",
]
