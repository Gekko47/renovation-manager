"""Read-only audit export before a cutoff date (Phase 4B, ADR 0045).

Writes CSV via the shared ``apps.core.csv_writer`` helper (csv_safe formula
neutralisation). Never edits, deletes or fabricates audit rows.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, time
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from apps.audit.models import AuditEvent
from apps.core.csv_writer import render_csv

COLUMNS = (
    "id",
    "created_at",
    "project_id",
    "actor_id",
    "event_type",
    "target_type",
    "target_id",
    "request_id",
    "metadata",
)


def _parse_cutoff(raw: str) -> datetime:
    text = raw.strip()
    try:
        if len(text) == 10:
            parsed_date = datetime.strptime(text, "%Y-%m-%d").date()
            return datetime.combine(parsed_date, time.min, tzinfo=UTC)
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise CommandError(f"export_audit: invalid --before value: {raw!r}") from exc
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _iso(value: datetime | None) -> str:
    if value is None:
        return ""
    return value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _cell(value: object) -> object:
    if value is None:
        return ""
    return value


class Command(BaseCommand):
    help = "Export audit rows created before DATE as CSV (read-only, csv_safe)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--before",
            required=True,
            help="Cutoff date YYYY-MM-DD (UTC midnight) or ISO-8601 timestamp.",
        )
        parser.add_argument(
            "--output",
            default=None,
            help="Optional new file path (refuses to overwrite an existing file).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        cutoff = _parse_cutoff(str(options["before"]))
        output = options.get("output")
        rows_out: list[list[object]] = []
        rows = (
            AuditEvent.objects.filter(created_at__lt=cutoff)
            .order_by("created_at", "id")
            .values_list(*COLUMNS[1:], "id")
        )
        count = 0
        for row in rows.iterator():
            (
                created_at,
                project_id,
                actor_id,
                event_type,
                target_type,
                target_id,
                request_id,
                metadata,
                event_id,
            ) = row
            rows_out.append(
                [
                    _cell(event_id),
                    _cell(_iso(created_at)),
                    _cell(str(project_id) if project_id is not None else ""),
                    _cell(str(actor_id) if actor_id is not None else ""),
                    _cell(event_type),
                    _cell(target_type),
                    _cell(str(target_id) if target_id is not None else ""),
                    _cell(request_id),
                    _cell(json.dumps(metadata or {}, sort_keys=True)),
                ]
            )
            count += 1
        content = render_csv(list(COLUMNS), rows_out, bom=False)
        if output:
            path = Path(str(output))
            try:
                with path.open("xb") as handle:
                    handle.write(content)
            except FileExistsError as exc:
                raise CommandError(f"export_audit: refusing to overwrite {path}") from exc
            except OSError as exc:
                raise CommandError(
                    f"export_audit: cannot write output file: {type(exc).__name__}"
                ) from exc
            self.stdout.write(
                self.style.SUCCESS(
                    f"export_audit: {count} audit row(s) before {_iso(cutoff)} written"
                )
            )
            return
        self.stdout.write(content.decode("utf-8"), ending="")
