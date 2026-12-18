"""Imports models (Phase 14, layer 5, ADR 0027). Standalone project-owned job."""

from django.conf import settings
from django.db import models

from apps.projects.models import ProjectOwnedModel


class ImportStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    RUNNING = "running", "Running"
    SUCCEEDED = "succeeded", "Succeeded"
    FAILED = "failed", "Failed"


TERMINAL_STATUSES = (ImportStatus.SUCCEEDED, ImportStatus.FAILED)


class ImportJob(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="import_jobs"
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="import_jobs"
    )
    url = models.CharField(max_length=2048)
    status = models.CharField(
        max_length=16, choices=ImportStatus.choices, default=ImportStatus.PENDING
    )
    result = models.JSONField(default=dict, blank=True)
    error_code = models.CharField(max_length=32, blank=True, default="")
    completed_at = models.DateTimeField(null=True, blank=True)
    # Phase 4B D-32 soft-retention marker: expired terminal jobs are redacted
    # in place and excluded from default selectors; rows are never hard-deleted.
    redacted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        app_label = "imports"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=~models.Q(url=""), name="chk_import_job_url_not_empty"
            ),
        ]
        indexes = [models.Index(fields=["project", "status"])]

    def __str__(self) -> str:
        return f"import:{self.status}:{self.pk}"
