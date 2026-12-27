"""Requirements services: all writes/business rules (plan 3.3/4.3)."""

from decimal import Decimal
from typing import Any

from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.core.edit_version import ensure_unchanged
from apps.projects.models import Project
from apps.projects.services import Conflict
from apps.requirements import workflow
from apps.requirements.models import (
    Category,
    CategoryKind,
    Requirement,
    RequirementStatusEvent,
    Room,
)

DEFAULT_CATEGORIES = [str(label) for label in CategoryKind.labels]


def seed_default_categories(project: Project, actor: Any = None) -> None:
    """Project-created hook: one type of every kind, idempotent (ADR 0071)."""
    existing = {
        name.lower()
        for name in Category.objects.filter(project=project, archived_at__isnull=True).values_list(
            "name", flat=True
        )
    }
    to_create = [
        Category(project=project, name=name, kind=kind, sort_order=index)
        for index, (kind, name) in enumerate(CategoryKind.choices)
        if name.lower() not in existing
    ]
    if to_create:
        Category.objects.bulk_create(to_create)


def _ensure_project_not_archived(project: Project) -> None:
    if project.is_archived:
        raise Conflict("Project is archived and read-only.")


def _category_name_taken(project: Project, name: str, exclude_id: Any = None) -> bool:
    qs = Category.objects.filter(
        project=project, archived_at__isnull=True, name__iexact=name.strip()
    )
    if exclude_id is not None:
        qs = qs.exclude(id=exclude_id)
    return qs.exists()


def _verify_parent(project: Project, obj: Any, field: str) -> None:
    if obj is None:
        return
    if obj.project_id != project.id:
        raise ValidationError({field: ["Must belong to this project."]})
    if getattr(obj, "archived_at", None) is not None:
        raise ValidationError({field: ["Must not be archived."]})


# --- Category ---
@transaction.atomic
def create_category(
    actor: User, project: Project, data: dict[str, Any], request_id: str = ""
) -> Category:
    _ensure_project_not_archived(project)
    name = str(data["name"]).strip()
    if _category_name_taken(project, name):
        raise ValidationError({"name": ["A category with this name already exists."]})
    try:
        with transaction.atomic():
            category = Category.objects.create(
                project=project,
                name=name,
                kind=data.get("kind") or CategoryKind.OTHER,
                sort_order=int(data.get("sort_order", 0) or 0),
            )
    except IntegrityError:
        raise Conflict("A category with this name already exists.") from None
    audit_services.record(
        project.id, actor, audit_events.CATEGORY_CREATED, "category", category.id, {}, request_id
    )
    return category


@transaction.atomic
def update_category(
    actor: User, project: Project, target: Category, data: dict[str, Any], request_id: str = ""
) -> Category:
    _ensure_project_not_archived(project)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Category belongs to another project."]})
    if target.is_archived:
        raise Conflict("Category is archived.")
    if "name" in data:
        name = str(data["name"]).strip()
        if _category_name_taken(project, name, exclude_id=target.id):
            raise ValidationError({"name": ["A category with this name already exists."]})
        target.name = name
    if data.get("kind"):
        target.kind = data["kind"]
    if "sort_order" in data and data["sort_order"] is not None:
        target.sort_order = int(data["sort_order"])
    try:
        with transaction.atomic():
            target.save()
    except IntegrityError:
        # Race: another writer created the same Lower(name) concurrently
        # after the pre-check above (F6). Map to 409 like create does.
        raise Conflict("A category with this name already exists.") from None
    audit_services.record(
        project.id, actor, audit_events.CATEGORY_UPDATED, "category", target.id, {}, request_id
    )
    return target


@transaction.atomic
def archive_category(
    actor: User, project: Project, target: Category, request_id: str = ""
) -> Category:
    _ensure_project_not_archived(project)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Category belongs to another project."]})
    if target.is_archived:
        raise Conflict("Category is already archived.")
    target.archived_at = timezone.now()
    target.archived_by = actor
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id, actor, audit_events.CATEGORY_ARCHIVED, "category", target.id, {}, request_id
    )
    return target


@transaction.atomic
def restore_category(
    actor: User, project: Project, target: Category, request_id: str = ""
) -> Category:
    _ensure_project_not_archived(project)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Category belongs to another project."]})
    if not target.is_archived:
        raise Conflict("Category is not archived.")
    if _category_name_taken(project, target.name, exclude_id=target.id):
        raise Conflict("A category with this name already exists.")
    target.archived_at = None
    target.archived_by = None
    try:
        with transaction.atomic():
            target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    except IntegrityError:
        # Race on the functional Lower(name) unique after the pre-check (F6).
        raise Conflict("A category with this name already exists.") from None
    audit_services.record(
        project.id, actor, audit_events.CATEGORY_RESTORED, "category", target.id, {}, request_id
    )
    return target


# --- Room ---
@transaction.atomic
def create_room(actor: User, project: Project, data: dict[str, Any], request_id: str = "") -> Room:
    _ensure_project_not_archived(project)
    room = Room.objects.create(
        project=project,
        name=str(data["name"]).strip(),
        room_type=data.get("room_type") or "other",
        level=str(data.get("level") or "")[:40],
        description=data.get("description") or "",
        internal_notes=data.get("internal_notes") or "",
        sort_order=int(data.get("sort_order", 0) or 0),
    )
    audit_services.record(
        project.id, actor, audit_events.ROOM_CREATED, "room", room.id, {}, request_id
    )
    return room


@transaction.atomic
def update_room(
    actor: User, project: Project, target: Room, data: dict[str, Any], request_id: str = ""
) -> Room:
    _ensure_project_not_archived(project)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Room belongs to another project."]})
    if target.is_archived:
        raise Conflict("Room is archived.")
    for field in ("name", "room_type", "level", "description", "internal_notes", "sort_order"):
        if field in data and data[field] is not None:
            value = data[field]
            if field == "name":
                value = str(value).strip()
            if field == "level":
                value = str(value)[:40]
            if field == "sort_order":
                value = int(value)
            setattr(target, field, value)
    target.save()
    audit_services.record(
        project.id, actor, audit_events.ROOM_UPDATED, "room", target.id, {}, request_id
    )
    return target


@transaction.atomic
def archive_room(actor: User, project: Project, target: Room, request_id: str = "") -> Room:
    _ensure_project_not_archived(project)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Room belongs to another project."]})
    if target.is_archived:
        raise Conflict("Room is already archived.")
    target.archived_at = timezone.now()
    target.archived_by = actor
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id, actor, audit_events.ROOM_ARCHIVED, "room", target.id, {}, request_id
    )
    return target


@transaction.atomic
def restore_room(actor: User, project: Project, target: Room, request_id: str = "") -> Room:
    _ensure_project_not_archived(project)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Room belongs to another project."]})
    if not target.is_archived:
        raise Conflict("Room is not archived.")
    target.archived_at = None
    target.archived_by = None
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id, actor, audit_events.ROOM_RESTORED, "room", target.id, {}, request_id
    )
    return target


# --- Requirement ---
def _validate_requirement_parents(
    project: Project, data: dict[str, Any], current: Requirement | None = None
) -> None:
    room = data.get("room", current.room if current else None)
    category = data.get("category", current.category if current else None)
    if category is None:
        raise ValidationError({"category": ["This field is required."]})
    _verify_parent(project, category, "category")
    _verify_parent(project, room, "room")
    quantity = data.get("quantity", current.quantity if current else None)
    if quantity is not None and Decimal(str(quantity)) <= 0:
        raise ValidationError({"quantity": ["Quantity must be greater than zero."]})
    cost = data.get("estimated_unit_cost", current.estimated_unit_cost if current else None)
    if cost is not None and Decimal(str(cost)) < 0:
        raise ValidationError({"estimated_unit_cost": ["Must be zero or greater."]})


def _default_item_name(project: Project, category: Category, room: Room | None) -> str:
    """The name of the type, numbered when the room already has one."""
    taken = {
        name.lower()
        for name in Requirement.objects.filter(
            project=project, room=room, archived_at__isnull=True
        ).values_list("name", flat=True)
    }
    name, number = category.name, 1
    while name.lower() in taken:
        number += 1
        name = f"{category.name} {number}"
    return name


@transaction.atomic
def create_requirement(
    actor: User, project: Project, data: dict[str, Any], request_id: str = ""
) -> Requirement:
    _ensure_project_not_archived(project)
    _validate_requirement_parents(project, data)
    requirement = Requirement.objects.create(
        project=project,
        room=data.get("room"),
        category=data["category"],
        name=str(data.get("name") or "").strip()
        or _default_item_name(project, data["category"], data.get("room")),
        description=data.get("description") or "",
        quantity=data["quantity"],
        unit=data.get("unit") or "each",
        priority=data.get("priority") or "normal",
        estimated_unit_cost=data.get("estimated_unit_cost"),
        needed_by=data.get("needed_by"),
        allow_multiple_selections=bool(data.get("allow_multiple_selections", False)),
        installation_notes=data.get("installation_notes") or "",
        technical_notes=data.get("technical_notes") or "",
        internal_notes=data.get("internal_notes") or "",
    )
    audit_services.record(
        project.id,
        actor,
        audit_events.REQUIREMENT_CREATED,
        "requirement",
        requirement.id,
        {},
        request_id,
    )
    return requirement


@transaction.atomic
def update_requirement(
    actor: User,
    project: Project,
    target: Requirement,
    data: dict[str, Any],
    request_id: str = "",
    if_match: str | None = None,
) -> Requirement:
    _ensure_project_not_archived(project)
    target = Requirement.objects.select_for_update().get(id=target.id)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Requirement belongs to another project."]})
    if target.is_archived:
        raise Conflict("Requirement is archived.")
    ensure_unchanged(if_match, target)
    veto = workflow.requirement_update_veto(target, data)
    if veto:
        raise ValidationError({"allow_multiple_selections": [veto]})
    _validate_requirement_parents(project, data, current=target)
    for field in (
        "room",
        "category",
        "name",
        "description",
        "quantity",
        "unit",
        "priority",
        "estimated_unit_cost",
        "needed_by",
        "allow_multiple_selections",
        "installation_notes",
        "technical_notes",
        "internal_notes",
    ):
        if field in data:
            value = data[field]
            if field == "name" and value is not None:
                value = str(value).strip()
            setattr(target, field, value)
    target.save()
    audit_services.record(
        project.id,
        actor,
        audit_events.REQUIREMENT_UPDATED,
        "requirement",
        target.id,
        {},
        request_id,
    )
    return target


@transaction.atomic
def archive_requirement(
    actor: User, project: Project, target: Requirement, request_id: str = ""
) -> Requirement:
    _ensure_project_not_archived(project)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Requirement belongs to another project."]})
    if target.is_archived:
        raise Conflict("Requirement is already archived.")
    veto = workflow.archive_guard_veto(target)
    if veto:
        raise Conflict(veto)
    target.archived_at = timezone.now()
    target.archived_by = actor
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id,
        actor,
        audit_events.REQUIREMENT_ARCHIVED,
        "requirement",
        target.id,
        {},
        request_id,
    )
    return target


@transaction.atomic
def restore_requirement(
    actor: User, project: Project, target: Requirement, request_id: str = ""
) -> Requirement:
    _ensure_project_not_archived(project)
    if target.project_id != project.id:
        raise ValidationError({"project": ["Requirement belongs to another project."]})
    if not target.is_archived:
        raise Conflict("Requirement is not archived.")
    target.archived_at = None
    target.archived_by = None
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id,
        actor,
        audit_events.REQUIREMENT_RESTORED,
        "requirement",
        target.id,
        {},
        request_id,
    )
    return target


@transaction.atomic
def transition_requirement(
    actor: User,
    project: Project,
    target: Requirement,
    to_status: str,
    reason: str = "",
    request_id: str = "",
) -> Requirement:
    _ensure_project_not_archived(project)
    # Lock without select_related: FOR UPDATE over the nullable room join
    # is rejected by PostgreSQL.
    locked = Requirement.objects.select_for_update().get(id=target.id)
    if locked.project_id != project.id:
        raise ValidationError({"project": ["Requirement belongs to another project."]})
    if locked.is_archived:
        raise workflow.InvalidTransition("Requirement is archived.")
    from_status = str(locked.status)
    if not workflow.is_manual_transition_allowed(locked, to_status):
        raise workflow.InvalidTransition(f"Cannot transition from {from_status} to {to_status}.")
    # ADR 0022 A15: purchasing registers a guard so ordered -> on_hold/
    # cancelled is allowed only with no active order lines.
    veto = workflow.requirement_transition_veto(locked, to_status)
    if veto:
        raise workflow.InvalidTransition(veto)
    if to_status in workflow.PAUSE_STATUSES:
        locked.status_before_pause = from_status
    elif from_status in workflow.PAUSE_STATUSES:
        locked.status_before_pause = None
    locked.status = to_status
    locked.save(update_fields=["status", "status_before_pause", "updated_at"])
    RequirementStatusEvent.objects.create(
        project=project,
        requirement=locked,
        from_status=from_status,
        to_status=to_status,
        actor=actor,
        reason=(reason or "")[:500],
    )
    audit_services.record(
        project.id,
        actor,
        audit_events.REQUIREMENT_STATUS_CHANGED,
        "requirement",
        locked.id,
        {"from_status": from_status, "to_status": to_status},
        request_id,
    )
    return locked


@transaction.atomic
def set_requirement_status_system(
    actor: User,
    project: Project,
    target: Requirement,
    to_status: str,
    reason: str = "",
    request_id: str = "",
) -> Requirement:
    """System-only requirement transition (ADR 0021 B2): decision service only.

    Validates SYSTEM_TRANSITIONS, writes the status-event row + audit event
    exactly once. Never exposed as an endpoint.
    """
    _ensure_project_not_archived(project)
    locked = Requirement.objects.select_for_update().get(id=target.id)
    if locked.project_id != project.id:
        raise ValidationError({"project": ["Requirement belongs to another project."]})
    from_status = str(locked.status)
    if not workflow.is_system_transition_allowed(locked, to_status):
        raise workflow.InvalidTransition(f"Cannot transition from {from_status} to {to_status}.")
    if from_status in workflow.PAUSE_STATUSES:
        locked.status_before_pause = None
    locked.status = to_status
    locked.save(update_fields=["status", "status_before_pause", "updated_at"])
    RequirementStatusEvent.objects.create(
        project=project,
        requirement=locked,
        from_status=from_status,
        to_status=to_status,
        actor=actor,
        reason=(reason or "")[:500],
    )
    audit_services.record(
        project.id,
        actor,
        audit_events.REQUIREMENT_STATUS_CHANGED,
        "requirement",
        locked.id,
        {"from_status": from_status, "to_status": to_status},
        request_id,
    )
    return locked
