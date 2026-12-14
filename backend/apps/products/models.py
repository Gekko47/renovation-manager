"""Products models (plan 4.2, layer 6, ADR 0019)."""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models import TimestampedModel
from apps.projects.models import ArchivableModel, PriceBasis, ProjectOwnedModel


class OptionStatus(models.TextChoices):
    CANDIDATE = "candidate", "Candidate"
    SHORTLISTED = "shortlisted", "Shortlisted"
    REJECTED = "rejected", "Rejected"
    APPROVED = "approved", "Approved"


class DimensionUnit(models.TextChoices):
    MM = "mm", "Millimetres"
    CM = "cm", "Centimetres"
    M = "m", "Metres"
    IN = "in", "Inches"


class Availability(models.TextChoices):
    UNKNOWN = "unknown", "Unknown"
    IN_STOCK = "in_stock", "In stock"
    TO_ORDER = "to_order", "To order"
    DISCONTINUED = "discontinued", "Discontinued"


class PriceSource(models.TextChoices):
    MANUAL = "manual", "Manual"
    QUOTE = "quote", "Quote"
    WEBSITE = "website", "Website"
    IN_STORE = "in_store", "In store"
    OTHER = "other", "Other"


class ProductOption(ProjectOwnedModel, ArchivableModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="product_options"
    )
    requirement = models.ForeignKey(
        "requirements.Requirement",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="product_options",
    )
    is_draft = models.BooleanField(default=False)
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    manufacturer = models.CharField(max_length=200, blank=True, default="")
    model_number = models.CharField(max_length=200, blank=True, default="")
    sku = models.CharField(max_length=200, blank=True, default="")
    barcode = models.CharField(max_length=64, blank=True, default="")
    range_name = models.CharField(max_length=200, blank=True, default="")
    variant = models.CharField(max_length=200, blank=True, default="")
    style = models.CharField(max_length=200, blank=True, default="")
    colour = models.CharField(max_length=200, blank=True, default="")
    colour_code = models.CharField(max_length=200, blank=True, default="")
    finish = models.CharField(max_length=200, blank=True, default="")
    material = models.CharField(max_length=200, blank=True, default="")
    width = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    height = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    depth = models.DecimalField(
        max_digits=12,
        decimal_places=3,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    dimension_unit = models.CharField(
        max_length=8, choices=DimensionUnit.choices, default=DimensionUnit.MM
    )
    specifications = models.JSONField(default=list, blank=True)
    warranty_info = models.TextField(blank=True, default="")
    certifications = models.TextField(blank=True, default="")
    product_url = models.CharField(max_length=500, blank=True, default="")
    installation_notes = models.TextField(blank=True, default="")
    technical_notes = models.TextField(blank=True, default="")
    internal_notes = models.TextField(blank=True, default="")
    status = models.CharField(
        max_length=32, choices=OptionStatus.choices, default=OptionStatus.CANDIDATE
    )
    rejection_reason = models.CharField(max_length=500, blank=True, default="")
    preferred_offer = models.ForeignKey(
        "products.Offer",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    class Meta:
        app_label = "products"
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(requirement__isnull=False) | models.Q(is_draft=True),
                name="chk_option_requirement_or_draft",
            )
        ]

    def __str__(self) -> str:
        return self.name


class OptionStatusEvent(TimestampedModel):
    """Append-only option status history (service-only writes)."""

    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="option_status_events"
    )
    option = models.ForeignKey(
        ProductOption, on_delete=models.CASCADE, related_name="status_events"
    )
    from_status = models.CharField(max_length=32, choices=OptionStatus.choices)
    to_status = models.CharField(max_length=32, choices=OptionStatus.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="option_status_events"
    )
    reason = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        app_label = "products"
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.from_status}->{self.to_status}"


class Offer(ProjectOwnedModel, ArchivableModel):
    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="offers")
    option = models.ForeignKey(ProductOption, on_delete=models.CASCADE, related_name="offers")
    supplier = models.ForeignKey(
        "suppliers.Supplier", on_delete=models.PROTECT, related_name="offers"
    )
    branch = models.ForeignKey(
        "suppliers.SupplierBranch",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="offers",
    )
    supplier_sku = models.CharField(max_length=200, blank=True, default="")
    availability = models.CharField(
        max_length=32, choices=Availability.choices, default=Availability.UNKNOWN
    )
    lead_time_days = models.IntegerField(null=True, blank=True, validators=[MinValueValidator(0)])
    internal_notes = models.TextField(blank=True, default="")

    class Meta:
        app_label = "products"
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"offer:{self.pk}"


class OfferPrice(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="offer_prices"
    )
    offer = models.ForeignKey(Offer, on_delete=models.CASCADE, related_name="prices")
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=4,
        validators=[MinValueValidator(Decimal("0"))],
    )
    currency = models.CharField(max_length=3)
    tax_basis = models.CharField(
        max_length=16, choices=PriceBasis.choices, default=PriceBasis.INCLUSIVE
    )
    tax_rate = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0")), MaxValueValidator(Decimal("100"))],
    )
    captured_on = models.DateField()
    valid_until = models.DateField(null=True, blank=True)
    source = models.CharField(
        max_length=32, choices=PriceSource.choices, default=PriceSource.MANUAL
    )
    source_reference = models.CharField(max_length=200, blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="offer_prices"
    )

    class Meta:
        app_label = "products"
        ordering = ["-captured_on", "-created_at"]

    def __str__(self) -> str:
        return f"{self.amount} {self.currency}"
