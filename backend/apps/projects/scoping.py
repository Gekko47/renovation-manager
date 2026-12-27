"""ProjectScopedViewSet + ProjectScopedPrimaryKeyRelatedField (plan 5.3)."""

from typing import Any

from django.core.exceptions import ImproperlyConfigured
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers, viewsets
from rest_framework.exceptions import NotFound, PermissionDenied

from apps.projects import capabilities as caps_module
from apps.projects import selectors
from apps.projects.models import Project
from apps.projects.services import Conflict, ensure_mfa_requirement_met

VIEWSET_REGISTRY: list[type[Any]] = []


class ProjectScopedViewSet(viewsets.ModelViewSet):  # type: ignore[type-arg]
    capability_map: dict[str, str] = {}
    # Actions that change no project record and so may run on an archived project.
    allowed_when_archived: frozenset[str] = frozenset({"restore"})
    project: Project
    member: Any

    def __init_subclass__(cls, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        VIEWSET_REGISTRY.append(cls)

    def initial(self, request: Any, *args: Any, **kwargs: Any) -> None:
        super().initial(request, *args, **kwargs)
        project_id = kwargs.get("project_id") or kwargs.get("pid")
        try:
            project = Project.objects.get(id=str(project_id))
        except (Project.DoesNotExist, ValueError, TypeError, DjangoValidationError):
            raise NotFound("Project not found.") from None
        member = selectors.active_membership(request.user, project.id)
        if member is None:
            raise NotFound("Project not found.")
        ensure_mfa_requirement_met(request.user, member)
        self.project = project
        self.member = member
        action = getattr(self, "action", None)
        capability = self.capability_map.get(str(action))
        if capability is None:
            raise ImproperlyConfigured(
                f"{type(self).__name__} has no capability_map entry for action {action!r}."
            )
        if not caps_module.has_capability(member, capability):
            raise PermissionDenied("You do not have permission to perform this action.")
        # Optional feature gates fail closed here (after membership/capability,
        # before the archived-project conflict) so disabled features do not
        # leak 409s or consume throttles for otherwise-authorised callers.
        self.check_feature_gate(request)
        if (
            project.is_archived
            and request.method not in ("GET", "HEAD", "OPTIONS")
            and action not in self.allowed_when_archived
        ):
            raise Conflict("Project is archived and read-only.")

    def check_feature_gate(self, request: Any) -> None:
        """Hook for feature-flag fail-closed checks (default: no gate)."""

    def get_serializer_context(self) -> dict[str, Any]:
        context = dict(super().get_serializer_context())
        context["member"] = getattr(self, "member", None)
        context["project"] = getattr(self, "project", None)
        return context


class ProjectScopedPrimaryKeyRelatedField(serializers.PrimaryKeyRelatedField):  # type: ignore[type-arg]
    """FK field whose queryset is filtered by request project + visibility.

    The target model must be project-owned (have a `project` FK). Used by
    later phases; Phase 2 serializers have no writable project-owned FKs,
    but the field is provided and scan-tested.
    """

    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)

    def get_queryset(self) -> Any:
        queryset = super().get_queryset()
        if queryset is None:
            return queryset
        # Archived targets are never valid FK choices for new links (ADR-9).
        model = getattr(queryset, "model", None)
        if model is not None and any(f.name == "archived_at" for f in model._meta.get_fields()):
            queryset = queryset.filter(archived_at__isnull=True)
        request = self.context.get("request")
        project = self.context.get("project")
        if project is None and request is not None:
            project_id = request.parser_context.get("kwargs", {}).get("project_id")
            if project_id:
                queryset = queryset.filter(project_id=project_id)
                return queryset
        if project is not None:
            queryset = queryset.filter(project_id=project.id)
        return queryset
