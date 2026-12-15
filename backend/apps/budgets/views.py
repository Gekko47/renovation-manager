"""Budgets views: thin wrappers over services/selectors (ADR 0023)."""

from typing import Any, cast

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.budgets import selectors, services
from apps.budgets.models import BudgetAllocation
from apps.budgets.serializers import (
    BudgetAllocationCreateSerializer,
    BudgetAllocationPatchSerializer,
    BudgetAllocationSerializer,
    BudgetSummarySerializer,
)
from apps.projects.scoping import ProjectScopedViewSet


def _request_id(request: Request) -> str:
    return str(getattr(request, "request_id", "") or request.headers.get("X-Request-Id", ""))


def _user(request: Request) -> User:
    return cast(User, request.user)


class BudgetViewSet(ProjectScopedViewSet):
    serializer_class = BudgetSummarySerializer
    # Action is named "summary" (not "list") so drf-spectacular types the
    # response as a plain object instead of a paginated/array list (MAJOR-2).
    capability_map = {"summary": "budget.view"}
    http_method_names = ["get", "head", "options"]
    pagination_class = None

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return BudgetAllocation.objects.none()
        return selectors.visible_to(self.member)

    @extend_schema(responses={200: BudgetSummarySerializer})
    def summary(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        summary = selectors.budget_summary(self.member, self.project)
        return Response(BudgetSummarySerializer(summary).data)


class BudgetAllocationViewSet(ProjectScopedViewSet):
    serializer_class = BudgetAllocationSerializer
    capability_map = {
        "list": "budget.view",
        "create": "budget.manage",
        "partial_update": "budget.manage",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]
    ordering_fields = ["created_at"]
    ordering = ["scope", "created_at"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return BudgetAllocation.objects.none()
        return selectors.visible_to(self.member)

    @extend_schema(
        request=BudgetAllocationCreateSerializer, responses={201: BudgetAllocationSerializer}
    )
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = BudgetAllocationCreateSerializer(
            data=request.data, context=self.get_serializer_context()
        )
        serializer.is_valid(raise_exception=True)
        obj = services.create_allocation(
            _user(request), self.project, dict(serializer.validated_data), _request_id(request)
        )
        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        request=BudgetAllocationPatchSerializer, responses={200: BudgetAllocationSerializer}
    )
    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = BudgetAllocationPatchSerializer(
            data=request.data, context=self.get_serializer_context()
        )
        serializer.is_valid(raise_exception=True)
        obj = services.update_allocation(
            _user(request),
            self.project,
            self.get_object(),
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)
