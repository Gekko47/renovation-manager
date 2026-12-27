"""Projects models (plan 4.2). ProjectOwned/Archivable bases live here (ADR 0015 F6)."""

from datetime import datetime
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.models import TimestampedModel


class ProjectOwnedModel(TimestampedModel):
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        related_name="%(app_label)s_%(class)s_set",
    )

    class Meta:
        abstract = True


class ArchivableModel(TimestampedModel):
    archived_at = models.DateTimeField(null=True, blank=True)
    archived_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
    )

    @property
    def is_archived(self) -> bool:
        return self.archived_at is not None

    class Meta:
        abstract = True


class Role(models.TextChoices):
    OWNER = "owner", "Owner"
    EDITOR = "editor", "Editor"
    BUILDER = "builder", "Builder"
    VIEWER = "viewer", "Viewer"


INTERNAL_ROLES = {Role.OWNER, Role.EDITOR}
EXTERNAL_ROLES = {Role.BUILDER, Role.VIEWER}


class PriceBasis(models.TextChoices):
    INCLUSIVE = "inclusive", "Inclusive"
    EXCLUSIVE = "exclusive", "Exclusive"


class ProjectStatus(models.TextChoices):
    ACTIVE = "active", "Active"
    ARCHIVED = "archived", "Archived"


class Project(TimestampedModel):
    name = models.CharField(max_length=150)
    description = models.TextField(blank=True, default="")
    address = models.TextField(blank=True, default="")
    currency = models.CharField(max_length=3, default=settings.DEFAULT_CURRENCY)
    price_basis = models.CharField(
        max_length=16, choices=PriceBasis.choices, default=PriceBasis.INCLUSIVE
    )
    default_tax_rate = models.DecimalField(max_digits=5, decimal_places=2, default=Decimal("20.00"))
    timezone = models.CharField(max_length=64, default=settings.TIME_ZONE)
    status = models.CharField(
        max_length=16, choices=ProjectStatus.choices, default=ProjectStatus.ACTIVE
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_projects",
    )

    class Meta:
        app_label = "projects"

    def __str__(self) -> str:
        return self.name

    @property
    def is_archived(self) -> bool:
        return self.status == ProjectStatus.ARCHIVED


class Membership(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="memberships"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    role = models.CharField(max_length=16, choices=Role.choices)
    can_approve = models.BooleanField(default=False)
    can_view_prices = models.BooleanField(default=False)
    can_view_budget = models.BooleanField(default=False)
    can_view_orders = models.BooleanField(default=False)
    # This project stays closed to the member until two-factor authentication is set up.
    require_mfa = models.BooleanField(default=False)
    expires_at = models.DateTimeField(null=True, blank=True)
    expired_noted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="revoked_memberships",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="created_memberships",
    )

    class Meta:
        app_label = "projects"
        constraints = [
            models.UniqueConstraint(
                fields=["project", "user"],
                condition=models.Q(revoked_at__isnull=True),
                name="uniq_active_membership_per_project_user",
            )
        ]
        indexes = [models.Index(fields=["project", "user"])]

    def __str__(self) -> str:
        return f"{self.user_id}:{self.role}"

    @property
    def is_external(self) -> bool:
        return self.role in EXTERNAL_ROLES

    def is_active_at(self, now: datetime | None = None) -> bool:
        now = now or timezone.now()
        return self.revoked_at is None and (self.expires_at is None or self.expires_at > now)


class Invitation(ProjectOwnedModel):
    project = models.ForeignKey(
        "projects.Project", on_delete=models.CASCADE, related_name="invitations"
    )
    email = models.EmailField()
    role = models.CharField(max_length=16, choices=Role.choices)
    can_approve = models.BooleanField(default=False)
    can_view_prices = models.BooleanField(default=False)
    can_view_budget = models.BooleanField(default=False)
    can_view_orders = models.BooleanField(default=False)
    require_mfa = models.BooleanField(default=False)
    membership_expires_at = models.DateTimeField(null=True, blank=True)
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    # ADR 0046: non-secret nonce used to re-derive the link token in the worker;
    # blank for legacy rows (re-invite to issue a usable link).
    token_nonce = models.CharField(max_length=64, blank=True, default="")
    expires_at = models.DateTimeField()
    accepted_at = models.DateTimeField(null=True, blank=True)
    revoked_at = models.DateTimeField(null=True, blank=True)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="sent_invitations",
    )

    class Meta:
        app_label = "projects"
        indexes = [models.Index(fields=["project", "email"])]

    def __str__(self) -> str:
        return f"invitation:{self.role}:{self.expires_at:%Y-%m-%d}"

    def is_pending_at(self, now: datetime | None = None) -> bool:
        now = now or timezone.now()
        return self.accepted_at is None and self.revoked_at is None and self.expires_at > now
