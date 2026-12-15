"""Budgets services: all writes/business rules (ADR 0023 B6/B8)."""

from decimal import Decimal
from typing import Any

from django.db import IntegrityError, transaction
from rest_framework.exceptions import ValidationError

from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.budgets.models import BudgetAllocation, BudgetScope

# No public helper exists in projects.services (checked 2026-12-15); the
# private _ensure_not_archived is the only archived-project guard. Do not
# invent a public API here — reuse it until projects exposes one.
from apps.projects.services import _ensure_not_archived


def _validate_scope_combo(
    scope: str, category: Any, room: Any, contingency_amount: Decimal
) -> None:
    errors: dict[str, list[str]] = {}
    if scope == BudgetScope.PROJECT:
        if category is not None:
            errors["category"] = ["Project-scope allocations have no category."]
        if room is not None:
            errors["room"] = ["Project-scope allocations have no room."]
    elif scope == BudgetScope.CATEGORY:
        if category is None:
            errors["category"] = ["Category is required for category-scope allocations."]
        if room is not None:
            errors["room"] = ["Category-scope allocations have no room."]
        if contingency_amount != 0:
            errors["contingency_amount"] = [
                "Contingency is only allowed on project-scope allocations."
            ]
    elif scope == BudgetScope.ROOM:
        if room is None:
            errors["room"] = ["Room is required for room-scope allocations."]
        if category is not None:
            errors["category"] = ["Room-scope allocations have no category."]
        if contingency_amount != 0:
            errors["contingency_amount"] = [
                "Contingency is only allowed on project-scope allocations."
            ]
    else:
        errors["scope"] = ["Unknown budget scope."]
    if errors:
        raise ValidationError(errors)


def _validate_same_project_target(project: Any, category: Any, room: Any) -> None:
    errors: dict[str, list[str]] = {}
    if category is not None:
        if category.project_id != project.id or category.archived_at is not None:
            errors["category"] = ["Category must belong to this project and not be archived."]
    if room is not None:
        if room.project_id != project.id or room.archived_at is not None:
            errors["room"] = ["Room must belong to this project and not be archived."]
    if errors:
        raise ValidationError(errors)


def _validate_amounts(amount: Decimal | None, contingency_amount: Decimal | None) -> None:
    errors: dict[str, list[str]] = {}
    if amount is not None and amount < 0:
        errors["amount"] = ["Amount must be zero or greater."]
    if contingency_amount is not None and contingency_amount < 0:
        errors["contingency_amount"] = ["Contingency amount must be zero or greater."]
    if errors:
        raise ValidationError(errors)


def _metadata(
    allocation: BudgetAllocation,
    *,
    action: str,
    old_amount: Decimal | None,
    old_contingency: Decimal | None,
) -> dict[str, Any]:
    # Ids/scope/amounts only, never notes (B8).
    return {
        "action": action,
        "scope": str(allocation.scope),
        "category_id": str(allocation.category_id) if allocation.category_id else None,
        "room_id": str(allocation.room_id) if allocation.room_id else None,
        "amount": str(allocation.amount),
        "contingency_amount": str(allocation.contingency_amount),
        "old_amount": str(old_amount) if old_amount is not None else None,
        "old_contingency_amount": str(old_contingency) if old_contingency is not None else None,
    }


@transaction.atomic
def create_allocation(
    actor: Any, project: Any, data: dict[str, Any], request_id: str = ""
) -> BudgetAllocation:
    _ensure_not_archived(project)
    scope = str(data.get("scope") or "")
    category = data.get("category")
    room = data.get("room")
    amount = Decimal(data.get("amount") or 0)
    contingency = Decimal(data.get("contingency_amount") or 0)
    _validate_amounts(amount, contingency)
    _validate_scope_combo(scope, category, room, contingency)
    _validate_same_project_target(project, category, room)
    # The partial unique is the DB guard; this pre-check turns a duplicate
    # into a clean 400.
    if scope == BudgetScope.PROJECT:
        if BudgetAllocation.objects.filter(
            project_id=project.id, scope=BudgetScope.PROJECT
        ).exists():
            raise ValidationError({"scope": ["A project allocation already exists."]})
    elif scope == BudgetScope.CATEGORY and category is not None:
        if BudgetAllocation.objects.filter(
            project_id=project.id, scope=BudgetScope.CATEGORY, category_id=str(category.id)
        ).exists():
            raise ValidationError({"category": ["An allocation for this category already exists."]})
    elif scope == BudgetScope.ROOM and room is not None:
        if BudgetAllocation.objects.filter(
            project_id=project.id, scope=BudgetScope.ROOM, room_id=str(room.id)
        ).exists():
            raise ValidationError({"room": ["An allocation for this room already exists."]})
    # Race guard: a concurrent create can pass the pre-check above and hit a
    # partial unique. The inner atomic() is a savepoint so the IntegrityError
    # can be converted to a clean 400 without poisoning the outer transaction.
    try:
        with transaction.atomic():
            allocation = BudgetAllocation.objects.create(
                project=project,
                scope=scope,
                category=category,
                room=room,
                amount=amount,
                contingency_amount=contingency,
                notes=data.get("notes") or "",
                updated_by=actor,
            )
    except IntegrityError:
        if scope == BudgetScope.PROJECT:
            raise ValidationError({"scope": ["A project allocation already exists."]}) from None
        if scope == BudgetScope.CATEGORY:
            raise ValidationError(
                {"category": ["An allocation for this category already exists."]}
            ) from None
        raise ValidationError({"room": ["An allocation for this room already exists."]}) from None
    audit_services.record(
        project_id=project.id,
        actor=actor,
        event_type=audit_events.BUDGET_ALLOCATION_CHANGED,
        target_type="budget_allocation",
        target_id=allocation.id,
        metadata=_metadata(allocation, action="created", old_amount=None, old_contingency=None),
        request_id=request_id,
    )
    return allocation


@transaction.atomic
def update_allocation(
    actor: Any,
    project: Any,
    allocation: BudgetAllocation,
    data: dict[str, Any],
    request_id: str = "",
) -> BudgetAllocation:
    _ensure_not_archived(project)
    if allocation.project_id != project.id:
        raise ValidationError({"allocation": ["Allocation belongs to a different project."]})
    for immutable in ("scope", "category", "room"):
        if immutable in data:
            current = getattr(allocation, immutable)
            incoming = data[immutable]
            incoming_id = getattr(incoming, "id", incoming)
            current_id = getattr(current, "id", current)
            if str(incoming_id) != str(current_id):
                key: str = immutable
                raise ValidationError({key: ["Scope, category and room cannot be changed."]})
    amount = Decimal(data["amount"]) if data.get("amount") is not None else None
    contingency = (
        Decimal(data["contingency_amount"]) if data.get("contingency_amount") is not None else None
    )
    _validate_amounts(amount, contingency)
    if contingency is not None and contingency != 0 and allocation.scope != BudgetScope.PROJECT:
        raise ValidationError(
            {"contingency_amount": ["Contingency is only allowed on project-scope allocations."]}
        )
    old_amount = Decimal(allocation.amount)
    old_contingency = Decimal(allocation.contingency_amount)
    if amount is not None:
        allocation.amount = amount
    if contingency is not None:
        allocation.contingency_amount = contingency
    if data.get("notes") is not None:
        allocation.notes = data["notes"]
    allocation.updated_by = actor
    allocation.save(
        update_fields=["amount", "contingency_amount", "notes", "updated_by", "updated_at"]
    )
    audit_services.record(
        project_id=project.id,
        actor=actor,
        event_type=audit_events.BUDGET_ALLOCATION_CHANGED,
        target_type="budget_allocation",
        target_id=allocation.id,
        metadata=_metadata(
            allocation, action="updated", old_amount=old_amount, old_contingency=old_contingency
        ),
        request_id=request_id,
    )
    return allocation
