"""Project read queries incl. visible_to(member) (plan 3.3/5.3)."""

from typing import Any
from uuid import UUID

from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.projects.models import Invitation, Membership, Project


def active_membership(user: Any, project_id: UUID) -> Membership | None:
    now = timezone.now()
    return (
        Membership.objects.filter(
            project_id=project_id,
            user=user,
            revoked_at__isnull=True,
        )
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .first()
    )


def projects_for_user(user: Any) -> QuerySet[Project]:
    now = timezone.now()
    return (
        Project.objects.filter(
            memberships__user=user,
            memberships__revoked_at__isnull=True,
        )
        .filter(Q(memberships__expires_at__isnull=True) | Q(memberships__expires_at__gt=now))
        .distinct()
        .order_by("-created_at")
    )


def visible_to(member: Any, model: type[Any] | None = None) -> QuerySet[Any]:
    """Queryset for `model` visible to `member` (defaults to Membership)."""
    target = model or Membership
    if target is Project:
        return Project.objects.filter(id=member.project_id)
    if target is Invitation:
        return Invitation.objects.filter(project_id=member.project_id).order_by("-created_at")
    return Membership.objects.filter(project_id=member.project_id).order_by("created_at")
