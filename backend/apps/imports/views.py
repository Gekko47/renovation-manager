"""Imports views: thin wrappers over services/selectors (ADR 0027)."""

from typing import Any, cast

from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.exceptions import MethodNotAllowed, NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.models import User
from apps.core.throttling import TrustedScopedRateThrottle
from apps.imports import selectors, services
from apps.imports.models import ImportJob
from apps.imports.serializers import ImportJobCreateSerializer, ImportJobSerializer
from apps.projects.scoping import ProjectScopedViewSet


def _request_id(request: Request) -> str:
    return str(getattr(request, "request_id", "") or request.headers.get("X-Request-Id", ""))


def _user(request: Request) -> User:
    return cast(User, request.user)


class _NoUnmappedMethodMixin:
    """Unmapped verbs (PUT/PATCH/DELETE) -> 405, not a capability-map 500."""

    def initial(self, request: Any, *args: Any, **kwargs: Any) -> None:
        if getattr(self, "action", None) is None and not getattr(self, "swagger_fake_view", False):
            raise MethodNotAllowed(str(request.method))
        super().initial(request, *args, **kwargs)  # type: ignore[misc]


class ImportJobViewSet(_NoUnmappedMethodMixin, ProjectScopedViewSet):
    """Optional product URL import jobs (ADR 0027): create (202) and detail."""

    serializer_class = ImportJobSerializer
    capability_map = {
        "create": "catalog.write",
        "retrieve": "catalog.write",
    }
    http_method_names = ["get", "post", "head", "options"]

    def check_feature_gate(self, request: Any) -> None:
        # Auth/membership/capability checks run first; the feature flag then
        # fails closed (404) for otherwise-authorised callers (ADR 0027 #4),
        # before the archived-project 409 and without consuming throttles.
        if not getattr(settings, "FEATURE_URL_IMPORT", False):
            raise NotFound("URL import is not enabled.")

    def check_throttles(self, request: Any) -> None:
        # While disabled, always fail closed at check_feature_gate() with 404;
        # never consume or be blocked by the imports throttle (ADR 0027 #4).
        if not getattr(settings, "FEATURE_URL_IMPORT", False):
            return
        super().check_throttles(request)

    def get_throttles(self) -> list[Any]:
        if getattr(self, "action", None) == "create":
            self.throttle_scope = "imports"
            return [TrustedScopedRateThrottle()]
        return []

    def get_queryset(self) -> Any:
        if getattr(self, "swagger_fake_view", False):
            return ImportJob.objects.none()
        return selectors.visible_to(self.member)

    @extend_schema(
        request=ImportJobCreateSerializer,
        responses={202: ImportJobSerializer},
    )
    def create(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        serializer = ImportJobCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job = services.create_import_job(
            _user(request),
            self.project,
            dict(serializer.validated_data),
            _request_id(request),
        )
        return Response(self.get_serializer(job).data, status=status.HTTP_202_ACCEPTED)
