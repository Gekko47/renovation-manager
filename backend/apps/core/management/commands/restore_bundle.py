"""Restore an in-container backup bundle (Phase 4A, ADR 0045)."""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.core import backup, maintenance
from apps.core.backup import BackupError


class Command(BaseCommand):
    # Explicit operator verb: entrypoint defers S23 startup checks to allow restore
    # on a fresh/partial stack, so Django must not run them automatically either.
    requires_system_checks: list[str] = []
    help = (
        "Restore a verified backup bundle (database, media, optional secret key with "
        "--restore-secret) and run verify_restore/migrate checks using maintenance mode."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("bundle", help="Bundle directory (or manifest file).")
        parser.add_argument(
            "--timestamp",
            default=None,
            help="Bundle timestamp when the argument is a bundle directory.",
        )
        parser.add_argument(
            "--confirm",
            action="store_true",
            help="Required acknowledgement that this replaces target data.",
        )
        parser.add_argument(
            "--restore-secret",
            action="store_true",
            help="Explicit opt-in to restore the bundle's secret-key entry.",
        )
        parser.add_argument(
            "--force-secret",
            action="store_true",
            help="Allow overwriting an existing secret key file (requires --restore-secret).",
        )
        parser.add_argument(
            "--force",
            action="store_true",
            help=(
                "Allow restoring into a non-empty database/media directory "
                "(requires --confirm-force)."
            ),
        )
        parser.add_argument(
            "--confirm-force",
            action="store_true",
            help="Explicit confirmation for --force.",
        )
        parser.add_argument(
            "--keep-maintenance",
            action="store_true",
            help="Leave maintenance mode enabled after a successful restore.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            result = backup.restore_bundle(
                str(options["bundle"]),
                timestamp=options.get("timestamp"),
                confirm=bool(options.get("confirm")),
                restore_secret=bool(options.get("restore_secret")),
                force_secret=bool(options.get("force_secret")),
                force=bool(options.get("force")),
                confirm_force=bool(options.get("confirm_force")),
                keep_maintenance=bool(options.get("keep_maintenance")),
            )
        except (BackupError, maintenance.MaintenanceError) as exc:
            raise CommandError(f"restore_bundle failed: {exc}") from exc
        self.stdout.write(
            self.style.SUCCESS("restore_bundle: OK " + json.dumps(result, sort_keys=True))
        )
