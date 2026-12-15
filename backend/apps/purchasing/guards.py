"""Purchasing guard registrations (ADR 0022 A9/A15)."""

from typing import Any

from apps.projects.capabilities import has_capability
from apps.purchasing.models import PurchaseOrderLine


def decision_in_use_guard(decision: Any) -> bool:
    return PurchaseOrderLine.objects.filter(
        decision_id=decision.id,
        order__status__in=["draft", "ordered", "partially_delivered", "delivered"],
    ).exists()


def requirement_archive_guard(requirement: Any) -> str | None:
    if PurchaseOrderLine.objects.filter(
        requirement_id=requirement.id,
        order__status__in=["draft", "ordered", "partially_delivered"],
    ).exists():
        return "Requirement has active purchase order lines."
    return None


def supplier_archive_guard(supplier: Any) -> str | None:
    from apps.purchasing.models import PurchaseOrder

    if PurchaseOrder.objects.filter(
        supplier_id=supplier.id, status__in=["draft", "ordered", "partially_delivered"]
    ).exists():
        return "Supplier has active purchase orders."
    return None


def requirement_transition_guard(requirement: Any, to_status: str) -> str | None:
    if str(requirement.status) == "ordered" and to_status in ("on_hold", "cancelled"):
        if PurchaseOrderLine.objects.filter(
            requirement_id=requirement.id,
            order__status__in=["ordered", "partially_delivered"],
        ).exists():
            return "Requirement has active order lines."
    return None


def purchase_order_visible(member: Any, target: Any) -> bool:
    """Fail-closed external hook: external sees target only with orders.view."""
    if not bool(getattr(member, "is_external", False)):
        return True
    return has_capability(member, "orders.view")
