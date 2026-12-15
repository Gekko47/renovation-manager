"""Projects views: thin wrappers over services/selectors (plan 3.3)."""

from typing import Any, cast

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import NotFound, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.accounts.views import enforce_csrf
from apps.audit import selectors as audit_selectors
from apps.audit.models import AuditEvent
from apps.audit.serializers import AuditEventSerializer
from apps.projects import capabilities as caps_module
from apps.projects import selectors, services
from apps.projects.models import Invitation, Membership, Project
from apps.projects.scoping import ProjectScopedViewSet
from apps.projects.serializers import (
    AcceptInvitationSerializer,
    InvitationCreateSerializer,
    InvitationPreviewSerializer,
    InvitationSerializer,
    MembershipSerializer,
    ProjectDetailSerializer,
    ProjectSerializer,
)


def _request_id(request: Request) -> str:
    return str(getattr(request, "request_id", "") or request.headers.get("X-Request-Id", ""))


def _user(request: Request) -> User:
    return cast(User, request.user)


class ProjectViewSet(viewsets.ModelViewSet):  # type: ignore[type-arg]
    """GET/POST /projects/ and GET/PATCH /projects/{id}/ + archive/restore."""

    capability_map = {
        "list": "project.view",
        "create": "project.view",
        "retrieve": "project.view",
        "update": "project.manage",
        "partial_update": "project.manage",
        "archive": "project.manage",
        "restore": "project.manage",
        "destroy": "project.manage",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]
    permission_classes = [IsAuthenticated]
    project_obj: Project
    member: Any

    def initial(self, request: Any, *args: Any, **kwargs: Any) -> None:
        super().initial(request, *args, **kwargs)
        action_name = getattr(self, "action", None)
        if action_name in ("list", "create"):
            return
        pk = kwargs.get("pk")
        try:
            project = Project.objects.get(id=str(pk))
        except (Project.DoesNotExist, ValueError, TypeError, DjangoValidationError):
            raise NotFound("Project not found.") from None
        member = selectors.active_membership(request.user, project.id)
        if member is None:
            raise NotFound("Project not found.")
        self.project_obj = project
        self.member = member
        if action_name in ("partial_update", "update", "archive", "restore"):
            if not caps_module.has_capability(member, "project.manage"):
                raise PermissionDenied("You do not have permission to perform this action.")
        if (
            project.is_archived
            and request.method not in ("GET", "HEAD", "OPTIONS")
            and action_name != "restore"
        ):
            raise services.Conflict("Project is archived and read-only.")

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Project.objects.none()
        return selectors.projects_for_user(self.request.user)

    def get_serializer_class(self) -> Any:
        if getattr(self, "action", None) == "retrieve":
            return ProjectDetailSerializer
        return ProjectSerializer

    def get_serializer_context(self) -> dict[str, Any]:
        context = dict(super().get_serializer_context())
        context["member"] = getattr(self, "member", None)
        context["project"] = getattr(self, "project_obj", None)
        context["membership_map"] = getattr(self, "_membership_map", {})
        return context

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        queryset = self.filter_queryset(self.get_queryset())
        now = timezone.now()
        memberships = (
            Membership.objects.filter(user=_user(request), revoked_at__isnull=True)
            .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
            .only(
                "id",
                "project_id",
                "role",
                "can_approve",
                "can_view_prices",
                "can_view_budget",
                "can_view_orders",
                "expires_at",
                "revoked_at",
            )
        )
        self._membership_map: dict[Any, Any] = {m.project_id: m for m in memberships}
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data)

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        project = services.create_project(
            _user(request), dict(serializer.validated_data), _request_id(request)
        )
        member = selectors.active_membership(_user(request), project.id)
        out = ProjectDetailSerializer(project, context={"member": member, "request": request})
        return Response(out.data, status=status.HTTP_201_CREATED)

    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = self.get_serializer(self.project_obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        project = services.update_project(
            _user(request), self.project_obj, dict(serializer.validated_data), _request_id(request)
        )
        out = ProjectDetailSerializer(project, context={"member": self.member, "request": request})
        return Response(out.data)

    @extend_schema(request=None, responses={200: ProjectDetailSerializer})
    @action(detail=True, methods=["post"])
    def archive(self, request: Request, pk: Any = None) -> Response:
        project = services.archive_project(_user(request), self.project_obj, _request_id(request))
        out = ProjectDetailSerializer(project, context={"member": self.member, "request": request})
        return Response(out.data)

    @extend_schema(request=None, responses={200: ProjectDetailSerializer})
    @action(detail=True, methods=["post"])
    def restore(self, request: Request, pk: Any = None) -> Response:
        project = services.restore_project(_user(request), self.project_obj, _request_id(request))
        out = ProjectDetailSerializer(project, context={"member": self.member, "request": request})
        return Response(out.data)


class MembershipViewSet(ProjectScopedViewSet):
    serializer_class = MembershipSerializer
    capability_map = {
        "list": "project.view",
        "retrieve": "project.view",
        "update": "members.manage",
        "partial_update": "members.manage",
        "revoke": "members.manage",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Membership.objects.none()
        return selectors.visible_to(self.member, Membership).select_related("user")

    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        target = self.get_object()
        serializer = self.get_serializer(target, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        updated = services.change_member(
            _user(request),
            self.project,
            target,
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(updated).data)

    @extend_schema(request=None, responses={200: MembershipSerializer})
    @action(detail=True, methods=["post"])
    def revoke(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        target = self.get_object()
        updated = services.revoke_member(_user(request), self.project, target, _request_id(request))
        return Response(self.get_serializer(updated).data)


class InvitationViewSet(ProjectScopedViewSet):
    serializer_class = InvitationSerializer
    capability_map = {
        "list": "members.manage",
        "create": "members.manage",
        "retrieve": "members.manage",
        "update": "members.manage",
        "partial_update": "members.manage",
        "revoke": "members.manage",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Invitation.objects.none()
        return selectors.visible_to(self.member, Invitation)

    def get_serializer_class(self) -> Any:
        if getattr(self, "action", None) == "create":
            return InvitationCreateSerializer
        return InvitationSerializer

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        invitation, plain = services.create_invitation(
            _user(request), self.project, dict(serializer.validated_data), _request_id(request)
        )
        context = self.get_serializer_context()
        context["invitation_token"] = plain
        context["invitation_token_id"] = str(invitation.id)
        out = InvitationCreateSerializer(invitation, context=context)
        return Response(out.data, status=status.HTTP_201_CREATED)

    @extend_schema(request=None, responses={200: InvitationSerializer})
    @action(detail=True, methods=["post"])
    def revoke(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        target = self.get_object()
        updated = services.revoke_invitation(
            _user(request), self.project, target, _request_id(request)
        )
        return Response(self.get_serializer(updated).data)


class AuditEventViewSet(ProjectScopedViewSet):
    serializer_class = AuditEventSerializer
    capability_map = {"list": "audit.view", "retrieve": "audit.view"}
    http_method_names = ["get", "head", "options"]
    filterset_fields = ["event_type", "target_type"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return AuditEvent.objects.none()
        return audit_selectors.visible_to(self.member).select_related("actor")


@extend_schema(responses={200: InvitationPreviewSerializer}, auth=[])
@api_view(["GET"])
@permission_classes([AllowAny])
def invitation_preview_view(request: Request, token: str) -> Response:
    invitation = services.get_invitation_by_token(token)
    if not invitation.is_pending_at(timezone.now()):
        from rest_framework.exceptions import ValidationError

        raise ValidationError({"token": ["Invitation link is invalid or expired."]})
    data = {
        "project_name": invitation.project.name,
        "role": invitation.role,
        "masked_email": services.mask_email(invitation.email),
        "expires_at": invitation.expires_at,
    }
    return Response(InvitationPreviewSerializer(data).data)


@extend_schema(request=AcceptInvitationSerializer, responses={201: MembershipSerializer}, auth=[])
@api_view(["POST"])
@permission_classes([AllowAny])
def invitation_accept_view(request: Request, token: str) -> Response:
    enforce_csrf(request)
    serializer = AcceptInvitationSerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    membership = services.accept_invitation(
        request._request,
        token,
        display_name=serializer.validated_data.get("display_name") or None,
        password=serializer.validated_data.get("password") or None,
        request_id=_request_id(request),
    )
    # Explicit member context (the new membership) keeps the fail-closed
    # serializer deterministic on the accept path.
    out = MembershipSerializer(membership, context={"member": membership, "request": request})
    return Response(out.data, status=status.HTTP_201_CREATED)
