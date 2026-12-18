"""Re-enqueue old pending_scan assets before stale-rejection (Phase 4B, ADR 0045)."""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand

from apps.media import services


class Command(BaseCommand):
    help = (
        "Idempotently re-enqueue old pending_scan assets so the current scan/decode "
        "path can finish them before reject_stale_pending_assets; never mutates rows."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--older-than-seconds",
            type=int,
            default=3600,
            help="Only pending_scan assets older than this many seconds (default 3600).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        result = services.finalize_pending_assets(
            older_than_seconds=int(options.get("older_than_seconds", 3600))
        )
        self.stdout.write(
            self.style.SUCCESS("finalize_pending_assets: " + json.dumps(result, sort_keys=True))
        )
