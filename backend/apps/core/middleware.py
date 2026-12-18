import re
import uuid
from collections.abc import Callable
from pathlib import Path

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse

VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_HEALTH_PATHS = frozenset(
    {
        "/api/v1/health/live",
        "/api/v1/health/live/",
        "/api/v1/health/ready",
        "/api/v1/health/ready/",
    }
)


def _maintenance_flag() -> Path:
    raw = str(getattr(settings, "MAINTENANCE_FLAG_PATH", "") or "")
    if raw:
        return Path(raw).expanduser()
    data_root = str(getattr(settings, "DATA_DIR", "/data") or "/data")
    return Path(data_root) / "maintenance"


class MaintenanceModeMiddleware:
    """Return the standard 503 envelope while the maintenance flag exists.

    Health endpoints (/api/v1/health/live|ready, both slash forms) stay
    reachable; the public endpoint set (S01) is unchanged. A symlink at the
    flag path counts as enabled (fail closed).
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        flag = _maintenance_flag()
        try:
            active = (flag.exists() or flag.is_symlink()) and request.path not in _HEALTH_PATHS
        except OSError:
            active = request.path not in _HEALTH_PATHS
        if active:
            request_id = resolve_request_id(request.headers.get("X-Request-ID"))
            response = JsonResponse(
                {
                    "error": {
                        "code": "maintenance_mode",
                        "message": "Service is in maintenance mode.",
                        "details": {},
                        "request_id": request_id,
                    }
                },
                status=503,
            )
            response["X-Request-ID"] = request_id
            response["Retry-After"] = "120"
            return response
        return self.get_response(request)


def resolve_request_id(incoming: str | None) -> str:
    if incoming and VALID_REQUEST_ID.match(incoming):
        return incoming
    return str(uuid.uuid4())


class RequestIdMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        request_id = resolve_request_id(request.headers.get("X-Request-ID"))
        request.request_id = request_id  # type: ignore[attr-defined]
        request.META["HTTP_X_REQUEST_ID"] = request_id
        response = self.get_response(request)
        response["X-Request-ID"] = request_id
        return response


class SecurityHeadersMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        response.setdefault("X-Content-Type-Options", "nosniff")
        response.setdefault("Referrer-Policy", "same-origin")
        if request.path.startswith("/api/"):
            response.setdefault("Cache-Control", "no-store")
        return response
