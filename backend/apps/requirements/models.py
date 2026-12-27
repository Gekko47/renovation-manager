"""Requirements models (plan 4.2, layer 5)."""

from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models.functions import Lower

from apps.core.models import TimestampedModel
from apps.projects.models import ArchivableModel, ProjectOwnedModel


class RoomType(models.TextChoices):
    BEDROOM = "bedroom", "Bedroom"
    BATHROOM = "bathroom", "Bathroom"
    KITCHEN = "kitchen", "Kitchen"
    LIVING_ROOM = "living_room", "Living room"
    DINING_ROOM = "dining_room", "Dining room"
    HALLWAY = "hallway", "Hallway"
    UTILITY = "utility", "Utility"
    OFFICE = "office", "Office"
    GARAGE = "garage", "Garage"
    LOFT = "loft", "Loft"
    BASEMENT = "basement", "Basement"
    EXTERNAL = "external", "External"
    WHOLE_HOUSE = "whole_house", "Whole house"
    OTHER = "other", "Other"


class RequirementStatus(models.TextChoices):
    TO_RESEARCH = "to_research", "To research"
    RESEARCHING = "researching", "Researching"
    OPTIONS_AVAILABLE = "options_available", "Options available"
    SHORTLISTED = "shortlisted", "Shortlisted"
    AWAITING_DECISION = "awaiting_decision", "Awaiting decision"
    APPROVED = "approved", "Approved"
    READY_TO_PURCHASE = "ready_to_purchase", "Ready to purchase"
    ORDERED = "ordered", "Ordered"
    PARTIALLY_DELIVERED = "partially_delivered", "Partially delivered"
    DELIVERED = "delivered", "Delivered"
    INSTALLED = "installed", "Installed"
    ON_HOLD = "on_hold", "On hold"
    CANCELLED = "cancelled", "Cancelled"


class Priority(models.TextChoices):
    LOW = "low", "Low"
    NORMAL = "normal", "Normal"
    HIGH = "high", "High"
    CRITICAL = "critical", "Critical"


class Unit(models.TextChoices):
    EACH = "each", "Each"
    METRE = "metre", "Metre"
    SQUARE_METRE = "square_metre", "Square metre"
    CUBIC_METRE = "cubic_metre", "Cubic metre"
    LITRE = "litre", "Litre"
    KILOGRAM = "kilogram", "Kilogram"
    HOUR = "hour", "Hour"
    DAY = "day", "Day"
    SET = "set", "Set"
    BOX = "box", "Box"
    PACK = "pack", "Pack"
    OTHER = "other", "Other"


class CategoryKind(models.TextChoices):
    """What a type is, whatever it is called. Gives it an icon (ADR 0071)."""

    FLOORING = "flooring", "Flooring"
    TILES = "tiles", "Tiles"
    PAINT = "paint", "Paint"
    WALLPAPER = "wallpaper", "Wallpaper"
    LIGHTING = "lighting", "Lighting"
    SOCKETS = "sockets", "Sockets and switches"
    HEATING = "heating", "Heating"
    DOORS = "doors", "Doors"
    WINDOWS = "windows", "Windows"
    CURTAINS = "curtains", "Curtains and blinds"
    UNITS = "units", "Kitchen units"
    WORKTOP = "worktop", "Worktop"
    SINK = "sink", "Sink and tap"
    APPLIANCE = "appliance", "Appliances"
    BATH = "bath", "Bath"
    SHOWER = "shower", "Shower"
    TOILET = "toilet", "Toilet"
    BASIN = "basin", "Basin and tap"
    BED = "bed", "Bed"
    SOFA = "sofa", "Sofa and chairs"
    STORAGE = "storage", "Storage"
    GARDEN = "garden", "Garden"
    OTHER = "other", "Other"


class Category(ProjectOwnedModel, ArchivableModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="categories"
    )
    name = models.CharField(max_length=150)
    kind = models.CharField(max_length=16, choices=CategoryKind.choices, default=CategoryKind.OTHER)
    sort_order = models.IntegerField(default=0)

    class Meta:
        app_label = "requirements"
        ordering = ["sort_order", "name"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                "project",
                condition=models.Q(archived_at__isnull=True),
                name="uniq_category_name_per_project",
            )
        ]

    def __str__(self) -> str:
        return self.name


class Room(ProjectOwnedModel, ArchivableModel):
    project = models.ForeignKey("projects.Project", on_delete=models.CASCADE, related_name="rooms")
    name = models.CharField(max_length=150)
    room_type = models.CharField(max_length=32, choices=RoomType.choices, default=RoomType.OTHER)
    level = models.CharField(max_length=40, blank=True, default="")
    description = models.TextField(blank=True, default="")
    internal_notes = models.TextField(blank=True, default="")
    sort_order = models.IntegerField(default=0)

    class Meta:
        app_label = "requirements"
        ordering = ["sort_order", "name"]

    def __str__(self) -> str:
        return self.name


class Requirement(ProjectOwnedModel, ArchivableModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="requirements"
    )
    room = models.ForeignKey(
        Room, null=True, blank=True, on_delete=models.SET_NULL, related_name="requirements"
    )
    category = models.ForeignKey(Category, on_delete=models.PROTECT, related_name="requirements")
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True, default="")
    quantity = models.DecimalField(
        max_digits=12, decimal_places=3, validators=[MinValueValidator(Decimal("0.001"))]
    )
    unit = models.CharField(max_length=32, choices=Unit.choices, default=Unit.EACH)
    priority = models.CharField(max_length=16, choices=Priority.choices, default=Priority.NORMAL)
    status = models.CharField(
        max_length=32, choices=RequirementStatus.choices, default=RequirementStatus.TO_RESEARCH
    )
    status_before_pause = models.CharField(
        max_length=32, choices=RequirementStatus.choices, null=True, blank=True
    )
    estimated_unit_cost = models.DecimalField(
        max_digits=12,
        decimal_places=4,
        null=True,
        blank=True,
        validators=[MinValueValidator(Decimal("0"))],
    )
    needed_by = models.DateField(null=True, blank=True)
    allow_multiple_selections = models.BooleanField(default=False)
    installation_notes = models.TextField(blank=True, default="")
    technical_notes = models.TextField(blank=True, default="")
    internal_notes = models.TextField(blank=True, default="")

    class Meta:
        app_label = "requirements"
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.name


class RequirementStatusEvent(TimestampedModel):
    """Append-only status history (ADR-3: direct project FK, actor PROTECT)."""

    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="requirement_status_events"
    )
    requirement = models.ForeignKey(
        Requirement, on_delete=models.CASCADE, related_name="status_events"
    )
    from_status = models.CharField(max_length=32, choices=RequirementStatus.choices)
    to_status = models.CharField(max_length=32, choices=RequirementStatus.choices)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="requirement_status_events"
    )
    reason = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        app_label = "requirements"
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.from_status}->{self.to_status}"
