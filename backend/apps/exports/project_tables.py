"""What a full project export contains (decision D6, ADR 0067).

One CSV file per table, columns listed by hand. ``test_project_export`` fails when
a project-owned model is neither here nor in ``NOT_EXPORTED``, so a new table
cannot be forgotten, and a new secret column cannot slip in.
"""

import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from django.apps import apps
from django.core.serializers.json import DjangoJSONEncoder

_DATES = ("created_at", "updated_at")
_ARCHIVED = ("archived_at", *_DATES)


@dataclass(frozen=True)
class Table:
    file: str
    model: str
    # A dotted name follows a relation: "room.name" becomes column "room_name".
    columns: tuple[str, ...]
    project_lookup: str = "project_id"


TABLES: tuple[Table, ...] = (
    Table(
        "project.csv",
        "projects.Project",
        (
            "id",
            "name",
            "description",
            "address",
            "currency",
            "price_basis",
            "default_tax_rate",
            "timezone",
            "status",
            "created_by.display_name",
            *_DATES,
        ),
        project_lookup="id",
    ),
    Table(
        "members.csv",
        "projects.Membership",
        (
            "id",
            "user.display_name",
            "user.email",
            "role",
            "can_approve",
            "can_view_prices",
            "can_view_budget",
            "can_view_orders",
            "require_mfa",
            "expires_at",
            "revoked_at",
            "created_at",
        ),
    ),
    Table(
        "categories.csv",
        "requirements.Category",
        ("id", "name", "sort_order", *_ARCHIVED),
    ),
    Table(
        "rooms.csv",
        "requirements.Room",
        (
            "id",
            "name",
            "room_type",
            "level",
            "description",
            "internal_notes",
            "sort_order",
            *_ARCHIVED,
        ),
    ),
    Table(
        "items.csv",
        "requirements.Requirement",
        (
            "id",
            "name",
            "room_id",
            "room.name",
            "category_id",
            "category.name",
            "status",
            "quantity",
            "unit",
            "priority",
            "estimated_unit_cost",
            "needed_by",
            "allow_multiple_selections",
            "description",
            "installation_notes",
            "technical_notes",
            "internal_notes",
            *_ARCHIVED,
        ),
    ),
    Table(
        "item_history.csv",
        "requirements.RequirementStatusEvent",
        (
            "id",
            "requirement_id",
            "requirement.name",
            "from_status",
            "to_status",
            "reason",
            "actor.display_name",
            "created_at",
        ),
    ),
    Table(
        "alternatives.csv",
        "products.ProductOption",
        (
            "id",
            "name",
            "requirement_id",
            "requirement.name",
            "is_draft",
            "status",
            "rejection_reason",
            "manufacturer",
            "model_number",
            "sku",
            "barcode",
            "range_name",
            "variant",
            "style",
            "colour",
            "colour_code",
            "finish",
            "material",
            "width",
            "height",
            "depth",
            "dimension_unit",
            "specifications",
            "warranty_info",
            "certifications",
            "product_url",
            "description",
            "installation_notes",
            "technical_notes",
            "internal_notes",
            "preferred_offer_id",
            *_ARCHIVED,
        ),
    ),
    Table(
        "alternative_history.csv",
        "products.OptionStatusEvent",
        (
            "id",
            "option_id",
            "option.name",
            "from_status",
            "to_status",
            "reason",
            "actor.display_name",
            "created_at",
        ),
    ),
    Table(
        "offers.csv",
        "products.Offer",
        (
            "id",
            "option_id",
            "option.name",
            "supplier_id",
            "supplier.name",
            "branch_id",
            "branch.name",
            "supplier_sku",
            "availability",
            "lead_time_days",
            "internal_notes",
            *_ARCHIVED,
        ),
    ),
    Table(
        "prices.csv",
        "products.OfferPrice",
        (
            "id",
            "offer_id",
            "amount",
            "currency",
            "tax_basis",
            "tax_rate",
            "captured_on",
            "valid_until",
            "source",
            "source_reference",
            "created_by.display_name",
            "created_at",
        ),
    ),
    Table(
        "stores.csv",
        "suppliers.Supplier",
        (
            "id",
            "name",
            "supplier_type",
            "website",
            "phone",
            "email",
            "internal_notes",
            *_ARCHIVED,
        ),
    ),
    Table(
        "store_branches.csv",
        "suppliers.SupplierBranch",
        (
            "id",
            "supplier_id",
            "supplier.name",
            "name",
            "address",
            "phone",
            "email",
            "internal_notes",
            *_ARCHIVED,
        ),
    ),
    Table(
        "visits.csv",
        "visits.SupplierVisit",
        (
            "id",
            "supplier_id",
            "supplier.name",
            "branch_id",
            "branch.name",
            "visited_on",
            "visited_by.display_name",
            "internal_notes",
            *_ARCHIVED,
        ),
    ),
    Table(
        "visit_items.csv",
        "visits.SupplierVisit.requirements",
        ("suppliervisit_id", "requirement_id", "requirement.name"),
        project_lookup="suppliervisit__project_id",
    ),
    Table(
        "visit_alternatives.csv",
        "visits.SupplierVisit.options",
        ("suppliervisit_id", "productoption_id", "productoption.name"),
        project_lookup="suppliervisit__project_id",
    ),
    Table(
        "visit_follow_ups.csv",
        "visits.VisitAction",
        (
            "id",
            "visit_id",
            "description",
            "due_on",
            "completed_at",
            "completed_by.display_name",
            *_DATES,
        ),
    ),
    Table(
        "decisions.csv",
        "decisions.Decision",
        (
            "id",
            "requirement_id",
            "requirement.name",
            "option_id",
            "option.name",
            "quantity",
            "state",
            "is_exclusive",
            "proposed_by.display_name",
            "proposed_at",
            "decided_by.display_name",
            "decided_at",
            "note",
            "reason",
            "supersedes_id",
        ),
    ),
    Table(
        "comments.csv",
        "comments.Comment",
        (
            "id",
            "requirement_id",
            "option_id",
            "author.display_name",
            "body",
            "visibility",
            "created_at",
        ),
    ),
    Table(
        "orders.csv",
        "purchasing.PurchaseOrder",
        (
            "id",
            "reference",
            "supplier_id",
            "supplier.name",
            "status",
            "ordered_on",
            "expected_on",
            "delivery_charge",
            "actual_total",
            "internal_notes",
            "created_by.display_name",
            *_DATES,
        ),
    ),
    Table(
        "order_lines.csv",
        "purchasing.PurchaseOrderLine",
        (
            "id",
            "order_id",
            "decision_id",
            "requirement_id",
            "requirement.name",
            "offer_id",
            "description",
            "quantity",
            "unit",
            "unit_price",
            "currency",
            "tax_basis",
            "tax_rate",
            "product_snapshot",
            "position",
            *_DATES,
        ),
    ),
    Table(
        "deliveries.csv",
        "purchasing.Delivery",
        ("id", "order_id", "expected_on", "received_on", "status", "notes", *_DATES),
    ),
    Table(
        "delivery_lines.csv",
        "purchasing.DeliveryLine",
        ("id", "delivery_id", "order_line_id", "quantity_expected", "quantity_received", *_DATES),
    ),
    Table(
        "budget.csv",
        "budgets.BudgetAllocation",
        (
            "id",
            "scope",
            "category_id",
            "category.name",
            "room_id",
            "room.name",
            "amount",
            "contingency_amount",
            "notes",
            "updated_by.display_name",
            *_DATES,
        ),
    ),
    Table(
        "schedules.csv",
        "exports.ScheduleRevision",
        (
            "id",
            "number",
            "title",
            "notes",
            "include_prices",
            "shared_with_external",
            "status",
            "snapshot_sha256",
            "issued_by.display_name",
            "issued_at",
        ),
    ),
    Table(
        "file_links.csv",
        "media.AssetLink",
        ("asset_id", "target_type", "target_id", "is_cover", "sort_order"),
    ),
    Table(
        "history.csv",
        "audit.AuditEvent",
        (
            "id",
            "created_at",
            "actor.display_name",
            "event_type",
            "target_type",
            "target_id",
            "metadata",
        ),
    ),
)

# Project-owned models that are left out on purpose.
NOT_EXPORTED = {
    "projects.Invitation": "open invitations and their link secrets",
    "imports.ImportJob": "temporary import results",
    "ocr.OcrResult": "temporary suggestions read from a photo",
    "sorting.SortPhoto": "photos still waiting to be sorted; the images are in files.csv",
    "exports.ProjectExport": "the exports themselves",
    "media.MediaAsset": "written as files.csv together with the images",
}


def table_model(label: str) -> Any:
    """``app.Model``, or ``app.Model.field`` for a many-to-many link table."""
    app_label, model_name, *relation = label.split(".")
    model: Any = apps.get_model(app_label, model_name)
    return getattr(model, relation[0]).through if relation else model


def _cell(value: Any) -> Any:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, (dict, list)):
        return json.dumps(value, cls=DjangoJSONEncoder, ensure_ascii=False) if value else ""
    if hasattr(value, "hex") and not isinstance(value, (str, float)):
        return str(value)
    return value


def _value(row: Any, column: str) -> Any:
    value = row
    for part in column.split("."):
        value = getattr(value, part)
        if value is None:
            break
    return _cell(value)


def header(table: Table) -> list[str]:
    return [column.replace(".", "_") for column in table.columns]


def rows(table: Table, project_id: Any) -> Any:
    related = sorted({c.rsplit(".", 1)[0] for c in table.columns if "." in c})
    queryset = table_model(table.model).objects.filter(**{table.project_lookup: project_id})
    if related:
        queryset = queryset.select_related(*related)
    for row in queryset.order_by("pk").iterator(chunk_size=500):
        yield [_value(row, column) for column in table.columns]
