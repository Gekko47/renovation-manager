"""Enable, disable or inspect maintenance mode (Phase 4A, ADR 0045)."""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.core import maintenance


class Command(BaseCommand):
    requires_system_checks: list[str] = []
    help = "Enable/disable/status the 0600 maintenance flag (/data/maintenance)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--enable", action="store_true", help="Enable maintenance mode.")
        parser.add_argument("--disable", action="store_true", help="Disable maintenance mode.")
        parser.add_argument("--status", action="store_true", help="Report the current state.")

    def handle(self, *args: Any, **options: Any) -> None:
        enable = bool(options.get("enable"))
        disable = bool(options.get("disable"))
        status_only = bool(options.get("status"))
        if sum([enable, disable, status_only]) > 1:
            raise CommandError("choose only one of --enable, --disable or --status")
        try:
            if enable:
                maintenance.enable()
            elif disable:
                maintenance.disable()
        except maintenance.MaintenanceError as exc:
            raise CommandError(f"maintenance_mode failed: {exc}") from exc
        self.stdout.write(json.dumps(maintenance.describe(), sort_keys=True))
