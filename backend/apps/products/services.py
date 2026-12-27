"""Products services: all writes/business rules (plan 3.3/4.5, ADR 0019)."""

import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any
from urllib.parse import urlparse

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.core.edit_version import ensure_unchanged
from apps.products import workflow
from apps.products.models import (
    Availability,
    DimensionUnit,
    Offer,
    OfferPrice,
    OptionStatus,
    OptionStatusEvent,
    PriceSource,
    ProductOption,
)
from apps.projects.models import PriceBasis, Project
from apps.projects.services import Conflict
from apps.requirements.models import Requirement

_TEXT_FIELDS = (
    "description",
    "manufacturer",
    "model_number",
    "sku",
    "range_name",
    "variant",
    "style",
    "colour",
    "colour_code",
    "finish",
    "material",
    "warranty_info",
    "certifications",
    "installation_notes",
    "technical_notes",
    "internal_notes",
)
_MAX_TEXT = 200


def _ensure_project_not_archived(project: Project) -> None:
    if project.is_archived:
        raise Conflict("Project is archived and read-only.")


# --- Validators (shared by serializers and services; ADR 0019 M3-M5/M9/M10) ---


def validate_name(value: Any) -> str:
    cleaned = str(value or "").strip()
    if not cleaned:
        raise ValidationError({"name": ["This field may not be blank."]})
    if len(cleaned) > 200:
        raise ValidationError({"name": ["Ensure this field has no more than 200 characters."]})
    return cleaned


def validate_barcode(value: Any) -> str:
    cleaned = str(value or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) > 64:
        raise ValidationError({"barcode": ["Ensure this field has no more than 64 characters."]})
    if not cleaned.isprintable():
        raise ValidationError({"barcode": ["Barcode must be printable."]})
    if cleaned.isdigit() and len(cleaned) in (8, 12, 13, 14):
        if not _gtin_check_digit_ok(cleaned):
            raise ValidationError({"barcode": ["Invalid GTIN check digit."]})
    return cleaned


def _gtin_check_digit_ok(digits: str) -> bool:
    body = digits[:-1]
    check = int(digits[-1])
    total = 0
    for index, ch in enumerate(reversed(body)):
        total += int(ch) * (3 if index % 2 == 0 else 1)
    return (10 - (total % 10)) % 10 == check


def validate_specifications(value: Any) -> list[dict[str, str]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValidationError({"specifications": ["Specifications must be a list."]})
    if len(value) > 50:
        raise ValidationError({"specifications": ["At most 50 specifications are allowed."]})
    cleaned: list[dict[str, str]] = []
    for entry in value:
        if not isinstance(entry, dict):
            raise ValidationError({"specifications": ["Each specification must be an object."]})
        extra = set(entry) - {"name", "value", "unit"}
        if extra:
            raise ValidationError({"specifications": ["Specification keys are name, value, unit."]})
        name = str(entry.get("name") or "").strip()
        val = str(entry.get("value") or "").strip()
        if not name:
            raise ValidationError({"specifications": ["Specification name is required."]})
        if not val:
            raise ValidationError({"specifications": ["Specification value is required."]})
        if len(name) > 200 or len(val) > 200:
            raise ValidationError(
                {"specifications": ["Specification name/value must be at most 200 characters."]}
            )
        item: dict[str, str] = {"name": name, "value": val}
        if "unit" in entry and entry.get("unit") is not None:
            unit = str(entry.get("unit") or "").strip()
            if len(unit) > 200:
                raise ValidationError(
                    {"specifications": ["Specification unit must be at most 200 characters."]}
                )
            if unit:
                item["unit"] = unit
        cleaned.append(item)
    return cleaned


def validate_dimension(value: Any, field: str) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError):
        raise ValidationError({field: ["Enter a number."]}) from None
    if dec < 0:
        raise ValidationError({field: ["Must be zero or greater."]})
    return dec


def validate_dimension_unit(value: Any) -> str:
    cleaned = str(value or "mm")
    if cleaned not in DimensionUnit.values:
        raise ValidationError({"dimension_unit": ["Must be a valid dimension unit."]})
    return cleaned


def validate_product_url(value: Any) -> str:
    cleaned = str(value or "").strip()
    if len(cleaned) > 500:
        raise ValidationError(
            {"product_url": ["Ensure this field has no more than 500 characters."]}
        )
    if cleaned:
        parsed = urlparse(cleaned)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ValidationError({"product_url": ["Enter a valid http(s) URL."]})
    return cleaned


def validate_currency(value: Any) -> str:
    cleaned = str(value or "").strip().upper()
    if not re.fullmatch(r"[A-Z]{3}", cleaned):
        raise ValidationError({"currency": ["Enter a 3-letter currency code."]})
    return cleaned


def validate_amount(value: Any) -> Decimal:
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError({"amount": ["Enter a number."]}) from None
    if dec < 0:
        raise ValidationError({"amount": ["Must be zero or greater."]})
    return dec


def validate_tax_rate(value: Any) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError({"tax_rate": ["Enter a number."]}) from None
    if dec < 0 or dec > 100:
        raise ValidationError({"tax_rate": ["Must be between 0 and 100."]})
    return dec


def validate_tax_basis(value: Any) -> str:
    cleaned = str(value or PriceBasis.INCLUSIVE)
    if cleaned not in PriceBasis.values:
        raise ValidationError({"tax_basis": ["Must be a valid tax basis."]})
    return cleaned


def validate_source(value: Any) -> str:
    cleaned = str(value or PriceSource.MANUAL)
    if cleaned not in PriceSource.values:
        raise ValidationError({"source": ["Must be a valid price source."]})
    return cleaned


def validate_availability(value: Any) -> str:
    cleaned = str(value or Availability.UNKNOWN)
    if cleaned not in Availability.values:
        raise ValidationError({"availability": ["Must be a valid availability."]})
    return cleaned


def validate_lead_time(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        ivalue = int(value)
    except (TypeError, ValueError):
        raise ValidationError({"lead_time_days": ["Enter a whole number."]}) from None
    if ivalue < 0:
        raise ValidationError({"lead_time_days": ["Must be zero or greater."]})
    return ivalue


def _validate_short_text(value: Any, field: str) -> str:
    cleaned = str(value or "")
    if len(cleaned) > _MAX_TEXT:
        raise ValidationError(
            {field: [f"Ensure this field has no more than {_MAX_TEXT} characters."]}
        )
    return cleaned


def _coerce_date(value: Any, field: str) -> date:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise ValidationError({field: ["Enter a valid date (YYYY-MM-DD)."]}) from None


# --- Parent verification (S03) ---


def _verify_requirement(project: Project, requirement: Any) -> None:
    if requirement is None:
        return
    if requirement.project_id != project.id:
        raise ValidationError({"requirement": ["Must belong to this project."]})
    if getattr(requirement, "archived_at", None) is not None:
        raise ValidationError({"requirement": ["Must not be archived."]})


def _verify_supplier(project: Project, supplier: Any) -> None:
    if supplier is None:
        raise ValidationError({"supplier": ["This field is required."]})
    if supplier.project_id != project.id:
        raise ValidationError({"supplier": ["Must belong to this project."]})
    if getattr(supplier, "archived_at", None) is not None:
        raise ValidationError({"supplier": ["Must not be archived."]})


def _verify_branch(project: Project, supplier: Any, branch: Any) -> None:
    if branch is None:
        return
    if branch.project_id != project.id:
        raise ValidationError({"branch": ["Must belong to this project."]})
    if getattr(branch, "archived_at", None) is not None:
        raise ValidationError({"branch": ["Must not be archived."]})
    if supplier is not None and branch.supplier_id != supplier.id:
        raise ValidationError({"branch": ["Branch belongs to another supplier."]})


def _lock_option(target: ProductOption) -> ProductOption:
    return ProductOption.objects.select_for_update().get(id=target.id)


def _lock_offer(target: Offer) -> Offer:
    return Offer.objects.select_for_update().get(id=target.id)


def _option_fields(data: dict[str, Any], current: ProductOption | None) -> dict[str, Any]:
    """Validate + collect writable option fields from data (merged with current)."""
    out: dict[str, Any] = {}
    if current is None or "name" in data:
        out["name"] = validate_name(data.get("name"))
    for field in _TEXT_FIELDS:
        if field in data and data[field] is not None:
            out[field] = (
                _validate_short_text(data[field], field)
                if field
                not in (
                    "description",
                    "warranty_info",
                    "certifications",
                    "installation_notes",
                    "technical_notes",
                    "internal_notes",
                )
                else str(data[field])
            )
    if "barcode" in data:
        out["barcode"] = validate_barcode(data.get("barcode"))
    if "product_url" in data:
        out["product_url"] = validate_product_url(data.get("product_url"))
    for field in ("width", "height", "depth"):
        if field in data:
            out[field] = validate_dimension(data.get(field), field)
    if "dimension_unit" in data:
        out["dimension_unit"] = validate_dimension_unit(data.get("dimension_unit"))
    if "specifications" in data:
        out["specifications"] = validate_specifications(data.get("specifications"))
    if "is_draft" in data:
        out["is_draft"] = bool(data.get("is_draft"))
    return out


# --- ProductOption ---
def _default_option_name(requirement: Requirement) -> str:
    """The name of the item, numbered in the order the alternatives were added."""
    taken = {name.lower() for name in requirement.product_options.values_list("name", flat=True)}
    number = len(taken) + 1
    while (name := f"{requirement.name[:190]} {number}").lower() in taken:
        number += 1
    return name


@transaction.atomic
def create_option(
    actor: User, project: Project, data: dict[str, Any], request_id: str = ""
) -> ProductOption:
    _ensure_project_not_archived(project)
    requirement = data.get("requirement")
    is_draft = bool(data.get("is_draft", False))
    if requirement is None and not is_draft:
        raise ValidationError({"requirement": ["Requirement is required unless is_draft."]})
    _verify_requirement(project, requirement)
    if requirement is not None and not str(data.get("name") or "").strip():
        data = {**data, "name": _default_option_name(requirement)}
    fields = _option_fields(data, None)
    fields.pop("is_draft", None)  # passed explicitly below
    option = ProductOption.objects.create(
        project=project,
        requirement=requirement,
        is_draft=is_draft,
        status=OptionStatus.CANDIDATE,
        **fields,
    )
    audit_services.record(
        project.id, actor, audit_events.OPTION_CREATED, "product_option", option.id, {}, request_id
    )
    return option


@transaction.atomic
def update_option(
    actor: User,
    project: Project,
    target: ProductOption,
    data: dict[str, Any],
    request_id: str = "",
    if_match: str | None = None,
) -> ProductOption:
    _ensure_project_not_archived(project)
    target = _lock_option(target)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Option belongs to another project."]})
    if target.is_archived:
        raise Conflict("Option is archived.")
    ensure_unchanged(if_match, target)
    # Draft completion is the dedicated Phase 13 complete endpoint (ADR 0026
    # BLOCKER-1): PATCH must not complete a draft, nor draft a non-draft.
    if target.is_draft:
        if "is_draft" in data and not bool(data.get("is_draft")):
            raise ValidationError({"is_draft": ["Use the complete endpoint to complete a draft."]})
        if "requirement" in data and data.get("requirement") is not None:
            new_req_id = getattr(data.get("requirement"), "id", None)
            if target.requirement_id is None or new_req_id != target.requirement_id:
                raise ValidationError(
                    {
                        "requirement": [
                            "Setting a requirement on a draft completes it; "
                            "use the complete endpoint."
                        ]
                    }
                )
    elif "is_draft" in data and bool(data.get("is_draft")):
        raise ValidationError({"is_draft": ["Cannot mark a non-draft option as draft."]})
    if "requirement" in data:
        _verify_requirement(project, data.get("requirement"))
        target.requirement = data.get("requirement")
    fields = _option_fields(data, target)
    # Merged draft/requirement invariant (B7).
    merged_draft = fields.get("is_draft", target.is_draft)
    merged_req = target.requirement
    if merged_req is None and not merged_draft:
        raise ValidationError({"requirement": ["Requirement is required unless is_draft."]})
    for field, value in fields.items():
        setattr(target, field, value)
    target.save()
    audit_services.record(
        project.id, actor, audit_events.OPTION_UPDATED, "product_option", target.id, {}, request_id
    )
    return target


@transaction.atomic
def complete_option(
    actor: User, project: Project, target: ProductOption, data: dict[str, Any], request_id: str = ""
) -> ProductOption:
    """Complete a draft option (Phase 13, ADR 0026 BLOCKER-1).

    Requirement-only body; re-verifies same-project/non-archived requirement
    and a non-blank stored name; sets requirement, clears is_draft, leaves
    status untouched (candidate). Archived or non-draft targets -> 409.
    """
    _ensure_project_not_archived(project)
    locked = _lock_option(target)
    if locked.project_id != project.id:
        raise ValidationError({"project": ["Option belongs to another project."]})
    if locked.is_archived:
        raise Conflict("Option is archived.")
    if not locked.is_draft:
        raise Conflict("Option is not a draft.")
    requirement = data.get("requirement")
    if requirement is None:
        raise ValidationError({"requirement": ["This field is required."]})
    # Re-fetch inside the transaction so a concurrent archive/transfer between
    # serializer validation and this service call cannot slip through.
    requirement_id = getattr(requirement, "pk", requirement)
    fresh_requirement = Requirement.objects.filter(pk=requirement_id).first()
    if fresh_requirement is None:
        raise ValidationError({"requirement": ["Must belong to this project."]})
    _verify_requirement(project, fresh_requirement)
    validate_name(locked.name)
    locked.requirement = fresh_requirement
    locked.is_draft = False
    locked.save(update_fields=["requirement", "is_draft", "updated_at"])
    audit_services.record(
        project.id,
        actor,
        audit_events.OPTION_COMPLETED,
        "product_option",
        locked.id,
        {},
        request_id,
    )
    return locked


@transaction.atomic
def archive_option(
    actor: User, project: Project, target: ProductOption, request_id: str = ""
) -> ProductOption:
    _ensure_project_not_archived(project)
    target = _lock_option(target)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Option belongs to another project."]})
    if target.is_archived:
        raise Conflict("Option is already archived.")
    veto = workflow.option_archive_veto(target)
    if veto:
        raise Conflict(veto)
    target.archived_at = timezone.now()
    target.archived_by = actor
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id, actor, audit_events.OPTION_ARCHIVED, "product_option", target.id, {}, request_id
    )
    return target


@transaction.atomic
def restore_option(
    actor: User, project: Project, target: ProductOption, request_id: str = ""
) -> ProductOption:
    _ensure_project_not_archived(project)
    target = _lock_option(target)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Option belongs to another project."]})
    if not target.is_archived:
        raise Conflict("Option is not archived.")
    target.archived_at = None
    target.archived_by = None
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id, actor, audit_events.OPTION_RESTORED, "product_option", target.id, {}, request_id
    )
    return target


@transaction.atomic
def change_option_status(
    actor: User,
    project: Project,
    target: ProductOption,
    to_status: str,
    reason: str = "",
    request_id: str = "",
) -> ProductOption:
    _ensure_project_not_archived(project)
    if to_status == OptionStatus.REJECTED and target.requirement_id is not None:
        # Lock order requirement -> decision -> option everywhere (ADR 0021
        # M10; review M-1): the reject hook locks decision rows, while
        # approve_decision locks requirement -> decision -> option. Locking
        # the requirement first here prevents a reject/approve deadlock.
        Requirement.objects.select_for_update().get(id=target.requirement_id)
    locked = _lock_option(target)
    if locked.project_id != project.id:
        raise ValidationError({"project": ["Option belongs to another project."]})
    if to_status not in OptionStatus.values:
        raise ValidationError({"to": ["Must be a valid option status."]})
    if locked.is_archived:
        raise workflow.InvalidTransition("Option is archived.")
    if locked.is_draft:
        raise workflow.InvalidTransition("Draft options cannot change status.")
    from_status = str(locked.status)
    if not workflow.is_manual_transition_allowed(locked, to_status):
        raise workflow.InvalidTransition(f"Cannot transition from {from_status} to {to_status}.")
    clean_reason = str(reason or "")[:500]
    locked.status = to_status
    if to_status == OptionStatus.REJECTED:
        locked.rejection_reason = clean_reason
    elif from_status == OptionStatus.REJECTED:
        locked.rejection_reason = ""
    locked.save(update_fields=["status", "rejection_reason", "updated_at"])
    OptionStatusEvent.objects.create(
        project=project,
        option=locked,
        from_status=from_status,
        to_status=to_status,
        actor=actor,
        reason=clean_reason,
    )
    # Reason lives ONLY on the event row, never in audit metadata (B8).
    audit_services.record(
        project.id,
        actor,
        audit_events.OPTION_STATUS_CHANGED,
        "product_option",
        locked.id,
        {"from_status": from_status, "to_status": to_status},
        request_id,
    )
    if to_status == OptionStatus.REJECTED:
        # ADR 0021 B3: decisions hook auto-declines proposed decisions for
        # this option inside this transaction.
        workflow.run_option_reject_hooks(actor, project, locked, clean_reason, request_id)
    return locked


@transaction.atomic
def set_option_status_system(
    actor: User,
    project: Project,
    target: ProductOption,
    to_status: str,
    reason: str = "",
    request_id: str = "",
) -> ProductOption:
    """System-only option transition (ADR 0021 B2): decision service only.

    Validates SYSTEM_TRANSITIONS, writes the status-event row + audit event
    exactly once. Never exposed as an endpoint.
    """
    _ensure_project_not_archived(project)
    locked = _lock_option(target)
    if locked.project_id != project.id:
        raise ValidationError({"project": ["Option belongs to another project."]})
    if to_status not in OptionStatus.values:
        raise ValidationError({"to": ["Must be a valid option status."]})
    from_status = str(locked.status)
    if not workflow.is_system_transition_allowed(locked, to_status):
        raise workflow.InvalidTransition(f"Cannot transition from {from_status} to {to_status}.")
    clean_reason = str(reason or "")[:500]
    locked.status = to_status
    if to_status == OptionStatus.APPROVED:
        locked.rejection_reason = ""
    locked.save(update_fields=["status", "rejection_reason", "updated_at"])
    OptionStatusEvent.objects.create(
        project=project,
        option=locked,
        from_status=from_status,
        to_status=to_status,
        actor=actor,
        reason=clean_reason,
    )
    audit_services.record(
        project.id,
        actor,
        audit_events.OPTION_STATUS_CHANGED,
        "product_option",
        locked.id,
        {"from_status": from_status, "to_status": to_status},
        request_id,
    )
    return locked


@transaction.atomic
def set_preferred_offer(
    actor: User,
    project: Project,
    option: ProductOption,
    offer: Offer,
    request_id: str = "",
) -> ProductOption:
    _ensure_project_not_archived(project)
    locked = _lock_option(option)
    if locked.project_id != project.id:
        raise ValidationError({"project": ["Option belongs to another project."]})
    if locked.is_archived:
        raise Conflict("Option is archived.")
    if offer is None:
        raise ValidationError({"offer": ["This field is required."]})
    if offer.project_id != project.id:
        raise ValidationError({"offer": ["Must belong to this project."]})
    if offer.option_id != locked.id:
        raise ValidationError({"offer": ["Offer belongs to another option."]})
    if offer.is_archived:
        raise ValidationError({"offer": ["Must not be archived."]})
    locked.preferred_offer = offer
    locked.save(update_fields=["preferred_offer", "updated_at"])
    audit_services.record(
        project.id,
        actor,
        audit_events.OPTION_PREFERRED_OFFER_CHANGED,
        "product_option",
        locked.id,
        {"offer_id": str(offer.id)},
        request_id,
    )
    return locked


# --- Offer ---
@transaction.atomic
def create_offer(
    actor: User,
    project: Project,
    option: ProductOption,
    data: dict[str, Any],
    request_id: str = "",
) -> Offer:
    _ensure_project_not_archived(project)
    locked_option = _lock_option(option)
    if locked_option.project_id != project.id:
        raise ValidationError({"project": ["Option belongs to another project."]})
    if locked_option.is_archived:
        raise ValidationError({"option": ["Must not be archived."]})
    supplier = data.get("supplier")
    branch = data.get("branch")
    _verify_supplier(project, supplier)
    _verify_branch(project, supplier, branch)
    if supplier is None:  # unreachable after _verify_supplier; narrows for mypy
        raise ValidationError({"supplier": ["This field is required."]})
    is_first = not Offer.objects.filter(option_id=locked_option.id).exists()
    offer = Offer.objects.create(
        project=project,
        option=locked_option,
        supplier=supplier,
        branch=branch,
        supplier_sku=_validate_short_text(data.get("supplier_sku"), "supplier_sku"),
        availability=validate_availability(data.get("availability")),
        lead_time_days=validate_lead_time(data.get("lead_time_days")),
        internal_notes=str(data.get("internal_notes") or ""),
    )
    audit_services.record(
        project.id, actor, audit_events.OFFER_CREATED, "offer", offer.id, {}, request_id
    )
    if is_first:
        locked_option.preferred_offer = offer
        locked_option.save(update_fields=["preferred_offer", "updated_at"])
        audit_services.record(
            project.id,
            actor,
            audit_events.OPTION_PREFERRED_OFFER_CHANGED,
            "product_option",
            locked_option.id,
            {"offer_id": str(offer.id)},
            request_id,
        )
    return offer


@transaction.atomic
def update_offer(
    actor: User,
    project: Project,
    option: ProductOption,
    target: Offer,
    data: dict[str, Any],
    request_id: str = "",
) -> Offer:
    _ensure_project_not_archived(project)
    target = _lock_offer(target)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Offer belongs to another project."]})
    if target.option_id != option.id:
        raise ValidationError({"option": ["Offer belongs to another option."]})
    if target.is_archived:
        raise Conflict("Offer is archived.")
    supplier = data.get("supplier", target.supplier)
    branch = data.get("branch", target.branch)
    if "supplier" in data or "branch" in data:
        _verify_supplier(project, supplier)
        _verify_branch(project, supplier, branch)
        target.supplier = supplier
        target.branch = branch
    if "supplier_sku" in data:
        target.supplier_sku = _validate_short_text(data.get("supplier_sku"), "supplier_sku")
    if "availability" in data:
        target.availability = validate_availability(data.get("availability"))
    if "lead_time_days" in data:
        target.lead_time_days = validate_lead_time(data.get("lead_time_days"))
    if "internal_notes" in data and data["internal_notes"] is not None:
        target.internal_notes = str(data["internal_notes"])
    target.save()
    audit_services.record(
        project.id, actor, audit_events.OFFER_UPDATED, "offer", target.id, {}, request_id
    )
    return target


@transaction.atomic
def archive_offer(
    actor: User,
    project: Project,
    option: ProductOption,
    target: Offer,
    request_id: str = "",
) -> Offer:
    _ensure_project_not_archived(project)
    # Lock the option row too (mirrors create_offer): the preferred-offer
    # check below must not race a concurrent set_preferred_offer (MINOR 6).
    locked_option = _lock_option(option)
    target = _lock_offer(target)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Offer belongs to another project."]})
    if target.option_id != locked_option.id:
        raise ValidationError({"option": ["Offer belongs to another option."]})
    if target.is_archived:
        raise Conflict("Offer is already archived.")
    if locked_option.preferred_offer_id == target.id:
        raise Conflict("Cannot archive the preferred offer.")
    target.archived_at = timezone.now()
    target.archived_by = actor
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id, actor, audit_events.OFFER_ARCHIVED, "offer", target.id, {}, request_id
    )
    return target


@transaction.atomic
def restore_offer(
    actor: User,
    project: Project,
    option: ProductOption,
    target: Offer,
    request_id: str = "",
) -> Offer:
    _ensure_project_not_archived(project)
    target = _lock_offer(target)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Offer belongs to another project."]})
    if target.option_id != option.id:
        raise ValidationError({"option": ["Offer belongs to another option."]})
    if not target.is_archived:
        raise Conflict("Offer is not archived.")
    target.archived_at = None
    target.archived_by = None
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id, actor, audit_events.OFFER_RESTORED, "offer", target.id, {}, request_id
    )
    return target


# --- OfferPrice (append-only) ---
@transaction.atomic
def add_offer_price(
    actor: User,
    project: Project,
    offer: Offer,
    data: dict[str, Any],
    request_id: str = "",
) -> OfferPrice:
    _ensure_project_not_archived(project)
    locked_offer = _lock_offer(offer)
    if locked_offer.project_id != project.id:
        raise ValidationError({"project": ["Offer belongs to another project."]})
    if locked_offer.is_archived:
        raise Conflict("Offer is archived.")
    amount = validate_amount(data.get("amount"))
    currency = validate_currency(data.get("currency"))
    tax_basis = validate_tax_basis(data.get("tax_basis"))
    tax_rate = validate_tax_rate(data.get("tax_rate"))
    if data.get("captured_on") is None:
        raise ValidationError({"captured_on": ["This field is required."]})
    captured_on = _coerce_date(data.get("captured_on"), "captured_on")
    valid_until_raw = data.get("valid_until")
    valid_until = _coerce_date(valid_until_raw, "valid_until") if valid_until_raw else None
    if valid_until is not None and valid_until < captured_on:
        raise ValidationError({"valid_until": ["Must be on or after captured_on."]})
    source = validate_source(data.get("source"))
    source_reference = str(data.get("source_reference") or "").strip()
    if len(source_reference) > 200:
        raise ValidationError(
            {"source_reference": ["Ensure this field has no more than 200 characters."]}
        )
    price = OfferPrice.objects.create(
        project=project,
        offer=locked_offer,
        amount=amount,
        currency=currency,
        tax_basis=tax_basis,
        tax_rate=tax_rate,
        captured_on=captured_on,
        valid_until=valid_until,
        source=source,
        source_reference=source_reference,
        created_by=actor,
    )
    audit_services.record(
        project.id,
        actor,
        audit_events.OFFER_PRICE_CREATED,
        "offer_price",
        price.id,
        {"amount": str(amount), "currency": currency},
        request_id,
    )
    return price
