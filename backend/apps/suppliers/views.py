"""Suppliers views: thin wrappers over services/selectors (plan 3.3, ADR 0018)."""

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
from apps.suppliers import selectors, services
from apps.suppliers.models import Supplier, SupplierBranch
from apps.suppliers.serializers import SupplierBranchSerializer, SupplierSerializer


def _request_id(request: Request) -> str:
    return str(getattr(request, "request_id", "") or request.headers.get("X-Request-Id", ""))


def _user(request: Request) -> User:
    return cast(User, request.user)


def _archived_filter(request: Request, qs: Any, action_name: str | None) -> Any:
    if action_name in ("archive", "restore", "retrieve"):
        # L1: archive/restore querysets include rows in BOTH states so the
        # service's Conflict (409) fires over HTTP for a double-archive or
        # restore-of-active, instead of a misleading 404 from get_object().
        # Archived detail likewise stays reachable for internal members who
        # may restore it; external visibility is enforced by visible_to()
        # and the capability check (403) fires before this for externals.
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


class SupplierFilterSet(_ArchivedFilterSet):
    class Meta:
        model = Supplier
        fields = ["archived", "supplier_type"]


class SupplierBranchFilterSet(_ArchivedFilterSet):
    class Meta:
        model = SupplierBranch
        fields = ["archived"]


class SupplierViewSet(ProjectScopedViewSet):
    serializer_class = SupplierSerializer
    filterset_class = SupplierFilterSet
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
    search_fields = ["name"]
    ordering_fields = ["name"]
    ordering = ["name"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Supplier.objects.none()
        return _archived_filter(
            self.request, selectors.visible_to(self.member, Supplier), getattr(self, "action", None)
        )

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = services.create_supplier(
            _user(request), self.project, dict(serializer.validated_data), _request_id(request)
        )
        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        target = self.get_object()
        serializer = self.get_serializer(target, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obj = services.update_supplier(
            _user(request),
            self.project,
            target,
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: SupplierSerializer})
    @action(detail=True, methods=["post"])
    def archive(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.archive_supplier(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: SupplierSerializer})
    @action(detail=True, methods=["post"])
    def restore(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.restore_supplier(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)


class SupplierBranchViewSet(ProjectScopedViewSet):
    serializer_class = SupplierBranchSerializer
    filterset_class = SupplierBranchFilterSet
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
    search_fields = ["name"]
    ordering_fields = ["name"]
    ordering = ["name"]

    def _supplier_id(self) -> Any:
        return self.kwargs.get("supplier_id")

    def _supplier(self) -> Supplier:
        """Active same-project supplier from the nested URL, else 404.

        Capability was already checked in initial() (external -> 403), so
        reaching here means an internal member; an archived or
        cross-project supplier is simply not found.
        """
        supplier = Supplier.objects.filter(
            id=self._supplier_id(), project_id=self.project.id, archived_at__isnull=True
        ).first()
        if supplier is None:
            raise NotFound("Supplier not found.")
        return supplier

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return SupplierBranch.objects.none()
        qs = selectors.visible_to(self.member, SupplierBranch, supplier_id=self._supplier_id())
        return _archived_filter(self.request, qs, getattr(self, "action", None))

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # A foreign supplier id is 404 (S02); an archived same-project
        # supplier yields an empty list (visible_to excludes its branches).
        if not Supplier.objects.filter(id=self._supplier_id(), project_id=self.project.id).exists():
            raise NotFound("Supplier not found.")
        return super().list(request, *args, **kwargs)

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        supplier = self._supplier()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = services.create_branch(
            _user(request),
            self.project,
            supplier,
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        supplier = self._supplier()
        target = self.get_object()
        serializer = self.get_serializer(target, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obj = services.update_branch(
            _user(request),
            self.project,
            supplier,
            target,
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: SupplierBranchSerializer})
    @action(detail=True, methods=["post"])
    def archive(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        supplier = self._supplier()
        obj = services.archive_branch(
            _user(request), self.project, supplier, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: SupplierBranchSerializer})
    @action(detail=True, methods=["post"])
    def restore(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        # Restore must work for an archived branch of an active supplier;
        # _supplier() requires an active supplier (ADR-3), and the
        # queryset's restore filter selects archived branches.
        supplier = self._supplier()
        obj = services.restore_branch(
            _user(request), self.project, supplier, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)
