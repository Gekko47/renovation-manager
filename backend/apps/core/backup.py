"""In-container backup, verification, restore and status helpers (Phase 4A).

Implements the flat bundle layout approved by ADR 0041 decision 2 and ADR 0045:

  db-<TS>.dump                 PostgreSQL custom-format dump (pg_dump -Fc)
  media-manifest-<TS>.json     verify_media --write-manifest output
  row-counts-<TS>.json         verify_restore --write-summary output
  media-<TS>.tar               optional media archive (BACKUP_INCLUDE_MEDIA)
  secret-key-<TS>              optional generated key copy (0600, opt-out)
  extra-<TS>.tar               optional BACKUP_EXTRA_PATH archive (copy-only)
  README-<TS>.txt              operator notes (never contains secrets)
  manifest-<TS>.json           sizes + sha256 + secret/extra/pre migration metadata

The host scripts (``scripts/backup.sh``/``restore.sh``) stay compatible: their
manifest has the same required fields and simply omits the Phase 4 additions.
Host mode never includes the secret key and never prunes. No secret value,
connection URL or password is ever printed, logged or stored in the status file.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import tarfile
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError, connection
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from apps.core import maintenance

logger = logging.getLogger(__name__)

TIMESTAMP_RE = re.compile(r"^[0-9]{8}T[0-9]{6}Z$")
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
NAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
MANIFEST_SCHEMA_VERSION = 1
STATUS_SCHEMA_VERSION = 1
SECRET_KEY_MODE = 0o600
SECRET_KEY_MODE_TEXT = "0600"
BACKUP_DIR_MODE = 0o700
FILE_MODE = 0o600
CHUNK_SIZE = 64 * 1024
REQUIRED_MANIFEST_KINDS = ("database_dump", "row_counts", "media_manifest")
SECRET_KIND = "secret_key"
EXTRA_KIND = "extra_archive"


class BackupError(RuntimeError):
    """Fail-closed backup/verify/restore error (no secret values or URLs)."""


def utc_now() -> datetime:
    return timezone.now().astimezone(UTC)


def iso_utc(value: datetime) -> str:
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def new_timestamp() -> str:
    return utc_now().strftime("%Y%m%dT%H%M%SZ")


def validate_timestamp(value: str) -> str:
    if not isinstance(value, str) or not TIMESTAMP_RE.fullmatch(value):
        raise BackupError(f"invalid backup timestamp: {value!r} (expected YYYYMMDDTHHMMSSZ)")
    return value


def timestamp_to_datetime(value: str) -> datetime:
    validate_timestamp(value)
    return datetime.strptime(value, "%Y%m%dT%H%M%SZ").replace(tzinfo=UTC)


def parse_iso_datetime(value: str) -> datetime:
    text = value.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise BackupError(f"invalid ISO timestamp: {value!r}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def backup_root(create: bool = False) -> Path:
    raw = str(getattr(settings, "BACKUP_DIR", "") or "")
    if not raw:
        data_root = str(getattr(settings, "DATA_DIR", "/data") or "/data")
        raw = str(Path(data_root) / "backups")
    root = Path(raw).expanduser()
    if root.is_symlink():
        raise BackupError(f"BACKUP_DIR must not be a symlink: {root}")
    if create:
        try:
            root.mkdir(parents=True, exist_ok=True, mode=BACKUP_DIR_MODE)
            if root.is_symlink() or not root.is_dir():
                raise BackupError(f"BACKUP_DIR is not a directory: {root}")
            os.chmod(root, BACKUP_DIR_MODE)
        except BackupError:
            raise
        except OSError as exc:
            raise BackupError(f"cannot prepare BACKUP_DIR: {type(exc).__name__}") from exc
    elif not root.is_dir():
        raise BackupError(f"backup directory not found: {root}")
    return root


def bundle_paths(root: Path, timestamp: str) -> dict[str, Path]:
    validate_timestamp(timestamp)
    return {
        "database_dump": root / f"db-{timestamp}.dump",
        "media_manifest": root / f"media-manifest-{timestamp}.json",
        "row_counts": root / f"row-counts-{timestamp}.json",
        "media_archive": root / f"media-{timestamp}.tar",
        "secret_key": root / f"secret-key-{timestamp}",
        "extra_archive": root / f"extra-{timestamp}.tar",
        "notes": root / f"README-{timestamp}.txt",
        "manifest": root / f"manifest-{timestamp}.json",
    }


def manifest_path_for(root: Path, timestamp: str) -> Path:
    validate_timestamp(timestamp)
    return root / f"manifest-{timestamp}.json"


def _sha256_file(path: Path) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    try:
        with path.open("rb") as handle:
            while True:
                chunk = handle.read(CHUNK_SIZE)
                if not chunk:
                    break
                size += len(chunk)
                digest.update(chunk)
    except OSError as exc:
        raise BackupError(f"could not read file {path.name}: {type(exc).__name__}") from exc
    return size, digest.hexdigest()


def _ensure_private_dir(path: Path) -> None:
    try:
        path.mkdir(parents=True, exist_ok=True, mode=BACKUP_DIR_MODE)
        if path.is_symlink() or not path.is_dir():
            raise BackupError(f"directory is not a real directory: {path}")
        os.chmod(path, BACKUP_DIR_MODE)
    except BackupError:
        raise
    except OSError as exc:
        raise BackupError(f"cannot prepare directory {path}: {type(exc).__name__}") from exc


def _ensure_file_mode(path: Path, mode: int = FILE_MODE) -> None:
    try:
        os.chmod(path, mode)
    except OSError as exc:
        raise BackupError(
            f"could not set permissions on {path.name}: {type(exc).__name__}"
        ) from exc


def _open_exclusive(path: Path, mode: int = FILE_MODE) -> int:
    if path.is_symlink():
        raise BackupError(f"refusing symlink destination: {path.name}")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    try:
        return os.open(str(path), flags, mode)
    except FileExistsError as exc:
        raise BackupError(f"backup destination already exists: {path.name}") from exc
    except OSError as exc:
        raise BackupError(f"cannot create backup file {path.name}: {type(exc).__name__}") from exc


def _write_text_exclusive(path: Path, content: str, mode: int = FILE_MODE) -> None:
    fd = _open_exclusive(path, mode)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(path, mode)
    except OSError as exc:
        try:
            path.unlink()
        except OSError:
            pass
        raise BackupError(f"cannot write backup file {path.name}: {type(exc).__name__}") from exc


def _copy_file_exclusive(source: Path, destination: Path) -> None:
    if source.is_symlink():
        raise BackupError("refusing to copy a symlink into a backup bundle")
    if not source.is_file():
        raise BackupError("source file is not a regular file")
    fd = _open_exclusive(destination, FILE_MODE)
    try:
        with (
            source.open("rb") as src,
            os.fdopen(fd, "wb") as dst,
        ):
            while True:
                chunk = src.read(CHUNK_SIZE)
                if not chunk:
                    break
                dst.write(chunk)
            dst.flush()
            os.fsync(dst.fileno())
        os.chmod(destination, FILE_MODE)
    except BackupError:
        raise
    except OSError as exc:
        try:
            destination.unlink()
        except OSError:
            pass
        raise BackupError(f"cannot copy file into bundle: {type(exc).__name__}") from exc


def _atomic_write_json(path: Path, payload: dict[str, Any], mode: int = FILE_MODE) -> None:
    if path.is_symlink():
        raise BackupError(f"refusing symlink status file: {path.name}")
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=BACKUP_DIR_MODE)
    except OSError as exc:
        raise BackupError(f"cannot prepare status directory: {type(exc).__name__}") from exc
    tmp = path.parent / f".{path.name}.tmp-{uuid.uuid4().hex}"
    try:
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except OSError as exc:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise BackupError(f"cannot write status file atomically: {type(exc).__name__}") from exc


def status_path() -> Path:
    raw = str(getattr(settings, "BACKUP_STATUS_FILE", "") or "")
    if raw:
        return Path(raw).expanduser()
    root_raw = str(getattr(settings, "BACKUP_DIR", "") or "")
    if not root_raw:
        data_root = str(getattr(settings, "DATA_DIR", "/data") or "/data")
        root_raw = str(Path(data_root) / "backups")
    return Path(root_raw).expanduser() / ".backup-status.json"


def secret_key_file_path() -> Path:
    raw = str(getattr(settings, "BACKUP_SECRET_KEY_FILE", "") or "")
    if raw:
        return Path(raw).expanduser()
    data_root = str(getattr(settings, "DATA_DIR", "/data") or "/data")
    return Path(data_root) / "secrets" / "secret_key"


def _default_status() -> dict[str, Any]:
    return {
        "schema_version": STATUS_SCHEMA_VERSION,
        "last_backup": None,
        "last_verify": None,
        "last_prune": None,
        "last_scheduled_run": None,
        "updated_at": None,
    }


def read_status(strict: bool = False) -> dict[str, Any]:
    path = status_path()
    if not path.exists():
        return _default_status()
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        if strict:
            raise BackupError(f"backup status file is unreadable: {type(exc).__name__}") from exc
        logger.warning("backup_status_corrupt: resetting")
        return _default_status()
    if not isinstance(data, dict) or data.get("schema_version") != STATUS_SCHEMA_VERSION:
        if strict:
            raise BackupError("backup status file has an unsupported schema")
        logger.warning("backup_status_invalid_schema: resetting")
        return _default_status()
    status = _default_status()
    status.update(data)
    return status


@contextmanager
def _status_lock(path: Path) -> Iterator[None]:
    lock_path = path.parent / f".{path.name}.lock"
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=BACKUP_DIR_MODE)
        fd = os.open(str(lock_path), os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, FILE_MODE)
    except OSError as exc:
        raise BackupError(f"cannot lock backup status: {type(exc).__name__}") from exc
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        try:
            fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def update_status(mutator: Any, *, strict_existing: bool = False) -> dict[str, Any]:
    path = status_path()
    with _status_lock(path):
        status = read_status(strict=strict_existing)
        mutator(status)
        status["updated_at"] = iso_utc(utc_now())
        _atomic_write_json(path, status)
        return status


def _record(section: str, payload: dict[str, Any], *, strict_existing: bool = False) -> None:
    def _mutate(status: dict[str, Any]) -> None:
        status[section] = payload

    update_status(_mutate, strict_existing=strict_existing)


def record_backup_status(
    *,
    timestamp: str,
    ok: bool,
    pre_migration: bool = False,
    secret_key_included: bool = False,
    error: str = "",
) -> None:
    _record(
        "last_backup",
        {
            "timestamp": iso_utc(utc_now()),
            "bundle_timestamp": timestamp,
            "ok": ok,
            "pre_migration": pre_migration,
            "secret_key_included": secret_key_included,
            "error": error,
        },
    )


def record_verify_status(
    *, bundle_timestamp: str, ok: bool, errors: list[str] | None = None
) -> None:
    _record(
        "last_verify",
        {
            "timestamp": iso_utc(utc_now()),
            "bundle_timestamp": bundle_timestamp,
            "ok": ok,
            "errors": list(errors or []),
        },
    )


def record_prune_status(payload: dict[str, Any], *, strict_existing: bool = False) -> None:
    data = dict(payload)
    data.setdefault("timestamp", iso_utc(utc_now()))
    _record("last_prune", data, strict_existing=strict_existing)


def record_scheduled_run(payload: dict[str, Any], *, strict_existing: bool = False) -> None:
    data = dict(payload)
    data.setdefault("timestamp", iso_utc(utc_now()))
    _record("last_scheduled_run", data, strict_existing=strict_existing)


def _pg_env() -> dict[str, str]:
    database = settings.DATABASES["default"]
    engine = str(database.get("ENGINE", ""))
    if engine != "django.db.backends.postgresql":
        raise BackupError("in-container backup/restore requires PostgreSQL")
    env = os.environ.copy()
    env.pop("DATABASE_URL", None)
    env["PGHOST"] = str(database.get("HOST") or "localhost")
    env["PGPORT"] = str(database.get("PORT") or "5432")
    env["PGUSER"] = str(database.get("USER") or "")
    env["PGPASSWORD"] = str(database.get("PASSWORD") or "")
    env["PGDATABASE"] = str(database.get("NAME") or "")
    return env


def _database_name() -> str:
    name = str(settings.DATABASES["default"].get("NAME") or "")
    if not name:
        raise BackupError("database NAME is not configured")
    return name


def _tool_binary(setting_name: str, default: str) -> str:
    return str(getattr(settings, setting_name, "") or default)


def _run_pg_dump(destination: Path) -> None:
    binary = _tool_binary("BACKUP_PG_DUMP_BIN", "pg_dump")
    command = [binary, "--format=custom", "--file", str(destination)]
    try:
        result = subprocess.run(
            command,
            env=_pg_env(),
            capture_output=True,
            text=True,
            timeout=600,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BackupError(f"pg_dump unavailable or timed out: {type(exc).__name__}") from exc
    if result.returncode != 0:
        raise BackupError(f"pg_dump failed (exit {result.returncode})")


def _run_pg_restore_list(dump: Path) -> None:
    binary = _tool_binary("BACKUP_PG_RESTORE_BIN", "pg_restore")
    command = [binary, "--list", str(dump)]
    try:
        result = subprocess.run(
            command,
            env=_pg_env(),
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BackupError(f"pg_restore --list unavailable: {type(exc).__name__}") from exc
    if result.returncode != 0 or not result.stdout.strip():
        raise BackupError(f"pg_restore --list failed (exit {result.returncode})")


def _run_pg_restore(dump: Path, *, force: bool) -> None:
    binary = _tool_binary("BACKUP_PG_RESTORE_BIN", "pg_restore")
    target = _database_name()
    command = [binary]
    if force:
        command.extend(["--clean", "--if-exists"])
    command.extend(
        [
            "--exit-on-error",
            "--no-owner",
            "--no-privileges",
            f"--dbname={target}",
            str(dump),
        ]
    )
    try:
        result = subprocess.run(
            command,
            env=_pg_env(),
            capture_output=True,
            text=True,
            timeout=1800,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise BackupError(f"pg_restore unavailable or timed out: {type(exc).__name__}") from exc
    if result.returncode != 0:
        raise BackupError(f"pg_restore failed (exit {result.returncode})")


def _check_min_free_space(root: Path) -> None:
    try:
        min_gb = int(getattr(settings, "BACKUP_MIN_FREE_GB", 5))
    except (TypeError, ValueError):
        min_gb = 5
    if min_gb <= 0:
        return
    try:
        free = shutil.disk_usage(str(root)).free
    except OSError as exc:
        raise BackupError(f"cannot determine backup free space: {type(exc).__name__}") from exc
    required = min_gb * 1024 * 1024 * 1024
    if free < required:
        raise BackupError(
            f"backup destination free space is below BACKUP_MIN_FREE_GB={min_gb} "
            f"({free // (1024 * 1024)} MiB free)"
        )


def _validate_secret_source(source: Path) -> None:
    if source.is_symlink():
        raise BackupError("secret key source must not be a symlink")
    try:
        info = source.stat()
    except OSError as exc:
        raise BackupError(f"secret key source is unreadable: {type(exc).__name__}") from exc
    if not stat.S_ISREG(info.st_mode):
        raise BackupError("secret key source must be a regular file")
    if stat.S_IMODE(info.st_mode) & 0o077:
        raise BackupError("secret key source must be mode 0600 (not group/other accessible)")
    if info.st_size <= 0:
        raise BackupError("secret key source is empty")


def _create_safe_tar(
    source: Path, destination: Path, label: str, skip_dirs: frozenset[str] = frozenset()
) -> None:
    if destination.is_symlink():
        raise BackupError(f"refusing symlink destination: {destination.name}")
    if not source.is_dir():
        raise BackupError(f"{label} is not a directory")
    fd = _open_exclusive(destination, FILE_MODE)
    try:
        with os.fdopen(fd, "wb") as raw:
            with tarfile.open(fileobj=raw, mode="w") as archive:
                for dirpath, dirnames, filenames in os.walk(source, followlinks=False):
                    current = Path(dirpath)
                    if current == source:
                        dirnames[:] = [name for name in dirnames if name not in skip_dirs]
                    dirnames.sort()
                    filenames.sort()
                    for name in dirnames + filenames:
                        entry = current / name
                        relative = entry.relative_to(source).as_posix()
                        if entry.is_symlink():
                            raise BackupError(f"refusing symlink in {label}: {relative}")
                        if entry.is_dir():
                            continue
                        if not entry.is_file():
                            raise BackupError(f"refusing special file in {label}: {relative}")
                        archive.add(entry, arcname=relative, recursive=False)
            raw.flush()
            os.fsync(raw.fileno())
        os.chmod(destination, FILE_MODE)
    except BackupError:
        try:
            destination.unlink()
        except OSError:
            pass
        raise
    except (OSError, tarfile.TarError) as exc:
        try:
            destination.unlink()
        except OSError:
            pass
        raise BackupError(f"cannot create {label} archive: {type(exc).__name__}") from exc


def _manifest_entry(kind: str, path: Path) -> dict[str, Any]:
    if path.is_symlink() or not path.is_file():
        raise BackupError(f"manifest source file is not a regular file: {path.name}")
    size, sha = _sha256_file(path)
    entry: dict[str, Any] = {
        "kind": kind,
        "name": path.name,
        "size_bytes": size,
        "sha256": sha,
    }
    if kind == SECRET_KIND:
        entry["mode"] = SECRET_KEY_MODE_TEXT
    return entry


def _write_manifest_exclusive(
    path: Path,
    *,
    timestamp: str,
    created_at: str,
    entries: dict[str, Path],
    secret_key_included: bool,
    pre_migration: bool,
) -> None:
    files: list[dict[str, Any]] = []
    kind_to_name: dict[str, str] = {}
    for kind, file_path in entries.items():
        entry = _manifest_entry(kind, file_path)
        files.append(entry)
        kind_to_name[kind] = entry["name"]
    payload: dict[str, Any] = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "backup_timestamp": timestamp,
        "created_at": created_at,
        "database_dump": kind_to_name["database_dump"],
        "row_counts": kind_to_name["row_counts"],
        "media_manifest": kind_to_name["media_manifest"],
        "media_archive": kind_to_name.get("media_archive"),
        "notes": kind_to_name.get("notes"),
        "secret_key": kind_to_name.get(SECRET_KIND),
        "secret_key_included": secret_key_included,
        "secret_key_mode": SECRET_KEY_MODE_TEXT if secret_key_included else None,
        "extra_archive": kind_to_name.get(EXTRA_KIND),
        "pre_migration": bool(pre_migration),
        "files": files,
    }
    if secret_key_included and "secret_key" not in kind_to_name:
        raise BackupError("secret key inclusion requested without a secret entry")
    _write_text_exclusive(path, json.dumps(payload, indent=2, sort_keys=True) + "\n", FILE_MODE)


def load_manifest(base: Path, manifest_path: Path) -> dict[str, Any]:
    """Validate a manifest and every listed file against the bundle root."""
    if manifest_path.is_symlink():
        raise BackupError("bundle manifest must not be a symlink")
    try:
        raw = manifest_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise BackupError(f"cannot read bundle manifest: {type(exc).__name__}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BackupError(f"bundle manifest is not valid JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise BackupError("bundle manifest root must be an object")
    version = data.get("schema_version")
    if isinstance(version, bool) or version != MANIFEST_SCHEMA_VERSION:
        raise BackupError("unsupported bundle manifest schema_version (expected 1)")
    timestamp = data.get("backup_timestamp")
    if not isinstance(timestamp, str) or not TIMESTAMP_RE.fullmatch(timestamp):
        raise BackupError("bundle manifest has an invalid backup_timestamp")
    files = data.get("files")
    if not isinstance(files, list) or not files:
        raise BackupError("bundle manifest files must be a non-empty list")
    by_name: dict[str, dict[str, Any]] = {}
    by_kind: dict[str, dict[str, Any]] = {}
    for index, entry in enumerate(files):
        if not isinstance(entry, dict):
            raise BackupError(f"bundle manifest files[{index}] must be an object")
        kind = entry.get("kind")
        name = entry.get("name")
        size = entry.get("size_bytes")
        sha = entry.get("sha256")
        if not isinstance(kind, str) or not kind:
            raise BackupError(f"bundle manifest files[{index}] invalid kind")
        if not isinstance(name, str) or not NAME_RE.fullmatch(name):
            raise BackupError(f"bundle manifest files[{index}] unsafe or invalid name")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise BackupError(f"bundle manifest files[{index}] invalid size_bytes")
        if not isinstance(sha, str) or not SHA256_RE.fullmatch(sha):
            raise BackupError(f"bundle manifest files[{index}] invalid sha256")
        if name in by_name:
            raise BackupError(f"bundle manifest has a duplicate entry for {name}")
        file_path = base / name
        if file_path.is_symlink():
            raise BackupError(f"bundle file must not be a symlink: {name}")
        if not file_path.is_file():
            raise BackupError(f"bundle file missing: {name}")
        if file_path.resolve().parent != base.resolve():
            raise BackupError(f"bundle file escapes the bundle root: {name}")
        actual_size, actual_sha = _sha256_file(file_path)
        if actual_size != size:
            raise BackupError(f"bundle size mismatch for {name} ({actual_size} != {size})")
        if actual_sha != sha:
            raise BackupError(f"bundle sha256 mismatch for {name}")
        if kind == SECRET_KIND:
            mode = stat.S_IMODE(file_path.stat().st_mode)
            if mode != SECRET_KEY_MODE:
                raise BackupError(f"bundle secret key entry must be mode 0600 (found {oct(mode)})")
        by_name[name] = entry
        by_kind[kind] = entry

    for field in REQUIRED_MANIFEST_KINDS:
        ref = data.get(field)
        if not isinstance(ref, str) or ref not in by_name:
            raise BackupError(f"bundle manifest {field} is not listed in files")
    for field in ("media_archive", "notes", "secret_key", "extra_archive"):
        ref = data.get(field)
        if ref is not None:
            if not isinstance(ref, str) or ref not in by_name:
                raise BackupError(f"bundle manifest {field} is not listed in files")

    secret_included = data.get("secret_key_included", False)
    if not isinstance(secret_included, bool):
        raise BackupError("bundle manifest secret_key_included must be a boolean")
    secret_entry = by_kind.get(SECRET_KIND)
    if secret_included:
        if secret_entry is None or data.get("secret_key") != secret_entry["name"]:
            raise BackupError("bundle manifest secret_key_included is inconsistent")
        if data.get("secret_key_mode") != SECRET_KEY_MODE_TEXT:
            raise BackupError("bundle manifest secret_key_mode must be 0600")
    elif secret_entry is not None or data.get("secret_key") is not None:
        raise BackupError("bundle manifest lists a secret key while secret_key_included is false")

    pre_migration = data.get("pre_migration", False)
    if not isinstance(pre_migration, bool):
        raise BackupError("bundle manifest pre_migration must be a boolean")
    return {
        "manifest": data,
        "files": by_name,
        "files_by_kind": by_kind,
        "timestamp": timestamp,
        "secret_key_included": secret_included,
        "pre_migration": pre_migration,
        "bundle_dir": base,
    }


def _load_json_file(path: Path, label: str) -> dict[str, Any]:
    try:
        raw = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        raise BackupError(f"cannot read {label} file: {type(exc).__name__}") from exc
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise BackupError(f"{label} file is not valid JSON: {exc.msg}") from exc
    if not isinstance(data, dict):
        raise BackupError(f"{label} JSON root must be an object")
    return data


def _validate_row_counts(path: Path) -> int:
    data = _load_json_file(path, "row_counts")
    version = data.get("schema_version")
    if isinstance(version, bool) or version != 1:
        raise BackupError("row_counts schema_version must be 1")
    counts = data.get("counts")
    if not isinstance(counts, dict):
        raise BackupError("row_counts counts must be an object")
    for key, value in counts.items():
        if not isinstance(key, str) or not key:
            raise BackupError("row_counts keys must be non-empty strings")
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise BackupError(f"row_counts value for {key} must be a non-negative integer")
    return len(counts)


def _validate_media_manifest(path: Path) -> list[dict[str, Any]]:
    data = _load_json_file(path, "media_manifest")
    version = data.get("schema_version")
    if isinstance(version, bool) or version != 1:
        raise BackupError("media_manifest schema_version must be 1")
    assets = data.get("assets")
    if not isinstance(assets, list):
        raise BackupError("media_manifest assets must be a list")
    entries: list[dict[str, Any]] = []
    for index, entry in enumerate(assets):
        if not isinstance(entry, dict):
            raise BackupError(f"media_manifest asset #{index} must be an object")
        asset_id = entry.get("id")
        rel_path = entry.get("path")
        size = entry.get("size_bytes")
        sha = entry.get("sha256")
        if not isinstance(asset_id, str) or not asset_id:
            raise BackupError(f"media_manifest asset #{index} invalid id")
        if not isinstance(rel_path, str) or not rel_path or "\\" in rel_path:
            raise BackupError(f"media_manifest asset #{index} invalid path")
        relative = Path(rel_path)
        if relative.is_absolute() or ".." in relative.parts:
            raise BackupError(f"media_manifest asset #{index} unsafe path")
        if isinstance(size, bool) or not isinstance(size, int) or size < 0:
            raise BackupError(f"media_manifest asset #{index} invalid size_bytes")
        if not isinstance(sha, str) or not SHA256_RE.fullmatch(sha):
            raise BackupError(f"media_manifest asset #{index} invalid sha256")
        entries.append(entry)
    return entries


def _open_safe_tar(archive: Path) -> tarfile.TarFile:
    try:
        handle = tarfile.open(archive, "r:*")
    except (OSError, tarfile.TarError) as exc:
        raise BackupError(f"cannot open media archive: {type(exc).__name__}") from exc
    try:
        members = handle.getmembers()
    except (OSError, tarfile.TarError) as exc:
        handle.close()
        raise BackupError(f"cannot read media archive: {type(exc).__name__}") from exc
    for member in members:
        name = member.name
        if not name or name.startswith("/") or "\\" in name:
            handle.close()
            raise BackupError(f"unsafe archive member: {name!r}")
        parts = [part for part in name.split("/") if part not in ("", ".")]
        if any(part == ".." for part in parts):
            handle.close()
            raise BackupError(f"unsafe archive member: {name!r}")
        if not (member.isreg() or member.isdir()):
            handle.close()
            raise BackupError(f"unsafe archive member type: {name!r}")
    return handle


def _tar_member_key(name: str) -> str:
    return name[2:] if name.startswith("./") else name


def _verify_media_archive(archive: Path, entries: list[dict[str, Any]], sample_size: int) -> int:
    if sample_size < 0:
        sample_size = 0
    if not entries or sample_size == 0:
        with _open_safe_tar(archive):
            return 0
    selected = entries[:sample_size]
    if sample_size > 1 and entries[-1] not in selected:
        selected = [*selected, entries[-1]]
    checked = 0
    with _open_safe_tar(archive) as handle:
        members = {_tar_member_key(member.name): member for member in handle.getmembers()}
        for entry in selected:
            rel_path = _tar_member_key(str(entry["path"]))
            member = members.get(rel_path)
            if member is None or not member.isreg():
                raise BackupError(f"media archive missing sampled file: {rel_path}")
            extracted = handle.extractfile(member)
            if extracted is None:
                raise BackupError(f"media archive unreadable sampled file: {rel_path}")
            digest = hashlib.sha256()
            size = 0
            try:
                while True:
                    chunk = extracted.read(CHUNK_SIZE)
                    if not chunk:
                        break
                    size += len(chunk)
                    digest.update(chunk)
            except OSError as exc:
                raise BackupError(f"media archive read failed: {type(exc).__name__}") from exc
            if size != entry["size_bytes"] or digest.hexdigest() != entry["sha256"]:
                raise BackupError(f"media archive checksum mismatch for sampled file: {rel_path}")
            checked += 1
    return checked


def resolve_bundle_manifest(bundle: str | Path, timestamp: str | None = None) -> Path:
    raw = Path(bundle).expanduser()
    if raw.is_file():
        if raw.is_symlink():
            raise BackupError("bundle manifest must not be a symlink")
        return raw
    if not raw.is_dir():
        raise BackupError(f"backup bundle directory not found: {raw}")
    if timestamp:
        validate_timestamp(timestamp)
        return manifest_path_for(raw, timestamp)
    candidates: list[str] = []
    for path in raw.glob("manifest-*.json"):
        stem = path.name[len("manifest-") : -len(".json")]
        if TIMESTAMP_RE.fullmatch(stem):
            candidates.append(stem)
    if not candidates:
        raise BackupError(f"no manifest-<TS>.json found in bundle: {raw}")
    return manifest_path_for(raw, max(candidates))


def verify_bundle(
    bundle: str | Path,
    timestamp: str | None = None,
    *,
    check_pg_restore: bool = True,
    sample_media: int | None = None,
) -> dict[str, Any]:
    errors: list[str] = []
    base = Path(bundle).expanduser()
    manifest_path = base
    try:
        manifest_path = resolve_bundle_manifest(bundle, timestamp)
        base = manifest_path.parent
        loaded = load_manifest(base, manifest_path)
        data = loaded["manifest"]
        dump_path = base / str(data["database_dump"])
        if check_pg_restore:
            _run_pg_restore_list(dump_path)
        counts_checked = _validate_row_counts(base / str(data["row_counts"]))
        media_entries = _validate_media_manifest(base / str(data["media_manifest"]))
        if sample_media is None:
            sample_media = int(getattr(settings, "BACKUP_VERIFY_SAMPLE_MEDIA", 5))
        media_checked = 0
        media_archive = data.get("media_archive")
        if media_archive:
            media_checked = _verify_media_archive(
                base / str(media_archive), media_entries, sample_media
            )
        return {
            "ok": True,
            "bundle_dir": str(base),
            "timestamp": loaded["timestamp"],
            "manifest": data,
            "loaded": loaded,
            "errors": errors,
            "files_verified": len(loaded["files"]),
            "row_counts_checked": counts_checked,
            "sample_media_checked": media_checked,
            "secret_key_included": loaded["secret_key_included"],
            "pre_migration": loaded["pre_migration"],
        }
    except BackupError as exc:
        errors.append(str(exc))
        timestamp_value = ""
        if manifest_path.is_file() and TIMESTAMP_RE.fullmatch(
            manifest_path.name[len("manifest-") : -len(".json")]
        ):
            timestamp_value = manifest_path.name[len("manifest-") : -len(".json")]
        elif timestamp:
            timestamp_value = timestamp
        return {
            "ok": False,
            "bundle_dir": str(base),
            "timestamp": timestamp_value,
            "manifest": None,
            "loaded": None,
            "errors": errors,
            "files_verified": 0,
            "row_counts_checked": 0,
            "sample_media_checked": 0,
            "secret_key_included": False,
            "pre_migration": False,
        }


def verify_bundle_or_raise(bundle: str | Path, timestamp: str | None = None) -> dict[str, Any]:
    result = verify_bundle(bundle, timestamp)
    if not result["ok"]:
        raise BackupError("; ".join(result["errors"]) or "backup verification failed")
    return result


def _write_notes(path: Path, *, timestamp: str, created_at: str, secret_included: bool) -> None:
    lines = [
        "Renovation Manager in-container backup bundle",
        f"Timestamp: {timestamp}",
        f"Created at (UTC): {created_at}",
        "",
        "This bundle contains private application data and photographs.",
        "Store /data/backups as 0700 and encrypt any offsite copy.",
        (
            "Secret key: included as a mode-0600 manifest entry."
            if secret_included
            else "Secret key: NOT included (supply it from your secret store separately)."
        ),
        "",
        "In-container verify/restore:",
        "  manage.py backup_verify <bundle-dir>",
        "  manage.py restore_bundle <bundle-dir> --confirm [--restore-secret]",
        "Host scripts remain available; host mode is non-destructive and never",
        "includes the secret key or prunes old bundles.",
        "",
    ]
    _write_text_exclusive(path, "\n".join(lines), FILE_MODE)


def create_backup_bundle(
    timestamp: str | None = None, *, pre_migration: bool = False
) -> dict[str, Any]:
    ts = validate_timestamp(timestamp) if timestamp else new_timestamp()
    root = backup_root(create=True)
    _check_min_free_space(root)
    paths = bundle_paths(root, ts)
    destinations = [
        paths["database_dump"],
        paths["media_manifest"],
        paths["row_counts"],
        paths["notes"],
        paths["manifest"],
    ]
    for destination in destinations:
        if destination.exists() or destination.is_symlink():
            raise BackupError(f"backup destination already exists: {destination.name}")

    created_at = iso_utc(utc_now())
    _run_pg_dump(paths["database_dump"])
    if not paths["database_dump"].is_file() or paths["database_dump"].stat().st_size == 0:
        raise BackupError("pg_dump produced an empty dump file")
    _ensure_file_mode(paths["database_dump"])

    try:
        call_command(
            "verify_media",
            "--write-manifest",
            str(paths["media_manifest"]),
            verbosity=0,
        )
    except (CommandError, DatabaseError, SystemExit) as exc:
        raise BackupError("verify_media failed while writing the media manifest") from exc
    if not paths["media_manifest"].is_file() or paths["media_manifest"].stat().st_size == 0:
        raise BackupError("verify_media did not write a media manifest")
    _ensure_file_mode(paths["media_manifest"])

    try:
        call_command(
            "verify_restore",
            "--write-summary",
            str(paths["row_counts"]),
            verbosity=0,
        )
    except (CommandError, DatabaseError, SystemExit) as exc:
        raise BackupError("verify_restore failed while writing row counts") from exc
    if not paths["row_counts"].is_file() or paths["row_counts"].stat().st_size == 0:
        raise BackupError("verify_restore did not write a row-count summary")
    _ensure_file_mode(paths["row_counts"])

    entries: dict[str, Path] = {
        "database_dump": paths["database_dump"],
        "media_manifest": paths["media_manifest"],
        "row_counts": paths["row_counts"],
    }

    if bool(getattr(settings, "BACKUP_INCLUDE_MEDIA", True)):
        media_root_raw = str(getattr(settings, "MEDIA_ROOT", "") or "")
        if not media_root_raw:
            raise BackupError("MEDIA_ROOT is not configured for media backup")
        media_root = Path(media_root_raw).expanduser()
        # Project exports are copies of what is in this backup already.
        _create_safe_tar(
            media_root, paths["media_archive"], "media directory", frozenset({"exports"})
        )
        entries["media_archive"] = paths["media_archive"]

    secret_included = False
    if bool(getattr(settings, "BACKUP_INCLUDE_SECRET_KEY", True)):
        secret_source = secret_key_file_path()
        if secret_source.exists() or secret_source.is_symlink():
            _validate_secret_source(secret_source)
            _copy_file_exclusive(secret_source, paths["secret_key"])
            entries[SECRET_KIND] = paths["secret_key"]
            secret_included = True

    extra_raw = str(getattr(settings, "BACKUP_EXTRA_PATH", "") or "").strip()
    if extra_raw:
        extra = Path(extra_raw).expanduser()
        if extra.is_symlink():
            raise BackupError("BACKUP_EXTRA_PATH must not be a symlink")
        if extra.is_dir():
            _create_safe_tar(extra, paths["extra_archive"], "BACKUP_EXTRA_PATH")
            entries[EXTRA_KIND] = paths["extra_archive"]
        elif extra.is_file():
            _copy_file_exclusive(extra, paths["extra_archive"])
            entries[EXTRA_KIND] = paths["extra_archive"]
        else:
            raise BackupError("BACKUP_EXTRA_PATH does not exist or is unsupported")

    _write_notes(
        paths["notes"],
        timestamp=ts,
        created_at=created_at,
        secret_included=secret_included,
    )
    entries["notes"] = paths["notes"]
    _write_manifest_exclusive(
        paths["manifest"],
        timestamp=ts,
        created_at=created_at,
        entries=entries,
        secret_key_included=secret_included,
        pre_migration=pre_migration,
    )
    return {
        "timestamp": ts,
        "bundle_dir": str(root),
        "manifest": str(paths["manifest"]),
        "secret_key_included": secret_included,
        "pre_migration": bool(pre_migration),
    }


def _extract_safe_tar(archive: Path, destination: Path) -> int:
    handle = _open_safe_tar(archive)
    try:
        members = handle.getmembers()
        destination.mkdir(parents=True, exist_ok=True)
        root = destination.resolve()
        for member in members:
            target = (destination / member.name).resolve()
            try:
                target.relative_to(root)
            except ValueError as exc:
                raise BackupError(f"archive member escapes destination: {member.name!r}") from exc
        for member in members:
            target = (destination / member.name).resolve()
            mode = member.mode & 0o777
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                os.chmod(target, (mode or 0o700) & ~0o002)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                source = handle.extractfile(member)
                if source is None:
                    raise BackupError(f"cannot read archive member: {member.name!r}")
                with source, target.open("wb") as out:
                    shutil.copyfileobj(source, out)
                os.chmod(target, (mode or 0o600) & ~0o002)
        return len(members)
    except BackupError:
        raise
    except (OSError, tarfile.TarError) as exc:
        raise BackupError(f"archive extraction failed: {type(exc).__name__}") from exc
    finally:
        handle.close()


def _database_tables() -> list[str]:
    try:
        return sorted(connection.introspection.table_names())
    except Exception as exc:
        raise BackupError(f"cannot inspect target database: {type(exc).__name__}") from exc


def _pending_migrations() -> list[str]:
    try:
        executor = MigrationExecutor(connection)
        targets = executor.loader.graph.leaf_nodes()
        plan = executor.migration_plan(targets)
    except Exception as exc:
        raise BackupError(f"cannot check migrations: {type(exc).__name__}") from exc
    return [f"{m.app_label}.{m.name}" for m, backwards in plan if not backwards]


def _validate_secret_restore_source(source: Path) -> None:
    if source.is_symlink():
        raise BackupError("bundle secret key entry must not be a symlink")
    if not source.is_file():
        raise BackupError("bundle secret key entry is missing")
    try:
        info = source.stat()
    except OSError as exc:
        raise BackupError(f"cannot inspect bundle secret key entry: {type(exc).__name__}") from exc
    if info.st_size <= 0:
        raise BackupError("bundle secret key entry is empty")
    if stat.S_IMODE(info.st_mode) != SECRET_KEY_MODE:
        raise BackupError("bundle secret key entry must be mode 0600")


def _validate_secret_restore_target(target: Path, *, force_secret: bool) -> None:
    if target.is_symlink():
        raise BackupError("secret key destination must not be a symlink")
    if target.exists() and not force_secret:
        raise BackupError("secret key already exists; pass --force-secret to overwrite")
    parent = target.parent
    if parent.is_symlink():
        raise BackupError("secret key directory must not be a symlink")
    if parent.exists() and not parent.is_dir():
        raise BackupError("secret key directory is not a directory")


def _restore_secret_key(source: Path, target: Path, *, force_secret: bool) -> None:
    _validate_secret_restore_source(source)
    _validate_secret_restore_target(target, force_secret=force_secret)
    parent = target.parent
    try:
        parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(parent, 0o700)
    except OSError as exc:
        raise BackupError(f"cannot prepare secret key directory: {type(exc).__name__}") from exc
    tmp = parent / f".{target.name}.tmp-{uuid.uuid4().hex}"
    try:
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        with source.open("rb") as src, os.fdopen(fd, "wb") as dst:
            shutil.copyfileobj(src, dst)
            dst.flush()
            os.fsync(dst.fileno())
        os.chmod(tmp, 0o600)
        os.replace(tmp, target)
    except OSError as exc:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise BackupError(f"cannot restore secret key: {type(exc).__name__}") from exc


def restore_bundle(
    bundle: str | Path,
    *,
    timestamp: str | None = None,
    confirm: bool = False,
    restore_secret: bool = False,
    force_secret: bool = False,
    force: bool = False,
    confirm_force: bool = False,
    keep_maintenance: bool = False,
) -> dict[str, Any]:
    if not confirm:
        raise BackupError("restore_bundle requires --confirm")
    if force and not confirm_force:
        raise BackupError("--force requires --confirm-force")
    verified = verify_bundle_or_raise(bundle, timestamp)
    loaded = verified["loaded"]
    base = Path(verified["bundle_dir"])
    data = loaded["manifest"]

    already_maintenance = maintenance.is_enabled()
    maintenance.enable()
    try:
        # Validate every refusal precondition before mutating the database.
        if _database_tables():
            if not (force and confirm_force):
                raise BackupError(
                    "target database is not empty; refusing without --force --confirm-force"
                )

        media_root_raw = str(getattr(settings, "MEDIA_ROOT", "") or "")
        if not media_root_raw:
            raise BackupError("MEDIA_ROOT is not configured")
        media_root = Path(media_root_raw).expanduser()
        media_archive = data.get("media_archive")
        if media_root.is_symlink():
            raise BackupError("MEDIA_ROOT must not be a symlink")
        if media_root.exists() and not media_root.is_dir():
            raise BackupError("MEDIA_ROOT is not a directory")
        try:
            media_nonempty = media_root.is_dir() and any(media_root.iterdir())
        except OSError as exc:
            raise BackupError(f"cannot inspect MEDIA_ROOT: {type(exc).__name__}") from exc
        if media_nonempty and not (force and confirm_force):
            raise BackupError(
                "media directory is not empty; refusing without --force --confirm-force"
            )

        secret_source: Path | None = None
        secret_target: Path | None = None
        if restore_secret:
            if not loaded["secret_key_included"]:
                raise BackupError("bundle does not include a secret key")
            secret_name = data.get("secret_key")
            if not isinstance(secret_name, str):
                raise BackupError("bundle manifest has no secret_key entry")
            secret_source = base / secret_name
            _validate_secret_restore_source(secret_source)
            secret_target = secret_key_file_path()
            _validate_secret_restore_target(secret_target, force_secret=force_secret)

        _run_pg_restore(base / str(data["database_dump"]), force=force)

        media_restored = False
        if media_archive:
            _extract_safe_tar(base / str(media_archive), media_root)
            media_restored = True
        else:
            try:
                media_root.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise BackupError(f"cannot prepare MEDIA_ROOT: {type(exc).__name__}") from exc

        secret_restored = False
        if restore_secret:
            assert secret_source is not None and secret_target is not None
            _restore_secret_key(
                secret_source,
                secret_target,
                force_secret=force_secret,
            )
            secret_restored = True

        try:
            call_command(
                "verify_restore",
                "--summary",
                str(base / str(data["row_counts"])),
                "--manifest",
                str(base / str(data["media_manifest"])),
                "--media-dir",
                str(media_root),
                verbosity=0,
            )
        except (CommandError, SystemExit) as exc:
            raise BackupError("verify_restore failed after restore") from exc

        pending = _pending_migrations()
        if pending:
            raise BackupError(f"pending migrations after restore: {', '.join(pending)}")
    except Exception:
        # Leave maintenance mode enabled on failure so no partial data is served.
        raise
    else:
        if not keep_maintenance and not already_maintenance:
            maintenance.disable()
    return {
        "timestamp": loaded["timestamp"],
        "bundle_dir": str(base),
        "media_restored": media_restored,
        "secret_restored": secret_restored,
        "verified": True,
    }


def mark_scheduled_run_consumed(run_id: str, *, now: datetime | None = None) -> None:
    current = (now or utc_now()).astimezone(UTC)

    def _mutate(status: dict[str, Any]) -> None:
        scheduled = status.get("last_scheduled_run")
        if isinstance(scheduled, dict) and scheduled.get("run_id") == run_id:
            scheduled = dict(scheduled)
            scheduled["consumed"] = True
            scheduled["consumed_at"] = iso_utc(current)
            status["last_scheduled_run"] = scheduled

    update_status(_mutate, strict_existing=True)


def verify_and_record(bundle: str | Path, timestamp: str | None = None) -> dict[str, Any]:
    result = verify_bundle(bundle, timestamp)
    if result["timestamp"]:
        record_verify_status(
            bundle_timestamp=result["timestamp"],
            ok=bool(result["ok"]),
            errors=list(result["errors"]),
        )
    return result
