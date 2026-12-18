"""Shared helpers for Phase 4A/4B backup tests (fictional data only)."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_FAKE_PG_DUMP = """#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
out = None
for index, arg in enumerate(args):
    if arg == "--file" and index + 1 < len(args):
        out = args[index + 1]
    elif arg.startswith("--file="):
        out = arg.split("=", 1)[1]
log = os.environ.get("PHASE4_PG_LOG")
if log:
    with Path(log).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"tool": "pg_dump", "args": args}) + "\\n")
if os.environ.get("PHASE4_PG_DUMP_FAIL") == "1":
    sys.exit("forced pg_dump failure")
if not out:
    sys.exit("fake pg_dump: missing --file")
Path(out).write_bytes(b"PGDMP-phase4-fictional-dump")
"""

_FAKE_PG_RESTORE = """#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
log = os.environ.get("PHASE4_PG_LOG")
if log:
    with Path(log).open("a", encoding="utf-8") as handle:
        handle.write(json.dumps({"tool": "pg_restore", "args": args}) + "\\n")
if "--list" in args:
    if os.environ.get("PHASE4_PG_RESTORE_LIST_FAIL") == "1":
        sys.exit("forced pg_restore --list failure")
    dump = args[args.index("--list") + 1]
    if not Path(dump).is_file():
        sys.exit("missing dump file")
    print("; Archive created at 2026-01-01 00:00:00 UTC")
    print("1; 0 0 TABLE public fictional_table postgres")
    sys.exit(0)
if os.environ.get("PHASE4_PG_RESTORE_FAIL") == "1":
    sys.exit("forced pg_restore failure")
for arg in args:
    if arg.endswith(".dump") and not Path(arg).is_file():
        sys.exit("missing dump file")
sys.exit(0)
"""


def _write_executable(path: Path, content: str) -> None:
    content = "#!" + sys.executable + content[len("#!/usr/bin/env python3") :]
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


@dataclass
class Phase4Env:
    settings: dict[str, Any]
    data_dir: Path
    backup_dir: Path
    media_root: Path
    secret_file: Path
    bin_dir: Path
    pg_log: Path


def make_phase4_env(
    tmp_path: Path,
    *,
    secret_value: str | None = "phase4-fictional-generated-secret-value",
    media_files: dict[str, bytes] | None = None,
    **overrides: Any,
) -> Phase4Env:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    _write_executable(bin_dir / "pg_dump", _FAKE_PG_DUMP)
    _write_executable(bin_dir / "pg_restore", _FAKE_PG_RESTORE)

    data_dir = tmp_path / "data"
    backup_dir = data_dir / "backups"
    media_root = data_dir / "media"
    media_root.mkdir(parents=True, exist_ok=True)
    secrets_dir = data_dir / "secrets"
    secrets_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(secrets_dir, 0o700)
    secret_file = secrets_dir / "secret_key"
    if secret_value is not None:
        secret_file.write_text(secret_value + "\n", encoding="utf-8")
        os.chmod(secret_file, 0o600)
    if media_files:
        for rel, payload in media_files.items():
            target = media_root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(payload)

    settings: dict[str, Any] = {
        "DATA_DIR": str(data_dir),
        "BACKUP_DIR": str(backup_dir),
        "BACKUP_STATUS_FILE": "",
        "BACKUP_SECRET_KEY_FILE": str(secret_file),
        "BACKUP_INCLUDE_SECRET_KEY": True,
        "BACKUP_INCLUDE_MEDIA": True,
        "BACKUP_EXTRA_PATH": "",
        "BACKUP_MIN_FREE_GB": 0,
        "BACKUP_RETENTION_ENABLED": True,
        "BACKUP_KEEP_DAILY": 7,
        "BACKUP_KEEP_WEEKLY": 4,
        "BACKUP_KEEP_MONTHLY": 3,
        "BACKUP_RUN_MAX_AGE_SECONDS": 3600,
        "BACKUP_VERIFY_SAMPLE_MEDIA": 5,
        "BACKUP_PG_DUMP_BIN": str(bin_dir / "pg_dump"),
        "BACKUP_PG_RESTORE_BIN": str(bin_dir / "pg_restore"),
        "MEDIA_ROOT": str(media_root),
        "MAINTENANCE_FLAG_PATH": str(data_dir / "maintenance"),
        "IMPORT_JOB_RETENTION_DAYS": 90,
    }
    settings.update(overrides)
    pg_log = tmp_path / "pg.log"
    return Phase4Env(
        settings=settings,
        data_dir=data_dir,
        backup_dir=backup_dir,
        media_root=media_root,
        secret_file=secret_file,
        bin_dir=bin_dir,
        pg_log=pg_log,
    )


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def write_manual_bundle(
    root: Path,
    timestamp: str,
    *,
    pre_migration: bool = False,
    tamper_file: str | None = None,
    secret_value: str | None = None,
) -> Path:
    """Create a valid flat-layout bundle directly (no DB/pg_dump needed)."""
    root.mkdir(parents=True, exist_ok=True)
    dump = root / f"db-{timestamp}.dump"
    dump.write_bytes(b"PGDMP-phase4-fictional-dump")
    summary = root / f"row-counts-{timestamp}.json"
    summary.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "generated_at": "2026-01-01T00:00:00Z",
                "counts": {"accounts.User": 0},
            }
        ),
        encoding="utf-8",
    )
    media_manifest = root / f"media-manifest-{timestamp}.json"
    media_manifest.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "generated_at": "2026-01-01T00:00:00Z",
                "assets": [],
            }
        ),
        encoding="utf-8",
    )
    notes = root / f"README-{timestamp}.txt"
    notes.write_text("fictional phase4 bundle notes\n", encoding="utf-8")
    entries: list[tuple[str, Path]] = [
        ("database_dump", dump),
        ("media_manifest", media_manifest),
        ("row_counts", summary),
        ("notes", notes),
    ]
    secret_path: Path | None = None
    if secret_value is not None:
        secret_path = root / f"secret-key-{timestamp}"
        secret_path.write_text(secret_value + "\n", encoding="utf-8")
        os.chmod(secret_path, 0o600)
        entries.append(("secret_key", secret_path))

    files: list[dict[str, Any]] = []
    kind_to_name: dict[str, str] = {}
    for kind, path in entries:
        os.chmod(path, 0o600)
        payload = path.read_bytes()
        if tamper_file == path.name:
            payload = payload + b"-tampered"
        entry: dict[str, Any] = {
            "kind": kind,
            "name": path.name,
            "size_bytes": len(payload),
            "sha256": sha256_bytes(payload),
        }
        if kind == "secret_key":
            entry["mode"] = "0600"
        files.append(entry)
        kind_to_name[kind] = path.name

    manifest = root / f"manifest-{timestamp}.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "backup_timestamp": timestamp,
                "created_at": "2026-01-02T03:04:05Z",
                "database_dump": kind_to_name["database_dump"],
                "row_counts": kind_to_name["row_counts"],
                "media_manifest": kind_to_name["media_manifest"],
                "media_archive": None,
                "notes": kind_to_name["notes"],
                "secret_key": kind_to_name.get("secret_key"),
                "secret_key_included": secret_path is not None,
                "secret_key_mode": "0600" if secret_path is not None else None,
                "extra_archive": None,
                "pre_migration": pre_migration,
                "files": files,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    os.chmod(manifest, 0o600)
    return manifest
