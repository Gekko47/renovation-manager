"""Exports read queries incl. visible_to(member) + snapshot builder (ADR 0024)."""

import hashlib
import json
from decimal import Decimal
from typing import Any

from django.db.models import Q, QuerySet

from apps.core.money import line_total as money_line_total
from apps.decisions.models import Decision
from apps.exports.models import ProjectExport, ScheduleRevision
from apps.media.models import AssetLink
from apps.products import selectors as product_selectors
from apps.projects import capabilities as caps_module
from apps.requirements.models import Requirement


def visible_to(member: Any) -> QuerySet[Any]:
    """Internal: all. External: shared only, priced revisions need prices.view."""
    qs = ScheduleRevision.objects.filter(project_id=member.project_id).select_related(
        "issued_by", "csv_asset"
    )
    if member.is_external:
        qs = qs.filter(shared_with_external=True)
        if not caps_module.has_capability(member, "prices.view"):
            qs = qs.filter(include_prices=False)
    return qs.order_by("-number")


def project_exports(member: Any) -> QuerySet[Any]:
    """Owners only; nobody else ever gets a row."""
    if not caps_module.has_capability(member, "project.manage"):
        return ProjectExport.objects.none()
    return (
        ProjectExport.objects.filter(project_id=member.project_id)
        .select_related("requested_by")
        .order_by("-created_at")
    )


def _cover_photo_ids(
    project_id: Any, requirement_ids: list[Any], option_ids: list[Any]
) -> dict[str, str]:
    """Cover asset id per requirement (fallback: per option), as strings."""
    covers: dict[str, str] = {}
    links = (
        AssetLink.objects.filter(project_id=project_id, is_cover=True)
        .filter(
            Q(target_type="requirement", target_id__in=requirement_ids)
            | Q(target_type="product_option", target_id__in=option_ids)
        )
        .values("target_type", "target_id", "asset_id")
    )
    by_req: dict[Any, str] = {}
    by_opt: dict[Any, str] = {}
    for link in links:
        if link["target_type"] == "requirement":
            by_req[link["target_id"]] = str(link["asset_id"])
        elif link["target_type"] == "product_option":
            by_opt[link["target_id"]] = str(link["asset_id"])
    for req_id in requirement_ids:
        if req_id in by_req:
            covers[str(req_id)] = by_req[req_id]
    return covers | {"_by_option": by_opt}  # type: ignore[return-value]


def _dimensions(option: Any) -> str:
    parts = []
    for value in (option.width, option.height, option.depth):
        parts.append(str(value) if value is not None else "")
    if not any(parts):
        return ""
    return "x".join(parts) + f" {option.dimension_unit}"


def build_snapshot_rows(
    project: Any,
    *,
    room_ids: list[str] | None,
    category_ids: list[str] | None,
    include_prices: bool,
) -> list[dict[str, Any]]:
    """Rows from current approved decisions (ADR 0024 BLOCKING-1/MAJOR-1/2)."""
    reqs = Requirement.objects.filter(project_id=project.id, archived_at__isnull=True).exclude(
        status="cancelled"
    )
    if room_ids:
        reqs = reqs.filter(room_id__in=room_ids)
    if category_ids:
        reqs = reqs.filter(category_id__in=category_ids)
    reqs = reqs.select_related("room", "category")
    req_by_id = {r.id: r for r in reqs}
    if not req_by_id:
        return []
    decisions = (
        Decision.objects.filter(
            project_id=project.id, state="approved", requirement_id__in=list(req_by_id.keys())
        )
        .select_related(
            "option",
            "option__preferred_offer",
            "option__preferred_offer__supplier",
            "option__preferred_offer__branch",
        )
        .order_by("created_at")
    )
    decision_list = list(decisions)
    if not decision_list:
        return []
    preferred_ids = [
        d.option.preferred_offer_id
        for d in decision_list
        if d.option.preferred_offer_id is not None
    ]
    prices = product_selectors.current_prices_for_offers(preferred_ids)
    covers = _cover_photo_ids(
        project.id,
        list(req_by_id.keys()),
        [d.option_id for d in decision_list],
    )
    by_option: dict[Any, str] = covers.pop("_by_option", {})  # type: ignore[assignment]
    currency = str(project.currency)
    basis = str(project.price_basis)
    default_rate = Decimal(project.default_tax_rate)
    rows: list[dict[str, Any]] = []
    for decision in decision_list:
        req = req_by_id[decision.requirement_id]
        option = decision.option
        offer = option.preferred_offer if option.preferred_offer_id else None
        row: dict[str, Any] = {
            "room": req.room.name if req.room else "No room",
            "category": req.category.name if req.category else "",
            "requirement": req.name,
            "requirement_status": str(req.status),
            "decision_id": str(decision.id),
            "reference_photo_id": covers.get(str(req.id)) or by_option.get(option.id, ""),
            "manufacturer": option.manufacturer,
            "model": option.model_number,
            "sku": option.sku,
            "barcode": option.barcode,
            "colour": option.colour,
            "finish": option.finish,
            "dimensions": _dimensions(option),
            "supplier": offer.supplier.name if offer else "",
            "branch": offer.branch.name if offer and offer.branch else "",
            "supplier_sku": offer.supplier_sku if offer else "",
            "quantity": str(Decimal(decision.quantity)),
            "unit": str(req.unit),
            "lead_time_days": offer.lead_time_days if offer else None,
            "installation_notes": option.installation_notes,
            "technical_notes": option.technical_notes,
        }
        if include_prices:
            price = prices.get(option.preferred_offer_id) if option.preferred_offer_id else None
            if price is None:
                row["unit_price"] = ""
                row["currency"] = ""
                row["tax_basis"] = ""
                row["tax_rate"] = ""
                row["line_total"] = ""
            else:
                row["unit_price"] = str(Decimal(price.amount))
                row["currency"] = str(price.currency)
                row["tax_basis"] = str(price.tax_basis)
                row["tax_rate"] = str(price.tax_rate) if price.tax_rate is not None else ""
                if str(price.currency) == currency:
                    rate = Decimal(price.tax_rate) if price.tax_rate is not None else default_rate
                    row["line_total"] = str(
                        money_line_total(
                            Decimal(decision.quantity),
                            Decimal(price.amount),
                            str(price.tax_basis),
                            basis,
                            rate,
                        )
                    )
                else:
                    row["line_total"] = ""
        rows.append(row)
    rows.sort(key=lambda r: (r["room"], r["category"], r["requirement"], r["decision_id"]))
    return rows


def snapshot_sha256(project_block: dict[str, Any], rows: list[dict[str, Any]]) -> str:
    """Canonical JSON over rows + project block only (BLOCKING-1)."""
    canonical = json.dumps(
        {"project": project_block, "rows": rows},
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
