"""Durable backup/verify/retention status command (Phase 4A/4B, ADR 0045)."""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.core import backup


class Command(BaseCommand):
    requires_system_checks: list[str] = []
    help = "Print the durable backup status file (.backup-status.json); never contains secrets."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--json", action="store_true", help="Print JSON (default).")

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            status = backup.read_status(strict=True)
        except backup.BackupError as exc:
            raise CommandError(f"backup_status failed: {exc}") from exc
        self.stdout.write(json.dumps(status, indent=2, sort_keys=True))
