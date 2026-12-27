"""Photos to sort: add them, see where they would go, confirm."""

from typing import Any, cast

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import MethodNotAllowed
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.core.idempotency import OPTIONAL_KEY_PARAMETER, execute_with_optional_key
from apps.core.throttling import TrustedScopedRateThrottle
from apps.ocr.services import feature_enabled
from apps.projects.scoping import ProjectScopedViewSet
from apps.sorting import selectors, services
from apps.sorting.models import SortPhoto
from apps.sorting.serializers import (
    SortDismissSerializer,
    SortListSerializer,
    SortPhotoSerializer,
    SortPlacedSerializer,
    SortPlaceRequestSerializer,
)


class SortPhotoViewSet(ProjectScopedViewSet):
    serializer_class = SortPhotoSerializer
    capability_map = {
        "list": "catalog.write",
        "create": "catalog.write",
        "place": "catalog.write",
        "dismiss": "catalog.write",
    }
    http_method_names = ["get", "post", "head", "options"]

    def initial(self, request: Any, *args: Any, **kwargs: Any) -> None:
        if getattr(self, "action", None) is None:
            raise MethodNotAllowed(str(request.method))
        super().initial(request, *args, **kwargs)

    def check_feature_gate(self, request: Any) -> None:
        services.ensure_enabled()

    def get_throttles(self) -> list[Any]:
        if self.action == "create" and feature_enabled():
            self.throttle_scope = "sorting"
            return [TrustedScopedRateThrottle()]
        return super().get_throttles()

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return SortPhoto.objects.none()
        return selectors.visible_to(self.member)

    @extend_schema(responses={200: SortListSerializer})
    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        return Response(selectors.arrange(self.member))

    @extend_schema(parameters=[OPTIONAL_KEY_PARAMETER])
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        def _do() -> Response:
            serializer = self.get_serializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            photo = services.add_photo(
                cast(User, request.user), self.project, dict(serializer.validated_data)
            )
            return Response(self.get_serializer(photo).data, status=status.HTTP_201_CREATED)

        return execute_with_optional_key(request, _do)

    @extend_schema(
        parameters=[OPTIONAL_KEY_PARAMETER],
        request=SortPlaceRequestSerializer,
        responses={200: SortPlacedSerializer},
    )
    def place(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        def _do() -> Response:
            serializer = SortPlaceRequestSerializer(
                data=request.data, context=self.get_serializer_context()
            )
            serializer.is_valid(raise_exception=True)
            options = services.place(
                cast(User, request.user),
                self.project,
                serializer.validated_data["placements"],
                str(getattr(request, "request_id", "") or ""),
            )
            return Response({"options": [str(option.id) for option in options]})

        return execute_with_optional_key(request, _do)

    @extend_schema(request=SortDismissSerializer, responses={204: None})
    def dismiss(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = SortDismissSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.dismiss(self.project, serializer.validated_data["photos"])
        return Response(status=status.HTTP_204_NO_CONTENT)
