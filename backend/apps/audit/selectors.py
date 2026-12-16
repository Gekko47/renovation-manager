"""Audit read queries. Duck-typed member (project_id) avoids importing projects."""

from typing import Any

from django.db.models import QuerySet

from apps.audit.models import AuditEvent


def visible_to(member: Any) -> QuerySet[AuditEvent]:
    return (
        AuditEvent.objects.filter(project_id=member.project_id)
        .select_related("actor")
        .order_by("-created_at")
    )
