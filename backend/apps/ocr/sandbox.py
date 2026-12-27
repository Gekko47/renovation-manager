"""Reads one photo in a limited child process (S46, ADR 0068, ADR 0069).

The caller passes the re-encoded copy of a photo, never uploaded bytes. The text
that comes back is untrusted.
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
from collections import OrderedDict
from pathlib import Path

from django.conf import settings

_CHILD_SCRIPT = Path(__file__).resolve().with_name("sandbox_ocr.py")
_MATCH_SCRIPT = _CHILD_SCRIPT.with_name("sandbox_match.py")
MAX_OUTPUT_CHARS = 1_000_000
MAX_POINTS_BYTES = 1_000_000
# What the comparing child found on the last photos, by digest of the photo. Each photo
# is compared with the next few, and finding its points again takes most of that time.
_POINTS_KEPT = 4
_points: OrderedDict[str, bytes] = OrderedDict()


class OcrError(Exception):
    """Reading failed; ``code`` is safe to store and show."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _run(script: Path, images: list[bytes], points: dict[int, bytes] | None = None) -> str:
    """Runs a child on images and returns what it wrote, still untrusted.

    ``points`` has what an earlier child found on an image; new finds are added to it.
    """
    seconds = settings.OCR_TIMEOUT_SECONDS
    with tempfile.TemporaryDirectory(prefix="renovation-ocr-") as tmp:
        output = Path(tmp) / "out.json"
        sources = [Path(tmp) / f"input{index}.jpg" for index in range(len(images))]
        try:
            for source, image in zip(sources, images, strict=True):
                source.write_bytes(image)
            for index, found in (points or {}).items():
                sources[index].with_suffix(".npz").write_bytes(found)
            completed = subprocess.run(
                [sys.executable, "-I", str(script), str(output), *map(str, sources)],
                env={
                    "PATH": os.environ.get("PATH", ""),
                    "OMP_NUM_THREADS": "1",
                    "OCR_CPU_SECONDS": str(seconds),
                },
                cwd=tmp,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=seconds,
                check=False,
            )
            if completed.returncode != 0:
                raise OcrError("failed")
            if points is not None:
                for index, source in enumerate(sources):
                    kept = source.with_suffix(".npz")
                    if index not in points and kept.is_file() and not kept.is_symlink():
                        if kept.stat().st_size <= MAX_POINTS_BYTES:
                            points[index] = kept.read_bytes()
            with output.open(encoding="utf-8", errors="replace") as stream:
                return stream.read(MAX_OUTPUT_CHARS)
        except subprocess.TimeoutExpired:
            raise OcrError("timeout") from None
        except OSError:
            raise OcrError("failed") from None


def read_text(image: bytes) -> str:
    """The lines of text on one image with their places, as JSON."""
    return _run(_CHILD_SCRIPT, [image])


def compare(new: bytes, earlier: list[bytes]) -> list[tuple[int, float]]:
    """For each earlier photo: points it shares with the new one, and the zoom."""
    images = [new, *earlier]
    digests = [hashlib.sha256(image).hexdigest() for image in images]
    known = {index: _points[key] for index, key in enumerate(digests) if key in _points}
    try:
        rows = json.loads(_run(_MATCH_SCRIPT, images, known))
        result = [(int(points), float(zoom)) for points, zoom in rows]
    except (TypeError, ValueError):
        raise OcrError("failed") from None
    # The new photo last: it is the one the next photos are compared with.
    for index in sorted(known, reverse=True):
        _points[digests[index]] = known[index]
        _points.move_to_end(digests[index])
    while len(_points) > _POINTS_KEPT:
        _points.popitem(last=False)
    return result
