"""Comment read queries incl. visible_to(member) (plan 5.2, ADR 0021 M1/M8)."""

from typing import Any

from django.db.models import Q, QuerySet

from apps.comments.models import Comment
from apps.requirements import workflow as req_workflow


def _requirement_external_q(prefix: str = "") -> Q:
    ext = list(req_workflow.EXTERNAL_VISIBLE)
    return Q(
        **{
            f"{prefix}requirement__archived_at__isnull": True,
            f"{prefix}requirement__status__in": ext,
        }
    ) | Q(
        **{
            f"{prefix}requirement__archived_at__isnull": True,
            f"{prefix}requirement__status": "on_hold",
            f"{prefix}requirement__status_before_pause__in": ext,
        }
    )


def _option_external_q() -> Q:
    ext = list(req_workflow.EXTERNAL_VISIBLE)
    return Q(
        option__archived_at__isnull=True,
        option__is_draft=False,
        option__status="approved",
        option__requirement__isnull=False,
        option__requirement__archived_at__isnull=True,
        option__requirement__status__in=ext,
    ) | Q(
        option__archived_at__isnull=True,
        option__is_draft=False,
        option__status="approved",
        option__requirement__isnull=False,
        option__requirement__archived_at__isnull=True,
        option__requirement__status="on_hold",
        option__requirement__status_before_pause__in=ext,
    )


def visible_to(
    member: Any,
    requirement_id: Any = None,
    option_id: Any = None,
) -> QuerySet[Any]:
    qs: QuerySet[Any] = Comment.objects.filter(project_id=member.project_id)
    if requirement_id is not None:
        qs = qs.filter(requirement_id=requirement_id)
    if option_id is not None:
        qs = qs.filter(option_id=option_id)
    if member.is_external:
        qs = qs.filter(visibility="shared").filter(
            Q(requirement__isnull=False) & _requirement_external_q()
            | Q(option__isnull=False) & _option_external_q()
        )
    return qs.select_related("author", "requirement", "option").order_by("created_at")


def for_requirement(member: Any, requirement: Any) -> QuerySet[Any]:
    """Comments on the requirement plus comments on its options (timeline)."""
    qs: QuerySet[Any] = Comment.objects.filter(project_id=member.project_id).filter(
        Q(requirement_id=requirement.id) | Q(option__requirement_id=requirement.id)
    )
    if member.is_external:
        qs = qs.filter(visibility="shared")
    return qs.select_related("author", "requirement", "option").order_by("created_at")
