"""Projects services: all writes/business rules (plan 3.3, 4.2, 5)."""

import hashlib
from datetime import timedelta
from typing import Any
from uuid import UUID, uuid4

from django.apps import apps
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import (
    APIException,
    NotAuthenticated,
    PermissionDenied,
    ValidationError,
)

from apps.accounts.models import User, normalize_email
from apps.accounts.services import has_confirmed_mfa
from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.core.tokens import (
    INVITATION_TOKEN_PURPOSE,
    derive_email_token,
    new_token_nonce,
    verify_email_token,
)
from apps.projects import hooks
from apps.projects.models import (
    INTERNAL_ROLES,
    Invitation,
    Membership,
    Project,
    ProjectStatus,
    Role,
)


class Conflict(APIException):
    status_code = 409
    default_code = "conflict"

    def __init__(self, message: str) -> None:
        super().__init__(detail={"code": "conflict", "message": message, "details": {}})


def _ensure_not_archived(project: Project) -> None:
    if project.is_archived:
        raise Conflict("Project is archived and read-only.")


def project_currency_locked(project: Project) -> bool:
    """True once any price/allocation/order exists (ADR 0015 F4).

    App labels are the short labels (``products`` etc.); ``apps.is_installed``
    expects the full dotted path (``apps.products``), so gate on
    ``get_model`` raising ``LookupError`` instead.
    """
    for app_label, model_name in (
        ("products", "OfferPrice"),
        ("budgets", "BudgetAllocation"),
        ("purchasing", "PurchaseOrder"),
    ):
        try:
            model = apps.get_model(app_label, model_name)
        except LookupError:
            continue
        if model.objects.filter(project_id=project.id).exists():
            return True
    return False


def _validate_flags(role: str, data: dict[str, Any]) -> dict[str, Any]:
    """can_approve only for editors; can_view_* only for external roles (F1)."""
    errors: dict[str, list[str]] = {}
    if data.get("can_approve") and role != Role.EDITOR:
        errors["can_approve"] = ["can_approve may only be granted to editors."]
    for flag in ("can_view_prices", "can_view_budget", "can_view_orders"):
        if data.get(flag) and role in INTERNAL_ROLES:
            errors[flag] = [f"{flag} applies only to builder and viewer roles."]
    if errors:
        raise ValidationError(errors)
    cleaned = dict(data)
    if role != Role.EDITOR:
        cleaned["can_approve"] = False
    if role in INTERNAL_ROLES:
        for flag in ("can_view_prices", "can_view_budget", "can_view_orders"):
            cleaned[flag] = False
    return cleaned


def _lock_project_for_owners(project_id: Any) -> Project:
    """Serialize owner-set changes on the project row (ADR 0025, S16).

    Every mutation that can remove the last non-expiring owner (demote,
    revoke, finite owner expiry, invitation accept) locks the project row
    first, so concurrent calls are checked against each other's committed
    result instead of both observing the pre-change owner set.
    """
    return Project.objects.select_for_update().get(id=project_id)


def _has_non_expiring_owner(project_id: Any, *, exclude_id: Any = None) -> bool:
    qs = Membership.objects.filter(
        project_id=project_id, role=Role.OWNER, revoked_at__isnull=True, expires_at__isnull=True
    )
    if exclude_id is not None:
        qs = qs.exclude(id=exclude_id)
    return qs.exists()


def _ensure_not_last_owner(target: Membership) -> None:
    # ADR 0025: demote/revoke of an active owner requires another
    # non-expiring owner, so a finite expiry set earlier cannot orphan
    # the project when it lapses.
    if target.role == Role.OWNER and target.is_active_at():
        if not _has_non_expiring_owner(target.project_id, exclude_id=target.id):
            raise Conflict("A project must keep at least one active owner.")


def _ensure_owner_active_at_expiry(target: Membership, resulting_expires: Any) -> None:
    """Finite expiry on an owner needs another NON-EXPIRING owner (ADR 0025).

    Merely being active at the expiry instant is not enough: two owners
    with staggered finite expiries would still orphan the project when
    the later one lapses.
    """
    if resulting_expires is None:
        return
    if not _has_non_expiring_owner(target.project_id, exclude_id=target.id):
        raise Conflict("A project must keep at least one active owner.")


@transaction.atomic
def note_expired_membership(membership_id: Any) -> bool:
    """Write membership.expired_noted once per expired membership (ADR 0025).

    Ids-only entry point for the daily task: reloads, rechecks, locks.
    Returns True only when this call wrote the note.
    """
    now = timezone.now()
    try:
        membership = Membership.objects.select_for_update().get(id=membership_id)
    except Membership.DoesNotExist:
        return False
    if (
        membership.revoked_at is not None
        or membership.expires_at is None
        or membership.expires_at > now
        or membership.expired_noted_at is not None
    ):
        return False
    membership.expired_noted_at = now
    membership.save(update_fields=["expired_noted_at", "updated_at"])
    audit_services.record(
        membership.project_id,
        None,
        audit_events.MEMBERSHIP_EXPIRED_NOTED,
        "membership",
        membership.id,
        {},
        "",
    )
    return True


@transaction.atomic
def create_project(actor: User, data: dict[str, Any], request_id: str = "") -> Project:
    if not actor.can_create_projects:
        raise PermissionDenied("This user may not create projects.")
    project = Project.objects.create(
        name=data["name"],
        description=data.get("description", ""),
        address=data.get("address", ""),
        currency=data.get("currency") or project_currency_default(),
        price_basis=data.get("price_basis") or "inclusive",
        default_tax_rate=data.get("default_tax_rate", "20.00"),
        timezone=data.get("timezone") or default_timezone(),
        created_by=actor,
    )
    Membership.objects.create(project=project, user=actor, role=Role.OWNER, created_by=actor)
    audit_services.record(
        project.id, actor, audit_events.PROJECT_CREATED, "project", project.id, {}, request_id
    )
    hooks.run_project_created_hooks(project, actor)
    return project


def project_currency_default() -> str:
    from django.conf import settings

    return str(settings.DEFAULT_CURRENCY)


def default_timezone() -> str:
    from django.conf import settings

    return str(settings.TIME_ZONE)


@transaction.atomic
def update_project(
    actor: User, project: Project, data: dict[str, Any], request_id: str = ""
) -> Project:
    _ensure_not_archived(project)
    if project_currency_locked(project):
        for field in ("currency", "price_basis"):
            if field in data and str(data[field]) != str(getattr(project, field)):
                raise Conflict(f"{field} is locked once prices, allocations or orders exist.")
    allowed = (
        "name",
        "description",
        "address",
        "currency",
        "price_basis",
        "default_tax_rate",
        "timezone",
    )
    changed = []
    for field in allowed:
        if field in data and data[field] is not None:
            setattr(project, field, data[field])
            changed.append(field)
    project.save()
    audit_services.record(
        project.id,
        actor,
        audit_events.PROJECT_UPDATED,
        "project",
        project.id,
        {"fields": changed},
        request_id,
    )
    return project


@transaction.atomic
def archive_project(actor: User, project: Project, request_id: str = "") -> Project:
    if project.is_archived:
        raise Conflict("Project is already archived.")
    project.status = ProjectStatus.ARCHIVED
    project.save(update_fields=["status", "updated_at"])
    audit_services.record(
        project.id, actor, audit_events.PROJECT_ARCHIVED, "project", project.id, {}, request_id
    )
    return project


@transaction.atomic
def restore_project(actor: User, project: Project, request_id: str = "") -> Project:
    if not project.is_archived:
        raise Conflict("Project is not archived.")
    project.status = ProjectStatus.ACTIVE
    project.save(update_fields=["status", "updated_at"])
    audit_services.record(
        project.id, actor, audit_events.PROJECT_RESTORED, "project", project.id, {}, request_id
    )
    return project


class MfaSetupRequired(APIException):
    status_code = 403
    default_code = "mfa_setup_required"

    def __init__(self) -> None:
        super().__init__(
            detail={
                "code": "mfa_setup_required",
                "message": (
                    "This project needs two-factor authentication. Set it up in your account."
                ),
                "details": {},
            }
        )


def ensure_mfa_requirement_met(user: Any, member: Membership) -> None:
    """Keep a project closed until a member who must use MFA has set it up."""
    if member.require_mfa and not has_confirmed_mfa(user):
        raise MfaSetupRequired()


@transaction.atomic
def change_member(
    actor: User,
    project: Project,
    target: Membership,
    data: dict[str, Any],
    request_id: str = "",
) -> Membership:
    _ensure_not_archived(project)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Membership belongs to another project."]})
    # MAJOR-1 race: serialize the last-owner guard on the project row so two
    # concurrent owner changes cannot each observe the other as non-expiring.
    locked_project = _lock_project_for_owners(project.id)
    target = Membership.objects.select_for_update().get(id=target.id)
    if target.project_id != locked_project.id:
        raise ValidationError({"project": ["Membership belongs to another project."]})
    new_role = str(data.get("role", target.role))
    merged: dict[str, Any] = {
        "can_approve": target.can_approve,
        "can_view_prices": target.can_view_prices,
        "can_view_budget": target.can_view_budget,
        "can_view_orders": target.can_view_orders,
    }
    if new_role != target.role:
        # ADR 0015 F1: clear flags that no longer apply on role change
        # before validation, so carried-over values do not spuriously fail.
        if new_role != Role.EDITOR:
            merged["can_approve"] = False
        if new_role in INTERNAL_ROLES:
            for flag in ("can_view_prices", "can_view_budget", "can_view_orders"):
                merged[flag] = False
    # Overlay explicitly provided values (true values are then validated;
    # explicit true for an inapplicable flag still fails in _validate_flags).
    for flag in merged:
        if flag in data:
            merged[flag] = bool(data[flag])
    cleaned = _validate_flags(new_role, merged)
    # Last-owner guard (ADR 0025): demotion needs a non-expiring owner;
    # a finite expiry needs another owner active at that instant.
    if target.role == Role.OWNER and target.is_active_at():
        resulting_expires = data["expires_at"] if "expires_at" in data else target.expires_at
        if new_role != Role.OWNER:
            _ensure_not_last_owner(target)
        elif "expires_at" in data and resulting_expires is not None:
            _ensure_owner_active_at_expiry(target, resulting_expires)
    role_changed = new_role != target.role
    flags_changed = any(cleaned[k] != getattr(target, k) for k in cleaned)
    expiry_changed = "expires_at" in data and data["expires_at"] != target.expires_at
    target.role = new_role
    for key, value in cleaned.items():
        setattr(target, key, value)
    mfa_changed = "require_mfa" in data and bool(data["require_mfa"]) != target.require_mfa
    if mfa_changed:
        target.require_mfa = bool(data["require_mfa"])
    if "expires_at" in data:
        target.expires_at = data["expires_at"]
        # ADR 0025: active again -> clear the noted marker so a later
        # expiry is noted once more.
        if target.expires_at is None or target.expires_at > timezone.now():
            target.expired_noted_at = None
    target.save()
    if role_changed:
        audit_services.record(
            project.id,
            actor,
            audit_events.MEMBERSHIP_ROLE_CHANGED,
            "membership",
            target.id,
            {"role": new_role},
            request_id,
        )
    if flags_changed or expiry_changed or mfa_changed:
        audit_services.record(
            project.id,
            actor,
            audit_events.MEMBERSHIP_FLAGS_CHANGED,
            "membership",
            target.id,
            {"require_mfa": target.require_mfa} if mfa_changed else {},
            request_id,
        )
    return target


@transaction.atomic
def revoke_member(
    actor: User, project: Project, target: Membership, request_id: str = ""
) -> Membership:
    _ensure_not_archived(project)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Membership belongs to another project."]})
    locked_project = _lock_project_for_owners(project.id)
    target = Membership.objects.select_for_update().get(id=target.id)
    if target.project_id != locked_project.id:
        raise ValidationError({"project": ["Membership belongs to another project."]})
    if target.revoked_at is not None:
        raise ValidationError({"membership": ["Membership is already revoked."]})
    _ensure_not_last_owner(target)
    target.revoked_at = timezone.now()
    target.revoked_by = actor
    target.save(update_fields=["revoked_at", "revoked_by", "updated_at"])
    audit_services.record(
        project.id,
        actor,
        audit_events.MEMBERSHIP_REVOKED,
        "membership",
        target.id,
        {},
        request_id,
    )
    return target


def hash_token(plain: str) -> str:
    return hashlib.sha256(plain.encode()).hexdigest()


@transaction.atomic
def create_invitation(
    actor: User, project: Project, data: dict[str, Any], request_id: str = ""
) -> tuple[Invitation, str]:
    _ensure_not_archived(project)
    email = normalize_email(str(data["email"]))
    role = str(data["role"])
    cleaned = _validate_flags(
        role,
        {
            "can_approve": bool(data.get("can_approve", False)),
            "can_view_prices": bool(data.get("can_view_prices", False)),
            "can_view_budget": bool(data.get("can_view_budget", False)),
            "can_view_orders": bool(data.get("can_view_orders", False)),
        },
    )
    now = timezone.now()
    # Revoke prior pending invitations for same project+email (ADR 0015 F3).
    Invitation.objects.filter(
        project=project,
        email=email,
        accepted_at__isnull=True,
        revoked_at__isnull=True,
        expires_at__gt=now,
    ).update(revoked_at=now)
    invitation_id = uuid4()
    nonce = new_token_nonce()
    plain = derive_email_token(INVITATION_TOKEN_PURPOSE, invitation_id, nonce)
    invitation = Invitation.objects.create(
        id=invitation_id,
        project=project,
        email=email,
        role=role,
        can_approve=cleaned["can_approve"],
        can_view_prices=cleaned["can_view_prices"],
        can_view_budget=cleaned["can_view_budget"],
        can_view_orders=cleaned["can_view_orders"],
        require_mfa=bool(data.get("require_mfa", False)),
        membership_expires_at=data.get("membership_expires_at"),
        token_nonce=nonce,
        token_hash=hash_token(plain),
        expires_at=now + timedelta(days=7),
        invited_by=actor,
    )
    audit_services.record(
        project.id,
        actor,
        audit_events.MEMBERSHIP_INVITED,
        "invitation",
        invitation.id,
        {"role": role},
        request_id,
    )
    transaction.on_commit(lambda: _maybe_send_invitation_email(str(invitation.id)))
    return invitation, plain


def _maybe_send_invitation_email(invitation_id: str) -> None:
    import logging

    from django.conf import settings

    if not getattr(settings, "EMAIL_CONFIGURED", False):
        return
    try:
        from apps.projects.tasks import send_invitation_email

        send_invitation_email.delay(invitation_id)
    except Exception:
        logging.getLogger(__name__).warning("invitation email dispatch failed")
        return


@transaction.atomic
def revoke_invitation(
    actor: User, project: Project, target: Invitation, request_id: str = ""
) -> Invitation:
    _ensure_not_archived(project)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Invitation belongs to another project."]})
    if target.revoked_at is not None or target.accepted_at is not None:
        raise ValidationError({"invitation": ["Invitation is no longer pending."]})
    target.revoked_at = timezone.now()
    target.save(update_fields=["revoked_at", "updated_at"])
    audit_services.record(
        project.id,
        actor,
        audit_events.MEMBERSHIP_REVOKED,
        "invitation",
        target.id,
        {},
        request_id,
    )
    return target


def _invitation_token_verified(invitation: Invitation) -> bool:
    """Fail closed for legacy blank nonces, tampered rows and rotated keys."""
    return (
        verify_email_token(
            INVITATION_TOKEN_PURPOSE,
            invitation.id,
            invitation.token_nonce,
            invitation.token_hash,
        )
        is not None
    )


def get_invitation_by_token(plain: str) -> Invitation:
    try:
        invitation = Invitation.objects.select_related("project").get(token_hash=hash_token(plain))
    except Invitation.DoesNotExist:
        raise ValidationError({"token": ["Invitation link is invalid or expired."]}) from None
    if not _invitation_token_verified(invitation):
        raise ValidationError({"token": ["Invitation link is invalid or expired."]})
    return invitation


def mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    masked_local = (local[:1] + "***") if local else "***"
    return f"{masked_local}@{domain}" if domain else masked_local


@transaction.atomic
def accept_invitation(
    request: Any,
    plain: str,
    display_name: str | None = None,
    password: str | None = None,
    request_id: str = "",
) -> Membership:
    from apps.accounts.services import (
        clear_throttle,
        get_client_ip,
        reserve_throttle,
    )

    ip = get_client_ip(request)
    reserve_throttle("invite_accept_ip", ip, 10, 15 * 60)
    invitation = (
        Invitation.objects.select_for_update()
        .select_related("project")
        .filter(token_hash=hash_token(plain))
        .first()
    )
    if (
        invitation is None
        or not _invitation_token_verified(invitation)
        or not invitation.is_pending_at()
    ):
        raise ValidationError({"token": ["Invitation link is invalid or expired."]})
    project = _lock_project_for_owners(invitation.project_id)
    if project.is_archived:
        raise Conflict("Project is archived and read-only.")
    user = getattr(request, "user", None)
    authenticated = bool(user and user.is_authenticated)
    existing = User.objects.filter(email=invitation.email).first()
    acting_user: User
    if existing is not None:
        if not authenticated or user is None:
            raise NotAuthenticated("Log in with the invited email to accept this invitation.")
        if normalize_email(user.email) != invitation.email:
            raise PermissionDenied("Log in with the invited email to accept this invitation.")
        acting_user = user
    else:
        if authenticated:
            raise PermissionDenied("Log in with the invited email to accept this invitation.")
        if not display_name or not password:
            raise ValidationError(
                {
                    "display_name": ["Display name is required."],
                    "password": ["Password is required."],
                }
            )
        candidate = User(email=invitation.email, display_name=display_name.strip())
        try:
            validate_password(password, candidate)
        except DjangoValidationError as exc:
            raise ValidationError({"password": list(exc.messages)}) from exc
        acting_user = User.objects.create_user(
            email=invitation.email,
            display_name=display_name.strip(),
            password=password,
            can_create_projects=False,
        )
    now = timezone.now()
    if Membership.objects.filter(
        project=project, user=acting_user, revoked_at__isnull=True
    ).exists():
        raise Conflict("User is already a member of this project.")
    if (
        invitation.role == Role.OWNER
        and invitation.membership_expires_at is not None
        and not _has_non_expiring_owner(project.id)
    ):
        raise Conflict("A project must keep at least one active owner.")
    membership = Membership.objects.create(
        project=project,
        user=acting_user,
        role=invitation.role,
        can_approve=invitation.can_approve,
        can_view_prices=invitation.can_view_prices,
        can_view_budget=invitation.can_view_budget,
        can_view_orders=invitation.can_view_orders,
        require_mfa=invitation.require_mfa,
        expires_at=invitation.membership_expires_at,
        created_by=invitation.invited_by,
    )
    invitation.accepted_at = now
    invitation.save(update_fields=["accepted_at", "updated_at"])
    audit_services.record(
        project.id,
        acting_user,
        audit_events.MEMBERSHIP_ACCEPTED,
        "membership",
        membership.id,
        {"role": invitation.role},
        request_id,
    )
    clear_throttle("invite_accept_ip", ip)
    return membership


# ---------------------------------------------------------------------------
# Account anonymisation helpers (ADR 0035)
# ---------------------------------------------------------------------------


@transaction.atomic
def revoke_memberships_for_anonymisation(user: User, request_id: str = "") -> list[UUID]:
    """Revoke a user's memberships without breaking last-owner protection.

    An active sole-owner membership is left untouched so the project keeps an
    active owner; all other non-revoked memberships are revoked (history is
    preserved, nothing is deleted) and audited with ids/enums only.
    """
    now = timezone.now()
    rows = list(
        Membership.objects.filter(user=user, revoked_at__isnull=True)
        .order_by("project_id", "id")
        .values_list("id", "project_id")
    )
    by_project: dict[UUID, list[UUID]] = {}
    for membership_id, project_id in rows:
        by_project.setdefault(project_id, []).append(membership_id)
    revoked: list[UUID] = []
    for project_id in sorted(by_project, key=str):
        locked_project = _lock_project_for_owners(project_id)
        for membership_id in by_project[project_id]:
            target = Membership.objects.select_for_update().get(id=membership_id)
            if target.revoked_at is not None:
                continue
            if (
                target.role == Role.OWNER
                and target.is_active_at(now)
                and not _has_non_expiring_owner(locked_project.id, exclude_id=target.id)
            ):
                continue
            target.revoked_at = now
            target.revoked_by = None
            target.save(update_fields=["revoked_at", "revoked_by", "updated_at"])
            audit_services.record(
                locked_project.id,
                None,
                audit_events.MEMBERSHIP_REVOKED,
                "membership",
                target.id,
                {"cause": "user_anonymised"},
                request_id,
            )
            revoked.append(target.id)
    return revoked


@transaction.atomic
def revoke_invitations_for_anonymisation(email: str, request_id: str = "") -> list[UUID]:
    """Revoke pending invitations addressed to an email (ADR 0035)."""
    email_norm = normalize_email(email or "")
    if not email_norm:
        return []
    now = timezone.now()
    rows = list(
        Invitation.objects.filter(
            email=email_norm, accepted_at__isnull=True, revoked_at__isnull=True
        )
        .order_by("project_id", "id")
        .values_list("id", "project_id")
    )
    by_project: dict[UUID, list[UUID]] = {}
    for invitation_id, project_id in rows:
        by_project.setdefault(project_id, []).append(invitation_id)
    revoked: list[UUID] = []
    for project_id in sorted(by_project, key=str):
        locked_project = _lock_project_for_owners(project_id)
        for invitation_id in by_project[project_id]:
            target = Invitation.objects.select_for_update().get(id=invitation_id)
            if target.revoked_at is not None or target.accepted_at is not None:
                continue
            target.revoked_at = now
            target.save(update_fields=["revoked_at", "updated_at"])
            audit_services.record(
                locked_project.id,
                None,
                audit_events.MEMBERSHIP_REVOKED,
                "invitation",
                target.id,
                {"cause": "user_anonymised"},
                request_id,
            )
            revoked.append(target.id)
    return revoked
