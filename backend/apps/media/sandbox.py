"""Decode sandbox parent/child contract (ADR 0042 Phase 1B, S29).

The parent spawns ``sandbox_decode.py`` as a child process with a minimal
environment (memory/CPU limits + pixel cap), a fresh temporary directory and a
wall timeout. The child re-encodes the image and strips EXIF/GPS metadata. Any
timeout, non-zero exit or malformed result maps to ``SandboxError`` and the
caller rejects the asset as ``invalid_image``.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from django.conf import settings

_CHILD_SCRIPT = Path(__file__).resolve().with_name("sandbox_decode.py")


class SandboxError(Exception):
    """Decode failed in the sandbox (invalid image, timeout or child error)."""


@dataclass(frozen=True)
class DecodeLimits:
    memory_mb: int
    cpu_seconds: int
    wall_timeout: float
    max_pixels: int
    concurrency: int = 2


@dataclass(frozen=True)
class DecodeResult:
    width: int
    height: int
    ext: str
    content_type: str
    original: bytes
    display: bytes
    thumb: bytes


def limits_from_settings() -> DecodeLimits:
    return DecodeLimits(
        memory_mb=int(getattr(settings, "UPLOAD_DECODE_MEMORY_MB", 768)),
        cpu_seconds=int(getattr(settings, "UPLOAD_DECODE_CPU_SECONDS", 20)),
        wall_timeout=float(getattr(settings, "UPLOAD_DECODE_WALL_TIMEOUT_SECONDS", 30)),
        max_pixels=int(getattr(settings, "UPLOAD_MAX_PIXELS", 50_000_000)),
        concurrency=int(getattr(settings, "UPLOAD_DECODE_CONCURRENCY", 2)),
    )


def child_environment(limits: DecodeLimits) -> dict[str, str]:
    """Minimal child environment with the decode limits (no app secrets)."""
    return {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONIOENCODING": "utf-8",
        "MEDIA_MAX_PIXELS": str(limits.max_pixels),
        "MEDIA_DECODE_MEMORY_MB": str(limits.memory_mb),
        "MEDIA_DECODE_CPU_SECONDS": str(limits.cpu_seconds),
    }


_semaphore_lock = threading.Lock()
_semaphore_key: int | None = None
_semaphore: threading.BoundedSemaphore | None = None


@contextmanager
def _decode_slot(concurrency: int) -> Any:
    global _semaphore_key, _semaphore
    key = max(1, int(concurrency))
    with _semaphore_lock:
        if _semaphore is None or _semaphore_key != key:
            _semaphore = threading.BoundedSemaphore(key)
            _semaphore_key = key
    with _semaphore:
        yield


def _read_output(output_dir: Path) -> DecodeResult:
    meta_path = output_dir / "meta.json"
    if not meta_path.is_file():
        raise SandboxError("sandbox produced no metadata")
    try:
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        width = int(meta["width"])
        height = int(meta["height"])
        ext = str(meta["ext"])
        content_type = str(meta["content_type"])
        original = (output_dir / f"original.{ext}").read_bytes()
        display = (output_dir / "display.jpg").read_bytes()
        thumb = (output_dir / "thumb.jpg").read_bytes()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise SandboxError("sandbox output malformed") from exc
    if width <= 0 or height <= 0 or not original or not display or not thumb:
        raise SandboxError("sandbox output empty")
    return DecodeResult(
        width=width,
        height=height,
        ext=ext,
        content_type=content_type,
        original=original,
        display=display,
        thumb=thumb,
    )


def decode_image(
    raw: bytes,
    *,
    limits: DecodeLimits | None = None,
    runner: Callable[..., subprocess.CompletedProcess[Any]] = subprocess.run,
) -> DecodeResult:
    """Decode/re-encode ``raw`` in the sandbox child; raise SandboxError on failure."""
    if not raw:
        raise SandboxError("empty input")
    active = limits or limits_from_settings()
    with _decode_slot(active.concurrency):
        with tempfile.TemporaryDirectory(prefix="renovation-decode-") as tmp:
            root = Path(tmp)
            input_path = root / "input.bin"
            output_dir = root / "out"
            output_dir.mkdir()
            try:
                input_path.write_bytes(raw)
            except OSError as exc:
                raise SandboxError("sandbox input write failed") from exc
            command = [
                sys.executable,
                # -I removes the script directory (apps/media) from sys.path so
                # sibling modules like selectors.py cannot shadow stdlib names.
                "-I",
                str(_CHILD_SCRIPT),
                str(input_path),
                str(output_dir),
            ]
            try:
                completed = runner(
                    command,
                    env=child_environment(active),
                    capture_output=True,
                    text=True,
                    timeout=active.wall_timeout,
                    check=False,
                )
            except (subprocess.TimeoutExpired, OSError) as exc:
                raise SandboxError("sandbox timeout or execution failure") from exc
            if completed.returncode != 0:
                raise SandboxError("sandbox decode failed")
            return _read_output(output_dir)
