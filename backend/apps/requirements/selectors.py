"""Requirement read queries incl. visible_to(member) (plan 5.2)."""

from typing import Any

from django.apps import apps
from django.db.models import Count, Q, QuerySet

from apps.requirements import workflow
from apps.requirements.models import Category, Requirement, RequirementStatusEvent, Room


def _annotate_option_counts(qs: QuerySet[Any], member: Any) -> QuerySet[Any]:
    """option_counts by status (ADR 0019 B3): guarded lazy app-registry
    lookup — requirements (layer 5) never imports products (layer 6).
    One annotated query; drafts/archived excluded; external approved-only.
    """
    try:
        apps.get_model("products", "ProductOption")
    except LookupError:
        return qs
    base = Q(
        product_options__archived_at__isnull=True,
        product_options__is_draft=False,
    )
    if member.is_external:
        base &= Q(product_options__status="approved")
    annotated: QuerySet[Any] = qs.annotate(
        option_counts_candidate=Count(
            "product_options", filter=base & Q(product_options__status="candidate"), distinct=True
        ),
        option_counts_shortlisted=Count(
            "product_options",
            filter=base & Q(product_options__status="shortlisted"),
            distinct=True,
        ),
        option_counts_rejected=Count(
            "product_options", filter=base & Q(product_options__status="rejected"), distinct=True
        ),
        option_counts_approved=Count(
            "product_options", filter=base & Q(product_options__status="approved"), distinct=True
        ),
    )
    return annotated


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
    return _annotate_option_counts(qs.select_related("room", "category"), member)


def history_for(member: Any, requirement: Requirement) -> QuerySet[RequirementStatusEvent]:
    return (
        RequirementStatusEvent.objects.filter(project_id=member.project_id, requirement=requirement)
        .select_related("actor")
        .order_by("created_at")
    )
