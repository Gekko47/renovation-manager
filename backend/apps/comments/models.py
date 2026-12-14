"""Comments models (plan 4.2, layer 7 sub-layer, ADR 0021)."""

from django.conf import settings
from django.db import models

from apps.projects.models import ProjectOwnedModel


class CommentVisibility(models.TextChoices):
    INTERNAL = "internal", "Internal"
    SHARED = "shared", "Shared"


class Comment(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="comments"
    )
    requirement = models.ForeignKey(
        "requirements.Requirement",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="comments",
    )
    option = models.ForeignKey(
        "products.ProductOption",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="comments",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="comments"
    )
    body = models.TextField()
    visibility = models.CharField(
        max_length=16, choices=CommentVisibility.choices, default=CommentVisibility.INTERNAL
    )

    class Meta:
        app_label = "comments"
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(requirement__isnull=False, option__isnull=True)
                    | models.Q(requirement__isnull=True, option__isnull=False)
                ),
                name="chk_comment_exactly_one_target",
            )
        ]
        indexes = [
            models.Index(fields=["project", "requirement"]),
            models.Index(fields=["project", "option"]),
        ]

    def __str__(self) -> str:
        return f"comment:{self.visibility}:{self.pk}"
