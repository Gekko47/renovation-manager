"""Products views: thin wrappers over services/selectors (plan 3.3, ADR 0019)."""

from typing import Any, cast

import django_filters  # type: ignore[import-untyped]
from django.core.exceptions import ValidationError as DjangoValidationError
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import status
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.core.edit_version import IF_MATCH_PARAMETER, etag_for
from apps.core.idempotency import OPTIONAL_KEY_PARAMETER, execute_with_optional_key
from apps.products import selectors, services
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.products.serializers import (
    ComparisonSerializer,
    CompleteOptionSerializer,
    OfferPriceSerializer,
    OfferSerializer,
    OptionStatusTransitionSerializer,
    PhotoSerializer,
    PhotoSummarySerializer,
    PreferredOfferSerializer,
    ProductOptionSerializer,
    RoomItemSerializer,
)
from apps.projects.scoping import ProjectScopedViewSet
from apps.requirements import selectors as req_selectors
from apps.requirements.models import Requirement, Room


def _request_id(request: Request) -> str:
    return str(getattr(request, "request_id", "") or request.headers.get("X-Request-Id", ""))


def _user(request: Request) -> User:
    return cast(User, request.user)


def _truthy(raw: Any) -> bool:
    return str(raw or "").lower() in ("true", "1", "yes")


_BOTH_STATES_ACTIONS = (
    "archive",
    "restore",
    "retrieve",
    "partial_update",
    "update",
    "status",
    "preferred_offer",
    "complete",
)


def _archived_filter(request: Request, qs: Any, action_name: str | None) -> Any:
    if action_name in _BOTH_STATES_ACTIONS:
        return qs
    raw = request.query_params.get("archived")
    if raw is not None:
        return qs
    return qs.filter(archived_at__isnull=True)


class _ArchivedFilterSet(django_filters.FilterSet):  # type: ignore[misc]
    archived = django_filters.BooleanFilter(method="filter_archived")

    def filter_archived(self, qs: Any, name: str, value: bool) -> Any:
        if value:
            return qs.filter(archived_at__isnull=False)
        return qs.filter(archived_at__isnull=True)


class ProductOptionFilterSet(_ArchivedFilterSet):
    # Read manually in get_queryset (internal members only); declared here so
    # the generated OpenAPI schema documents it (BLOCKING 2).
    include_rejected = django_filters.BooleanFilter(method="filter_include_rejected")

    def filter_include_rejected(self, qs: Any, name: str, value: bool) -> Any:
        return qs

    class Meta:
        model = ProductOption
        fields = ["archived", "requirement", "status", "is_draft", "include_rejected"]


class OfferFilterSet(_ArchivedFilterSet):
    class Meta:
        model = Offer
        fields = ["archived", "supplier", "branch", "availability"]


class ProductOptionViewSet(ProjectScopedViewSet):
    serializer_class = ProductOptionSerializer
    filterset_class = ProductOptionFilterSet
    capability_map = {
        "list": "project.view",
        "retrieve": "project.view",
        "create": "catalog.write",
        "update": "catalog.write",
        "partial_update": "catalog.write",
        "complete": "catalog.write",
        "status": "catalog.write",
        "archive": "catalog.write",
        "restore": "catalog.write",
        "preferred_offer": "catalog.write",
    }
    http_method_names = ["get", "post", "patch", "head", "options"]
    search_fields = ["name", "manufacturer", "model_number", "sku", "barcode"]
    ordering_fields = ["created_at", "name"]
    ordering = ["-created_at"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return ProductOption.objects.none()
        qs = selectors.visible_to(self.member, ProductOption)
        action_name = getattr(self, "action", None)
        if action_name == "list":
            if not self.member.is_external and not _truthy(
                self.request.query_params.get("include_rejected")
            ):
                qs = qs.exclude(status="rejected")
        return _archived_filter(self.request, qs, action_name)

    @extend_schema(parameters=[OPTIONAL_KEY_PARAMETER])
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        def _do() -> Response:
            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            obj = services.create_option(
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
        obj = services.update_option(
            _user(request),
            self.project,
            target,
            dict(serializer.validated_data),
            _request_id(request),
            request.headers.get("If-Match"),
        )
        return Response(self.get_serializer(obj).data, headers={"ETag": etag_for(obj.updated_at)})

    @extend_schema(
        request=OptionStatusTransitionSerializer, responses={200: ProductOptionSerializer}
    )
    @action(detail=True, methods=["post"])
    def status(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        target = self.get_object()
        serializer = OptionStatusTransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = services.change_option_status(
            _user(request),
            self.project,
            target,
            str(serializer.validated_data["to"]),
            str(serializer.validated_data.get("reason") or ""),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(
        parameters=[OPTIONAL_KEY_PARAMETER],
        request=CompleteOptionSerializer,
        responses={200: ProductOptionSerializer},
    )
    @action(detail=True, methods=["post"])
    def complete(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        def _do() -> Response:
            target = self.get_object()
            serializer = CompleteOptionSerializer(
                data=request.data, context=self.get_serializer_context()
            )
            serializer.is_valid(raise_exception=True)
            obj = services.complete_option(
                _user(request),
                self.project,
                target,
                dict(serializer.validated_data),
                _request_id(request),
            )
            return Response(self.get_serializer(obj).data)

        return execute_with_optional_key(request, _do)

    @extend_schema(request=PreferredOfferSerializer, responses={200: ProductOptionSerializer})
    @action(detail=True, methods=["post"], url_path="preferred-offer")
    def preferred_offer(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        target = self.get_object()
        serializer = PreferredOfferSerializer(
            data=request.data, context=self.get_serializer_context()
        )
        serializer.is_valid(raise_exception=True)
        obj = services.set_preferred_offer(
            _user(request),
            self.project,
            target,
            serializer.validated_data["offer"],
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: ProductOptionSerializer})
    @action(detail=True, methods=["post"])
    def archive(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.archive_option(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: ProductOptionSerializer})
    @action(detail=True, methods=["post"])
    def restore(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        obj = services.restore_option(
            _user(request), self.project, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)


class OfferViewSet(ProjectScopedViewSet):
    serializer_class = OfferSerializer
    filterset_class = OfferFilterSet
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
    ordering_fields = ["created_at"]
    ordering = ["created_at"]

    def _option_id(self) -> Any:
        return self.kwargs.get("option_id")

    def _option(self) -> ProductOption:
        option = ProductOption.objects.filter(
            id=self._option_id(), project_id=self.project.id
        ).first()
        if option is None:
            raise NotFound("Option not found.")
        return option

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Offer.objects.none()
        qs = selectors.visible_to(self.member, Offer, option_id=self._option_id())
        return _archived_filter(self.request, qs, getattr(self, "action", None))

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # Existence is checked against visible_to (ADR B1): an option hidden
        # from this member (e.g. external + non-approved) is 404, exactly
        # like a nonexistent UUID — never 200-empty (BLOCKING 3).
        if (
            not selectors.visible_to(self.member, ProductOption)
            .filter(id=self._option_id())
            .exists()
        ):
            raise NotFound("Option not found.")
        return super().list(request, *args, **kwargs)

    @extend_schema(parameters=[OPTIONAL_KEY_PARAMETER])
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        def _do() -> Response:
            option = self._option()
            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            obj = services.create_offer(
                _user(request),
                self.project,
                option,
                dict(serializer.validated_data),
                _request_id(request),
            )
            return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

        return execute_with_optional_key(request, _do)

    def partial_update(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        option = self._option()
        target = self.get_object()
        serializer = self.get_serializer(target, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        obj = services.update_offer(
            _user(request),
            self.project,
            option,
            target,
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: OfferSerializer})
    @action(detail=True, methods=["post"])
    def archive(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        option = self._option()
        obj = services.archive_offer(
            _user(request), self.project, option, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)

    @extend_schema(request=None, responses={200: OfferSerializer})
    @action(detail=True, methods=["post"])
    def restore(self, request: Request, pk: Any = None, **kwargs: Any) -> Response:
        option = self._option()
        obj = services.restore_offer(
            _user(request), self.project, option, self.get_object(), _request_id(request)
        )
        return Response(self.get_serializer(obj).data)


class OfferPriceViewSet(ProjectScopedViewSet):
    serializer_class = OfferPriceSerializer
    capability_map = {
        "list": "prices.view",
        "create": "catalog.write",
    }
    http_method_names = ["get", "post", "head", "options"]
    ordering_fields = ["captured_on", "created_at"]
    ordering = ["-captured_on", "-created_at"]

    def _offer_id(self) -> Any:
        return self.kwargs.get("offer_id")

    def _offer(self) -> Offer:
        offer = Offer.objects.filter(
            id=self._offer_id(),
            project_id=self.project.id,
            option_id=self.kwargs.get("option_id"),
        ).first()
        if offer is None:
            raise NotFound("Offer not found.")
        return offer

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return OfferPrice.objects.none()
        return selectors.visible_to(self.member, OfferPrice, offer_id=self._offer_id())

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        # Existence is checked against visible_to (ADR B1): an offer hidden
        # from this member is 404, exactly like a nonexistent UUID — never
        # 200-empty (BLOCKING 3).
        visible_offers = selectors.visible_to(
            self.member, Offer, option_id=self.kwargs.get("option_id")
        )
        if not visible_offers.filter(id=self._offer_id()).exists():
            raise NotFound("Offer not found.")
        return super().list(request, *args, **kwargs)

    @extend_schema(parameters=[OPTIONAL_KEY_PARAMETER])
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        def _do() -> Response:
            offer = self._offer()
            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            obj = services.add_offer_price(
                _user(request),
                self.project,
                offer,
                dict(serializer.validated_data),
                _request_id(request),
            )
            return Response(self.get_serializer(obj).data, status=status.HTTP_201_CREATED)

        return execute_with_optional_key(request, _do)


class RequirementComparisonViewSet(ProjectScopedViewSet):
    serializer_class = ComparisonSerializer
    capability_map = {"retrieve": "project.view"}
    http_method_names = ["get", "head", "options"]

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Requirement.objects.none()
        return req_selectors.visible_to(self.member, Requirement)

    @extend_schema(
        parameters=[
            OpenApiParameter(
                name="include_rejected",
                type=OpenApiTypes.BOOL,
                location=OpenApiParameter.QUERY,
                required=False,
                description="Include rejected options (internal members only).",
            )
        ]
    )
    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        requirement = self.get_object()
        include_rejected = _truthy(request.query_params.get("include_rejected"))
        data = selectors.comparison(self.member, self.project, requirement, include_rejected)
        return Response(ComparisonSerializer(data).data)


def _visible_room(member: Any, room_id: str) -> Any:
    try:
        room = req_selectors.visible_to(member, Room).filter(id=room_id).first()
    except DjangoValidationError:
        room = None
    if room is None:
        raise NotFound("Room not found.")
    return room


class RoomItemViewSet(ProjectScopedViewSet):
    """Everything planned, in one room or in all rooms, as shown on the item tiles."""

    serializer_class = RoomItemSerializer
    capability_map = {"list": "project.view"}
    http_method_names = ["get", "head", "options"]
    filter_backends = []

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return Requirement.objects.none()
        params = self.request.query_params
        items = selectors.items_queryset(self.member, _truthy(params.get("cancelled")))
        if _truthy(params.get("unassigned")):
            if params.get("room"):
                raise ValidationError({"room": ["Give either room or unassigned=true."]})
            return items.filter(room__isnull=True)
        if not params.get("room"):
            return items
        return items.filter(room_id=_visible_room(self.member, params["room"]).id)

    @extend_schema(
        parameters=[
            OpenApiParameter("room", OpenApiTypes.UUID, description="Items in this room."),
            OpenApiParameter("unassigned", OpenApiTypes.BOOL, description="Items without a room."),
            OpenApiParameter("cancelled", OpenApiTypes.BOOL, description="Also cancelled items."),
        ]
    )
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        page = self.paginate_queryset(self.get_queryset()) or []
        rows = selectors.room_items(self.member, self.project, page)
        return self.get_paginated_response(self.get_serializer(rows, many=True).data)


class PhotoViewSet(ProjectScopedViewSet):
    """Photos with the room, item and alternative they belong to (ADR 0071)."""

    serializer_class = PhotoSerializer
    capability_map = {"list": "project.view", "summary": "project.view"}
    http_method_names = ["get", "head", "options"]
    filter_backends = []

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return ProductOption.objects.none()
        return selectors.photos(self.member)

    @extend_schema(
        parameters=[
            OpenApiParameter("room", OpenApiTypes.UUID, description="Photos of this room."),
            OpenApiParameter(
                "state", OpenApiTypes.STR, enum=selectors.PHOTO_STATES, description="Only these."
            ),
        ]
    )
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        rows = self.get_queryset()
        if state := request.query_params.get("state"):
            if state not in selectors.PHOTO_STATES:
                raise ValidationError({"state": ["Unknown state."]})
            rows = [row for row in rows if row["state"] == state]
        if room_id := request.query_params.get("room"):
            room = _visible_room(self.member, room_id).id
            rows = [
                row
                for row in rows
                if room in (row["taken_for"], *(place["room"] for place in row["places"]))
            ]
        page = self.paginate_queryset(rows) or []
        return self.get_paginated_response(self.get_serializer(page, many=True).data)

    @extend_schema(responses={200: PhotoSummarySerializer})
    def summary(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return Response(selectors.photo_summary(self.get_queryset()))
