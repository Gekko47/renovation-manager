"""Purchasing read queries incl. visible_to(member) (ADR 0022)."""

from decimal import Decimal
from typing import Any

from django.db.models import QuerySet, Sum
from django.utils import timezone

from apps.decisions.models import Decision
from apps.products import selectors as product_selectors
from apps.purchasing.models import Delivery, PurchaseOrder, PurchaseOrderLine


def visible_to(member: Any, model: type[Any] | None = None) -> QuerySet[Any]:
    target = model or PurchaseOrder
    if target is Delivery:
        qs: QuerySet[Any] = Delivery.objects.filter(project_id=member.project_id)
        return (
            qs.select_related("order")
            .prefetch_related("lines")
            .order_by("expected_on", "created_at")
        )
    qs = PurchaseOrder.objects.filter(project_id=member.project_id)
    return (
        qs.select_related("project", "supplier", "created_by")
        .prefetch_related("lines", "deliveries__order", "deliveries__lines")
        .order_by("-created_at")
    )


def approved_items(member: Any) -> list[dict[str, Any]]:
    """Approved decisions with remaining qty + price defaults (A11)."""
    decisions = list(
        Decision.objects.filter(project_id=member.project_id, state="approved")
        .select_related("requirement", "option", "option__preferred_offer__supplier")
        .order_by("created_at")
    )
    offer_ids = [
        d.option.preferred_offer_id for d in decisions if d.option.preferred_offer_id is not None
    ]
    prices = product_selectors.current_prices_for_offers(offer_ids)
    # Single aggregate grouped by decision (MINOR-3) instead of a
    # per-decision loop over PurchaseOrderLine quantities.
    ordered_by_decision: dict[Any, Decimal] = {}
    if decisions:
        rows = (
            PurchaseOrderLine.objects.filter(
                decision_id__in=[d.id for d in decisions],
                order__status__in=["draft", "ordered", "partially_delivered", "delivered"],
            )
            .values("decision_id")
            .annotate(total=Sum("quantity"))
        )
        for row in rows:
            ordered_by_decision[row["decision_id"]] = Decimal(row["total"] or 0)
    items: list[dict[str, Any]] = []
    for decision in decisions:
        ordered = ordered_by_decision.get(decision.id, Decimal("0"))
        remaining = Decimal(decision.quantity) - ordered
        if remaining <= 0:
            continue
        offer = decision.option.preferred_offer
        price = prices.get(decision.option.preferred_offer_id)
        items.append(
            {
                "decision": decision.id,
                "requirement": decision.requirement_id,
                "requirement_name": decision.requirement.name,
                "option": decision.option_id,
                "option_name": decision.option.name,
                "quantity": decision.quantity,
                "remaining_quantity": remaining,
                "unit": decision.requirement.unit,
                "offer": decision.option.preferred_offer_id,
                "supplier": offer.supplier_id if offer else None,
                "supplier_name": offer.supplier.name if offer else None,
                "unit_price": price.amount if price else None,
                "currency": price.currency if price else None,
                "tax_basis": price.tax_basis if price else None,
                "tax_rate": price.tax_rate if price else None,
                "unpriced": price is None,
            }
        )
    return items


def upcoming_deliveries(member: Any) -> QuerySet[Any]:
    """Scheduled deliveries expected today or later (A13)."""
    return (
        Delivery.objects.filter(
            project_id=member.project_id, status="scheduled", expected_on__gte=timezone.localdate()
        )
        .select_related("order")
        .prefetch_related("lines")
        .order_by("expected_on", "created_at")
    )
