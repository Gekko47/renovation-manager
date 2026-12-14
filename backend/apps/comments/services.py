"""Comments services: all writes/business rules (plan 3.3/4.5, ADR 0021 M1/M8/M9)."""

from typing import Any

from django.db import transaction
from rest_framework.exceptions import PermissionDenied, ValidationError

from apps.accounts.models import User
from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.comments.models import Comment, CommentVisibility
from apps.products.models import ProductOption
from apps.projects import capabilities as caps_module
from apps.projects.models import Project
from apps.projects.services import Conflict
from apps.requirements.models import Requirement


def _ensure_project_not_archived(project: Project) -> None:
    if project.is_archived:
        raise Conflict("Project is archived and read-only.")


def _resolve_requirement(project: Project, value: Any) -> Requirement:
    req_id = getattr(value, "id", value)
    requirement = Requirement.objects.filter(id=req_id).first()
    if requirement is None or requirement.project_id != project.id:
        raise ValidationError({"requirement": ["Must belong to this project."]})
    return requirement


def _resolve_option(project: Project, value: Any) -> ProductOption:
    opt_id = getattr(value, "id", value)
    option = ProductOption.objects.filter(id=opt_id).first()
    if option is None or option.project_id != project.id:
        raise ValidationError({"option": ["Must belong to this project."]})
    return option


@transaction.atomic
def create_comment(
    actor: User,
    project: Project,
    member: Any,
    data: dict[str, Any],
    request_id: str = "",
) -> Comment:
    _ensure_project_not_archived(project)
    visibility = str(data.get("visibility") or CommentVisibility.INTERNAL)
    if visibility not in CommentVisibility.values:
        raise ValidationError({"visibility": ["Must be a valid visibility."]})
    # M1: internal requires internal.view; shared requires comments.write_shared.
    if visibility == CommentVisibility.INTERNAL:
        if not caps_module.has_capability(member, "internal.view"):
            raise PermissionDenied("You do not have permission to post internal comments.")
    else:
        if not caps_module.has_capability(member, "comments.write_shared"):
            raise PermissionDenied("You do not have permission to post shared comments.")
    requirement_value = data.get("requirement")
    option_value = data.get("option")
    has_requirement = (
        requirement_value is not None and getattr(requirement_value, "id", requirement_value) != ""
    )
    has_option = option_value is not None and getattr(option_value, "id", option_value) != ""
    if has_requirement == has_option:
        raise ValidationError(
            {"requirement": ["Exactly one of requirement or option must be set."]}
        )
    body = str(data.get("body") or "").strip()
    if not body:
        raise ValidationError({"body": ["This field may not be blank."]})
    if len(body) > 4000:
        raise ValidationError({"body": ["Ensure this field has no more than 4000 characters."]})
    requirement = _resolve_requirement(project, requirement_value) if has_requirement else None
    option = _resolve_option(project, option_value) if has_option else None
    comment = Comment.objects.create(
        project=project,
        requirement=requirement,
        option=option,
        author=actor,
        body=body,
        visibility=visibility,
    )
    # M9: ids + visibility enum only, never the body.
    audit_services.record(
        project.id,
        actor,
        audit_events.COMMENT_CREATED,
        "comment",
        comment.id,
        {
            "visibility": visibility,
            "requirement_id": str(requirement.id) if requirement else None,
            "option_id": str(option.id) if option else None,
        },
        request_id,
    )
    return comment
