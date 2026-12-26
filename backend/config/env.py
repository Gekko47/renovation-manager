"""Typed environment helpers (plan 12.3; ADR 0044 secret resolution)."""

import os
import stat
from pathlib import Path
from urllib.parse import urlsplit

from django.core.exceptions import ImproperlyConfigured

_SECRET_CACHE: dict[tuple[str, str], str | None] = {}


def env_str(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return int(raw)


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    raw = os.environ.get(name, default)
    return [part.strip() for part in raw.split(",") if part.strip()]


def hosts_for_public_url(url: str) -> list[str]:
    """Allowed hosts for one public URL, plus the names Compose uses internally.

    Returns nothing when the URL has no usable host.
    """
    try:
        host = urlsplit(url).hostname
    except ValueError:
        host = None
    if not host:
        return []
    if ":" in host:
        host = f"[{host}]"
    return list(dict.fromkeys([host, "app", "localhost"]))


def read_secret_file(variable: str, path_text: str) -> str:
    """Read one secret file fail-closed; never log the path contents.

    A non-empty ``<NAME>_FILE`` value must name an existing, readable,
    non-empty, regular file that is not group/other accessible (0600).
    Missing, unreadable, empty or insecure files raise
    ``ImproperlyConfigured`` naming only the variable and path (ADR 0044).
    """
    cleaned = path_text.strip()
    if not cleaned:
        raise ImproperlyConfigured(
            f"{variable} is set but empty; provide a path to a 0600 secret file."
        )
    path = Path(cleaned)
    try:
        info = path.stat()
    except OSError as exc:
        raise ImproperlyConfigured(
            f"{variable} points to a missing or unreadable file: {cleaned}"
        ) from exc
    if not stat.S_ISREG(info.st_mode):
        raise ImproperlyConfigured(f"{variable} points to a non-regular file: {cleaned}")
    mode = stat.S_IMODE(info.st_mode)
    if mode & 0o077:
        raise ImproperlyConfigured(
            f"{variable} points to an insecure file ({oct(mode)}): {cleaned}; "
            f"restrict permissions to 0600 (chmod 600 {cleaned})."
        )
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ImproperlyConfigured(f"{variable} points to an unreadable file: {cleaned}") from exc
    except UnicodeDecodeError as exc:
        raise ImproperlyConfigured(
            f"{variable} points to a file that is not valid UTF-8 text: {cleaned}"
        ) from exc
    value = text.strip()
    if not value:
        raise ImproperlyConfigured(f"{variable} points to an empty file: {cleaned}")
    return value


def resolve_secret_file(file_variable: str) -> str | None:
    """Resolve an optional ``<NAME>_FILE`` secret.

    Unset (or empty, which Compose passes for optional interpolation) means the
    source is absent. A non-empty value must resolve through
    :func:`read_secret_file`; there is never a silent fallback to another
    source or generation (ADR 0044).
    """
    key = ("_file", file_variable)
    if key in _SECRET_CACHE:
        return _SECRET_CACHE[key]
    raw = os.environ.get(file_variable)
    if raw is None or not raw.strip():
        result: str | None = None
    else:
        result = read_secret_file(file_variable, raw)
    _SECRET_CACHE[key] = result
    return result


def resolve_secret(value_variable: str, file_variable: str | None = None) -> str | None:
    """Resolve a secret from the environment or its ``_FILE`` companion.

    Precedence: a non-empty environment value wins; otherwise the ``_FILE``
    companion is resolved fail-closed. Both absent returns ``None`` so callers
    (production checks / preflight generation) decide explicitly. Values are
    cached so a file is read once per process (ADR 0044).
    """
    key = (value_variable, file_variable or "")
    if key in _SECRET_CACHE:
        return _SECRET_CACHE[key]
    raw_value = os.environ.get(value_variable)
    value = raw_value.strip() if raw_value is not None else ""
    if value:
        result: str | None = value
    elif file_variable:
        result = resolve_secret_file(file_variable)
    else:
        result = None
    _SECRET_CACHE[key] = result
    return result


def clear_secret_cache() -> None:
    """Testing helper: forget cached secret values."""
    _SECRET_CACHE.clear()
