"""Project read queries incl. visible_to(member) (plan 3.3/5.3)."""

from typing import Any
from uuid import UUID

from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.projects.capabilities import has_capability
from apps.projects.models import (
    EXTERNAL_ROLES,
    INTERNAL_ROLES,
    Invitation,
    Membership,
    Project,
    ProjectStatus,
)


def _open_to_member() -> Q:
    """Archiving a project closes it to builders and viewers (ADR 0067).

    Their membership is kept, so restoring the project lets them back in.
    """
    return ~Q(project__status=ProjectStatus.ARCHIVED, role__in=EXTERNAL_ROLES)


def has_no_internal_membership(user: Any) -> bool:
    """True when the user is a guest everywhere (shorter session limit)."""
    now = timezone.now()
    return (
        not Membership.objects.filter(user=user, revoked_at__isnull=True, role__in=INTERNAL_ROLES)
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .exists()
    )


def active_membership(user: Any, project_id: UUID) -> Membership | None:
    """The one gate for project access; ``None`` always becomes a 404."""
    return active_memberships(user).filter(project_id=project_id).first()


def active_memberships(user: Any) -> QuerySet[Membership]:
    now = timezone.now()
    return (
        Membership.objects.filter(user=user, revoked_at__isnull=True)
        .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
        .filter(_open_to_member())
    )


def may_still(user: Any, project: Project, capability: str) -> bool:
    """For workers: may the person who asked still do this, now?"""
    if project.is_archived or not user.is_active or user.anonymised_at is not None:
        return False
    member = active_membership(user, project.id)
    return member is not None and has_capability(member, capability)


def projects_for_user(user: Any) -> QuerySet[Project]:
    return Project.objects.filter(id__in=active_memberships(user).values("project_id")).order_by(
        "-created_at"
    )


def visible_to(member: Any, model: type[Any] | None = None) -> QuerySet[Any]:
    """Queryset for `model` visible to `member` (defaults to Membership)."""
    target = model or Membership
    if target is Project:
        return Project.objects.filter(id=member.project_id)
    if target is Invitation:
        return Invitation.objects.filter(project_id=member.project_id).order_by("-created_at")
    return Membership.objects.filter(project_id=member.project_id).order_by("created_at")
