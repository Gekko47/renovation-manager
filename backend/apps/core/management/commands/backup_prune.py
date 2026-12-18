"""Safety-gated automatic backup retention command (Phase 4B, ADR 0045)."""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.core import backup_retention
from apps.core.backup import BackupError, parse_iso_datetime


class Command(BaseCommand):
    requires_system_checks: list[str] = []
    help = (
        "Prune old verified backup bundles. Refuses to delete unless the scheduled "
        "backup created and verified a new bundle in the same run; --dry-run/status-only "
        "reports without deleting."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Report eligible deletions and gate status without deleting.",
        )
        parser.add_argument(
            "--status-only",
            action="store_true",
            dest="status_only",
            help="Alias for --dry-run.",
        )
        parser.add_argument(
            "--now",
            default=None,
            help=(
                "Override current UTC time (ISO-8601) for deterministic reporting; "
                "allowed only with --dry-run or --status-only."
            ),
        )
        parser.add_argument(
            "--run-id",
            default=None,
            help="Require the same-run gate to match this run id.",
        )
        parser.add_argument("--json", action="store_true", help="Print the report as JSON.")

    def handle(self, *args: Any, **options: Any) -> None:
        dry_run = bool(options.get("dry_run") or options.get("status_only"))
        now_raw = options.get("now")
        try:
            now = parse_iso_datetime(str(now_raw)) if now_raw is not None else None
            if now_raw is not None and not dry_run:
                raise CommandError(
                    "backup_prune: --now is only allowed with --dry-run or --status-only"
                )
            report = backup_retention.prune_backups(
                dry_run=dry_run,
                now=now,
                run_id=options.get("run_id"),
            )
        except BackupError as exc:
            raise CommandError(f"backup_prune failed: {exc}") from exc
        if options.get("json") or dry_run:
            self.stdout.write(json.dumps(report, indent=2, sort_keys=True))
        else:
            summary = {
                "ok": report.get("ok"),
                "executed": report.get("executed"),
                "deleted_bundles": report.get("deleted_bundles", []),
                "skipped": len(report.get("skipped", [])),
                "failures": report.get("failures", []),
            }
            self.stdout.write(
                self.style.SUCCESS("backup_prune: " + json.dumps(summary, sort_keys=True))
                if report.get("ok")
                else self.style.ERROR("backup_prune: " + json.dumps(summary, sort_keys=True))
            )
        if not dry_run and not report.get("ok", False):
            raise CommandError("backup_prune failed")
