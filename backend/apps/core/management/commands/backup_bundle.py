"""In-container flat-layout backup bundle command (Phase 4A, ADR 0045)."""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.core import backup


class Command(BaseCommand):
    requires_system_checks: list[str] = []
    help = (
        "Create an in-container backup bundle under BACKUP_DIR (flat layout; optional "
        "secret-key entry at 0600; never logs secret values or connection URLs)."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--timestamp",
            default=None,
            help="UTC timestamp YYYYMMDDTHHMMSSZ (default: current UTC time).",
        )
        parser.add_argument(
            "--pre-migration",
            action="store_true",
            help="Tag the bundle as pre-migration so automatic retention pins it.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        timestamp = options.get("timestamp")
        pre_migration = bool(options.get("pre_migration"))
        ts_for_status = str(timestamp or backup.new_timestamp())
        try:
            result = backup.create_backup_bundle(timestamp, pre_migration=pre_migration)
        except backup.BackupError as exc:
            message = str(exc)
            backup.record_backup_status(
                timestamp=ts_for_status,
                ok=False,
                pre_migration=pre_migration,
                error=message[:300],
            )
            raise CommandError(f"backup_bundle failed: {message}") from exc
        backup.record_backup_status(
            timestamp=result["timestamp"],
            ok=True,
            pre_migration=pre_migration,
            secret_key_included=bool(result["secret_key_included"]),
        )
        self.stdout.write(
            self.style.SUCCESS(
                "backup_bundle: OK "
                + json.dumps(
                    {
                        "timestamp": result["timestamp"],
                        "bundle_dir": result["bundle_dir"],
                        "manifest": result["manifest"],
                        "secret_key_included": result["secret_key_included"],
                        "pre_migration": result["pre_migration"],
                    },
                    sort_keys=True,
                )
            )
        )
