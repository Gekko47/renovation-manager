"""Requirements views: thin wrappers over services/selectors (plan 3.3)."""

from typing import Any, cast

import django_filters  # type: ignore[import-untyped]
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.core.edit_version import IF_MATCH_PARAMETER, etag_for
from apps.core.idempotency import OPTIONAL_KEY_PARAMETER, execute_with_optional_key
from apps.projects.scoping import ProjectScopedViewSet
from apps.requirements import selectors, services
from apps.requirements.models import Category, Requirement, Room
from apps.requirements.serializers import (
    CategorySerializer,
    RequirementSerializer,
    RoomSerializer,
    TransitionSerializer,
)


def _request_id(request: Request) -> str:
    return str(getattr(request, "request_id", "") or request.headers.get("X-Request-Id", ""))


def _user(request: Request) -> User:
    return cast(User, request.user)


def _archived_filter(request: Request, qs: Any, action_name: str | None) -> Any:
    if action_name == "restore":
        return qs.filter(archived_at__isnull=False)
    if action_name == "archive":
        return qs.filter(archived_at__isnull=True)
    if action_name in ("retrieve", "history"):
        # Archived detail must stay reachable for members who may restore it
        # (F1 review fix). External visibility is already enforced by
        # selectors.visible_to(): archived categories/rooms/requirements are
        # excluded for external members, so they still get 404 here.
        return qs
    raw = request.query_params.get("archived")
    if raw is not None:
        return qs  # filterset BooleanFilter applies the archived condition
    return qs.filter(archived_at__isnull=True)


class _ArchivedFilterSet(django_filters.FilterSet):  # type: ignore[misc]
    archived = django_filters.BooleanFilter(method="filter_archived")

    def filter_archived(self, qs: Any, name: str, value: bool) -> Any:
        if value:
            return qs.filter(archived_at__isnull=False)
        return qs.filter(archived_at__isnull=True)


class CategoryFilterSet(_ArchivedFilterSet):
    class Meta:
        model = Category
        fields = ["archived"]


class RoomFilterSet(_ArchivedFilterSet):
    class Meta:
        model = Room
        fields = ["archived"]


class RequirementFilterSet(_ArchivedFilterSet):
    unassigned = django_filters.BooleanFilter(field_name="room", lookup_expr="isnull")

    class Meta:
        model = Requirement
        fields = ["archived", "room", "unassigned", "category", "status", "priority"]


class CategoryViewSet(ProjectScopedViewSet):
    serializer_class = CategorySerializer
    filterset_class = CategoryFilterSet
    capability_map = {
        "list": "project.view",
        "retrieve": "project.view",
        "create": "catalog.write",
        "update": "catalog.write",
        "partial_update": "catalog.write",
        "archive": "catalog.write",
        "restore": "catalog.write",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Category.objects.none()
        return _archived_filter(
            self.request, selectors.visible_to(self.member, Category), getattr(self, "action", None)
        )

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = services.create_category(
            _user(request), self.project, dict(serializer.validated_data), _request_id(request)
        )
        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        target = self.get_object()
        serializer = self.get_serializer(target, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obj = services.update_category(
            _user(request),
            self.project,
            target,
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: CategorySerializer})
    @action(detail=True, methods=["post"])
    def archive(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.archive_category(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: CategorySerializer})
    @action(detail=True, methods=["post"])
    def restore(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.restore_category(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)


class RoomViewSet(ProjectScopedViewSet):
    serializer_class = RoomSerializer
    filterset_class = RoomFilterSet
    capability_map = {
        "list": "project.view",
        "retrieve": "project.view",
        "create": "catalog.write",
        "update": "catalog.write",
        "partial_update": "catalog.write",
        "archive": "catalog.write",
        "restore": "catalog.write",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Room.objects.none()
        return _archived_filter(
            self.request, selectors.visible_to(self.member, Room), getattr(self, "action", None)
        )

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = services.create_room(
            _user(request), self.project, dict(serializer.validated_data), _request_id(request)
        )
        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        target = self.get_object()
        serializer = self.get_serializer(target, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obj = services.update_room(
            _user(request),
            self.project,
            target,
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: RoomSerializer})
    @action(detail=True, methods=["post"])
    def archive(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.archive_room(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: RoomSerializer})
    @action(detail=True, methods=["post"])
    def restore(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.restore_room(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)


class RequirementViewSet(ProjectScopedViewSet):
    serializer_class = RequirementSerializer
    filterset_class = RequirementFilterSet
    capability_map = {
        "list": "project.view",
        "retrieve": "project.view",
        "create": "catalog.write",
        "update": "catalog.write",
        "partial_update": "catalog.write",
        "archive": "catalog.write",
        "restore": "catalog.write",
        "transition": "catalog.write",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]
    filterset_fields = ["room", "category", "status", "priority"]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at", "needed_by", "priority", "status"]
    ordering = ["-created_at"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Requirement.objects.none()
        qs = selectors.visible_to(self.member, Requirement)
        return _archived_filter(self.request, qs, getattr(self, "action", None))

    @extend_schema(parameters=[OPTIONAL_KEY_PARAMETER])
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        def _do() -> Response:
            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            obj = services.create_requirement(
                _user(request), self.project, dict(serializer.validated_data), _request_id(request)
            )
            return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

        return execute_with_optional_key(request, _do)

    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        obj = self.get_object()
        return Response(self.get_serializer(obj).data, headers={"ETag": etag_for(obj.updated_at)})

    @extend_schema(parameters=[IF_MATCH_PARAMETER])
    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        target = self.get_object()
        serializer = self.get_serializer(target, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obj = services.update_requirement(
            _user(request),
            self.project,
            target,
            dict(serializer.validated_data),
            _request_id(request),
            request.headers.get("If-Match"),
        )
        return Response(self.get_serializer(obj).data, headers={"ETag": etag_for(obj.updated_at)})

    @extend_schema(request=None, responses={200: RequirementSerializer})
    @action(detail=True, methods=["post"])
    def archive(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.archive_requirement(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: RequirementSerializer})
    @action(detail=True, methods=["post"])
    def restore(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.restore_requirement(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=TransitionSerializer, responses={200: RequirementSerializer})
    @action(detail=True, methods=["post"])
    def transition(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        target = self.get_object()
        serializer = TransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = services.transition_requirement(
            _user(request),
            self.project,
            target,
            str(serializer.validated_data["to"]),
            str(serializer.validated_data.get("reason") or ""),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)
