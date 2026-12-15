"""Purchasing models (plan 4.2, layer 8, ADR 0022). Not archivable."""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from apps.projects.models import PriceBasis, ProjectOwnedModel
from apps.requirements.models import Unit


class PurchaseOrderStatus(models.TextChoices):
    DRAFT = "draft", "Draft"
    ORDERED = "ordered", "Ordered"
    PARTIALLY_DELIVERED = "partially_delivered", "Partially delivered"
    DELIVERED = "delivered", "Delivered"
    CANCELLED = "cancelled", "Cancelled"


class DeliveryStatus(models.TextChoices):
    SCHEDULED = "scheduled", "Scheduled"
    RECEIVED = "received", "Received"
    CANCELLED = "cancelled", "Cancelled"


class PurchaseOrder(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="purchase_orders"
    )
    supplier = models.ForeignKey(
        "suppliers.Supplier", on_delete=models.PROTECT, related_name="purchase_orders"
    )
    reference = models.CharField(max_length=32)
    status = models.CharField(
        max_length=32, choices=PurchaseOrderStatus.choices, default=PurchaseOrderStatus.DRAFT
    )
    ordered_on = models.DateField(null=True, blank=True)
    expected_on = models.DateField(null=True, blank=True)
    delivery_charge = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        default=Decimal("0"),
        validators=[MinValueValidator(Decimal("0"))],
    )
    actual_total = models.DecimalField(
        max_digits=14,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    internal_notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="purchase_orders"
    )

    class Meta:
        app_label = "purchasing"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["project", "reference"], name="uniq_po_reference_per_project"
            ),
            models.CheckConstraint(
                condition=models.Q(delivery_charge__gte=0), name="chk_po_delivery_charge_nonneg"
            ),
            models.CheckConstraint(
                condition=models.Q(actual_total__isnull=True) | models.Q(actual_total__gte=0),
                name="chk_po_actual_total_nonneg",
            ),
        ]
        indexes = [models.Index(fields=["project", "status"])]

    def __str__(self) -> str:
        return self.reference


class PurchaseOrderLine(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="purchase_order_lines"
    )
    order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="lines")
    decision = models.ForeignKey(
        "decisions.Decision", on_delete=models.PROTECT, related_name="purchase_order_lines"
    )
    requirement = models.ForeignKey(
        "requirements.Requirement", on_delete=models.PROTECT, related_name="purchase_order_lines"
    )
    offer = models.ForeignKey(
        "products.Offer", null=True, blank=True, on_delete=models.PROTECT, related_name="po_lines"
    )
    description = models.CharField(max_length=200, blank=True, default="")
    quantity = models.DecimalField(
        max_digits=12, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))]
    )
    unit = models.CharField(max_length=32, choices=Unit.choices, default=Unit.EACH)
    unit_price = models.DecimalField(
        max_digits=12, decimal_places=4, validators=[MinValueValidator(Decimal("0"))]
    )
    currency = models.CharField(max_length=3)
    tax_basis = models.CharField(max_length=16, choices=PriceBasis.choices)
    tax_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    product_snapshot = models.JSONField(default=dict, blank=True)
    position = models.IntegerField(default=0)

    class Meta:
        app_label = "purchasing"
        ordering = ["position", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(quantity__gt=0), name="chk_pol_quantity_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(unit_price__gte=0), name="chk_pol_unit_price_nonneg"
            ),
        ]
        indexes = [models.Index(fields=["project", "decision"])]

    def __str__(self) -> str:
        return f"line:{self.pk}"


class Delivery(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="deliveries"
    )
    order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="deliveries")
    expected_on = models.DateField()
    received_on = models.DateField(null=True, blank=True)
    status = models.CharField(
        max_length=16, choices=DeliveryStatus.choices, default=DeliveryStatus.SCHEDULED
    )
    notes = models.TextField(blank=True, default="")

    class Meta:
        app_label = "purchasing"
        ordering = ["expected_on", "created_at"]
        indexes = [models.Index(fields=["project", "status", "expected_on"])]

    def __str__(self) -> str:
        return f"delivery:{self.pk}"


class DeliveryLine(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="delivery_lines"
    )
    delivery = models.ForeignKey(Delivery, on_delete=models.CASCADE, related_name="lines")
    order_line = models.ForeignKey(
        PurchaseOrderLine, on_delete=models.CASCADE, related_name="delivery_lines"
    )
    quantity_expected = models.DecimalField(
        max_digits=12, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))]
    )
    quantity_received = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0.001"))],
    )

    class Meta:
        app_label = "purchasing"
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["delivery", "order_line"], name="uniq_delivery_line_per_order_line"
            ),
            models.CheckConstraint(
                condition=models.Q(quantity_expected__gt=0), name="chk_dl_expected_positive"
            ),
            models.CheckConstraint(
                condition=models.Q(quantity_received__isnull=True)
                | models.Q(quantity_received__gt=0),
                name="chk_dl_received_positive",
            ),
        ]

    def __str__(self) -> str:
        return f"delivery-line:{self.pk}"
