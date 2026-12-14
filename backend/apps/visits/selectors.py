"""Visit read queries incl. visible_to(member) (plan 5.2, ADR 0020)."""

from typing import Any

from django.db.models import QuerySet

from apps.visits.models import SupplierVisit, VisitAction


def visible_to(member: Any, model: type[Any] | None = None, visit_id: Any = None) -> QuerySet[Any]:
    target = model or SupplierVisit
    if target is VisitAction:
        qs: QuerySet[Any] = VisitAction.objects.filter(project_id=member.project_id)
        if visit_id is not None:
            qs = qs.filter(visit_id=visit_id)
        if member.is_external:
            # Defence in depth: visits are internal-only (ADR 0020 §1); the
            # capability check fires first (403), this keeps the queryset
            # empty even if a caller bypasses it.
            qs = qs.none()
        return qs.select_related("visit", "completed_by").order_by("due_on", "created_at")
    qs = SupplierVisit.objects.filter(project_id=member.project_id)
    if member.is_external:
        qs = qs.none()
    return (
        qs.select_related("supplier", "branch", "visited_by")
        .prefetch_related("requirements", "options")
        .order_by("-visited_on", "-created_at")
    )
