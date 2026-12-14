"""Decision read queries incl. visible_to(member) + unified timeline (ADR 0021 B1)."""

from typing import Any

from django.db.models import QuerySet

from apps.comments import selectors as comment_selectors
from apps.decisions.models import Decision
from apps.products.models import OptionStatusEvent
from apps.requirements.models import Requirement, RequirementStatusEvent


def visible_to(member: Any, requirement_id: Any = None) -> QuerySet[Any]:
    qs: QuerySet[Any] = Decision.objects.filter(project_id=member.project_id)
    if requirement_id is not None:
        qs = qs.filter(requirement_id=requirement_id)
    if member.is_external:
        # Decisions are internal-only (plan 5.2); capability fires first (403).
        qs = qs.none()
    return qs.select_related(
        "requirement", "option", "proposed_by", "decided_by", "supersedes"
    ).order_by("-created_at")


def timeline(member: Any, requirement: Requirement) -> list[dict[str, Any]]:
    """Merged created_at-ordered timeline with a ``kind`` discriminator.

    Four bounded queries: requirement status events, option status events,
    decisions, comments (incl. option-comments of this requirement's options).
    """
    project_id = member.project_id
    req_events = list(
        RequirementStatusEvent.objects.filter(project_id=project_id, requirement_id=requirement.id)
        .select_related("actor")
        .order_by("created_at")
    )
    opt_events = list(
        OptionStatusEvent.objects.filter(
            project_id=project_id, option__requirement_id=requirement.id
        )
        .select_related("actor", "option")
        .order_by("created_at")
    )
    decisions = list(
        Decision.objects.filter(project_id=project_id, requirement_id=requirement.id)
        .select_related("proposed_by", "decided_by")
        .order_by("created_at")
    )
    comments = list(comment_selectors.for_requirement(member, requirement))

    items: list[dict[str, Any]] = []
    for event in req_events:
        items.append(
            {
                "kind": "requirement_status",
                "id": event.id,
                "created_at": event.created_at,
                "actor": event.actor_id,
                "from_status": event.from_status,
                "to_status": event.to_status,
                "state": None,
                "requirement": event.requirement_id,
                "option": None,
                "visibility": None,
                "body": None,
                "reason": event.reason or None,
                "decided_by": None,
                "decided_at": None,
            }
        )
    for opt_event in opt_events:
        items.append(
            {
                "kind": "option_status",
                "id": opt_event.id,
                "created_at": opt_event.created_at,
                "actor": opt_event.actor_id,
                "from_status": opt_event.from_status,
                "to_status": opt_event.to_status,
                "state": None,
                "requirement": requirement.id,
                "option": opt_event.option_id,
                "visibility": None,
                "body": None,
                "reason": opt_event.reason or None,
                "decided_by": None,
                "decided_at": None,
            }
        )
    for decision in decisions:
        items.append(
            {
                "kind": "decision",
                "id": decision.id,
                "created_at": decision.created_at,
                "actor": decision.proposed_by_id,
                "from_status": None,
                "to_status": None,
                "state": decision.state,
                "requirement": decision.requirement_id,
                "option": decision.option_id,
                "visibility": None,
                "body": decision.note or None,
                "reason": decision.reason,
                "decided_by": decision.decided_by_id,
                "decided_at": decision.decided_at,
            }
        )
    for comment in comments:
        items.append(
            {
                "kind": "comment",
                "id": comment.id,
                "created_at": comment.created_at,
                "actor": comment.author_id,
                "from_status": None,
                "to_status": None,
                "state": None,
                "requirement": comment.requirement_id,
                "option": comment.option_id,
                "visibility": comment.visibility,
                "body": comment.body,
                "reason": None,
                "decided_by": None,
                "decided_at": None,
            }
        )
    items.sort(key=lambda item: item["created_at"])
    return items
