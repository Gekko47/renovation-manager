"""Visits views: thin wrappers over services/selectors (plan 3.3, ADR 0020)."""

from typing import Any, cast

import django_filters  # type: ignore[import-untyped]
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.projects.scoping import ProjectScopedViewSet
from apps.suppliers import selectors as supplier_selectors
from apps.suppliers.models import Supplier
from apps.visits import selectors, services
from apps.visits.models import SupplierVisit, VisitAction
from apps.visits.serializers import (
    SupplierOverviewSerializer,
    SupplierProductSerializer,
    SupplierVisitSerializer,
    VisitActionSerializer,
)


def _request_id(request: Request) -> str:
    return str(getattr(request, "request_id", "") or request.headers.get("X-Request-Id", ""))


def _user(request: Request) -> User:
    return cast(User, request.user)


def _archived_filter(request: Request, qs: Any, action_name: str | None) -> Any:
    if action_name in ("archive", "restore", "retrieve"):
        # Suppliers precedent (L1): archive/restore querysets include rows in
        # BOTH states so the service Conflict (409) fires over HTTP for a
        # double-archive or restore-of-active instead of a misleading 404.
        return qs
    raw = request.query_params.get("archived")
    if raw is not None:
        return qs  # filterset BooleanFilter applies the archived condition
    return qs.filter(archived_at__isnull=True)


class SupplierVisitFilterSet(django_filters.FilterSet):  # type: ignore[misc]
    supplier = django_filters.UUIDFilter(field_name="supplier_id")
    requirement = django_filters.UUIDFilter(field_name="requirements__id")
    option = django_filters.UUIDFilter(field_name="options__id")
    visited_from = django_filters.DateFilter(field_name="visited_on", lookup_expr="gte")
    visited_to = django_filters.DateFilter(field_name="visited_on", lookup_expr="lte")
    archived = django_filters.BooleanFilter(method="filter_archived")

    def filter_archived(self, qs: Any, name: str, value: bool) -> Any:
        if value:
            return qs.filter(archived_at__isnull=False)
        return qs.filter(archived_at__isnull=True)

    class Meta:
        model = SupplierVisit
        fields = ["supplier", "requirement", "option", "visited_from", "visited_to", "archived"]


class SupplierVisitViewSet(ProjectScopedViewSet):
    serializer_class = SupplierVisitSerializer
    filterset_class = SupplierVisitFilterSet
    capability_map = {
        "list": "internal.view",
        "retrieve": "internal.view",
        "create": "catalog.write",
        "update": "catalog.write",
        "partial_update": "catalog.write",
        "archive": "catalog.write",
        "restore": "catalog.write",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]
    ordering_fields = ["visited_on", "created_at"]
    ordering = ["-visited_on", "-created_at"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return SupplierVisit.objects.none()
        return _archived_filter(
            self.request,
            selectors.visible_to(self.member, SupplierVisit),
            getattr(self, "action", None),
        )

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = services.create_visit(
            _user(request), self.project, dict(serializer.validated_data), _request_id(request)
        )
        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        target = self.get_object()
        serializer = self.get_serializer(target, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obj = services.update_visit(
            _user(request),
            self.project,
            target,
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: SupplierVisitSerializer})
    @action(detail=True, methods=["post"])
    def archive(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.archive_visit(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: SupplierVisitSerializer})
    @action(detail=True, methods=["post"])
    def restore(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.restore_visit(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)


class VisitActionViewSet(ProjectScopedViewSet):
    serializer_class = VisitActionSerializer
    capability_map = {
        "list": "internal.view",
        "retrieve": "internal.view",
        "create": "catalog.write",
        "update": "catalog.write",
        "partial_update": "catalog.write",
        "complete": "catalog.write",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]
    ordering_fields = ["due_on", "created_at"]
    ordering = ["due_on", "created_at"]

    def _visit_id(self) -> Any:
        return self.kwargs.get("visit_id")

    def _visit(self) -> SupplierVisit:
        """Same-project visit from the nested URL (any archived state), else 404.

        Capability was already checked in initial() (external -> 403), so
        reaching here means an internal member.
        """
        visit = SupplierVisit.objects.filter(
            id=self._visit_id(), project_id=self.project.id
        ).first()
        if visit is None:
            raise NotFound("Visit not found.")
        return visit

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return VisitAction.objects.none()
        return selectors.visible_to(self.member, VisitAction, visit_id=self._visit_id())

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # A foreign visit id is 404 (S02), never an empty list.
        if not SupplierVisit.objects.filter(
            id=self._visit_id(), project_id=self.project.id
        ).exists():
            raise NotFound("Visit not found.")
        return super().list(request, *args, **kwargs)

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        visit = self._visit()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = services.create_action(
            _user(request),
            self.project,
            visit,
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        visit = self._visit()
        target = self.get_object()
        serializer = self.get_serializer(target, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obj = services.update_action(
            _user(request),
            self.project,
            visit,
            target,
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: VisitActionSerializer})
    @action(detail=True, methods=["post"])
    def complete(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        visit = self._visit()
        obj = services.complete_action(
            _user(request), self.project, visit, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)


class SupplierOverviewFilterSet(django_filters.FilterSet):  # type: ignore[misc]
    archived = django_filters.BooleanFilter(method="filter_archived")

    def filter_archived(self, qs: Any, name: str, value: bool) -> Any:
        return qs.filter(archived_at__isnull=not value)

    class Meta:
        model = Supplier
        fields = ["archived", "supplier_type"]


class SupplierOverviewViewSet(ProjectScopedViewSet):
    """The store list: each store with its last visit and what was seen there."""

    serializer_class = SupplierOverviewSerializer
    filterset_class = SupplierOverviewFilterSet
    capability_map = {"list": "internal.view"}
    http_method_names = ["get", "head", "options"]
    search_fields = ["name"]
    ordering_fields = ["name", "last_visited_on"]
    ordering = ["name"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Supplier.objects.none()
        return _archived_filter(
            self.request, selectors.supplier_overviews(self.member), getattr(self, "action", None)
        )


class SupplierProductViewSet(ProjectScopedViewSet):
    """Products at one store, with this store's price."""

    serializer_class = SupplierProductSerializer
    capability_map = {"list": "internal.view"}
    http_method_names = ["get", "head", "options"]
    filter_backends = []

    def get_queryset(self) -> Any:
        return Supplier.objects.none()

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        supplier = (
            supplier_selectors.visible_to(self.member, Supplier)
            .filter(id=self.kwargs["supplier_id"])
            .first()
        )
        if supplier is None:
            raise NotFound("Supplier not found.")
        page = (
            self.paginate_queryset(selectors.supplier_products_queryset(self.member, supplier))
            or []
        )
        rows = selectors.supplier_products(self.member, self.project, supplier, page)
        return self.get_paginated_response(self.get_serializer(rows, many=True).data)
