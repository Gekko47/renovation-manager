"""Text read from a photo (ADR 0056, ADR 0068). Derived data, never a record."""

from django.conf import settings
from django.db import models

from apps.projects.models import ProjectOwnedModel


class OcrTarget(models.TextChoices):
    PRODUCT = "product", "Product label or price tag"
    STORE = "store", "Business card or store sign"


class OcrStatus(models.TextChoices):
    PENDING = "pending", "Pending"
    RUNNING = "running", "Running"
    SUCCEEDED = "succeeded", "Succeeded"
    FAILED = "failed", "Failed"


TERMINAL_STATUSES = (OcrStatus.SUCCEEDED, OcrStatus.FAILED)


class OcrResult(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="ocr_results"
    )
    asset = models.ForeignKey(
        "media.MediaAsset", on_delete=models.CASCADE, related_name="ocr_results"
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="ocr_results"
    )
    target = models.CharField(max_length=16, choices=OcrTarget.choices)
    status = models.CharField(max_length=16, choices=OcrStatus.choices, default=OcrStatus.PENDING)
    # Only what was recognised as a value, never the full text of the photo.
    suggestions = models.JSONField(default=list, blank=True)
    error_code = models.CharField(max_length=32, blank=True, default="")
    completed_at = models.DateTimeField(null=True, blank=True)
    redacted_at = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        app_label = "ocr"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"ocr:{self.status}:{self.pk}"
