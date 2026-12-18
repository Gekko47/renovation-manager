"""Schedule CSV rendering (S19, ADR 0024).

Delegates CSV writing to ``apps.core.csv_writer`` (the only shared CSV writer
helper) while keeping schedule-specific numeric/price column handling here.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Any

from apps.core.csv_writer import render_csv as _core_render_csv

SCHEDULE_CSV_COLUMNS = [
    "revision",
    "issued_on",
    "room",
    "category",
    "requirement",
    "reference_photo_id",
    "manufacturer",
    "model",
    "sku",
    "barcode",
    "colour",
    "finish",
    "dimensions",
    "supplier",
    "branch",
    "supplier_sku",
    "quantity",
    "unit",
    "unit_price",
    "tax_basis",
    "line_total",
    "currency",
    "lead_time_days",
    "installation_notes",
    "technical_notes",
    "requirement_status",
]

PRICE_COLUMNS = {"unit_price", "tax_basis", "line_total", "currency"}


def _decimal_cell(value: Any) -> Any:
    """Render snapshot numeric strings as Decimal so csv_safe ignores them."""
    if value is None or value == "":
        return ""
    if isinstance(value, (int, Decimal)):
        return value
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError):
        return value


def render_csv(header: list[str], rows: list[list[Any]]) -> bytes:
    """UTF-8 BOM, comma separated; header cells are trusted constants."""
    return _core_render_csv(header, rows, bom=True)


def schedule_csv_bytes(snapshot: dict[str, Any]) -> bytes:
    revision = snapshot["revision"]
    include_prices = bool(snapshot.get("include_prices"))
    rows: list[list[Any]] = []
    for row in snapshot["rows"]:
        cells: list[Any] = []
        for column in SCHEDULE_CSV_COLUMNS:
            if column == "revision":
                cells.append(int(revision["number"]))
            elif column == "issued_on":
                cells.append(str(revision["issued_at"])[:10])
            elif column in PRICE_COLUMNS and not include_prices:
                cells.append("")
            elif column in ("quantity", "unit_price", "line_total"):
                cells.append(_decimal_cell(row.get(column)))
            elif column == "lead_time_days":
                value = row.get("lead_time_days")
                cells.append(value if value is not None else "")
            else:
                cells.append(row.get(column, ""))
        rows.append(cells)
    return render_csv(SCHEDULE_CSV_COLUMNS, rows)
