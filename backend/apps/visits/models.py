"""Visits models (plan 4.1, layer 7, ADR 0020)."""

from django.conf import settings
from django.db import models

from apps.projects.models import ArchivableModel, ProjectOwnedModel


class SupplierVisit(ProjectOwnedModel, ArchivableModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="supplier_visits"
    )
    supplier = models.ForeignKey(
        "suppliers.Supplier", on_delete=models.PROTECT, related_name="visits"
    )
    branch = models.ForeignKey(
        "suppliers.SupplierBranch",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="visits",
    )
    visited_on = models.DateField()
    visited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="supplier_visits"
    )
    internal_notes = models.TextField(blank=True, default="")
    requirements = models.ManyToManyField(
        "requirements.Requirement", blank=True, related_name="supplier_visits"
    )
    options = models.ManyToManyField(
        "products.ProductOption", blank=True, related_name="supplier_visits"
    )

    class Meta:
        app_label = "visits"
        ordering = ["-visited_on", "-created_at"]
        indexes = [
            models.Index(fields=["project", "visited_on"]),
            models.Index(fields=["project", "supplier"]),
        ]

    def __str__(self) -> str:
        return f"visit@{self.visited_on}"


class VisitAction(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="visit_actions"
    )
    visit = models.ForeignKey(SupplierVisit, on_delete=models.CASCADE, related_name="actions")
    description = models.TextField()
    due_on = models.DateField()
    completed_at = models.DateTimeField(null=True, blank=True)
    completed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="completed_visit_actions",
    )

    class Meta:
        app_label = "visits"
        ordering = ["due_on", "created_at"]
        indexes = [models.Index(fields=["project", "visit"])]

    def __str__(self) -> str:
        return self.description[:80]
