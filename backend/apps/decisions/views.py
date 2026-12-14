"""Decisions views: thin wrappers over services/selectors (plan 3.3, ADR 0021)."""

from typing import Any, cast

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.decisions import selectors, services
from apps.decisions.models import Decision
from apps.decisions.serializers import (
    DecisionReasonSerializer,
    DecisionSerializer,
    TimelineItemSerializer,
)
from apps.projects.scoping import ProjectScopedViewSet
from apps.requirements.models import Requirement


def _request_id(request: Request) -> str:
    return str(getattr(request, "request_id", "") or request.headers.get("X-Request-Id", ""))


def _user(request: Request) -> User:
    return cast(User, request.user)


class DecisionViewSet(ProjectScopedViewSet):
    """Nested list/create under a requirement (internal.view / decisions.propose)."""

    serializer_class = DecisionSerializer
    capability_map = {
        "list": "internal.view",
        "create": "decisions.propose",
    }
    http_method_names = ["get", "post", "head", "options"]
    ordering_fields = ["created_at"]
    ordering = ["-created_at"]

    def _requirement_id(self) -> Any:
        return self.kwargs.get("requirement_id")

    def _requirement(self) -> Requirement:
        requirement = Requirement.objects.filter(
            id=self._requirement_id(), project_id=self.project.id
        ).first()
        if requirement is None:
            raise NotFound("Requirement not found.")
        return requirement

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Decision.objects.none()
        return selectors.visible_to(self.member, requirement_id=self._requirement_id())

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        self._requirement()
        return super().list(request, *args, **kwargs)

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        requirement = self._requirement()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = services.propose_decision(
            _user(request),
            self.project,
            requirement,
            serializer.validated_data.get("option"),
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)


class DecisionActionViewSet(ProjectScopedViewSet):
    """Approve/decline/revoke verbs under /projects/{pid}/decisions/{id}/."""

    serializer_class = DecisionSerializer
    capability_map = {
        "approve": "decisions.approve",
        "decline": "decisions.propose",
        "revoke": "decisions.approve",
    }
    http_method_names = ["post", "head", "options"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Decision.objects.none()
        return selectors.visible_to(self.member)

    @extend_schema(request=None, responses={200: DecisionSerializer})
    @action(detail=True, methods=["post"])
    def approve(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.approve_decision(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=DecisionReasonSerializer, responses={200: DecisionSerializer})
    @action(detail=True, methods=["post"])
    def decline(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        serializer = DecisionReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = services.decline_decision(
            _user(request),
            self.project,
            self.get_object(),
            str(serializer.validated_data.get("reason") or ""),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=DecisionReasonSerializer, responses={200: DecisionSerializer})
    @action(detail=True, methods=["post"])
    def revoke(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        serializer = DecisionReasonSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = services.revoke_decision(
            _user(request),
            self.project,
            self.get_object(),
            str(serializer.validated_data.get("reason") or ""),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)


class RequirementTimelineViewSet(ProjectScopedViewSet):
    """Unified requirement timeline (ADR 0021 B1): internal.view only."""

    serializer_class = TimelineItemSerializer
    capability_map = {"history": "internal.view"}
    http_method_names = ["get", "head", "options"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Requirement.objects.none()
        return Requirement.objects.filter(project_id=self.project.id)

    @extend_schema(responses={200: TimelineItemSerializer(many=True)})
    @action(detail=True, methods=["get"])
    def history(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        target = self.get_object()
        items = selectors.timeline(self.member, target)
        return Response(TimelineItemSerializer(items, many=True).data)
