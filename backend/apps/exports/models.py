"""Exports models (plan 4.2, layer 10, ADR 0024). No archive, no DELETE."""

from django.conf import settings
from django.db import models

from apps.exports.workflow import ExportStatus, RevisionStatus
from apps.projects.models import ProjectOwnedModel


class ScheduleRevision(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="schedule_revisions"
    )
    number = models.PositiveIntegerField()
    title = models.CharField(max_length=200)
    notes = models.TextField(blank=True, default="")
    # JSON: optional room_ids / category_ids (absent != empty, ADR 0024).
    scope_filter = models.JSONField(default=dict, blank=True)
    include_prices = models.BooleanField(default=False)
    shared_with_external = models.BooleanField(default=False)
    status = models.CharField(
        max_length=16, choices=RevisionStatus.choices, default=RevisionStatus.GENERATING
    )
    snapshot = models.JSONField(default=dict, blank=True)
    snapshot_sha256 = models.CharField(max_length=64, blank=True, default="")
    # Phase 1A legacy expand/contract (ADR 0042): retained nullable for one
    # release, never written or serialized; RemoveField is scheduled for the
    # release after one deployed release.
    pdf_asset = models.ForeignKey(
        "media.MediaAsset",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="schedule_revision_pdfs",
    )
    csv_asset = models.ForeignKey(
        "media.MediaAsset",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="schedule_revision_csvs",
    )
    generation_error = models.CharField(max_length=64, blank=True, default="")
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="issued_revisions"
    )
    issued_at = models.DateTimeField()

    class Meta:
        app_label = "exports"
        ordering = ["-number"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "number"], name="uniq_revision_number_per_project"
            ),
            models.CheckConstraint(
                condition=models.Q(number__gte=1), name="chk_revision_number_positive"
            ),
        ]
        indexes = [models.Index(fields=["project", "status"])]

    def __str__(self) -> str:
        return f"schedule-rev{self.number}:{self.pk}"


class ProjectExport(ProjectOwnedModel):
    """One zip file with everything in a project (ADR 0067).

    The file is a copy that can always be made again, so it is removed after a
    few days; the row stays as a record of who asked for it.
    """

    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="exports"
    )
    status = models.CharField(
        max_length=16, choices=ExportStatus.choices, default=ExportStatus.GENERATING
    )
    error_code = models.CharField(max_length=32, blank=True, default="")
    storage_key = models.CharField(max_length=512, blank=True, default="")
    size_bytes = models.PositiveBigIntegerField(default=0)
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="project_exports"
    )
    ready_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        app_label = "exports"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["project"],
                condition=models.Q(status="generating"),
                name="uniq_running_export_per_project",
            )
        ]

    def __str__(self) -> str:
        return f"project-export:{self.pk}"
