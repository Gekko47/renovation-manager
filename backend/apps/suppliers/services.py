"""Suppliers services: all writes/business rules (plan 3.3/4.5, ADR 0018)."""

from typing import Any
from urllib.parse import urlparse

from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.projects.models import Project
from apps.projects.services import Conflict
from apps.suppliers import workflow
from apps.suppliers.models import Supplier, SupplierBranch, SupplierType


def _ensure_project_not_archived(project: Project) -> None:
    if project.is_archived:
        raise Conflict("Project is archived and read-only.")


def _verify_supplier_parent(project: Project, supplier: Any) -> None:
    """Same-project, non-archived parent check (S03; serializer alone is not enough)."""
    if supplier is None:
        raise ValidationError({"supplier": ["This field is required."]})
    if supplier.project_id != project.id:
        raise ValidationError({"supplier": ["Must belong to this project."]})
    if getattr(supplier, "archived_at", None) is not None:
        raise ValidationError({"supplier": ["Must not be archived."]})


def _verify_branch_parent(project: Project, supplier: Any, target: SupplierBranch) -> None:
    if target.project_id != project.id:
        raise ValidationError({"project": ["Branch belongs to another project."]})
    if supplier is not None and target.supplier_id != supplier.id:
        raise ValidationError({"supplier": ["Branch belongs to another supplier."]})


# --- Service-level validation (L3) ---
# The serializer is the HTTP boundary, but services are also called directly
# (tests, future tasks), so they re-validate with the same limits instead of
# silently truncating (phone was previously cut to 40 chars). HTTP behaviour
# is unchanged: the serializer still rejects first.


def _validate_name(value: Any) -> str:
    cleaned = str(value or "").strip()
    if not cleaned:
        raise ValidationError({"name": ["This field may not be blank."]})
    if len(cleaned) > 200:
        raise ValidationError({"name": ["Ensure this field has no more than 200 characters."]})
    return cleaned


def _validate_phone(value: Any) -> str:
    cleaned = str(value or "").strip()
    if len(cleaned) > 40:
        raise ValidationError({"phone": ["Ensure this field has no more than 40 characters."]})
    return cleaned


def _validate_email(value: Any) -> str:
    cleaned = str(value or "").strip()
    if not cleaned:
        return cleaned
    if len(cleaned) > 254:
        raise ValidationError({"email": ["Ensure this field has no more than 254 characters."]})
    try:
        validate_email(cleaned)
    except DjangoValidationError:
        raise ValidationError({"email": ["Enter a valid email address."]}) from None
    return cleaned


def _validate_website(value: Any) -> str:
    cleaned = str(value or "").strip()
    if len(cleaned) > 500:
        raise ValidationError({"website": ["Ensure this field has no more than 500 characters."]})
    if cleaned:
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValidationError({"website": ["Enter a valid http(s) URL."]})
    return cleaned


def _validate_supplier_type(value: Any) -> str:
    cleaned = str(value or "other")
    if cleaned not in SupplierType.values:
        raise ValidationError({"supplier_type": ["Must be a valid supplier type."]})
    return cleaned


def _lock_supplier(target: Supplier) -> Supplier:
    """Row-lock the supplier inside the caller's transaction (L2)."""
    return Supplier.objects.select_for_update().get(id=target.id)


def _lock_branch(target: SupplierBranch) -> SupplierBranch:
    """Row-lock the branch inside the caller's transaction (L2)."""
    return SupplierBranch.objects.select_for_update().get(id=target.id)


# --- Supplier ---
@transaction.atomic
def create_supplier(
    actor: User, project: Project, data: dict[str, Any], request_id: str = ""
) -> Supplier:
    _ensure_project_not_archived(project)
    supplier = Supplier.objects.create(
        project=project,
        name=_validate_name(data.get("name")),
        supplier_type=_validate_supplier_type(data.get("supplier_type")),
        website=_validate_website(data.get("website")),
        phone=_validate_phone(data.get("phone")),
        email=_validate_email(data.get("email")),
        internal_notes=str(data.get("internal_notes") or ""),
    )
    audit_services.record(
        project.id, actor, audit_events.SUPPLIER_CREATED, "supplier", supplier.id, {}, request_id
    )
    return supplier


@transaction.atomic
def update_supplier(
    actor: User, project: Project, target: Supplier, data: dict[str, Any], request_id: str = ""
) -> Supplier:
    _ensure_project_not_archived(project)
    target = _lock_supplier(target)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Supplier belongs to another project."]})
    if target.is_archived:
        raise Conflict("Supplier is archived.")
    validators = {
        "name": _validate_name,
        "supplier_type": _validate_supplier_type,
        "website": _validate_website,
        "phone": _validate_phone,
        "email": _validate_email,
    }
    for field in ("name", "supplier_type", "website", "phone", "email", "internal_notes"):
        if field in data and data[field] is not None:
            if field == "internal_notes":
                value: Any = str(data[field])
            else:
                value = validators[field](data[field])
            setattr(target, field, value)
    target.save()
    audit_services.record(
        project.id, actor, audit_events.SUPPLIER_UPDATED, "supplier", target.id, {}, request_id
    )
    return target


@transaction.atomic
def archive_supplier(
    actor: User, project: Project, target: Supplier, request_id: str = ""
) -> Supplier:
    _ensure_project_not_archived(project)
    target = _lock_supplier(target)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Supplier belongs to another project."]})
    if target.is_archived:
        raise Conflict("Supplier is already archived.")
    # ADR-3: no cascade to branches; guard registry stub (Phase 9 registers
    # the open-orders veto). A veto blocks archiving with 409.
    veto = workflow.archive_guard_veto(target)
    if veto:
        raise Conflict(veto)
    target.archived_at = timezone.now()
    target.archived_by = actor
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id, actor, audit_events.SUPPLIER_ARCHIVED, "supplier", target.id, {}, request_id
    )
    return target


@transaction.atomic
def restore_supplier(
    actor: User, project: Project, target: Supplier, request_id: str = ""
) -> Supplier:
    _ensure_project_not_archived(project)
    target = _lock_supplier(target)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Supplier belongs to another project."]})
    if not target.is_archived:
        raise Conflict("Supplier is not archived.")
    target.archived_at = None
    target.archived_by = None
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id, actor, audit_events.SUPPLIER_RESTORED, "supplier", target.id, {}, request_id
    )
    return target


# --- SupplierBranch ---
@transaction.atomic
def create_branch(
    actor: User,
    project: Project,
    supplier: Supplier,
    data: dict[str, Any],
    request_id: str = "",
) -> SupplierBranch:
    _ensure_project_not_archived(project)
    _verify_supplier_parent(project, supplier)
    branch = SupplierBranch.objects.create(
        project=project,
        supplier=supplier,
        name=_validate_name(data.get("name")),
        address=str(data.get("address") or ""),
        phone=_validate_phone(data.get("phone")),
        email=_validate_email(data.get("email")),
        internal_notes=str(data.get("internal_notes") or ""),
    )
    audit_services.record(
        project.id,
        actor,
        audit_events.SUPPLIER_BRANCH_CREATED,
        "supplier_branch",
        branch.id,
        {},
        request_id,
    )
    return branch


@transaction.atomic
def update_branch(
    actor: User,
    project: Project,
    supplier: Supplier,
    target: SupplierBranch,
    data: dict[str, Any],
    request_id: str = "",
) -> SupplierBranch:
    _ensure_project_not_archived(project)
    target = _lock_branch(target)
    _verify_branch_parent(project, supplier, target)
    _verify_supplier_parent(project, supplier)
    if target.is_archived:
        raise Conflict("Branch is archived.")
    validators = {"name": _validate_name, "phone": _validate_phone, "email": _validate_email}
    for field in ("name", "address", "phone", "email", "internal_notes"):
        if field in data and data[field] is not None:
            if field in validators:
                value: Any = validators[field](data[field])
            else:
                value = str(data[field])
            setattr(target, field, value)
    target.save()
    audit_services.record(
        project.id,
        actor,
        audit_events.SUPPLIER_BRANCH_UPDATED,
        "supplier_branch",
        target.id,
        {},
        request_id,
    )
    return target


@transaction.atomic
def archive_branch(
    actor: User,
    project: Project,
    supplier: Supplier,
    target: SupplierBranch,
    request_id: str = "",
) -> SupplierBranch:
    _ensure_project_not_archived(project)
    target = _lock_branch(target)
    _verify_branch_parent(project, supplier, target)
    if target.is_archived:
        raise Conflict("Branch is already archived.")
    target.archived_at = timezone.now()
    target.archived_by = actor
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id,
        actor,
        audit_events.SUPPLIER_BRANCH_ARCHIVED,
        "supplier_branch",
        target.id,
        {},
        request_id,
    )
    return target


@transaction.atomic
def restore_branch(
    actor: User,
    project: Project,
    supplier: Supplier,
    target: SupplierBranch,
    request_id: str = "",
) -> SupplierBranch:
    _ensure_project_not_archived(project)
    target = _lock_branch(target)
    _verify_branch_parent(project, supplier, target)
    if not target.is_archived:
        raise Conflict("Branch is not archived.")
    # Branches of an archived supplier stay hidden (ADR-3): restoring a
    # branch requires an active supplier.
    _verify_supplier_parent(project, supplier)
    target.archived_at = None
    target.archived_by = None
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id,
        actor,
        audit_events.SUPPLIER_BRANCH_RESTORED,
        "supplier_branch",
        target.id,
        {},
        request_id,
    )
    return target
