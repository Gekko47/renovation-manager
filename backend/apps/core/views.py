"""Health endpoints (ADR 0003, ADR 0029, ADR 0046, ADR 0048): readiness checks
the DB, pending migrations and the production media storage marker (no Redis).
The canonical liveness/readiness endpoints are /api/v1/health/live and
/api/v1/health/ready; /healthz is a Django liveness JSON alias."""

from django.conf import settings
from django.db import connection
from django.db.migrations.executor import MigrationExecutor
from django.http import HttpRequest, JsonResponse
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import (
    api_view,
    authentication_classes,
    permission_classes,
    throttle_classes,
)
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.response import Response

from apps.core.serializers import HealthSerializer


def _db_ok() -> bool:
    try:
        connection.ensure_connection()
        return True
    except Exception:
        return False


def _migrations_ok() -> bool:
    try:
        executor = MigrationExecutor(connection)
        plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
        return not plan
    except Exception:
        return False


def _live_response() -> Response:
    return Response({"status": "ok"}, status=status.HTTP_200_OK)


def healthz_live(request: HttpRequest) -> JsonResponse:
    """Liveness alias on /healthz (same JSON/status as /api/v1/health/live)."""
    del request
    return JsonResponse({"status": "ok"}, status=200)


# Health probes are public liveness/readiness checks and must not touch session
# authentication or cache-backed throttling; with an unmigrated DB those tables
# may be missing and the probe must still answer (ADR 0053).
@extend_schema(responses={200: HealthSerializer}, auth=[])
@api_view(["GET"])
@authentication_classes([])
@throttle_classes([])
@permission_classes([AllowAny])
def health_live(request: Request) -> Response:
    return _live_response()


@extend_schema(exclude=True, responses={200: HealthSerializer}, auth=[])
@api_view(["GET"])
@authentication_classes([])
@throttle_classes([])
@permission_classes([AllowAny])
def health_live_slash(request: Request) -> Response:
    return _live_response()


def _media_marker_ok() -> bool:
    # Production only (ADR 0017 C4): dev/test/e2e use the stub + temp root.
    if getattr(settings, "APP_ENV", "") != "production":
        return True
    from pathlib import Path

    return (Path(str(settings.MEDIA_ROOT)) / ".renovation-media-ok").is_file()


def _ready_response() -> Response:
    ok = _db_ok() and _migrations_ok() and _media_marker_ok()
    return Response(
        {"status": "ok" if ok else "unavailable"},
        status=status.HTTP_200_OK if ok else status.HTTP_503_SERVICE_UNAVAILABLE,
    )


@extend_schema(responses={200: HealthSerializer, 503: HealthSerializer}, auth=[])
@api_view(["GET"])
@authentication_classes([])
@throttle_classes([])
@permission_classes([AllowAny])
def health_ready(request: Request) -> Response:
    return _ready_response()


@extend_schema(exclude=True, responses={200: HealthSerializer, 503: HealthSerializer}, auth=[])
@api_view(["GET"])
@authentication_classes([])
@throttle_classes([])
@permission_classes([AllowAny])
def health_ready_slash(request: Request) -> Response:
    return _ready_response()
