import re
import uuid
from collections.abc import Callable
from pathlib import Path

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse

VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_HEALTH_PATHS = frozenset(
    {
        "/healthz",
        "/api/v1/health/live",
        "/api/v1/health/live/",
        "/api/v1/health/ready",
        "/api/v1/health/ready/",
    }
)
_UNSAFE_RAW_PATH = re.compile(r"(?i)%(?:2e|2f|5c)")


def is_public_health_path(path: str) -> bool:
    """Exact public health-probe paths (both slash forms plus /healthz)."""
    return path in _HEALTH_PATHS


def _maintenance_flag() -> Path:
    raw = str(getattr(settings, "MAINTENANCE_FLAG_PATH", "") or "")
    if raw:
        return Path(raw).expanduser()
    data_root = str(getattr(settings, "DATA_DIR", "/data") or "/data")
    return Path(data_root) / "maintenance"


def resolve_request_id(incoming: str | None) -> str:
    if incoming and VALID_REQUEST_ID.match(incoming):
        return incoming
    return str(uuid.uuid4())


def _error_response(code: str, message: str, status: int, request: HttpRequest) -> JsonResponse:
    request_id = resolve_request_id(request.headers.get("X-Request-ID"))
    response = JsonResponse(
        {
            "error": {
                "code": code,
                "message": message,
                "details": {},
                "request_id": request_id,
            }
        },
        status=status,
    )
    response["X-Request-ID"] = request_id
    response["Cache-Control"] = "no-store"
    return response


class MaintenanceModeMiddleware:
    """Return the standard 503 envelope while the maintenance flag exists.

    Health endpoints (/api/v1/health/live|ready, both slash forms and /healthz)
    stay reachable; the public endpoint set (S01) is unchanged. A symlink at
    the flag path counts as enabled (fail closed).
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
            response["Cache-Control"] = "no-store"
            return response
        return self.get_response(request)


class PathSafetyMiddleware:
    """Reject encoded traversal and double-slash/backslash paths (S20).

    Replaces the removed Node proxy traversal checks. Applies to API, static
    and SPA paths so a traversal string can never reach a resolver or file
    finder. Returns the standard 404 envelope.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        raw = str(
            request.META.get("RAW_URI") or request.META.get("REQUEST_URI") or request.path or ""
        )
        raw_path = raw.split("?", 1)[0]
        path = request.path or ""
        if (
            _UNSAFE_RAW_PATH.search(raw_path)
            or "\\" in path
            or "//" in path
            or ".." in path.split("/")
        ):
            return _error_response("not_found", "Not found.", 404, request)
        return self.get_response(request)


class RequestBodyLimitMiddleware:
    """Reject oversized request bodies (413) before any body parsing (S20/S38).

    Mirrors the removed Node proxy Content-Length cap using
    ``MAX_REQUEST_BODY_BYTES`` (upload limit plus multipart overhead). Chunked
    bodies without Content-Length remain capped by Django's
    ``DATA_UPLOAD_MAX_MEMORY_SIZE`` and the exception handler maps
    ``RequestDataTooBig`` to the same 413 envelope.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        raw_length = request.META.get("CONTENT_LENGTH")
        if isinstance(raw_length, str) and raw_length.strip():
            try:
                content_length = int(raw_length)
            except ValueError:
                return _error_response(
                    "validation_error", "Invalid Content-Length header.", 400, request
                )
            limit = int(getattr(settings, "MAX_REQUEST_BODY_BYTES", 0) or 0)
            if content_length < 0:
                return _error_response(
                    "validation_error", "Invalid Content-Length header.", 400, request
                )
            if limit > 0 and content_length > limit:
                return _error_response("payload_too_large", "Payload too large.", 413, request)
        return self.get_response(request)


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


class HeadMiddleware:
    """Answers HEAD without a body, as gunicorn logs a warning for each one that has it.

    The frontend asks for the headers of every linked page, so there are many.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        response = self.get_response(request)
        if request.method == "HEAD" and not response.streaming:
            response.setdefault("Content-Length", str(len(response.content)))
            response.content = b""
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
