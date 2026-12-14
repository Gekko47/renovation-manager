"""Decisions models (plan 4.2, layer 7 sub-layer, ADR 0021)."""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.projects.models import ProjectOwnedModel


class DecisionState(models.TextChoices):
    PROPOSED = "proposed", "Proposed"
    APPROVED = "approved", "Approved"
    DECLINED = "declined", "Declined"
    SUPERSEDED = "superseded", "Superseded"
    REVOKED = "revoked", "Revoked"


class Decision(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="decisions"
    )
    requirement = models.ForeignKey(
        "requirements.Requirement", on_delete=models.PROTECT, related_name="decisions"
    )
    option = models.ForeignKey(
        "products.ProductOption", on_delete=models.PROTECT, related_name="decisions"
    )
    quantity = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        validators=[MinValueValidator(Decimal("0.001"))],
    )
    state = models.CharField(
        max_length=32, choices=DecisionState.choices, default=DecisionState.PROPOSED
    )
    is_exclusive = models.BooleanField(default=True)
    proposed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="proposed_decisions"
    )
    proposed_at = models.DateTimeField(auto_now_add=True)
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="decided_decisions",
    )
    decided_at = models.DateTimeField(null=True, blank=True)
    note = models.TextField(blank=True, default="")
    reason = models.CharField(max_length=500, null=True, blank=True)
    supersedes = models.ForeignKey(
        "decisions.Decision",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="superseded_by",
    )

    class Meta:
        app_label = "decisions"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["requirement"],
                condition=models.Q(state="approved", is_exclusive=True),
                name="uniq_exclusive_approved_decision_per_requirement",
            ),
            models.UniqueConstraint(
                fields=["requirement", "option"],
                condition=models.Q(state__in=["proposed", "approved"]),
                name="uniq_active_decision_per_requirement_option",
            ),
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0),
                name="chk_decision_quantity_positive",
            ),
        ]
        indexes = [
            models.Index(fields=["project", "requirement"]),
            models.Index(fields=["project", "option"]),
            models.Index(fields=["project", "state"]),
        ]

    def __str__(self) -> str:
        return f"decision:{self.state}:{self.pk}"
