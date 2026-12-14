"""Suppliers models (plan 4.2, ADR 0018)."""

from django.db import models

from apps.projects.models import ArchivableModel, ProjectOwnedModel


class SupplierType(models.TextChoices):
    RETAILER = "retailer", "Retailer"
    MANUFACTURER = "manufacturer", "Manufacturer"
    TRADE_SUPPLIER = "trade_supplier", "Trade supplier"
    SHOWROOM = "showroom", "Showroom"
    OTHER = "other", "Other"


class Supplier(ProjectOwnedModel, ArchivableModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="suppliers"
    )
    name = models.CharField(max_length=200)
    supplier_type = models.CharField(
        max_length=32, choices=SupplierType.choices, default=SupplierType.OTHER
    )
    website = models.URLField(max_length=500, blank=True, default="")
    phone = models.CharField(max_length=40, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    internal_notes = models.TextField(blank=True, default="")

    class Meta:
        app_label = "suppliers"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class SupplierBranch(ProjectOwnedModel, ArchivableModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="supplier_branches"
    )
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="branches")
    name = models.CharField(max_length=200)
    address = models.TextField(blank=True, default="")
    phone = models.CharField(max_length=40, blank=True, default="")
    email = models.EmailField(blank=True, default="")
    internal_notes = models.TextField(blank=True, default="")

    class Meta:
        app_label = "suppliers"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name
