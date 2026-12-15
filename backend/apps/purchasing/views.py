"""Purchasing views: thin wrappers over services/selectors (ADR 0022)."""

from typing import Any, cast

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.core.idempotency import execute_idempotent
from apps.projects.scoping import ProjectScopedViewSet
from apps.purchasing import selectors, services
from apps.purchasing.models import Delivery, PurchaseOrder, PurchaseOrderLine
from apps.purchasing.serializers import (
    ApprovedItemSerializer,
    DeliveryCreateSerializer,
    DeliverySerializer,
    LineInputSerializer,
    LinePatchSerializer,
    PurchaseOrderCreateSerializer,
    PurchaseOrderPatchSerializer,
    PurchaseOrderSerializer,
    ReceiveSerializer,
)


def _request_id(request: Request) -> str:
    return str(getattr(request, "request_id", "") or request.headers.get("X-Request-Id", ""))


def _user(request: Request) -> User:
    return cast(User, request.user)


class PurchaseOrderViewSet(ProjectScopedViewSet):
    serializer_class = PurchaseOrderSerializer
    capability_map = {
        "list": "orders.view",
        "retrieve": "orders.view",
        "approved_items": "orders.view",
        "create": "orders.write",
        "partial_update": "orders.write",
        "add_line": "orders.write",
        "update_line": "orders.write",
        "remove_line": "orders.write",
        "place": "orders.write",
        "cancel": "orders.write",
    }
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    ordering_fields = ["created_at"]
    ordering = ["-created_at"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return PurchaseOrder.objects.none()
        return selectors.visible_to(self.member)

    def _line(self, order: PurchaseOrder, line_id: Any) -> PurchaseOrderLine:
        line = PurchaseOrderLine.objects.filter(
            id=line_id, order_id=order.id, project_id=self.project.id
        ).first()
        if line is None:
            raise NotFound("Line not found.")
        return line

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = PurchaseOrderCreateSerializer(
            data=request.data, context=self.get_serializer_context()
        )
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)

        def _do() -> Response:
            obj = services.create_order(
                _user(request), self.project, data["supplier"], data, _request_id(request)
            )
            return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

        return execute_idempotent(request, _do)

    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = PurchaseOrderPatchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = services.update_order(
            _user(request),
            self.project,
            self.get_object(),
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(responses={200: ApprovedItemSerializer(many=True)})
    @action(detail=False, methods=["get"], url_path="approved-items")
    def approved_items(self, request: Request, **kwargs: Any) -> Response:
        items = selectors.approved_items(self.member)
        return Response(
            ApprovedItemSerializer(items, many=True, context=self.get_serializer_context()).data
        )

    @extend_schema(request=LineInputSerializer, responses={201: PurchaseOrderSerializer})
    @action(detail=True, methods=["post"], url_path="lines")
    def add_line(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        serializer = LineInputSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        order = self.get_object()
        services.add_line(
            _user(request),
            self.project,
            order,
            dict(serializer.validated_data),
            _request_id(request),
        )
        order.refresh_from_db()
        return Response(self.get_serializer(order).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=LinePatchSerializer, responses={200: PurchaseOrderSerializer})
    @action(detail=True, methods=["patch"], url_path=r"lines/(?P<line_id>[^/.]+)")
    def update_line(
        self, request: Request, pk: Any = None, line_id: Any = None, **kwargs: Any
    ) -> Response:
        serializer = LinePatchSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        order = self.get_object()
        services.update_line(
            _user(request),
            self.project,
            order,
            self._line(order, line_id),
            dict(serializer.validated_data),
            _request_id(request),
        )
        order.refresh_from_db()
        return Response(self.get_serializer(order).data)

    @extend_schema(request=None, responses={204: None})
    @action(detail=True, methods=["delete"], url_path=r"lines/(?P<line_id>[^/.]+)")
    def remove_line(
        self, request: Request, pk: Any = None, line_id: Any = None, **kwargs: Any
    ) -> Response:
        order = self.get_object()
        services.remove_line(
            _user(request), self.project, order, self._line(order, line_id), _request_id(request)
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(request=None, responses={200: PurchaseOrderSerializer})
    @action(detail=True, methods=["post"])
    def place(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        order = self.get_object()

        def _do() -> Response:
            obj = services.place_order(_user(request), self.project, order, _request_id(request))
            return Response(self.get_serializer(obj).data)

        return execute_idempotent(request, _do)

    @extend_schema(request=None, responses={200: PurchaseOrderSerializer})
    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.cancel_order(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)


class DeliveryViewSet(ProjectScopedViewSet):
    serializer_class = DeliverySerializer
    capability_map = {
        "list": "orders.view",
        "create": "orders.write",
        "receive": "orders.write",
        "cancel": "orders.write",
    }
    http_method_names = ["get", "post", "head", "options"]
    ordering_fields = ["expected_on", "created_at"]
    ordering = ["expected_on", "created_at"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Delivery.objects.none()
        return selectors.visible_to(self.member, Delivery)

    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = DeliveryCreateSerializer(
            data=request.data, context=self.get_serializer_context()
        )
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        obj = services.schedule_delivery(
            _user(request), self.project, data["order"], data, _request_id(request)
        )
        return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ReceiveSerializer, responses={200: DeliverySerializer})
    @action(detail=True, methods=["post"])
    def receive(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        serializer = ReceiveSerializer(data=request.data, context=self.get_serializer_context())
        serializer.is_valid(raise_exception=True)
        obj = services.receive_delivery(
            _user(request),
            self.project,
            self.get_object(),
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: DeliverySerializer})
    @action(detail=True, methods=["post"])
    def cancel(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.cancel_delivery(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)
