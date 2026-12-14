"""Decisions services: all writes/business rules (plan 3.3/4.4/4.5, ADR 0021).

Lock order everywhere: requirement -> decision -> option (M10).
"""

from decimal import Decimal, InvalidOperation
from typing import Any, cast

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from apps.accounts.models import User
from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.decisions import guards, workflow
from apps.decisions.models import Decision
from apps.products.models import ProductOption
from apps.products.services import set_option_status_system
from apps.projects.models import Project
from apps.projects.services import Conflict
from apps.requirements import workflow as req_workflow
from apps.requirements.models import Requirement
from apps.requirements.services import set_requirement_status_system

PROPOSE_BLOCKED_STATUSES = {
    "ordered",
    "partially_delivered",
    "delivered",
    "installed",
    "cancelled",
}
APPROVE_BLOCKED_STATUSES = {
    "on_hold",
    "cancelled",
    "ordered",
    "partially_delivered",
    "delivered",
    "installed",
}


class DecisionInUse(APIException):
    status_code = 409
    default_code = "decision_in_use"

    def __init__(self, message: str = "Decision is in use by an order.") -> None:
        super().__init__(detail={"code": "decision_in_use", "message": message, "details": {}})


def _ensure_project_not_archived(project: Project) -> None:
    if project.is_archived:
        raise Conflict("Project is archived and read-only.")


def _lock_requirement(target: Requirement) -> Requirement:
    return Requirement.objects.select_for_update().get(id=target.id)


def _lock_decision(target: Decision) -> Decision:
    return Decision.objects.select_for_update().get(id=target.id)


def _lock_option(target: ProductOption) -> ProductOption:
    return ProductOption.objects.select_for_update().get(id=target.id)


def _validate_quantity(value: Any) -> Decimal:
    try:
        dec = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        raise ValidationError({"quantity": ["Enter a number."]}) from None
    if dec <= 0:
        raise ValidationError({"quantity": ["Quantity must be greater than zero."]})
    return dec


def _clean_reason(value: Any) -> str:
    cleaned = str(value or "").strip()
    if len(cleaned) > 500:
        raise ValidationError({"reason": ["Ensure this field has no more than 500 characters."]})
    return cleaned


def _verify_option_for_decision(
    project: Project, requirement: Requirement, option: Any, *, for_approve: bool = False
) -> ProductOption:
    if option is None:
        raise ValidationError({"option": ["This field is required."]})
    if option.project_id != project.id:
        raise ValidationError({"option": ["Must belong to this project."]})
    if option.requirement_id != requirement.id:
        raise ValidationError({"option": ["Option belongs to another requirement."]})
    if option.is_draft:
        raise ValidationError({"option": ["Option must not be a draft."]})
    if option.archived_at is not None:
        raise ValidationError({"option": ["Option must not be archived."]})
    if str(option.status) == "rejected":
        raise ValidationError({"option": ["Option must not be rejected."]})
    if for_approve and str(option.status) not in ("candidate", "shortlisted"):
        raise workflow.InvalidTransition("Option must be candidate or shortlisted to approve.")
    return cast(ProductOption, option)


def _check_decision_in_use(decision: Decision) -> None:
    if guards.decision_in_use(decision):
        raise DecisionInUse()


@transaction.atomic
def propose_decision(
    actor: User,
    project: Project,
    requirement: Requirement,
    option: Any,
    data: dict[str, Any],
    request_id: str = "",
) -> Decision:
    _ensure_project_not_archived(project)
    locked_req = _lock_requirement(requirement)
    if locked_req.project_id != project.id:
        raise ValidationError({"project": ["Requirement belongs to another project."]})
    if locked_req.is_archived:
        raise Conflict("Requirement is archived.")
    if str(locked_req.status) in PROPOSE_BLOCKED_STATUSES:
        raise Conflict("Requirement cannot receive new decisions in its current status.")
    locked_option = _lock_option(option) if option is not None else None
    _verify_option_for_decision(project, locked_req, locked_option)
    assert locked_option is not None
    quantity_value = data.get("quantity")
    quantity = (
        _validate_quantity(quantity_value)
        if quantity_value is not None and quantity_value != ""
        else Decimal(str(locked_req.quantity))
    )
    if Decision.objects.filter(
        requirement_id=locked_req.id,
        option_id=locked_option.id,
        state__in=["proposed", "approved"],
    ).exists():
        raise Conflict("An active decision already exists for this option.")
    try:
        with transaction.atomic():
            decision = Decision.objects.create(
                project=project,
                requirement=locked_req,
                option=locked_option,
                quantity=quantity,
                state="proposed",
                is_exclusive=not bool(locked_req.allow_multiple_selections),
                proposed_by=actor,
                note=str(data.get("note") or ""),
            )
    except IntegrityError:
        raise Conflict("An active decision already exists for this option.") from None
    audit_services.record(
        project.id,
        actor,
        audit_events.DECISION_PROPOSED,
        "decision",
        decision.id,
        {"requirement_id": str(locked_req.id), "option_id": str(locked_option.id)},
        request_id,
    )
    if (
        str(locked_req.status) in req_workflow.PRE_DECISION_GROUP
        and str(locked_req.status) != "awaiting_decision"
    ):
        set_requirement_status_system(
            actor, project, locked_req, "awaiting_decision", "", request_id
        )
    return decision


@transaction.atomic
def approve_decision(
    actor: User, project: Project, target: Decision, request_id: str = ""
) -> Decision:
    _ensure_project_not_archived(project)
    # Lock order: requirement -> decision -> option (M10).
    locked_req = _lock_requirement(Requirement.objects.get(id=target.requirement_id))
    locked = _lock_decision(target)
    if locked.project_id != project.id or locked_req.project_id != project.id:
        raise ValidationError({"project": ["Decision belongs to another project."]})
    if str(locked.state) != "proposed":
        raise workflow.InvalidTransition(f"Cannot transition from {locked.state} to approved.")
    if locked_req.is_archived:
        raise workflow.InvalidTransition("Requirement is archived.")
    if str(locked_req.status) in APPROVE_BLOCKED_STATUSES:
        raise workflow.InvalidTransition(
            f"Cannot approve while requirement is {locked_req.status}."
        )
    locked_option = _lock_option(ProductOption.objects.get(id=locked.option_id))
    _verify_option_for_decision(project, locked_req, locked_option, for_approve=True)

    superseded: Decision | None = None
    if locked.is_exclusive:
        current = (
            Decision.objects.select_for_update()
            .filter(requirement_id=locked_req.id, state="approved", is_exclusive=True)
            .exclude(id=locked.id)
            .order_by("created_at")
            .first()
        )
        if current is not None:
            _check_decision_in_use(current)
            superseded = current

    now = timezone.now()
    if superseded is not None:
        original_decided_by = superseded.decided_by_id
        superseded.state = "superseded"
        superseded.decided_by = actor
        superseded.decided_at = now
        superseded.save(update_fields=["state", "decided_by", "decided_at", "updated_at"])
        audit_services.record(
            project.id,
            actor,
            audit_events.DECISION_SUPERSEDED,
            "decision",
            superseded.id,
            {
                "requirement_id": str(locked_req.id),
                "option_id": str(superseded.option_id),
                "superseded_by": str(locked.id),
                "original_decided_by": str(original_decided_by) if original_decided_by else None,
            },
            request_id,
        )
        superseded_option = _lock_option(ProductOption.objects.get(id=superseded.option_id))
        set_option_status_system(actor, project, superseded_option, "shortlisted", "", request_id)

    locked.state = "approved"
    locked.decided_by = actor
    locked.decided_at = now
    if superseded is not None:
        locked.supersedes = superseded
    try:
        with transaction.atomic():
            locked.save(
                update_fields=["state", "decided_by", "decided_at", "supersedes", "updated_at"]
            )
    except IntegrityError:
        raise Conflict("An approved decision already exists for this requirement.") from None
    audit_services.record(
        project.id,
        actor,
        audit_events.DECISION_APPROVED,
        "decision",
        locked.id,
        {
            "requirement_id": str(locked_req.id),
            "option_id": str(locked_option.id),
            "supersedes_id": str(superseded.id) if superseded else None,
        },
        request_id,
    )
    set_option_status_system(actor, project, locked_option, "approved", "", request_id)
    if (
        str(locked_req.status) in req_workflow.PRE_DECISION_GROUP
        or str(locked_req.status) == "ready_to_purchase"
    ):
        set_requirement_status_system(actor, project, locked_req, "approved", "", request_id)
    return locked


@transaction.atomic
def decline_decision(
    actor: User,
    project: Project,
    target: Decision,
    reason: str = "",
    request_id: str = "",
) -> Decision:
    _ensure_project_not_archived(project)
    locked_req = _lock_requirement(Requirement.objects.get(id=target.requirement_id))
    locked = _lock_decision(target)
    if locked.project_id != project.id or locked_req.project_id != project.id:
        raise ValidationError({"project": ["Decision belongs to another project."]})
    if str(locked.state) != "proposed":
        raise workflow.InvalidTransition(f"Cannot transition from {locked.state} to declined.")
    clean_reason = _clean_reason(reason)
    locked.state = "declined"
    locked.decided_by = actor
    locked.decided_at = timezone.now()
    locked.reason = clean_reason or None
    locked.save(update_fields=["state", "decided_by", "decided_at", "reason", "updated_at"])
    audit_services.record(
        project.id,
        actor,
        audit_events.DECISION_DECLINED,
        "decision",
        locked.id,
        {"requirement_id": str(locked.requirement_id), "option_id": str(locked.option_id)},
        request_id,
    )
    return locked


@transaction.atomic
def revoke_decision(
    actor: User,
    project: Project,
    target: Decision,
    reason: str = "",
    request_id: str = "",
) -> Decision:
    _ensure_project_not_archived(project)
    locked_req = _lock_requirement(Requirement.objects.get(id=target.requirement_id))
    locked = _lock_decision(target)
    if locked.project_id != project.id or locked_req.project_id != project.id:
        raise ValidationError({"project": ["Decision belongs to another project."]})
    if str(locked.state) != "approved":
        raise workflow.InvalidTransition(f"Cannot transition from {locked.state} to revoked.")
    _check_decision_in_use(locked)
    locked_option = _lock_option(ProductOption.objects.get(id=locked.option_id))
    clean_reason = _clean_reason(reason)
    locked.state = "revoked"
    locked.decided_by = actor
    locked.decided_at = timezone.now()
    locked.reason = clean_reason or None
    locked.save(update_fields=["state", "decided_by", "decided_at", "reason", "updated_at"])
    audit_services.record(
        project.id,
        actor,
        audit_events.DECISION_REVOKED,
        "decision",
        locked.id,
        {"requirement_id": str(locked.requirement_id), "option_id": str(locked.option_id)},
        request_id,
    )
    set_option_status_system(actor, project, locked_option, "shortlisted", "", request_id)
    other_approved = Decision.objects.filter(
        requirement_id=locked_req.id, state="approved"
    ).exists()
    if not other_approved and str(locked_req.status) in ("approved", "ready_to_purchase"):
        set_requirement_status_system(
            actor, project, locked_req, "awaiting_decision", "", request_id
        )
    return locked
