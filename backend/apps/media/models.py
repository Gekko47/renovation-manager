"""Media models (plan 4.2, layer 4)."""

from django.conf import settings
from django.db import models

from apps.projects.models import ProjectOwnedModel


class AssetKind(models.TextChoices):
    PHOTO = "photo", "Photo"
    TECHNICAL_SHEET = "technical_sheet", "Technical sheet"
    QUOTATION = "quotation", "Quotation"
    RECEIPT = "receipt", "Receipt"
    BUSINESS_CARD = "business_card", "Business card"
    SCHEDULE_EXPORT = "schedule_export", "Schedule export"
    OTHER = "other", "Other"


class AssetStatus(models.TextChoices):
    PENDING_SCAN = "pending_scan", "Pending scan"
    READY = "ready", "Ready"
    REJECTED = "rejected", "Rejected"
    DELETED = "deleted", "Deleted"


class AssetVisibility(models.TextChoices):
    INTERNAL = "internal", "Internal"
    SHARED = "shared", "Shared"


class RejectReason(models.TextChoices):
    MALWARE = "malware", "Malware"
    SCAN_UNAVAILABLE = "scan_unavailable", "Scan unavailable"
    INVALID_IMAGE = "invalid_image", "Invalid image"
    STALE_PENDING = "stale_pending", "Stale pending"
    PROCESSING_FAILED = "processing_failed", "Processing failed"


class ScanBackend(models.TextChoices):
    NONE = "none", "None"
    CLAMAV = "clamav", "ClamAV"
    EICAR_STUB = "eicar_stub", "EICAR stub"


class AssetTargetType(models.TextChoices):
    ROOM = "room", "Room"
    REQUIREMENT = "requirement", "Requirement"
    PRODUCT_OPTION = "product_option", "Product option"
    OFFER = "offer", "Offer"
    SUPPLIER = "supplier", "Supplier"
    SUPPLIER_VISIT = "supplier_visit", "Supplier visit"
    PURCHASE_ORDER = "purchase_order", "Purchase order"


class MediaAsset(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="media_assets"
    )
    kind = models.CharField(max_length=32, choices=AssetKind.choices, default=AssetKind.OTHER)
    label = models.CharField(max_length=200, blank=True, default="")
    caption = models.TextField(blank=True, default="")
    # Metadata only: never used in paths, never exposed in the API (ADR 0017).
    original_filename = models.CharField(max_length=255, blank=True, default="")
    content_type = models.CharField(max_length=64, blank=True, default="")
    # Effective scanner backend recorded for this asset; blank for legacy rows
    # (ADR 0042 Phase 1B).
    scan_backend = models.CharField(
        max_length=16, choices=ScanBackend.choices, blank=True, default=""
    )
    size_bytes = models.PositiveBigIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True, default="", db_index=True)
    width = models.PositiveIntegerField(null=True, blank=True)
    height = models.PositiveIntegerField(null=True, blank=True)
    status = models.CharField(
        max_length=16, choices=AssetStatus.choices, default=AssetStatus.PENDING_SCAN
    )
    reject_reason = models.CharField(
        max_length=32, choices=RejectReason.choices, blank=True, default=""
    )
    storage_key = models.CharField(max_length=512, blank=True, default="")
    display_key = models.CharField(max_length=512, blank=True, default="")
    thumb_key = models.CharField(max_length=512, blank=True, default="")
    visibility = models.CharField(
        max_length=16, choices=AssetVisibility.choices, default=AssetVisibility.INTERNAL
    )
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="uploaded_assets"
    )
    deleted_at = models.DateTimeField(null=True, blank=True)
    purge_after = models.DateTimeField(null=True, blank=True)

    class Meta:
        app_label = "media"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["project", "status"]),
            models.Index(fields=["project", "visibility", "status"]),
        ]

    def __str__(self) -> str:
        return self.label or str(self.id)


class AssetLink(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="asset_links"
    )
    asset = models.ForeignKey(MediaAsset, on_delete=models.CASCADE, related_name="links")
    target_type = models.CharField(max_length=32, choices=AssetTargetType.choices)
    target_id = models.UUIDField()
    sort_order = models.IntegerField(default=0)
    is_cover = models.BooleanField(default=False)
    # Only for a room: the type was left for later, so this is not a place yet.
    needs_place = models.BooleanField(default=False)

    class Meta:
        app_label = "media"
        ordering = ["sort_order", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["asset", "target_type", "target_id"],
                name="uniq_asset_link_target",
            ),
            models.UniqueConstraint(
                fields=["project", "target_type", "target_id"],
                condition=models.Q(is_cover=True),
                name="uniq_cover_link_per_target",
            ),
        ]
        indexes = [models.Index(fields=["project", "target_type", "target_id"])]

    def __str__(self) -> str:
        return f"{self.target_type}:{self.target_id}"
