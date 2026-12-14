"""Requirement read queries incl. visible_to(member) (plan 5.2)."""

from typing import Any

from django.db.models import Q, QuerySet

from apps.requirements import workflow
from apps.requirements.models import Category, Requirement, RequirementStatusEvent, Room


def visible_to(member: Any, model: type[Any] | None = None) -> QuerySet[Any]:
    target = model or Requirement
    if target is Category:
        qs: QuerySet[Any] = Category.objects.filter(project_id=member.project_id)
        if member.is_external:
            qs = qs.filter(archived_at__isnull=True)
        return qs.order_by("sort_order", "name")
    if target is Room:
        qs = Room.objects.filter(project_id=member.project_id)
        if member.is_external:
            qs = qs.filter(archived_at__isnull=True)
        return qs.order_by("sort_order", "name")
    if target is RequirementStatusEvent:
        return RequirementStatusEvent.objects.filter(project_id=member.project_id)
    qs = Requirement.objects.filter(project_id=member.project_id)
    if member.is_external:
        # Archived requirements are invisible to external members (plan 5.2),
        # including on retrieve (F1): internal members may still retrieve an
        # archived requirement to restore it.
        qs = qs.filter(archived_at__isnull=True).filter(
            Q(status__in=list(workflow.EXTERNAL_VISIBLE))
            | Q(status="on_hold", status_before_pause__in=list(workflow.EXTERNAL_VISIBLE))
        )
    return qs.select_related("room", "category")


def history_for(member: Any, requirement: Requirement) -> QuerySet[RequirementStatusEvent]:
    return (
        RequirementStatusEvent.objects.filter(project_id=member.project_id, requirement=requirement)
        .select_related("actor")
        .order_by("created_at")
    )
