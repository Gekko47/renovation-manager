"""Health endpoints (ADR 0003, ADR 0029): readiness checks DB, Redis when
configured, and the media storage marker in production."""

from django.conf import settings
from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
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


def _redis_ok() -> bool:
    if not getattr(settings, "REDIS_HEALTH_REQUIRED", False):
        return True
    try:
        import redis

        client = redis.Redis.from_url(
            settings.REDIS_URL, socket_connect_timeout=2, socket_timeout=2
        )
        return bool(client.ping())
    except Exception:
        return False


def _live_response() -> Response:
    return Response({"status": "ok"}, status=status.HTTP_200_OK)


@extend_schema(responses={200: HealthSerializer}, auth=[])
@api_view(["GET"])
@permission_classes([AllowAny])
def health_live(request: Request) -> Response:
    return _live_response()


@extend_schema(exclude=True, responses={200: HealthSerializer}, auth=[])
@api_view(["GET"])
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
    ok = _db_ok() and _redis_ok() and _media_marker_ok()
    return Response(
        {"status": "ok" if ok else "unavailable"},
        status=status.HTTP_200_OK if ok else status.HTTP_503_SERVICE_UNAVAILABLE,
    )


@extend_schema(responses={200: HealthSerializer, 503: HealthSerializer}, auth=[])
@api_view(["GET"])
@permission_classes([AllowAny])
def health_ready(request: Request) -> Response:
    return _ready_response()


@extend_schema(exclude=True, responses={200: HealthSerializer, 503: HealthSerializer}, auth=[])
@api_view(["GET"])
@permission_classes([AllowAny])
def health_ready_slash(request: Request) -> Response:
    return _ready_response()
