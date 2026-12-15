"""Budgets models (plan 4.2, layer 9, ADR 0023). Not archivable, no DELETE."""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.projects.models import ProjectOwnedModel


class BudgetScope(models.TextChoices):
    PROJECT = "project", "Project"
    CATEGORY = "category", "Category"
    ROOM = "room", "Room"


class BudgetAllocation(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="budget_allocations"
    )
    scope = models.CharField(max_length=16, choices=BudgetScope.choices)
    category = models.ForeignKey(
        "requirements.Category",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="budget_allocations",
    )
    room = models.ForeignKey(
        "requirements.Room",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="budget_allocations",
    )
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0"))],
    )
    contingency_amount = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    notes = models.TextField(blank=True, default="")
    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="budget_allocations_updated",
    )

    class Meta:
        app_label = "budgets"
        ordering = ["scope", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["project"],
                condition=models.Q(scope="project"),
                name="uniq_budget_allocation_project",
            ),
            models.UniqueConstraint(
                fields=["project", "category"],
                condition=models.Q(scope="category"),
                name="uniq_budget_allocation_category",
            ),
            models.UniqueConstraint(
                fields=["project", "room"],
                condition=models.Q(scope="room"),
                name="uniq_budget_allocation_room",
            ),
            models.CheckConstraint(
                condition=models.Q(scope__in=["category", "room"])
                | models.Q(category__isnull=True, room__isnull=True),
                name="chk_budget_project_scope_nulls",
            ),
            models.CheckConstraint(
                condition=models.Q(scope__in=["project", "room"])
                | models.Q(
                    category__isnull=False, room__isnull=True, contingency_amount=Decimal("0")
                ),
                name="chk_budget_category_scope",
            ),
            models.CheckConstraint(
                condition=models.Q(scope__in=["project", "category"])
                | models.Q(
                    room__isnull=False, category__isnull=True, contingency_amount=Decimal("0")
                ),
                name="chk_budget_room_scope",
            ),
            models.CheckConstraint(
                condition=models.Q(amount__gte=0), name="chk_budget_amount_nonneg"
            ),
            models.CheckConstraint(
                condition=models.Q(contingency_amount__gte=0),
                name="chk_budget_contingency_nonneg",
            ),
        ]
        indexes = [models.Index(fields=["project", "scope"])]

    def __str__(self) -> str:
        return f"budget:{self.scope}:{self.pk}"
