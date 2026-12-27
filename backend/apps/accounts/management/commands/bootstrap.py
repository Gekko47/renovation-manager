"""Idempotent first-boot bootstrap (ADR 0041 decision 8, ADR 0044).

Sequence (entrypoint): preflight (key + dirs + marker) -> ``manage.py bootstrap``
-> ``manage.py check --tag production --fail-level ERROR`` -> exec.

Responsibilities:
- wait for the database, take a PostgreSQL advisory lock;
- ensure `/data` layout (dirs, media marker) with exact ownership advice and no
  automatic chown/escalation;
- detect pending migrations; when BOOTSTRAP_PREMIGRATE_BACKUP=true (Phase 4B
  default) and the database already has schema, take and verify a pinned
  pre-migration bundle via backup_bundle/backup_verify before migrating; fail
  closed if the backup or verification fails;
- when zero users exist, create the unique per-deployment bootstrap admin with
  generated one-time credentials written atomically to a local-only 0600 file
  (never logged/overwritten) or an operator-provided password file, set
  ``must_change_password=True`` and record a ``SecurityEvent``;
- idempotent when users exist (no regeneration/overwrite).
"""

from __future__ import annotations

import io
import json
import os
import secrets
import time
from pathlib import Path
from typing import Any

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor
from django.utils import timezone

from apps.accounts.models import SecurityEventType, User, normalize_email
from apps.accounts.services import record_event
from apps.core.bootstrap_preflight import (
    PreflightError,
    ensure_dirs,
    ensure_media_marker,
    ownership_advice,
)
from config.env import read_secret_file

ADVISORY_LOCK_KEY = 0x52454E4F  # "RENO"
# 176 random bits in exactly 30 characters, the longest password allowed.
GENERATED_PASSWORD_BYTES = 22


def _wait_for_db() -> None:
    timeout = int(getattr(settings, "BOOTSTRAP_DB_WAIT_SECONDS", 60))
    interval = max(1, int(getattr(settings, "BOOTSTRAP_DB_WAIT_INTERVAL", 2)))
    deadline = time.monotonic() + timeout
    while True:
        try:
            connection.ensure_connection()
            return
        except Exception as exc:  # pragma: no cover - exercised via patched seam
            if time.monotonic() >= deadline:
                raise CommandError(
                    f"bootstrap: database not reachable after {timeout}s: {type(exc).__name__}"
                ) from exc
            time.sleep(interval)


class _AdvisoryLock:
    def __init__(self, key: int) -> None:
        self.key = key
        self.acquired = False

    def __enter__(self) -> _AdvisoryLock:
        if connection.vendor == "postgresql":
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_lock(%s)", [self.key])
            self.acquired = True
        return self

    def __exit__(self, *exc: object) -> None:
        if self.acquired:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [self.key])
            self.acquired = False


def _pending_migrations() -> int:
    executor = MigrationExecutor(connection)
    targets = executor.loader.graph.leaf_nodes()
    return len(executor.migration_plan(targets))


def _database_has_tables() -> bool:
    try:
        return bool(connection.introspection.table_names())
    except Exception:
        return True


def _run_pre_migration_backup(stdout: Any) -> None:
    from apps.core import backup

    try:
        result = backup.create_backup_bundle(pre_migration=True)
        verification = backup.verify_and_record(result["bundle_dir"], result["timestamp"])
    except backup.BackupError as exc:
        backup.record_backup_status(
            timestamp=backup.new_timestamp(),
            ok=False,
            pre_migration=True,
            error=str(exc)[:300],
        )
        raise CommandError(f"bootstrap: pre-migration backup failed: {exc}") from exc
    if not verification["ok"]:
        message = "; ".join(verification["errors"]) or "verification failed"
        backup.record_backup_status(
            timestamp=result["timestamp"],
            ok=False,
            pre_migration=True,
            error=message[:300],
        )
        raise CommandError(
            "bootstrap: pre-migration backup verification failed; refusing to migrate"
        )
    backup.record_backup_status(
        timestamp=result["timestamp"],
        ok=True,
        pre_migration=True,
        secret_key_included=bool(result["secret_key_included"]),
    )
    stdout.write(f"bootstrap: pre-migration backup verified and pinned ({result['timestamp']})")


def _unique_bootstrap_email() -> str:
    while True:
        candidate = f"owner-{secrets.token_hex(8)}@bootstrap.invalid"
        if not User.objects.filter(email=candidate).exists():
            return candidate


def _generate_valid_password(user: User | None = None) -> str:
    for _ in range(5):
        candidate = secrets.token_urlsafe(GENERATED_PASSWORD_BYTES)
        try:
            validate_password(candidate, user=user)
        except Exception:
            continue
        return candidate
    raise CommandError("bootstrap: could not generate a password passing validators.")


def _operator_password() -> str | None:
    raw = str(getattr(settings, "BOOTSTRAP_ADMIN_PASSWORD_FILE", "") or "").strip()
    if not raw:
        return None
    try:
        return read_secret_file("BOOTSTRAP_ADMIN_PASSWORD_FILE", raw)
    except Exception as exc:
        raise CommandError(f"bootstrap: {exc}") from exc


def _write_credentials_file(path: Path, payload: dict[str, str]) -> None:
    parent = path.parent
    try:
        parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(parent, 0o700)
    except OSError as exc:
        raise CommandError(
            f"bootstrap: cannot prepare credentials directory {parent}: {exc}. "
            f"{ownership_advice(parent)}"
        ) from exc
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    try:
        fd = os.open(str(path), flags, 0o600)
    except FileExistsError as exc:
        raise CommandError(
            f"bootstrap: credentials file already exists; refusing to overwrite: {path}"
        ) from exc
    except OSError as exc:
        raise CommandError(
            f"bootstrap: cannot create credentials file {path}: {exc}. {ownership_advice(parent)}"
        ) from exc
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(path, 0o600)
    except OSError as exc:
        try:
            path.unlink()
        except OSError:
            pass
        raise CommandError(f"bootstrap: cannot write credentials file {path}: {exc}") from exc


def _create_bootstrap_admin(stdout: Any) -> None:
    password_from_file = _operator_password()
    email = normalize_email(str(getattr(settings, "BOOTSTRAP_ADMIN_EMAIL", "") or "").strip())
    if not email:
        email = _unique_bootstrap_email()
    display_name = (
        str(getattr(settings, "BOOTSTRAP_ADMIN_DISPLAY_NAME", "") or "").strip() or "Owner"
    )
    credentials_path = Path(str(settings.BOOTSTRAP_ADMIN_CREDENTIALS_FILE))
    generated_file: Path | None = None
    password = password_from_file or _generate_valid_password()
    try:
        validate_password(password)
    except Exception as exc:
        messages = "; ".join(getattr(exc, "messages", [str(exc)]))
        raise CommandError(
            f"bootstrap: bootstrap admin password does not meet password validators: {messages}"
        ) from exc
    if password_from_file is None:
        payload = {
            "email": email,
            "display_name": display_name,
            "password": password,
            "created_at": timezone.now().isoformat(),
            "notice": (
                "One-time bootstrap admin credentials. First sign-in forces a password "
                "change; this file is removed after that change. Never commit it."
            ),
        }
        _write_credentials_file(credentials_path, payload)
        generated_file = credentials_path
    try:
        with transaction.atomic():
            user = User.objects.create_user(
                email=email,
                display_name=display_name,
                password=password,
                can_create_projects=True,
                must_change_password=True,
            )
            record_event(user, SecurityEventType.BOOTSTRAP_ADMIN_CREATED, request_id="")
    except Exception as exc:
        if generated_file is not None:
            try:
                generated_file.unlink()
            except OSError:
                pass
        raise CommandError(f"bootstrap: failed to create bootstrap admin: {exc}") from exc
    if generated_file is not None:
        stdout.write(
            "bootstrap: bootstrap admin created; one-time credentials written to "
            f"{generated_file} (0600, local only)"
        )
    else:
        stdout.write(
            "bootstrap: bootstrap admin created from BOOTSTRAP_ADMIN_PASSWORD_FILE "
            "(no credentials file written)"
        )


class Command(BaseCommand):
    help = "Idempotent first-boot bootstrap (dirs, marker, migrations, bootstrap admin)."

    def handle(self, *args: object, **options: object) -> None:
        _wait_for_db()
        data_root = Path(str(getattr(settings, "DATA_DIR", "/data") or "/data"))
        media_root = Path(str(getattr(settings, "MEDIA_ROOT", str(data_root / "media"))))
        try:
            with _AdvisoryLock(ADVISORY_LOCK_KEY):
                ensure_dirs(data_root)
                ensure_media_marker(media_root)
                pending = _pending_migrations()
                if pending:
                    if getattr(settings, "BOOTSTRAP_PREMIGRATE_BACKUP", False) is True:
                        if _database_has_tables():
                            _run_pre_migration_backup(self.stdout)
                        else:
                            self.stdout.write(
                                "bootstrap: fresh database detected; no pre-migration "
                                "backup needed before the initial schema"
                            )
                        self.stdout.write(
                            f"bootstrap: applying {pending} pending migration(s) after "
                            "verified pre-migration backup"
                        )
                    else:
                        self.stdout.write(
                            f"bootstrap: applying {pending} pending migration(s) without a "
                            "pre-migration backup (BOOTSTRAP_PREMIGRATE_BACKUP=false)"
                        )
                    call_command("migrate", interactive=False, verbosity=0)
                call_command(
                    "finalize_pending_assets",
                    older_than_seconds=3600,
                    stdout=io.StringIO(),
                    verbosity=0,
                )
                if User.objects.exists():
                    self.stdout.write(
                        "bootstrap: existing users found; skipping bootstrap admin creation"
                    )
                else:
                    _create_bootstrap_admin(self.stdout)
                self.stdout.write("bootstrap: ready")
        except PreflightError as exc:
            raise CommandError(f"bootstrap: {exc}") from exc
        except CommandError:
            raise
        except Exception as exc:
            raise CommandError(f"bootstrap: failed: {type(exc).__name__}") from exc
