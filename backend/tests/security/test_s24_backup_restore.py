"""S24 backup, restore and verification contracts (plan 11.2, 14.1, ADR 0030/0035)."""

from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Any

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from apps.media import services as media_services
from apps.media.tests.helpers import make_png_bytes
from apps.projects.tests.helpers import make_project, make_user

ROOT = Path(__file__).resolve().parents[3]
SCRIPTS = ROOT / "scripts"
BACKUP_SCRIPT = SCRIPTS / "backup.sh"
RESTORE_SCRIPT = SCRIPTS / "restore.sh"
RESTORE_TEST_SCRIPT = SCRIPTS / "restore_test.sh"
COMMON_SCRIPT = SCRIPTS / "_backup_common.sh"
FIXED_TS = "20260102T030405Z"
SECRET_PASSWORD = "placeholder-pw"
SECRET_URL = f"postgres://app:{SECRET_PASSWORD}@db.invalid:5432/source_db"

_PG_DUMP_STUB = """#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
log = Path(os.environ["STUB_LOG"])
with log.open("a", encoding="utf-8") as handle:
    handle.write(
        json.dumps(
            {
                "tool": "pg_dump",
                "args": args,
                "pgdatabase": os.environ.get("PGDATABASE"),
            }
        )
        + "\\n"
    )
if os.environ.get("STUB_DUMP_FAIL") == "1":
    sys.exit("forced pg_dump failure")
out = None
for index, arg in enumerate(args):
    if arg == "--file" and index + 1 < len(args):
        out = args[index + 1]
    elif arg.startswith("--file="):
        out = arg.split("=", 1)[1]
if not out:
    sys.stdout.buffer.write(b"PGDMP-fictional-custom-dump")
    sys.exit(0)
Path(out).write_bytes(b"PGDMP-fictional-custom-dump")
"""

_FAKE_COMPOSE_STUB = """#!/usr/bin/env python3
import json
import os
import subprocess
import sys
from pathlib import Path

args = sys.argv[1:]
if not args:
    sys.exit("fake compose: missing args")
mode = args[0]

if mode == "exec":
    i = 1
    extra_env = {}
    service = ""
    while i < len(args):
        arg = args[i]
        if arg in ("-T", "-i"):
            i += 1
        elif arg in ("-e", "--env"):
            key, sep, value = args[i + 1].partition("=")
            if not sep:
                sys.exit("fake compose: env requires KEY=VALUE")
            extra_env[key] = value
            i += 2
        elif arg.startswith("-"):
            sys.exit(f"fake compose: unexpected exec option {arg}")
        else:
            service = arg
            i += 1
            break
    if service != os.environ.get("STUB_EXPECTED_DB_SERVICE", "db"):
        sys.exit(f"fake compose: unexpected db service {service}")
    env = os.environ.copy()
    env.update(extra_env)
    env["PATH"] = os.environ["STUB_BIN_DIR"] + os.pathsep + env.get("PATH", "")
    result = subprocess.run(args[i:], env=env)
    sys.exit(result.returncode)

if mode != "run":
    sys.exit(f"fake compose: unexpected subcommand {mode}")

i = 1
mounts = {}
extra_env = {}
service = ""
while i < len(args):
    arg = args[i]
    if arg in ("--rm", "--no-deps", "-T"):
        i += 1
    elif arg in ("--user", "-u"):
        i += 2
    elif arg in ("-v", "--volume"):
        spec_parts = args[i + 1].split(":")
        if len(spec_parts) != 3:
            sys.exit("fake compose: invalid volume spec")
        mounts[spec_parts[1]] = spec_parts[0]
        i += 2
    elif arg in ("-e", "--env"):
        key, sep, value = args[i + 1].partition("=")
        if not sep:
            sys.exit("fake compose: env requires KEY=VALUE")
        extra_env[key] = value
        i += 2
    elif arg.startswith("-"):
        sys.exit(f"fake compose: unexpected run option {arg}")
    else:
        service = arg
        i += 1
        break
if service != os.environ.get("STUB_EXPECTED_BACKEND_SERVICE", "app"):
    sys.exit(f"fake compose: unexpected backend service {service}")
cmd = args[i:]
if len(cmd) < 3 or cmd[0] != "python" or cmd[1] != "-c":
    sys.exit("fake compose: expected python -c wrapper")
manage_args = cmd[3:]


def translate(value):
    for target, source in sorted(mounts.items(), key=lambda item: -len(item[0])):
        if value == target:
            return source
        prefix = target + "/"
        if value.startswith(prefix):
            return os.path.join(source, value[len(prefix):])
    return value


translated = [translate(arg) for arg in manage_args]
record = {
    "tool": "compose",
    "subcommand": "run",
    "service": service,
    "wrapper": True,
    "mounts": sorted(mounts.values()),
    "extra_env_keys": sorted(extra_env),
}
with Path(os.environ["STUB_LOG"]).open("a", encoding="utf-8") as handle:
    handle.write(json.dumps(record) + "\\n")
child_env = os.environ.copy()
db = extra_env.get("RM_TARGET_DB", "")
if db:
    child_env["DATABASE_URL"] = "postgres://container-placeholder:pw@db:5432/" + db
else:
    child_env["DATABASE_URL"] = "postgres://container-placeholder:pw@db:5432/container_default"
media_root = extra_env.get("RM_TARGET_MEDIA_ROOT", "")
child_env["MEDIA_ROOT"] = translate(media_root) if media_root else "/data/media"
result = subprocess.run(
    [sys.executable, os.environ["STUB_MANAGE_CMD"], *translated], env=child_env
)
sys.exit(result.returncode)
"""

_PSQL_STUB = """#!/usr/bin/env python3
import json
import os
import re
import sys
from pathlib import Path

args = sys.argv[1:]
db = ""
sql = ""
index = 0
while index < len(args):
    arg = args[index]
    if arg == "-d" and index + 1 < len(args):
        db = args[index + 1]
        index += 2
        continue
    if arg in ("-c", "--command") and index + 1 < len(args):
        sql = args[index + 1]
        index += 2
        continue
    if arg.startswith("--dbname="):
        db = arg.split("=", 1)[1]
    index += 1
state = Path(os.environ["STUB_STATE_DIR"])
state.mkdir(parents=True, exist_ok=True)
log = Path(os.environ["STUB_LOG"])


def record(**extra):
    row = {"tool": "psql", "db": db, "sql": sql}
    row.update(extra)
    with log.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\\n")


if os.environ.get("STUB_PSQL_FAIL") == "1":
    record(result="forced_failure")
    sys.exit(1)
match = re.match(r"^\\s*SELECT 1 FROM pg_database WHERE datname = '([A-Za-z_][A-Za-z0-9_]*)'", sql)
if match:
    name = match.group(1)
    print("1" if (state / f"db_{name}.exists").exists() else "")
    record()
    sys.exit(0)
match = re.match(r'^\\s*CREATE DATABASE "([A-Za-z_][A-Za-z0-9_]*)"', sql)
if match:
    name = match.group(1)
    marker = state / f"db_{name}.exists"
    if marker.exists():
        record(result="already_exists")
        sys.exit(1)
    marker.write_text("1", encoding="utf-8")
    record(created=name)
    sys.exit(0)
match = re.match(r'^\\s*DROP DATABASE IF EXISTS "([A-Za-z_][A-Za-z0-9_]*)"', sql)
if match:
    name = match.group(1)
    marker = state / f"db_{name}.exists"
    if marker.exists():
        marker.unlink()
    record(dropped=name)
    sys.exit(0)
if "SELECT count(*) FROM pg_catalog.pg_class" in sql:
    nonempty = set(filter(None, os.environ.get("STUB_NONEMPTY_DBS", "").split(",")))
    print("1" if db in nonempty else "0")
    record()
    sys.exit(0)
record()
sys.exit(0)
"""

_PG_RESTORE_STUB = """#!/usr/bin/env python3
import json
import os
import sys
from pathlib import Path

args = sys.argv[1:]
log = Path(os.environ["STUB_LOG"])
with log.open("a", encoding="utf-8") as handle:
    handle.write(
        json.dumps(
            {
                "tool": "pg_restore",
                "args": args,
                "pgdatabase": os.environ.get("PGDATABASE"),
            }
        )
        + "\\n"
    )
if os.environ.get("STUB_PG_RESTORE_FAIL") == "1":
    sys.exit("forced pg_restore failure")
for arg in args:
    if arg.endswith(".dump") and not Path(arg).is_file():
        sys.exit("missing dump file")
"""

_FAKE_MANAGE_STUB = """#!/usr/bin/env python3
import hashlib
import json
import os
import sys
from pathlib import Path
from urllib.parse import unquote, urlsplit

args = sys.argv[1:]
if not args:
    sys.exit("missing management command")
command = args[0]
rest = args[1:]
state = Path(os.environ["STUB_STATE_DIR"])
log = Path(os.environ["STUB_LOG"])
database = unquote(urlsplit(os.environ.get("DATABASE_URL", "")).path.lstrip("/"))
record = {
    "tool": "manage",
    "cmd": command,
    "args": rest,
    "database": database,
    "media_root": os.environ.get("MEDIA_ROOT", ""),
}
with log.open("a", encoding="utf-8") as handle:
    handle.write(json.dumps(record) + "\\n")


def option(name):
    for index, arg in enumerate(rest):
        if arg == name and index + 1 < len(rest):
            return rest[index + 1]
        if arg.startswith(name + "="):
            return arg.split("=", 1)[1]
    return None


if command == "seed_demo":
    if os.environ.get("STUB_SEED_FAIL") == "1":
        sys.exit("forced seed failure")
    (state / "demo_seeded").write_text("1", encoding="utf-8")
    sys.exit(0)
if command == "verify_media":
    if os.environ.get("STUB_VERIFY_MEDIA_FAIL") == "1":
        sys.exit("forced verify_media failure")
    out = option("--write-manifest")
    if not out:
        sys.exit("missing --write-manifest")
    fixture = os.environ.get("STUB_MEDIA_MANIFEST_FILE")
    if fixture:
        payload = json.loads(Path(fixture).read_text(encoding="utf-8"))
    else:
        payload = {
            "schema_version": 1,
            "generated_at": "2026-01-01T00:00:00Z",
            "assets": [],
        }
    Path(out).write_text(json.dumps(payload, indent=2, sort_keys=True) + "\\n", encoding="utf-8")
    sys.exit(0)
if command == "verify_restore":
    if os.environ.get("STUB_VERIFY_RESTORE_FAIL") == "1":
        sys.exit("forced verify_restore failure")
    write = option("--write-summary")
    if write:
        payload = {
            "schema_version": 1,
            "generated_at": "2026-01-01T00:00:00Z",
            "counts": {"accounts.User": 0},
        }
        Path(write).write_text(
            json.dumps(payload, indent=2, sort_keys=True) + "\\n", encoding="utf-8"
        )
        sys.exit(0)
    summary = option("--summary")
    if not summary or not Path(summary).is_file():
        print("verify_restore: missing summary", file=sys.stderr)
        sys.exit(1)
    try:
        summary_data = json.loads(Path(summary).read_text(encoding="utf-8"))
        if (
            summary_data.get("schema_version") != 1
            or not isinstance(summary_data.get("counts"), dict)
        ):
            raise ValueError("invalid summary")
    except Exception as exc:
        print(f"verify_restore: invalid summary: {exc}", file=sys.stderr)
        sys.exit(1)
    manifest = option("--manifest")
    media_dir = option("--media-dir")
    if manifest and media_dir:
        root = Path(media_dir).resolve()
        if not root.is_dir():
            print("verify_restore: missing media directory", file=sys.stderr)
            sys.exit(1)
        try:
            manifest_data = json.loads(Path(manifest).read_text(encoding="utf-8"))
            for entry in manifest_data.get("assets", []):
                target = (root / entry["path"]).resolve()
                if not target.is_relative_to(root):
                    raise ValueError("unsafe path")
                if not target.is_file():
                    raise ValueError("missing file")
                content = target.read_bytes()
                if len(content) != entry["size_bytes"]:
                    raise ValueError("size mismatch")
                if hashlib.sha256(content).hexdigest() != entry["sha256"]:
                    raise ValueError("sha256 mismatch")
        except Exception as exc:
            print(f"verify_restore: media mismatch: {exc}", file=sys.stderr)
            sys.exit(1)
    print("verify_restore: PASS")
    sys.exit(0)
if command == "storage_check":
    sys.exit(0)
print(f"fake_manage: unsupported command {command}", file=sys.stderr)
sys.exit(1)
"""


def _write_executable(path: Path, content: str) -> None:
    if content.startswith("#!/usr/bin/env python3"):
        content = "#!" + sys.executable + content[len("#!/usr/bin/env python3") :]
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


@pytest.fixture
def stub_env(tmp_path: Path) -> dict[str, Any]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    state_dir = tmp_path / "state"
    state_dir.mkdir()
    log = tmp_path / "stub.log"
    log.write_text("", encoding="utf-8")
    _write_executable(bin_dir / "pg_dump", _PG_DUMP_STUB)
    _write_executable(bin_dir / "psql", _PSQL_STUB)
    _write_executable(bin_dir / "pg_restore", _PG_RESTORE_STUB)
    _write_executable(bin_dir / "fake_manage.py", _FAKE_MANAGE_STUB)

    env = os.environ.copy()
    for key in (
        "DATABASE_URL",
        "PGHOST",
        "PGPORT",
        "PGUSER",
        "PGPASSWORD",
        "PGDATABASE",
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "BACKUP_DIR",
        "MEDIA_DIR",
        "MEDIA_ROOT",
        "MANAGE_CMD",
        "DB_MODE",
        "COMPOSE_CMD",
        "COMPOSE_FILE",
        "COMPOSE_DB_SERVICE",
        "PSQL_CMD",
        "PG_DUMP_CMD",
        "PG_RESTORE_CMD",
        "PYTHON_BIN",
        "PG_MAINTENANCE_DB",
        "STUB_LOG",
        "STUB_STATE_DIR",
        "STUB_MEDIA_MANIFEST_FILE",
        "STUB_NONEMPTY_DBS",
        "STUB_VERIFY_RESTORE_FAIL",
        "STUB_VERIFY_MEDIA_FAIL",
        "STUB_SEED_FAIL",
        "STUB_DUMP_FAIL",
        "STUB_PG_RESTORE_FAIL",
        "STUB_PSQL_FAIL",
        "RESTORE_CONFIRM_FORCE",
        "RESTORE_TEST_SEED_IF_MISSING",
        "S24_REAL_POSTGRES_RESTORE",
    ):
        env.pop(key, None)
    env.update(
        {
            "DATABASE_URL": SECRET_URL,
            "APP_ENV": "test",
            "DJANGO_SETTINGS_MODULE": "config.settings.test",
            "DB_MODE": "local",
            "PG_DUMP_CMD": str(bin_dir / "pg_dump"),
            "PG_RESTORE_CMD": str(bin_dir / "pg_restore"),
            "PSQL_CMD": str(bin_dir / "psql"),
            "MANAGE_CMD": str(bin_dir / "fake_manage.py"),
            "PYTHON_BIN": sys.executable,
            "STUB_LOG": str(log),
            "STUB_STATE_DIR": str(state_dir),
        }
    )
    return {
        "bin_dir": bin_dir,
        "state_dir": state_dir,
        "log": log,
        "env": env,
        "tmp_path": tmp_path,
    }


def _run(args: list[str], env: dict[str, str], cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=str(cwd),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def _log_entries(env: dict[str, str]) -> list[dict[str, Any]]:
    path = Path(env["STUB_LOG"])
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _mark_db(env: dict[str, str], name: str) -> None:
    (Path(env["STUB_STATE_DIR"]) / f"db_{name}.exists").write_text("1", encoding="utf-8")


def _media_manifest_payload(media_dir: Path, rel_path: str) -> dict[str, Any]:
    data = (media_dir / rel_path).read_bytes()
    return {
        "schema_version": 1,
        "generated_at": "2026-01-01T00:00:00Z",
        "assets": [
            {
                "id": "00000000-0000-4000-8000-000000000001",
                "path": rel_path,
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        ],
    }


def _make_bundle(
    stub_env: dict[str, Any],
    *,
    with_media: bool = True,
    timestamp: str = FIXED_TS,
    subdir: str = "bundle",
) -> tuple[Path, Path | None]:
    tmp_path = stub_env["tmp_path"]
    env = dict(stub_env["env"])
    backup_dir = tmp_path / subdir
    env["BACKUP_DIR"] = str(backup_dir)
    media_dir: Path | None = None
    if with_media:
        source_media = tmp_path / "source-media"
        rel_path = "uploads/photo.bin"
        target = source_media / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"fictional-media-bytes")
        fixture = tmp_path / "media-fixture.json"
        fixture.write_text(
            json.dumps(_media_manifest_payload(source_media, rel_path)),
            encoding="utf-8",
        )
        media_dir = source_media
        env["MEDIA_DIR"] = str(source_media)
        env["STUB_MEDIA_MANIFEST_FILE"] = str(fixture)
    result = _run(
        [str(BACKUP_SCRIPT), "--backup-dir", str(backup_dir), "--timestamp", timestamp],
        env,
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    return backup_dir, media_dir


def _manual_bundle(
    bundle_dir: Path,
    *,
    timestamp: str = FIXED_TS,
    summary_counts: dict[str, int] | None = None,
    media_archive_members: dict[str, bytes] | None = None,
) -> Path:
    bundle_dir.mkdir(parents=True, exist_ok=True)
    dump = bundle_dir / f"db-{timestamp}.dump"
    dump.write_bytes(b"PGDMP-fictional-manual-dump")
    summary = bundle_dir / f"row-counts-{timestamp}.json"
    summary.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "generated_at": "2026-01-01T00:00:00Z",
                "counts": summary_counts or {"accounts.User": 0},
            }
        ),
        encoding="utf-8",
    )
    media_manifest = bundle_dir / f"media-manifest-{timestamp}.json"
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
    media_archive: Path | None = None
    if media_archive_members is not None:
        media_archive = bundle_dir / f"media-{timestamp}.tar"
        with tarfile.open(media_archive, "w") as archive:
            for name, payload in media_archive_members.items():
                info = tarfile.TarInfo(name=name)
                info.size = len(payload)
                archive.addfile(info, io.BytesIO(payload))
    notes = bundle_dir / f"README-{timestamp}.txt"
    notes.write_text("manual fictional bundle\n", encoding="utf-8")
    files = []
    for kind, path in (
        ("database_dump", dump),
        ("media_manifest", media_manifest),
        ("row_counts", summary),
    ):
        data = path.read_bytes()
        files.append(
            {
                "kind": kind,
                "name": path.name,
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    if media_archive is not None:
        data = media_archive.read_bytes()
        files.append(
            {
                "kind": "media_archive",
                "name": media_archive.name,
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )
    notes_data = notes.read_bytes()
    files.append(
        {
            "kind": "notes",
            "name": notes.name,
            "size_bytes": len(notes_data),
            "sha256": hashlib.sha256(notes_data).hexdigest(),
        }
    )
    manifest = bundle_dir / f"manifest-{timestamp}.json"
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "backup_timestamp": timestamp,
                "created_at": "2026-01-02T03:04:05Z",
                "database_dump": dump.name,
                "row_counts": summary.name,
                "media_manifest": media_manifest.name,
                "media_archive": media_archive.name if media_archive else None,
                "notes": notes.name,
                "files": files,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
    )
    return bundle_dir


@pytest.mark.parametrize("name", ["backup.sh", "restore.sh", "restore_test.sh"])
def test_s24_scripts_are_executable_and_bash_syntax_valid(name: str) -> None:
    script = SCRIPTS / name
    assert script.is_file()
    assert script.stat().st_mode & stat.S_IXUSR
    result = subprocess.run(
        ["bash", "-n", str(script)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_s24_common_script_syntax_and_backup_has_no_destructive_commands() -> None:
    result = subprocess.run(
        ["bash", "-n", str(COMMON_SCRIPT)],
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    backup_text = BACKUP_SCRIPT.read_text(encoding="utf-8")
    assert "set -euo pipefail" in backup_text
    assert not re.search(r"\brm\b", backup_text)
    assert not re.search(r"\bfind\b[^\n]*-delete", backup_text)
    assert "never deletes" in backup_text
    assert "verify_media --write-manifest" in backup_text
    assert "verify_restore --write-summary" in backup_text


def test_s24_backup_bundle_manifest_checksums_and_never_deletes(
    stub_env: dict[str, Any],
) -> None:
    tmp_path = stub_env["tmp_path"]
    env = dict(stub_env["env"])
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    sentinel = backup_dir / "operator-notes.txt"
    sentinel.write_text("keep this backup metadata", encoding="utf-8")
    existing = backup_dir / "db-20250101T000000Z.dump"
    existing.write_bytes(b"older-backup-must-stay")

    media_dir = tmp_path / "media"
    rel_path = "uploads/photo.bin"
    media_file = media_dir / rel_path
    media_file.parent.mkdir(parents=True)
    media_payload = b"fictional-media-bytes"
    media_file.write_bytes(media_payload)
    fixture = tmp_path / "media-fixture.json"
    fixture.write_text(json.dumps(_media_manifest_payload(media_dir, rel_path)), encoding="utf-8")
    env["MEDIA_DIR"] = str(media_dir)
    env["STUB_MEDIA_MANIFEST_FILE"] = str(fixture)

    result = _run(
        [str(BACKUP_SCRIPT), "--backup-dir", str(backup_dir), "--timestamp", FIXED_TS],
        env,
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    assert SECRET_PASSWORD not in result.stdout + result.stderr
    assert sentinel.read_text(encoding="utf-8") == "keep this backup metadata"
    assert existing.read_bytes() == b"older-backup-must-stay"

    expected_names = {
        f"db-{FIXED_TS}.dump",
        f"media-manifest-{FIXED_TS}.json",
        f"row-counts-{FIXED_TS}.json",
        f"media-{FIXED_TS}.tar",
        f"README-{FIXED_TS}.txt",
        f"manifest-{FIXED_TS}.json",
    }
    for name in expected_names:
        assert (backup_dir / name).is_file(), name

    manifest = json.loads((backup_dir / f"manifest-{FIXED_TS}.json").read_text(encoding="utf-8"))
    assert manifest["schema_version"] == 1
    assert manifest["backup_timestamp"] == FIXED_TS
    assert manifest["database_dump"] == f"db-{FIXED_TS}.dump"
    assert manifest["row_counts"] == f"row-counts-{FIXED_TS}.json"
    assert manifest["media_manifest"] == f"media-manifest-{FIXED_TS}.json"
    assert manifest["media_archive"] == f"media-{FIXED_TS}.tar"
    assert manifest["notes"] == f"README-{FIXED_TS}.txt"

    by_kind = {entry["kind"]: entry for entry in manifest["files"]}
    assert set(by_kind) == {
        "database_dump",
        "media_manifest",
        "row_counts",
        "media_archive",
        "notes",
    }
    for entry in manifest["files"]:
        path = backup_dir / entry["name"]
        data = path.read_bytes()
        assert entry["size_bytes"] == len(data)
        assert re.fullmatch(r"[0-9a-f]{64}", entry["sha256"])
        assert entry["sha256"] == hashlib.sha256(data).hexdigest()

    notes = (backup_dir / f"README-{FIXED_TS}.txt").read_text(encoding="utf-8")
    assert "never deletes" in notes
    assert "offsite" in notes
    assert SECRET_PASSWORD not in notes
    assert SECRET_PASSWORD not in (backup_dir / f"manifest-{FIXED_TS}.json").read_text(
        encoding="utf-8"
    )

    with tarfile.open(backup_dir / f"media-{FIXED_TS}.tar") as archive:
        matching = [member for member in archive.getmembers() if member.name.endswith(rel_path)]
        assert len(matching) == 1
        extracted = archive.extractfile(matching[0])
        assert extracted is not None
        assert extracted.read() == media_payload


def test_s24_backup_refuses_existing_destination_and_missing_connection(
    stub_env: dict[str, Any],
) -> None:
    tmp_path = stub_env["tmp_path"]
    env = dict(stub_env["env"])
    backup_dir = tmp_path / "backups"
    backup_dir.mkdir()
    existing = backup_dir / f"db-{FIXED_TS}.dump"
    existing.write_bytes(b"existing-bytes")

    result = _run(
        [str(BACKUP_SCRIPT), "--backup-dir", str(backup_dir), "--timestamp", FIXED_TS],
        env,
        tmp_path,
    )
    assert result.returncode != 0
    assert "already exists" in result.stderr
    assert existing.read_bytes() == b"existing-bytes"
    assert not (backup_dir / f"manifest-{FIXED_TS}.json").exists()

    no_db_env = dict(env)
    no_db_env.pop("DATABASE_URL", None)
    fresh_dir = tmp_path / "fresh-backups"
    result = _run(
        [
            str(BACKUP_SCRIPT),
            "--backup-dir",
            str(fresh_dir),
            "--timestamp",
            "20260102T030406Z",
        ],
        no_db_env,
        tmp_path,
    )
    assert result.returncode != 0
    assert "DATABASE_URL" in result.stderr or "PGDATABASE" in result.stderr
    assert not fresh_dir.exists()


def test_s24_restore_verified_bundle_into_empty_target(stub_env: dict[str, Any]) -> None:
    tmp_path = stub_env["tmp_path"]
    env = dict(stub_env["env"])
    bundle_dir, _media_dir = _make_bundle(stub_env)
    _mark_db(env, "restore_target")
    restored_media = tmp_path / "restored-media"

    result = _run(
        [
            str(RESTORE_SCRIPT),
            "--target-db",
            "restore_target",
            "--bundle",
            str(bundle_dir),
            "--timestamp",
            FIXED_TS,
            "--media-dir",
            str(restored_media),
        ],
        env,
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    assert SECRET_PASSWORD not in result.stdout + result.stderr
    restored_file = restored_media / "uploads" / "photo.bin"
    assert restored_file.is_file()
    assert restored_file.read_bytes() == b"fictional-media-bytes"
    assert not restored_file.stat().st_mode & stat.S_IWOTH

    entries = _log_entries(env)
    restores = [entry for entry in entries if entry["tool"] == "pg_restore"]
    assert len(restores) == 1
    restore_args = restores[0]["args"]
    assert "--exit-on-error" in restore_args
    assert "--dbname=restore_target" in restore_args
    assert "--clean" not in restore_args
    verifies = [
        entry
        for entry in entries
        if entry["tool"] == "manage"
        and entry["cmd"] == "verify_restore"
        and entry["database"] == "restore_target"
    ]
    assert verifies
    assert any("--media-dir" in item["args"] for item in verifies)


def test_s24_restore_refuses_tampered_bundle_and_unsafe_archive(
    stub_env: dict[str, Any],
) -> None:
    tmp_path = stub_env["tmp_path"]
    env = dict(stub_env["env"])
    bundle_dir, _media_dir = _make_bundle(stub_env, subdir="tamper-bundle")
    dump = bundle_dir / f"db-{FIXED_TS}.dump"
    dump.write_bytes(dump.read_bytes() + b"-tampered")
    _mark_db(env, "tamper_target")

    result = _run(
        [
            str(RESTORE_SCRIPT),
            "--target-db",
            "tamper_target",
            "--bundle",
            str(bundle_dir),
            "--timestamp",
            FIXED_TS,
        ],
        env,
        tmp_path,
    )
    assert result.returncode != 0
    assert "sha256 mismatch" in result.stderr or "size mismatch" in result.stderr
    entries = _log_entries(env)
    assert not [entry for entry in entries if entry["tool"] == "pg_restore"]

    malicious = tmp_path / "malicious-bundle"
    _manual_bundle(
        malicious,
        timestamp="20260103T000000Z",
        media_archive_members={"../escape.txt": b"do-not-write-outside"},
    )
    _mark_db(env, "unsafe_target")
    result = _run(
        [
            str(RESTORE_SCRIPT),
            "--target-db",
            "unsafe_target",
            "--bundle",
            str(malicious),
            "--timestamp",
            "20260103T000000Z",
            "--media-dir",
            str(tmp_path / "safe-media"),
        ],
        env,
        tmp_path,
    )
    assert result.returncode != 0
    assert "unsafe archive member" in result.stderr
    assert not (tmp_path / "escape.txt").exists()
    assert not [entry for entry in _log_entries(env) if entry["tool"] == "pg_restore"]


def test_s24_restore_refuses_nonempty_target_and_requires_force_confirmation(
    stub_env: dict[str, Any],
) -> None:
    tmp_path = stub_env["tmp_path"]
    env = dict(stub_env["env"])
    bundle_dir, _media_dir = _make_bundle(stub_env, with_media=False, subdir="no-media-bundle")
    _mark_db(env, "nonempty_target")
    env["STUB_NONEMPTY_DBS"] = "nonempty_target"

    def args_for(extra: list[str]) -> list[str]:
        return [
            str(RESTORE_SCRIPT),
            "--target-db",
            "nonempty_target",
            "--bundle",
            str(bundle_dir),
            "--timestamp",
            FIXED_TS,
            *extra,
        ]

    result = _run(args_for([]), env, tmp_path)
    assert result.returncode != 0
    assert "not empty" in result.stderr
    assert not [entry for entry in _log_entries(env) if entry["tool"] == "pg_restore"]

    result = _run(args_for(["--force"]), env, tmp_path)
    assert result.returncode != 0
    assert "--confirm-force" in result.stderr
    assert not [entry for entry in _log_entries(env) if entry["tool"] == "pg_restore"]

    result = _run(args_for(["--force", "--confirm-force"]), env, tmp_path)
    assert result.returncode == 0, result.stderr
    restores = [entry for entry in _log_entries(env) if entry["tool"] == "pg_restore"]
    assert len(restores) == 1
    restore_args = restores[0]["args"]
    assert "--clean" in restore_args
    assert "--if-exists" in restore_args
    assert "--exit-on-error" in restore_args

    empty_result = _run(
        [
            str(RESTORE_SCRIPT),
            "--target-db",
            "missing_target",
            "--bundle",
            str(bundle_dir),
            "--timestamp",
            FIXED_TS,
        ],
        env,
        tmp_path,
    )
    assert empty_result.returncode != 0
    assert "does not exist" in empty_result.stderr

    _mark_db(env, "source_db")
    source_result = _run(
        [
            str(RESTORE_SCRIPT),
            "--target-db",
            "source_db",
            "--bundle",
            str(bundle_dir),
            "--timestamp",
            FIXED_TS,
        ],
        env,
        tmp_path,
    )
    assert source_result.returncode != 0
    assert "source database" in source_result.stderr


def test_s24_restore_verify_failure_is_not_masked(stub_env: dict[str, Any]) -> None:
    tmp_path = stub_env["tmp_path"]
    env = dict(stub_env["env"])
    bundle_dir, _media_dir = _make_bundle(stub_env, subdir="verify-fail-bundle")
    _mark_db(env, "verify_target")
    env["STUB_VERIFY_RESTORE_FAIL"] = "1"

    result = _run(
        [
            str(RESTORE_SCRIPT),
            "--target-db",
            "verify_target",
            "--bundle",
            str(bundle_dir),
            "--timestamp",
            FIXED_TS,
            "--media-dir",
            str(tmp_path / "verify-fail-media"),
        ],
        env,
        tmp_path,
    )
    assert result.returncode != 0
    assert "verify_restore" in result.stderr
    assert "restore: OK" not in result.stdout


@pytest.mark.parametrize(
    "scratch_name",
    [
        "production",
        "main",
        "prod",
        "live",
        "postgres",
        "template0",
        "template1",
        "app",
        "restore_test",
        "production_restore_test_ci",
    ],
)
def test_s24_restore_test_refuses_unsafe_scratch_database_names(
    stub_env: dict[str, Any], scratch_name: str
) -> None:
    tmp_path = stub_env["tmp_path"]
    env = dict(stub_env["env"])
    result = _run(
        [
            str(RESTORE_TEST_SCRIPT),
            "--scratch-db",
            scratch_name,
            "--bundle",
            str(tmp_path / "does-not-matter"),
        ],
        env,
        tmp_path,
    )
    assert result.returncode != 0
    assert "unsafe scratch database name" in result.stderr
    assert _log_entries(env) == []


def test_s24_restore_test_creates_restores_verifies_and_drops_only_scratch(
    stub_env: dict[str, Any],
) -> None:
    tmp_path = stub_env["tmp_path"]
    env = dict(stub_env["env"])
    bundle_dir, _media_dir = _make_bundle(stub_env, subdir="restore-test-bundle")
    _mark_db(env, "source_db")
    _mark_db(env, "other_operator_db")
    scratch_name = "renovation_restore_test_ci_001"
    tmp_dir = tmp_path / "tmpdir"
    tmp_dir.mkdir()
    env["TMPDIR"] = str(tmp_dir)

    result = _run(
        [
            str(RESTORE_TEST_SCRIPT),
            "--scratch-db",
            scratch_name,
            "--bundle",
            str(bundle_dir),
            "--timestamp",
            FIXED_TS,
        ],
        env,
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    output = result.stdout + result.stderr
    assert SECRET_PASSWORD not in output
    assert "restore_test: PASS" in result.stdout
    assert "dropped scratch database" in output

    entries = _log_entries(env)
    psql_entries = [entry for entry in entries if entry["tool"] == "psql"]
    created = [entry for entry in psql_entries if entry.get("created")]
    dropped = [entry for entry in psql_entries if entry.get("dropped")]
    assert [entry["created"] for entry in created] == [scratch_name]
    assert [entry["dropped"] for entry in dropped] == [scratch_name]
    assert "other_operator_db" not in json.dumps(psql_entries)
    restores = [entry for entry in entries if entry["tool"] == "pg_restore"]
    assert len(restores) == 1
    assert f"--dbname={scratch_name}" in restores[0]["args"]
    verifies = [
        entry
        for entry in entries
        if entry["tool"] == "manage"
        and entry["cmd"] == "verify_restore"
        and entry["database"] == scratch_name
    ]
    assert verifies
    state_dir = Path(env["STUB_STATE_DIR"])
    assert not (state_dir / f"db_{scratch_name}.exists").exists()
    assert (state_dir / "db_other_operator_db.exists").exists()
    assert not list(tmp_dir.glob("renovation-restore-test-media-*"))


def test_s24_restore_test_failure_still_cleans_scratch_and_existing_db_is_untouched(
    stub_env: dict[str, Any],
) -> None:
    tmp_path = stub_env["tmp_path"]
    env = dict(stub_env["env"])
    bundle_dir, _media_dir = _make_bundle(stub_env, subdir="restore-test-fail-bundle")
    scratch_name = "renovation_restore_test_fail_001"
    tmp_dir = tmp_path / "tmpdir"
    tmp_dir.mkdir()
    env["TMPDIR"] = str(tmp_dir)
    env["STUB_VERIFY_RESTORE_FAIL"] = "1"

    result = _run(
        [
            str(RESTORE_TEST_SCRIPT),
            "--scratch-db",
            scratch_name,
            "--bundle",
            str(bundle_dir),
            "--timestamp",
            FIXED_TS,
        ],
        env,
        tmp_path,
    )
    assert result.returncode != 0
    output = result.stdout + result.stderr
    assert "restore_test: PASS" not in output
    assert "dropped scratch database" in output
    assert not (Path(env["STUB_STATE_DIR"]) / f"db_{scratch_name}.exists").exists()
    assert not list(tmp_dir.glob("renovation-restore-test-media-*"))

    existing_name = "renovation_restore_test_existing_001"
    _mark_db(env, existing_name)
    env.pop("STUB_VERIFY_RESTORE_FAIL", None)
    before = len(_log_entries(env))
    result = _run(
        [
            str(RESTORE_TEST_SCRIPT),
            "--scratch-db",
            existing_name,
            "--bundle",
            str(bundle_dir),
            "--timestamp",
            FIXED_TS,
        ],
        env,
        tmp_path,
    )
    assert result.returncode != 0
    assert "already exists" in result.stderr
    assert (Path(env["STUB_STATE_DIR"]) / f"db_{existing_name}.exists").exists()
    new_entries = _log_entries(env)[before:]
    assert not [entry for entry in new_entries if entry.get("dropped") or entry.get("created")]


def test_s24_restore_test_seed_if_missing_uses_seed_demo_and_backup(
    stub_env: dict[str, Any],
) -> None:
    tmp_path = stub_env["tmp_path"]
    env = dict(stub_env["env"])
    bundle_dir = tmp_path / "seed-bundle"
    _mark_db(env, "source_db")
    env["STUB_MEDIA_MANIFEST_FILE"] = ""
    env.pop("STUB_MEDIA_MANIFEST_FILE", None)
    scratch_name = "renovation_restore_test_seed_001"

    result = _run(
        [
            str(RESTORE_TEST_SCRIPT),
            "--scratch-db",
            scratch_name,
            "--bundle",
            str(bundle_dir),
            "--seed-if-missing",
        ],
        env,
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    assert "seeding demo data" in result.stdout
    entries = _log_entries(env)
    assert any(
        entry["tool"] == "manage"
        and entry["cmd"] == "seed_demo"
        and entry["database"] == "source_db"
        for entry in entries
    )
    assert list(bundle_dir.glob("manifest-*.json"))
    assert not (Path(env["STUB_STATE_DIR"]) / f"db_{scratch_name}.exists").exists()


@pytest.mark.django_db
def test_s24_verify_media_verify_restore_and_storage_check_command_contracts(
    tmp_path: Path,
) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    marker = media_root / ".renovation-media-ok"
    marker.write_text("ok\n", encoding="utf-8")
    backup_dir = tmp_path / "bundle"
    manifest_path = backup_dir / "media-manifest.json"
    summary_path = backup_dir / "row-counts.json"

    with override_settings(MEDIA_ROOT=str(media_root), MEDIA_MIN_FREE_MB=0):
        owner = make_user("s24-owner@example.com")
        project = make_project(owner)
        uploaded = SimpleUploadedFile("photo.png", make_png_bytes(), content_type="image/png")
        asset = media_services.upload_asset(
            owner,
            project,
            uploaded,
            {"kind": "photo", "label": "S24 fictional photo"},
        )
        asset.refresh_from_db()

        call_command("verify_media", "--write-manifest", str(manifest_path))
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert manifest["schema_version"] == 1
        assert manifest["generated_at"].endswith("Z")
        assert len(manifest["assets"]) == 1
        entry = manifest["assets"][0]
        assert entry["id"] == str(asset.id)
        assert entry["path"] == asset.storage_key
        assert not Path(entry["path"]).is_absolute()
        assert entry["size_bytes"] == asset.size_bytes
        assert entry["sha256"] == asset.sha256
        stored_file = media_root / entry["path"]
        assert hashlib.sha256(stored_file.read_bytes()).hexdigest() == entry["sha256"]

        call_command("verify_restore", "--write-summary", str(summary_path))
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
        assert summary["schema_version"] == 1
        assert summary["generated_at"].endswith("Z")
        counts = summary["counts"]
        assert list(counts) == sorted(counts)
        assert counts["accounts.User"] == 1
        assert counts["projects.Project"] == 1
        assert counts["media.MediaAsset"] == 1

        out = io.StringIO()
        call_command(
            "verify_restore",
            "--summary",
            str(summary_path),
            "--manifest",
            str(manifest_path),
            "--media-dir",
            str(media_root),
            stdout=out,
        )
        assert "verify_restore: PASS" in out.getvalue()
        assert "1 media files" in out.getvalue()

        original_bytes = stored_file.read_bytes()
        stored_file.write_bytes(b"tampered-media-bytes")
        with pytest.raises(CommandError, match="verify_restore failed"):
            call_command(
                "verify_restore",
                "--summary",
                str(summary_path),
                "--manifest",
                str(manifest_path),
                "--media-dir",
                str(media_root),
            )
        stored_file.write_bytes(original_bytes)

        storage_out = io.StringIO()
        call_command("storage_check", stdout=storage_out)
        assert "storage_check: OK" in storage_out.getvalue()
        assert not list(media_root.glob(".storage-check-*"))

        marker.unlink()
        with pytest.raises(CommandError, match="marker missing"):
            call_command("storage_check")

    backup_text = BACKUP_SCRIPT.read_text(encoding="utf-8")
    restore_text = RESTORE_SCRIPT.read_text(encoding="utf-8")
    restore_test_text = RESTORE_TEST_SCRIPT.read_text(encoding="utf-8")
    assert "verify_media --write-manifest" in backup_text
    assert "verify_restore --write-summary" in backup_text
    assert "verify_restore --summary" in restore_text
    assert "verify_restore --summary" in restore_test_text


def test_s24_compose_mode_runs_manage_through_backend_and_restores(
    stub_env: dict[str, Any],
) -> None:
    tmp_path = stub_env["tmp_path"]
    env = dict(stub_env["env"])
    fake_compose = stub_env["bin_dir"] / "fake_compose"
    _write_executable(fake_compose, _FAKE_COMPOSE_STUB)
    env.update(
        {
            "DB_MODE": "compose",
            "COMPOSE_CMD": str(fake_compose),
            "COMPOSE_BACKEND_SERVICE": "app",
            "COMPOSE_DB_SERVICE": "db",
            "STUB_BIN_DIR": str(stub_env["bin_dir"]),
            "STUB_MANAGE_CMD": str(stub_env["bin_dir"] / "fake_manage.py"),
            "POSTGRES_USER": "app",
            "POSTGRES_DB": "source_db",
        }
    )
    env.pop("MANAGE_CMD", None)

    media_dir = tmp_path / "compose-media"
    rel_path = "uploads/photo.bin"
    media_file = media_dir / rel_path
    media_file.parent.mkdir(parents=True)
    media_file.write_bytes(b"fictional-compose-media")
    fixture = tmp_path / "media-fixture.json"
    fixture.write_text(json.dumps(_media_manifest_payload(media_dir, rel_path)), encoding="utf-8")
    env["MEDIA_DIR"] = str(media_dir)
    env["STUB_MEDIA_MANIFEST_FILE"] = str(fixture)

    backup_dir = tmp_path / "compose-backups"
    result = _run(
        [str(BACKUP_SCRIPT), "--backup-dir", str(backup_dir), "--timestamp", FIXED_TS],
        env,
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    assert SECRET_PASSWORD not in result.stdout + result.stderr
    for name in (
        f"db-{FIXED_TS}.dump",
        f"media-manifest-{FIXED_TS}.json",
        f"row-counts-{FIXED_TS}.json",
        f"media-{FIXED_TS}.tar",
        f"manifest-{FIXED_TS}.json",
    ):
        assert (backup_dir / name).is_file(), name

    scratch_name = "renovation_restore_test_compose_001"
    result = _run(
        [
            str(RESTORE_TEST_SCRIPT),
            "--scratch-db",
            scratch_name,
            "--bundle",
            str(backup_dir),
            "--timestamp",
            FIXED_TS,
        ],
        env,
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    assert "restore_test: PASS" in result.stdout
    assert SECRET_PASSWORD not in result.stdout + result.stderr

    entries = _log_entries(env)
    compose_runs = [
        entry
        for entry in entries
        if entry["tool"] == "compose" and entry.get("subcommand") == "run"
    ]
    assert compose_runs
    assert all(entry["service"] == "app" and entry["wrapper"] for entry in compose_runs)
    assert any("RM_TARGET_DB" in entry["extra_env_keys"] for entry in compose_runs)
    assert any("RM_TARGET_MEDIA_ROOT" in entry["extra_env_keys"] for entry in compose_runs)
    assert any(str(backup_dir) in entry["mounts"] for entry in compose_runs)
    assert any(str(media_dir) in entry["mounts"] for entry in compose_runs)

    manage_entries = [entry for entry in entries if entry["tool"] == "manage"]
    assert any(
        entry["cmd"] == "verify_media"
        and entry["database"] == "source_db"
        and entry["media_root"] == str(media_dir)
        for entry in manage_entries
    )
    assert any(
        entry["cmd"] == "verify_restore" and entry["database"] == "source_db"
        for entry in manage_entries
    )
    assert any(
        entry["cmd"] == "verify_restore"
        and entry["database"] == scratch_name
        and entry["media_root"] != "/data/media"
        for entry in manage_entries
    )
    assert SECRET_PASSWORD not in (tmp_path / "stub.log").read_text(encoding="utf-8")


def test_s24_compose_backend_service_compatibility_alias() -> None:
    # Phase 7 (ADR 0050): canonical service is `app`; default and legacy
    # `backend` alias both resolve to `app`.
    base_env = os.environ.copy()
    base_env["PYTHON_BIN"] = sys.executable
    for provided, expected in ((None, "app"), ("backend", "app"), ("app", "app")):
        env = dict(base_env)
        env.pop("COMPOSE_BACKEND_SERVICE", None)
        if provided is not None:
            env["COMPOSE_BACKEND_SERVICE"] = provided
        result = subprocess.run(
            ["bash", "-c", f'. "{COMMON_SCRIPT}"; printf "%s" "$COMPOSE_BACKEND_SERVICE"'],
            cwd=str(ROOT),
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert result.returncode == 0, result.stderr
        assert result.stdout == expected, (provided, result.stdout)


def test_s24_compose_backend_service_rejects_unsafe_name(tmp_path: Path) -> None:
    env = os.environ.copy()
    env.update(
        {
            "DB_MODE": "compose",
            "COMPOSE_CMD": "docker compose",
            "COMPOSE_BACKEND_SERVICE": "backend;evil",
            "PYTHON_BIN": sys.executable,
        }
    )
    script = (
        f'. "{COMMON_SCRIPT}"; '
        f'manage_exec verify_media --write-manifest "{tmp_path / "manifest.json"}"'
    )
    result = subprocess.run(
        ["bash", "-c", script],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode != 0
    assert "COMPOSE_BACKEND_SERVICE is invalid" in result.stderr


def test_s24_python_bin_default_prefers_backend_venv() -> None:
    env = os.environ.copy()
    env.pop("PYTHON_BIN", None)
    result = subprocess.run(
        ["bash", "-c", f'. "{COMMON_SCRIPT}"; printf "%s" "$PYTHON_BIN"'],
        cwd=str(ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    venv_python = ROOT / "backend" / ".venv" / "bin" / "python"
    expected = str(venv_python) if os.access(venv_python, os.X_OK) else "python3"
    assert result.stdout == expected


@pytest.mark.skipif(
    os.environ.get("S24_REAL_POSTGRES_RESTORE") != "1",
    reason="requires opt-in S24_REAL_POSTGRES_RESTORE=1 with seeded PostgreSQL",
)
def test_s24_real_postgres_backup_and_restore_test_when_enabled(tmp_path: Path) -> None:
    database_url = os.environ.get("DATABASE_URL", "")
    if not database_url.startswith("postgres"):
        pytest.skip("DATABASE_URL is not PostgreSQL")
    for tool in ("pg_dump", "psql", "pg_restore"):
        if shutil.which(tool) is None:
            pytest.skip(f"{tool} client not installed")
    env = os.environ.copy()
    env.update(
        {
            "DATABASE_URL": database_url,
            "APP_ENV": "test",
            "DJANGO_SETTINGS_MODULE": "config.settings.test",
            "DB_MODE": "local",
            "PYTHON_BIN": sys.executable,
        }
    )
    for key in ("PG_DUMP_CMD", "PG_RESTORE_CMD", "PSQL_CMD", "MANAGE_CMD"):
        env.pop(key, None)
    backup_dir = tmp_path / "real-backup"
    result = _run(
        [str(BACKUP_SCRIPT), "--backup-dir", str(backup_dir)],
        env,
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    scratch_name = f"renovation_restore_test_real_{os.getpid()}"
    result = _run(
        [
            str(RESTORE_TEST_SCRIPT),
            "--scratch-db",
            scratch_name,
            "--bundle",
            str(backup_dir),
        ],
        env,
        tmp_path,
    )
    assert result.returncode == 0, result.stderr
    assert "restore_test: PASS" in result.stdout
