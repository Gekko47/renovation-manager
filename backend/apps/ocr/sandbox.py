"""Reads one photo in a limited child process (S46, ADR 0068, ADR 0069).

The caller passes the re-encoded copy of a photo, never uploaded bytes. The text
that comes back is untrusted.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

_CHILD_SCRIPT = Path(__file__).resolve().with_name("sandbox_ocr.py")
_MATCH_SCRIPT = _CHILD_SCRIPT.with_name("sandbox_match.py")
WALL_TIMEOUT_SECONDS = 60
MAX_OUTPUT_CHARS = 1_000_000


class OcrError(Exception):
    """Reading failed; ``code`` is safe to store and show."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def _run(script: Path, images: list[bytes]) -> str:
    """Runs a child on images and returns what it wrote, still untrusted."""
    with tempfile.TemporaryDirectory(prefix="renovation-ocr-") as tmp:
        output = Path(tmp) / "out.json"
        sources = [Path(tmp) / f"input{index}.jpg" for index in range(len(images))]
        try:
            for source, image in zip(sources, images, strict=True):
                source.write_bytes(image)
            completed = subprocess.run(
                [sys.executable, "-I", str(script), str(output), *map(str, sources)],
                env={"PATH": os.environ.get("PATH", ""), "OMP_NUM_THREADS": "1"},
                cwd=tmp,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=WALL_TIMEOUT_SECONDS,
                check=False,
            )
            if completed.returncode != 0:
                raise OcrError("failed")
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
    try:
        rows = json.loads(_run(_MATCH_SCRIPT, [new, *earlier]))
        return [(int(points), float(zoom)) for points, zoom in rows]
    except (TypeError, ValueError):
        raise OcrError("failed") from None
