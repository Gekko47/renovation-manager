"""Append-only audit log (plan 4.2/4.5). project_id has no FK by design."""

from django.conf import settings
from django.db import models

from apps.core.models import TimestampedModel


class AuditEvent(TimestampedModel):
    project_id = models.UUIDField(db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="audit_events",
    )
    event_type = models.CharField(max_length=64)
    target_type = models.CharField(max_length=64, blank=True, default="")
    target_id = models.UUIDField(null=True, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    request_id = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        app_label = "audit"
        indexes = [
            models.Index(fields=["project_id", "created_at"]),
            models.Index(fields=["project_id", "event_type"]),
        ]

    def __str__(self) -> str:
        return f"{self.event_type}:{self.target_type}:{self.target_id}"
