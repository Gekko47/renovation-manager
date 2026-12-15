"""Live-data report row builders (ADR 0024 MAJOR-3). Rows are lists of cells:
strings go through csv_safe at render time; Decimal/int cells stay numeric.
"""

from decimal import Decimal
from typing import Any

from apps.budgets import selectors as budget_selectors
from apps.products import selectors as product_selectors
from apps.requirements.models import Requirement

BUDGET_SUMMARY_HEADER = [
    "scope",
    "category_name",
    "room_name",
    "planned",
    "estimated",
    "approved",
    "committed",
    "actual",
    "forecast",
    "remaining",
    "remaining_after_contingency",
    "contingency_amount",
    "unallocated",
    "currency",
    "price_basis",
    "unpriced_requirements",
    "foreign_currency_prices",
]

REQUIREMENTS_HEADER = [
    "name",
    "room",
    "category",
    "status",
    "quantity",
    "unit",
    "priority",
    "estimated_unit_cost",
    "needed_by",
    "description",
    "installation_notes",
    "technical_notes",
]

COMPARISON_HEADER = [
    "requirement",
    "option_name",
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
    "lead_time_days",
    "availability",
    "unit_price",
    "currency",
    "tax_basis",
    "tax_rate",
    "converted_unit_price",
    "line_total",
    "unpriced",
    "status",
]


def _dec(value: Any) -> Any:
    return Decimal(value) if value is not None else ""


def budget_summary_rows(member: Any, project: Any) -> list[list[Any]]:
    summary = budget_selectors.budget_summary(member, project)
    rows: list[list[Any]] = []
    all_rows = [summary["project"], *summary["categories"], *summary["rooms"]]
    for row in all_rows:
        rows.append(
            [
                str(row["scope"]),
                row["category_name"] or "",
                row["room_name"] or "",
                _dec(row["planned"]),
                _dec(row["estimated"]),
                _dec(row["approved"]),
                _dec(row["committed"]),
                _dec(row["actual"]),
                _dec(row["forecast"]),
                _dec(row["remaining"]),
                _dec(row["remaining_after_contingency"]),
                _dec(row["contingency_amount"]),
                _dec(row["unallocated"]),
                str(summary["currency"]),
                str(summary["price_basis"]),
                int(summary["unpriced_requirements"]),
                int(summary["foreign_currency_prices"]),
            ]
        )
    return rows


def requirements_rows(project: Any) -> list[list[Any]]:
    reqs = (
        Requirement.objects.filter(project_id=project.id, archived_at__isnull=True)
        .select_related("room", "category")
        .order_by("category__sort_order", "category__name", "name", "created_at")
    )
    rows: list[list[Any]] = []
    for req in reqs:
        rows.append(
            [
                req.name,
                req.room.name if req.room else "",
                req.category.name if req.category else "",
                str(req.status),
                Decimal(req.quantity),
                str(req.unit),
                str(req.priority),
                _dec(req.estimated_unit_cost),
                req.needed_by.isoformat() if req.needed_by else "",
                req.description,
                req.installation_notes,
                req.technical_notes,
            ]
        )
    return rows


def _dimensions(option: Any) -> str:
    parts = [str(v) if v is not None else "" for v in (option.width, option.height, option.depth)]
    if not any(parts):
        return ""
    return "x".join(parts) + f" {option.dimension_unit}"


def comparison_rows(member: Any, project: Any, requirement: Any) -> list[list[Any]]:
    data = product_selectors.comparison(member, project, requirement)
    rows: list[list[Any]] = []
    for entry in data["options"]:
        option = entry["option"]
        price = entry["price"] or {}
        supplier = entry["supplier"] or {}
        branch = entry["branch"] or {}
        offer = option.preferred_offer if option.preferred_offer_id else None
        rows.append(
            [
                requirement.name,
                option.name,
                option.manufacturer,
                option.model_number,
                option.sku,
                option.barcode,
                option.colour,
                option.finish,
                _dimensions(option),
                supplier.get("name", ""),
                branch.get("name", ""),
                offer.supplier_sku if offer else "",
                offer.lead_time_days if offer and offer.lead_time_days is not None else "",
                str(offer.availability) if offer else "",
                _dec(price.get("amount")),
                str(price.get("currency") or ""),
                str(price.get("tax_basis") or ""),
                _dec(price.get("tax_rate")),
                _dec(entry["converted_unit_price"]),
                _dec(entry["line_total"]),
                "true" if entry["unpriced"] else "false",
                str(option.status),
            ]
        )
    return rows
