"""Visits services: all writes/business rules (plan 3.3/4.5, ADR 0020)."""

from datetime import date, datetime
from typing import Any

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.accounts.models import User
from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.products.models import ProductOption
from apps.projects.models import Project
from apps.projects.services import Conflict
from apps.requirements.models import Requirement
from apps.suppliers.models import Supplier, SupplierBranch
from apps.visits.models import SupplierVisit, VisitAction


def _ensure_project_not_archived(project: Project) -> None:
    if project.is_archived:
        raise Conflict("Project is archived and read-only.")


def _coerce_date(value: Any, field: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value.strip():
        try:
            return date.fromisoformat(value.strip())
        except ValueError:
            pass
    raise ValidationError({field: ["Enter a valid date (YYYY-MM-DD)."]})


def _validate_description(value: Any) -> str:
    cleaned = str(value or "").strip()
    if not cleaned:
        raise ValidationError({"description": ["This field may not be blank."]})
    if len(cleaned) > 2000:
        raise ValidationError(
            {"description": ["Ensure this field has no more than 2000 characters."]}
        )
    return cleaned


def _ids_of(values: Any) -> list[Any]:
    """Normalize model instances / raw ids to a de-duplicated id list."""
    seen: list[Any] = []
    for item in values or []:
        item_id = getattr(item, "id", item)
        if item_id not in seen:
            seen.append(item_id)
    return seen


def _resolve_supplier(project: Project, value: Any) -> Supplier:
    supplier_id = getattr(value, "id", value)
    if supplier_id is None or supplier_id == "":
        raise ValidationError({"supplier": ["This field is required."]})
    supplier = Supplier.objects.filter(id=supplier_id).first()
    if supplier is None or supplier.project_id != project.id:
        raise ValidationError({"supplier": ["Must belong to this project."]})
    if supplier.archived_at is not None:
        raise ValidationError({"supplier": ["Must not be archived."]})
    return supplier


def _resolve_branch(project: Project, supplier: Supplier, value: Any) -> SupplierBranch | None:
    if value is None or value == "":
        return None
    branch_id = getattr(value, "id", value)
    branch = SupplierBranch.objects.filter(id=branch_id).first()
    if branch is None or branch.project_id != project.id:
        raise ValidationError({"branch": ["Must belong to this project."]})
    if branch.archived_at is not None:
        raise ValidationError({"branch": ["Must not be archived."]})
    if branch.supplier_id != supplier.id:
        raise ValidationError({"branch": ["Branch belongs to another supplier."]})
    return branch


def _resolve_requirements(project: Project, values: Any) -> list[Requirement]:
    ids = _ids_of(values)
    if not ids:
        return []
    found = {str(r.id): r for r in Requirement.objects.filter(id__in=ids)}
    resolved: list[Requirement] = []
    for item_id in ids:
        req = found.get(str(item_id))
        if req is None or req.project_id != project.id:
            raise ValidationError({"requirements": ["Must belong to this project."]})
        if req.archived_at is not None:
            raise ValidationError({"requirements": ["Must not be archived."]})
        resolved.append(req)
    return resolved


def _resolve_options(project: Project, values: Any) -> list[ProductOption]:
    ids = _ids_of(values)
    if not ids:
        return []
    found = {str(o.id): o for o in ProductOption.objects.filter(id__in=ids)}
    resolved: list[ProductOption] = []
    for item_id in ids:
        option = found.get(str(item_id))
        if option is None or option.project_id != project.id:
            raise ValidationError({"options": ["Must belong to this project."]})
        if option.archived_at is not None:
            raise ValidationError({"options": ["Must not be archived."]})
        resolved.append(option)
    return resolved


def _lock_visit(target: SupplierVisit) -> SupplierVisit:
    return SupplierVisit.objects.select_for_update().get(id=target.id)


def _lock_action(target: VisitAction) -> VisitAction:
    return VisitAction.objects.select_for_update().get(id=target.id)


def _verify_visit_parent(project: Project, visit: SupplierVisit) -> None:
    if visit.project_id != project.id:
        raise ValidationError({"project": ["Visit belongs to another project."]})


# --- SupplierVisit ---
@transaction.atomic
def create_visit(
    actor: User, project: Project, data: dict[str, Any], request_id: str = ""
) -> SupplierVisit:
    _ensure_project_not_archived(project)
    supplier = _resolve_supplier(project, data.get("supplier"))
    branch = _resolve_branch(project, supplier, data.get("branch"))
    requirements = _resolve_requirements(project, data.get("requirements"))
    options = _resolve_options(project, data.get("options"))
    visit = SupplierVisit.objects.create(
        project=project,
        supplier=supplier,
        branch=branch,
        visited_on=_coerce_date(data.get("visited_on"), "visited_on"),
        visited_by=actor,
        internal_notes=str(data.get("internal_notes") or ""),
    )
    if requirements:
        visit.requirements.set(requirements)
    if options:
        visit.options.set(options)
    audit_services.record(
        project.id, actor, audit_events.VISIT_CREATED, "supplier_visit", visit.id, {}, request_id
    )
    return visit


@transaction.atomic
def update_visit(
    actor: User,
    project: Project,
    target: SupplierVisit,
    data: dict[str, Any],
    request_id: str = "",
) -> SupplierVisit:
    _ensure_project_not_archived(project)
    target = _lock_visit(target)
    _verify_visit_parent(project, target)
    if target.is_archived:
        raise Conflict("Visit is archived.")
    supplier = target.supplier
    if "supplier" in data and data["supplier"] is not None:
        supplier = _resolve_supplier(project, data["supplier"])
    if "branch" in data:
        branch = _resolve_branch(project, supplier, data["branch"])
    else:
        # Supplier may have changed: the existing branch must still belong
        # to the (possibly new) supplier.
        branch = _resolve_branch(project, supplier, target.branch) if target.branch_id else None
    requirements = (
        _resolve_requirements(project, data["requirements"]) if "requirements" in data else None
    )
    options = _resolve_options(project, data["options"]) if "options" in data else None
    target.supplier = supplier
    target.branch = branch
    if "visited_on" in data and data["visited_on"] is not None:
        target.visited_on = _coerce_date(data["visited_on"], "visited_on")
    if "internal_notes" in data and data["internal_notes"] is not None:
        target.internal_notes = str(data["internal_notes"])
    target.save()
    if requirements is not None:
        target.requirements.set(requirements)
    if options is not None:
        target.options.set(options)
    audit_services.record(
        project.id, actor, audit_events.VISIT_UPDATED, "supplier_visit", target.id, {}, request_id
    )
    return target


@transaction.atomic
def archive_visit(
    actor: User, project: Project, target: SupplierVisit, request_id: str = ""
) -> SupplierVisit:
    _ensure_project_not_archived(project)
    target = _lock_visit(target)
    _verify_visit_parent(project, target)
    if target.is_archived:
        raise Conflict("Visit is already archived.")
    target.archived_at = timezone.now()
    target.archived_by = actor
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id, actor, audit_events.VISIT_ARCHIVED, "supplier_visit", target.id, {}, request_id
    )
    return target


@transaction.atomic
def restore_visit(
    actor: User, project: Project, target: SupplierVisit, request_id: str = ""
) -> SupplierVisit:
    _ensure_project_not_archived(project)
    target = _lock_visit(target)
    _verify_visit_parent(project, target)
    if not target.is_archived:
        raise Conflict("Visit is not archived.")
    target.archived_at = None
    target.archived_by = None
    target.save(update_fields=["archived_at", "archived_by", "updated_at"])
    audit_services.record(
        project.id, actor, audit_events.VISIT_RESTORED, "supplier_visit", target.id, {}, request_id
    )
    return target


# --- VisitAction ---
@transaction.atomic
def create_action(
    actor: User,
    project: Project,
    visit: SupplierVisit,
    data: dict[str, Any],
    request_id: str = "",
) -> VisitAction:
    _ensure_project_not_archived(project)
    visit = _lock_visit(visit)
    _verify_visit_parent(project, visit)
    if visit.is_archived:
        raise Conflict("Visit is archived.")
    action = VisitAction.objects.create(
        project=project,
        visit=visit,
        description=_validate_description(data.get("description")),
        due_on=_coerce_date(data.get("due_on"), "due_on"),
    )
    audit_services.record(
        project.id,
        actor,
        audit_events.VISIT_ACTION_CREATED,
        "visit_action",
        action.id,
        {},
        request_id,
    )
    return action


@transaction.atomic
def update_action(
    actor: User,
    project: Project,
    visit: SupplierVisit,
    target: VisitAction,
    data: dict[str, Any],
    request_id: str = "",
) -> VisitAction:
    _ensure_project_not_archived(project)
    # Lock the visit row first (consistent visit -> action order with
    # create_action/archive_visit) so the archived check cannot race a
    # concurrent archive: actions are immutable once the visit is archived.
    visit = _lock_visit(visit)
    _verify_visit_parent(project, visit)
    target = _lock_action(target)
    if target.visit_id != visit.id or target.project_id != project.id:
        raise ValidationError({"visit": ["Action belongs to another visit."]})
    if visit.is_archived:
        raise Conflict("Visit is archived.")
    if target.completed_at is not None:
        raise Conflict("Action is already completed.")
    if "description" in data and data["description"] is not None:
        target.description = _validate_description(data["description"])
    if "due_on" in data and data["due_on"] is not None:
        target.due_on = _coerce_date(data["due_on"], "due_on")
    target.save()
    audit_services.record(
        project.id,
        actor,
        audit_events.VISIT_ACTION_UPDATED,
        "visit_action",
        target.id,
        {},
        request_id,
    )
    return target


@transaction.atomic
def complete_action(
    actor: User,
    project: Project,
    visit: SupplierVisit,
    target: VisitAction,
    request_id: str = "",
) -> VisitAction:
    _ensure_project_not_archived(project)
    # Lock the visit row first (consistent visit -> action order) so the
    # archived check cannot race a concurrent archive_visit.
    visit = _lock_visit(visit)
    _verify_visit_parent(project, visit)
    target = _lock_action(target)
    if target.visit_id != visit.id or target.project_id != project.id:
        raise ValidationError({"visit": ["Action belongs to another visit."]})
    if visit.is_archived:
        raise Conflict("Visit is archived.")
    if target.completed_at is not None:
        raise Conflict("Action is already completed.")
    target.completed_at = timezone.now()
    target.completed_by = actor
    target.save(update_fields=["completed_at", "completed_by", "updated_at"])
    audit_services.record(
        project.id,
        actor,
        audit_events.VISIT_ACTION_COMPLETED,
        "visit_action",
        target.id,
        {},
        request_id,
    )
    return target
