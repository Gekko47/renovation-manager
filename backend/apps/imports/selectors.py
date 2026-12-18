"""Imports read queries incl. visible_to(member) (ADR 0027)."""

from typing import Any

from django.db.models import QuerySet

from apps.imports.models import ImportJob


def visible_to(member: Any) -> QuerySet[ImportJob]:
    """Internal members only; external roles fail closed (no import results)."""
    if getattr(member, "is_external", True):
        return ImportJob.objects.none()
    return ImportJob.objects.filter(
        project_id=member.project_id, redacted_at__isnull=True
    ).select_related("project", "requested_by")
