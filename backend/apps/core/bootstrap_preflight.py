"""Pre-settings bootstrap preflight (ADR 0041 decision 8, ADR 0044).

Runs before any full Django settings import / production check so the
generated secret key (`/data/secrets/secret_key`, 0600) and the media marker
exist before ``core.E002``/``core.E010``/``core.E012`` are evaluated. It uses
only the standard library and never imports Django settings.

Behaviour (fail closed):
- ``DJANGO_SECRET_KEY`` set -> no key file work.
- ``DJANGO_SECRET_KEY_FILE`` set -> must exist, be readable, non-empty and
  private (0600); missing/unreadable/empty/insecure fails closed naming only
  the variable and path.
- neither set -> create ``<data>/secrets/secret_key`` atomically with
  ``O_CREAT|O_EXCL`` and mode 0600; an existing file must be valid/private.
- ensure ``<data>``, ``<data>/media``, ``<data>/backups``, ``<data>/secrets``
  (0700) and the media marker exist; on permission errors print the exact
  host ``chown`` command and exit non-zero (never auto-chown/escalate).

Never prints secret values.
"""

from __future__ import annotations

import os
import secrets
import stat
import sys
from pathlib import Path

MEDIA_MARKER = ".renovation-media-ok"
SECRET_KEY_BYTES = 64


class PreflightError(RuntimeError):
    """Fail-closed preflight error (message contains no secret values)."""


def ownership_advice(data_root: Path) -> str:
    return (
        "Ensure the data directory exists and is owned by the container app "
        'uid/gid 10001:10001: mkdir -p "${DATA_LOCATION:-./data}" && '
        'sudo chown -R 10001:10001 "${DATA_LOCATION:-./data}" '
        f"(container path {data_root})"
    )


def _ensure_dir(path: Path, mode: int | None = None) -> None:
    try:
        path.mkdir(parents=True, exist_ok=True, mode=mode if mode is not None else 0o755)
        if mode is not None:
            os.chmod(path, mode)
    except OSError as exc:
        raise PreflightError(
            f"cannot create or write directory {path}: {exc}. {ownership_advice(path)}"
        ) from exc


def ensure_dirs(data_root: Path) -> None:
    """Create the data layout; never auto-chowns host directories."""
    _ensure_dir(data_root)
    _ensure_dir(data_root / "media")
    _ensure_dir(data_root / "backups", mode=0o700)
    _ensure_dir(data_root / "secrets", mode=0o700)


def ensure_media_marker(media_root: Path) -> Path:
    try:
        media_root.mkdir(parents=True, exist_ok=True)
        marker = media_root / MEDIA_MARKER
        if not marker.exists():
            with open(marker, "w", encoding="utf-8") as handle:
                handle.write("ok\n")
        os.chmod(marker, 0o644)
        return marker
    except OSError as exc:
        raise PreflightError(
            f"cannot create media marker in {media_root}: {exc}. {ownership_advice(media_root)}"
        ) from exc


def validate_secret_file(path_text: str, label: str) -> Path:
    path = Path(path_text)
    try:
        info = path.stat()
    except OSError as exc:
        raise PreflightError(
            f"{label} points to a missing or unreadable file: {path_text}"
        ) from exc
    if not stat.S_ISREG(info.st_mode):
        raise PreflightError(f"{label} points to a non-regular file: {path_text}")
    mode = stat.S_IMODE(info.st_mode)
    if mode & 0o077:
        raise PreflightError(
            f"{label} points to an insecure file ({oct(mode)}): {path_text}; "
            f"restrict permissions to 0600 (chmod 600 {path_text})."
        )
    try:
        content = path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError) as exc:
        raise PreflightError(f"{label} points to an unreadable file: {path_text}") from exc
    if not content:
        raise PreflightError(f"{label} points to an empty file: {path_text}")
    return path


def ensure_secret_key(data_root: Path) -> Path:
    secrets_dir = data_root / "secrets"
    if secrets_dir.exists() and not secrets_dir.is_dir():
        raise PreflightError(f"{secrets_dir} exists but is not a directory")
    _ensure_dir(secrets_dir, mode=0o700)
    key_path = secrets_dir / "secret_key"
    if key_path.exists():
        validate_secret_file(str(key_path), "DJANGO_SECRET_KEY_FILE")
        return key_path
    try:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        fd = os.open(str(key_path), flags, 0o600)
        try:
            os.write(fd, (secrets.token_urlsafe(SECRET_KEY_BYTES) + "\n").encode("utf-8"))
            os.fsync(fd)
        finally:
            os.close(fd)
        os.chmod(key_path, 0o600)
    except FileExistsError:
        validate_secret_file(str(key_path), "DJANGO_SECRET_KEY_FILE")
    except OSError as exc:
        raise PreflightError(
            f"cannot write generated secret key {key_path}: {exc}. {ownership_advice(data_root)}"
        ) from exc
    return key_path


def run() -> int:
    data_root = Path(os.environ.get("DATA_DIR", "/data") or "/data")
    media_root = Path(os.environ.get("MEDIA_ROOT", str(data_root / "media")) or data_root / "media")
    try:
        ensure_dirs(data_root)
        ensure_media_marker(media_root)
        env_key = os.environ.get("DJANGO_SECRET_KEY", "").strip()
        file_value = os.environ.get("DJANGO_SECRET_KEY_FILE", "").strip()
        if env_key:
            print("bootstrap-preflight: using DJANGO_SECRET_KEY from environment")
        elif file_value:
            path = validate_secret_file(file_value, "DJANGO_SECRET_KEY_FILE")
            print(f"bootstrap-preflight: using DJANGO_SECRET_KEY_FILE at {path}")
        else:
            key_path = ensure_secret_key(data_root)
            print(f"bootstrap-preflight: secret key available at {key_path} (0600)")
    except PreflightError as exc:
        print(f"bootstrap-preflight: ERROR: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(run())
