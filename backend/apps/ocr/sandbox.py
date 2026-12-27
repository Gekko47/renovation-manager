"""Runs Tesseract on one photo in a limited child process (S46, ADR 0068).

The caller passes the re-encoded copy of a photo, never uploaded bytes. The text
that comes back is untrusted.
"""

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_CHILD_SCRIPT = Path(__file__).resolve().with_name("sandbox_ocr.py")
WALL_TIMEOUT_SECONDS = 20
MAX_OUTPUT_CHARS = 1_000_000


class OcrError(Exception):
    """Reading failed; ``code`` is safe to store and show."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


def is_available() -> bool:
    return shutil.which("tesseract") is not None


def read_tsv(image: bytes) -> str:
    """Tesseract's word table for one image."""
    if not is_available():
        raise OcrError("not_available")
    with tempfile.TemporaryDirectory(prefix="renovation-ocr-") as tmp:
        source = Path(tmp) / "input.jpg"
        output = Path(tmp) / "out"
        try:
            source.write_bytes(image)
            completed = subprocess.run(
                [sys.executable, "-I", str(_CHILD_SCRIPT), str(source), str(output)],
                # One thread: the app shares its container with the web server.
                env={"PATH": os.environ.get("PATH", ""), "OMP_THREAD_LIMIT": "1"},
                cwd=tmp,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=WALL_TIMEOUT_SECONDS,
                check=False,
            )
            if completed.returncode != 0:
                raise OcrError("failed")
            with output.with_suffix(".tsv").open(encoding="utf-8", errors="replace") as stream:
                return stream.read(MAX_OUTPUT_CHARS)
        except subprocess.TimeoutExpired:
            raise OcrError("timeout") from None
        except OSError:
            raise OcrError("failed") from None
