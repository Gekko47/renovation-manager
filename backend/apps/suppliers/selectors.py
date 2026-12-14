"""Supplier read queries incl. visible_to(member) (plan 5.2, ADR 0018)."""

from typing import Any

from django.db.models import QuerySet

from apps.suppliers.models import Supplier, SupplierBranch


def visible_to(
    member: Any, model: type[Any] | None = None, supplier_id: Any = None
) -> QuerySet[Any]:
    target = model or Supplier
    if target is SupplierBranch:
        # Branches of archived suppliers are excluded (ADR 0018 ADR-3):
        # archiving a supplier hides its still-active branches; restoring
        # the supplier re-exposes them. External members also never see
        # archived branches (defence in depth; capability check fires first).
        qs: QuerySet[Any] = SupplierBranch.objects.filter(
            project_id=member.project_id, supplier__archived_at__isnull=True
        )
        if supplier_id is not None:
            qs = qs.filter(supplier_id=supplier_id)
        if member.is_external:
            qs = qs.filter(archived_at__isnull=True)
        return qs.select_related("supplier").order_by("name")
    qs = Supplier.objects.filter(project_id=member.project_id)
    if member.is_external:
        qs = qs.filter(archived_at__isnull=True)
    return qs.order_by("name")
