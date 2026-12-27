"""Reading text from photos: start one, then ask for the result."""

from typing import Any, cast

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import MethodNotAllowed, NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.core.throttling import TrustedScopedRateThrottle
from apps.ocr import selectors, services
from apps.ocr.models import OcrResult
from apps.ocr.serializers import OcrJobCreateSerializer, OcrJobSerializer
from apps.projects.scoping import ProjectScopedViewSet


class OcrJobViewSet(ProjectScopedViewSet):
    serializer_class = OcrJobSerializer
    capability_map = {"create": "catalog.write", "retrieve": "catalog.write"}
    http_method_names = ["get", "post", "head", "options"]

    def initial(self, request: Any, *args: Any, **kwargs: Any) -> None:
        if getattr(self, "action", None) is None:
            raise MethodNotAllowed(str(request.method))
        super().initial(request, *args, **kwargs)

    def check_feature_gate(self, request: Any) -> None:
        # Runs after sign-in, membership and capability, as for URL import.
        if not services.feature_enabled():
            raise NotFound("Reading text from photos is not enabled.")

    def get_throttles(self) -> list[Any]:
        if self.action == "create" and services.feature_enabled():
            self.throttle_scope = "ocr"
            return [TrustedScopedRateThrottle()]
        return []

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return OcrResult.objects.none()
        return selectors.visible_to(self.member)

    @extend_schema(request=OcrJobCreateSerializer, responses={202: OcrJobSerializer})
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = OcrJobCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job = services.create_job(
            cast(User, request.user),
            self.project,
            serializer.validated_data["asset"],
            serializer.validated_data["target"],
            str(getattr(request, "request_id", "") or ""),
        )
        return Response(self.get_serializer(job).data, status=status.HTTP_202_ACCEPTED)
