"""Accounts models (plan 4.2, ADR 0007).

User inherits only Phase 0 bases (UUIDModel/TimestampedModel), NOT
ProjectOwned/Archivable (Phase 2, ADR 0002).
"""

from typing import Any

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models

from apps.core.models import TimestampedModel


def normalize_email(email: str) -> str:
    """Lower-case the ENTIRE email (ADR 0007), unlike Django's domain-only rule."""
    return email.strip().lower()


class UserManager(BaseUserManager["User"]):
    def _create_user(
        self, email: str, display_name: str, password: str | None, **extra: Any
    ) -> "User":
        if not email or not email.strip():
            raise ValueError("Email is required.")
        if not display_name or not display_name.strip():
            raise ValueError("Display name is required.")
        user = self.model(
            email=normalize_email(email),
            display_name=display_name.strip(),
            **extra,
        )
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_user(
        self, email: str, display_name: str = "", password: str | None = None, **extra: Any
    ) -> "User":
        # Operator-created users may create projects; never superusers (ADR 0007).
        extra.setdefault("can_create_projects", True)
        extra["is_superuser"] = False
        return self._create_user(email, display_name, password, **extra)

    def create_superuser(
        self, email: str, display_name: str = "", password: str | None = None, **extra: Any
    ) -> "User":
        # Django compatibility only; never used by commands/UI (ADR 0007).
        extra["is_superuser"] = True
        extra.setdefault("can_create_projects", True)
        return self._create_user(email, display_name, password, **extra)

    def get_by_natural_key(self, username: str | None) -> "User":
        return self.get(email=normalize_email(username or ""))


class User(TimestampedModel, AbstractBaseUser):
    email = models.EmailField(unique=True)
    display_name = models.CharField(max_length=150)
    is_active = models.BooleanField(default=True)
    is_superuser = models.BooleanField(default=False)
    can_create_projects = models.BooleanField(default=False)
    session_epoch = models.PositiveIntegerField(default=0)
    anonymised_at = models.DateTimeField(null=True, blank=True)
    # ADR 0041 decision 8 / ADR 0044: set only for bootstrap-created admins;
    # server-side middleware restricts the account until the first password change.
    must_change_password = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["display_name"]

    class Meta:
        app_label = "accounts"

    def __str__(self) -> str:
        return self.email

    @property
    def is_staff(self) -> bool:
        # No Django admin in this product; always False (ADR 0007).
        return False

    @is_staff.setter
    def is_staff(self, value: bool) -> None:
        # Accept assignment for Django internals compat; value is ignored.
        pass

    def has_perm(self, perm: str, obj: Any = None) -> bool:
        return bool(self.is_superuser)

    def has_module_perms(self, app_label: str) -> bool:
        return bool(self.is_superuser)


class SecurityEventType(models.TextChoices):
    LOGIN_SUCCESS = "login_success", "Login success"
    LOGIN_FAILURE = "login_failure", "Login failure"
    LOGIN_LOCKED = "login_locked", "Login locked"
    LOGOUT = "logout", "Logout"
    MFA_ENABLED = "mfa_enabled", "MFA enabled"
    MFA_DISABLED = "mfa_disabled", "MFA disabled"
    PASSWORD_CHANGED = "password_changed", "Password changed"
    PASSWORD_RESET = "password_reset", "Password reset"
    SESSIONS_REVOKED = "sessions_revoked", "Sessions revoked"
    USER_ANONYMISED = "user_anonymised", "User anonymised"
    BOOTSTRAP_ADMIN_CREATED = "bootstrap_admin_created", "Bootstrap admin created"


class SecurityEvent(TimestampedModel):
    user = models.ForeignKey(
        User,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="security_events",
    )
    event_type = models.CharField(max_length=32, choices=SecurityEventType.choices)
    email_hash = models.CharField(max_length=64, blank=True, default="")
    request_id = models.CharField(max_length=64, blank=True, default="")

    class Meta:
        app_label = "accounts"
        indexes = [
            models.Index(fields=["event_type", "created_at"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self) -> str:
        return f"{self.event_type}@{self.created_at:%Y-%m-%dT%H:%M:%SZ}"


class PasswordResetToken(TimestampedModel):
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name="password_reset_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True, db_index=True)
    # ADR 0046: non-secret nonce used to re-derive the link token in the worker;
    # blank for legacy rows (those require a fresh reset request).
    token_nonce = models.CharField(max_length=64, blank=True, default="")
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        app_label = "accounts"
        indexes = [models.Index(fields=["expires_at"])]

    def __str__(self) -> str:
        return f"reset-token:{self.user_id}:{self.expires_at:%Y-%m-%dT%H:%M:%SZ}"
