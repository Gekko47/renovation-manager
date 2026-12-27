"""Sandbox decode child (ADR 0042 Phase 1B, S29).

Executed as a standalone script with a minimal environment; imports only stdlib
and Pillow (no Django settings or secrets). Applies resource limits when the
platform supports ``resource``, verifies/decodes the image, rejects multi-frame
images and pixel-limit violations, re-encodes without EXIF/GPS metadata and
writes original/display/thumb outputs plus a small metadata JSON file.
"""

from __future__ import annotations

import io
import json
import os
import sys
import warnings
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps, UnidentifiedImageError

# Longest side of the stored original (decision D10, ADR 0067): sharp enough to
# read a price tag, about a tenth of the size of a phone photo.
ORIGINAL_MAX = 2048
DISPLAY_MAX = 1600
THUMB_MAX = 400


def _has_alpha(img: Image.Image) -> bool:
    if img.mode in ("RGBA", "LA"):
        return True
    return img.mode == "P" and "transparency" in img.info


def _flatten_for_jpeg(img: Image.Image) -> Image.Image:
    if img.mode == "RGB":
        return img
    if img.mode == "CMYK":
        return img.convert("RGB")
    if img.mode in ("RGBA", "LA") or _has_alpha(img):
        rgba = img.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(background, rgba).convert("RGB")
    return img.convert("RGB")


def _save_image(img: Image.Image, fmt: str) -> bytes:
    buf = io.BytesIO()
    if fmt == "JPEG":
        img.save(buf, format="JPEG", quality=85)
    elif fmt == "PNG":
        img.save(buf, format="PNG", optimize=True)
    else:
        img.save(buf, format=fmt)
    return buf.getvalue()


def _resize(img: Image.Image, max_side: int) -> Image.Image:
    if max(img.size) <= max_side:
        return img
    if img.mode not in ("RGB", "RGBA", "L", "LA", "CMYK"):
        # Palette, 1-bit and 16-bit images do not scale smoothly as they are.
        img = img.convert("RGBA" if _has_alpha(img) else "RGB")
    resized = img.copy()
    resized.thumbnail((max_side, max_side))
    return resized


def apply_limits(
    memory_mb: int,
    cpu_seconds: int,
    resource_module: Any | None = None,
) -> bool:
    """Apply RLIMIT_AS/RLIMIT_CPU; return False when unsupported (non-Linux)."""
    module: Any = resource_module
    if module is None:
        try:
            import resource as resource_stdlib
        except ImportError:
            return False
        module = resource_stdlib
    try:
        setrlimit = module.setrlimit
        rlimit_as = getattr(module, "RLIMIT_AS", None)
        rlimit_cpu = getattr(module, "RLIMIT_CPU", None)
    except AttributeError:
        return False
    applied = False
    if rlimit_as is not None and memory_mb > 0:
        memory_bytes = int(memory_mb) * 1024 * 1024
        try:
            setrlimit(rlimit_as, (memory_bytes, memory_bytes))
            applied = True
        except (ValueError, OSError):
            pass
    if rlimit_cpu is not None and cpu_seconds > 0:
        cpu = int(cpu_seconds)
        try:
            setrlimit(rlimit_cpu, (cpu, cpu))
            applied = True
        except (ValueError, OSError):
            pass
    return applied


def decode_to_outputs(raw: bytes, *, max_pixels: int) -> tuple[dict[str, Any], bytes, bytes, bytes]:
    Image.MAX_IMAGE_PIXELS = max_pixels
    with warnings.catch_warnings():
        warnings.simplefilter("error", Image.DecompressionBombWarning)
        with Image.open(io.BytesIO(raw)) as probe:
            frames = int(getattr(probe, "n_frames", 1) or 1)
            if frames > 1:
                raise ValueError("multi_frame")
            probe.verify()
        with Image.open(io.BytesIO(raw)) as img:
            if int(getattr(img, "n_frames", 1) or 1) > 1:
                raise ValueError("multi_frame")
            oriented = ImageOps.exif_transpose(img)
            oriented.load()
            width, height = oriented.size
            if width * height > max_pixels:
                raise ValueError("pixel_limit")
            oriented = _resize(oriented, ORIGINAL_MAX)
            width, height = oriented.size
            if _has_alpha(oriented):
                original_img = oriented.convert("RGBA")
                original_bytes = _save_image(original_img, "PNG")
                ext = "png"
                content_type = "image/png"
                base_for_variants = _flatten_for_jpeg(oriented)
            else:
                base_for_variants = _flatten_for_jpeg(oriented)
                original_bytes = _save_image(base_for_variants, "JPEG")
                ext = "jpg"
                content_type = "image/jpeg"
            display_bytes = _save_image(_resize(base_for_variants, DISPLAY_MAX), "JPEG")
            thumb_bytes = _save_image(_resize(base_for_variants, THUMB_MAX), "JPEG")
    meta = {
        "width": width,
        "height": height,
        "ext": ext,
        "content_type": content_type,
    }
    return meta, original_bytes, display_bytes, thumb_bytes


def main(argv: list[str]) -> int:
    if len(argv) != 3:
        return 2
    input_path = Path(argv[1])
    output_dir = Path(argv[2])
    try:
        os.nice(10)  # After web requests, before reading text.
        apply_limits(
            int(os.environ.get("MEDIA_DECODE_MEMORY_MB", "768")),
            int(os.environ.get("MEDIA_DECODE_CPU_SECONDS", "20")),
        )
        max_pixels = int(os.environ.get("MEDIA_MAX_PIXELS", "50000000"))
        raw = input_path.read_bytes()
        meta, original, display, thumb = decode_to_outputs(raw, max_pixels=max_pixels)
        ext = str(meta["ext"])
        (output_dir / f"original.{ext}").write_bytes(original)
        (output_dir / "display.jpg").write_bytes(display)
        (output_dir / "thumb.jpg").write_bytes(thumb)
        (output_dir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
        return 0
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
        KeyError,
        TypeError,
        MemoryError,
    ) as exc:
        try:
            (output_dir / "error.json").write_text(
                json.dumps({"code": "invalid_image", "reason": type(exc).__name__}),
                encoding="utf-8",
            )
        except OSError:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
