"""Verify an in-container or host-compatible backup bundle (Phase 4A, ADR 0045)."""

from __future__ import annotations

import json
import logging
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.core import backup

logger = logging.getLogger(__name__)


class Command(BaseCommand):
    requires_system_checks: list[str] = []
    help = (
        "Verify a backup bundle: manifest/sha256, pg_restore --list, row counts, "
        "sampled media checksums and the optional 0600 secret-key entry."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "bundle",
            nargs="?",
            default=None,
            help="Bundle directory or manifest file (default: BACKUP_DIR).",
        )
        parser.add_argument(
            "--timestamp",
            default=None,
            help="Bundle timestamp when the argument is a bundle directory.",
        )
        parser.add_argument("--json", action="store_true", help="Print the result as JSON.")

    def _target(self, bundle: str | None) -> str:
        if bundle:
            return bundle
        return str(backup.backup_root(create=False))

    def handle(self, *args: Any, **options: Any) -> None:
        try:
            target = self._target(options.get("bundle"))
            result = backup.verify_bundle(target, options.get("timestamp"))
        except backup.BackupError as exc:
            raise CommandError(f"backup_verify failed: {exc}") from exc
        if result["timestamp"]:
            backup.record_verify_status(
                bundle_timestamp=str(result["timestamp"]),
                ok=bool(result["ok"]),
                errors=list(result["errors"]),
            )
        else:
            backup.record_verify_status(
                bundle_timestamp="",
                ok=False,
                errors=list(result["errors"]),
            )
        summary = {
            "ok": bool(result["ok"]),
            "timestamp": result["timestamp"],
            "bundle_dir": result["bundle_dir"],
            "files_verified": result["files_verified"],
            "row_counts_checked": result["row_counts_checked"],
            "sample_media_checked": result["sample_media_checked"],
            "secret_key_included": result["secret_key_included"],
            "pre_migration": result["pre_migration"],
            "errors": result["errors"],
        }
        if options.get("json"):
            self.stdout.write(json.dumps(summary, sort_keys=True))
        for error in result["errors"]:
            self.stdout.write(self.style.ERROR(f"FAIL: {error}"))
        if not result["ok"]:
            logger.error("backup_verify_failed: %s", "; ".join(result["errors"]))
            raise CommandError("backup_verify failed: " + "; ".join(result["errors"]))
        if not options.get("json"):
            self.stdout.write(
                self.style.SUCCESS(
                    f"backup_verify: PASS ({result['files_verified']} files, "
                    f"{result['row_counts_checked']} row-count keys, "
                    f"{result['sample_media_checked']} sampled media files)"
                )
            )
