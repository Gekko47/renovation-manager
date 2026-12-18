"""Maintenance-mode flag helpers (Phase 4A, ADR 0045).

The maintenance flag is a local 0600 file (default ``/data/maintenance``).
While it exists the API returns the standard 503 ``maintenance_mode`` envelope
except for the public health endpoints (S01 public set unchanged). Restore and
operator maintenance commands create/remove it; it never contains secrets.
"""

from __future__ import annotations

import os
import stat
from pathlib import Path

from django.conf import settings

MAINTENANCE_CONTENT = "maintenance\n"


class MaintenanceError(RuntimeError):
    """Fail-closed maintenance flag error (never contains secret values)."""


def flag_path() -> Path:
    raw = str(getattr(settings, "MAINTENANCE_FLAG_PATH", "") or "")
    if not raw:
        data_root = str(getattr(settings, "DATA_DIR", "/data") or "/data")
        return Path(data_root) / "maintenance"
    return Path(raw).expanduser()


def is_enabled(path: Path | None = None) -> bool:
    """True when the maintenance flag exists (symlinks count; fail closed)."""
    target = path if path is not None else flag_path()
    try:
        return target.exists() or target.is_symlink()
    except OSError:
        return True


def enable(path: Path | None = None) -> Path:
    """Create the maintenance flag with mode 0600 (never follows symlinks)."""
    target = path if path is not None else flag_path()
    if target.is_symlink():
        raise MaintenanceError(f"maintenance flag must not be a symlink: {target}")
    parent = target.parent
    try:
        parent.mkdir(parents=True, exist_ok=True)
        if parent.is_symlink():
            raise MaintenanceError(f"maintenance directory must not be a symlink: {parent}")
        flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
        try:
            fd = os.open(str(target), flags | os.O_NOFOLLOW, 0o600)
        except OSError as exc:
            raise MaintenanceError(f"cannot write maintenance flag: {type(exc).__name__}") from exc
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(MAINTENANCE_CONTENT)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(target, 0o600)
        except OSError as exc:
            raise MaintenanceError(f"cannot write maintenance flag: {type(exc).__name__}") from exc
    except OSError as exc:
        raise MaintenanceError(f"cannot prepare maintenance flag: {type(exc).__name__}") from exc
    return target


def disable(path: Path | None = None) -> bool:
    """Remove the maintenance flag; returns True when a flag was removed."""
    target = path if path is not None else flag_path()
    if target.is_symlink():
        raise MaintenanceError(f"maintenance flag must not be a symlink: {target}")
    try:
        target.unlink()
        return True
    except FileNotFoundError:
        return False
    except OSError as exc:
        raise MaintenanceError(f"cannot remove maintenance flag: {type(exc).__name__}") from exc


def describe(path: Path | None = None) -> dict[str, object]:
    target = path if path is not None else flag_path()
    enabled = is_enabled(target)
    mode: str | None = None
    try:
        if target.exists() and not target.is_symlink():
            mode = oct(stat.S_IMODE(target.stat().st_mode))
    except OSError:
        mode = None
    return {"enabled": enabled, "path": str(target), "mode": mode}
