"""Photos waiting to be sorted into items and alternatives (ADR 0070)."""

from django.conf import settings
from django.db import models

from apps.projects.models import ProjectOwnedModel


class SortStatus(models.TextChoices):
    WAITING = "waiting", "Waiting to be read"
    READ = "read", "Read"
    FAILED = "failed", "Could not be read"
    DONE = "done", "Sorted"


class SortPhoto(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="sort_photos"
    )
    asset = models.OneToOneField(
        "media.MediaAsset", on_delete=models.CASCADE, related_name="sort_photo"
    )
    added_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="sort_photos"
    )
    # Chosen while adding: the room, the store, and the item that was being looked for.
    room = models.ForeignKey(
        "requirements.Room", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    supplier = models.ForeignKey(
        "suppliers.Supplier", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    requirement = models.ForeignKey(
        "requirements.Requirement",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )
    taken_at = models.DateTimeField()
    status = models.CharField(max_length=16, choices=SortStatus.choices, default=SortStatus.WAITING)
    # What each label on the photo says: recognised values only, never the text.
    products = models.JSONField(default=list, blank=True)
    # Earlier photo id -> how many points agree, and how much closer this one is.
    matches = models.JSONField(default=dict, blank=True)
    # Positions in ``products`` that already became an alternative.
    placed = models.JSONField(default=list, blank=True)
    redacted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        app_label = "sorting"
        ordering = ["taken_at", "created_at"]
        indexes = [models.Index(fields=["project", "status"])]

    def __str__(self) -> str:
        return f"sort:{self.status}:{self.pk}"
