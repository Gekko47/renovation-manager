"""Error envelope (plan 6): {"error": {"code","message","details","request_id"}}."""

import logging
from pathlib import Path
from traceback import extract_tb
from typing import Any

from django.core.exceptions import RequestDataTooBig
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

logger = logging.getLogger(__name__)

CODE_BY_STATUS = {
    status.HTTP_400_BAD_REQUEST: "validation_error",
    status.HTTP_401_UNAUTHORIZED: "unauthenticated",
    status.HTTP_403_FORBIDDEN: "permission_denied",
    status.HTTP_404_NOT_FOUND: "not_found",
    status.HTTP_409_CONFLICT: "conflict",
    status.HTTP_413_REQUEST_ENTITY_TOO_LARGE: "payload_too_large",
    status.HTTP_415_UNSUPPORTED_MEDIA_TYPE: "unsupported_media_type",
    status.HTTP_429_TOO_MANY_REQUESTS: "throttled",
}


def _request_id(request: Any) -> str:
    return str(
        getattr(request, "request_id", "")
        or getattr(request, "META", {}).get("HTTP_X_REQUEST_ID", "")
    )


def exception_handler(exc: Exception, context: dict[str, Any]) -> Response:
    request = context.get("request")
    if isinstance(exc, RequestDataTooBig):
        return Response(
            {
                "error": {
                    "code": "payload_too_large",
                    "message": "Payload too large.",
                    "details": {},
                    "request_id": _request_id(request),
                }
            },
            status=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        )
    response = drf_exception_handler(exc, context)
    if response is None:
        # Where and what kind only: messages can carry personal data.
        frames = extract_tb(exc.__traceback__)
        logger.error(
            "unexpected %s at %s",
            type(exc).__name__,
            f"{Path(frames[-1].filename).name}:{frames[-1].lineno}" if frames else "unknown",
        )
        return Response(
            {
                "error": {
                    "code": "server_error",
                    "message": "Internal server error.",
                    "details": {},
                    "request_id": _request_id(request),
                }
            },
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )
    code = CODE_BY_STATUS.get(
        response.status_code, "validation_error" if response.status_code == 400 else "server_error"
    )
    # Preserve explicit codes set by views via exc.code / detail dicts.
    detail = response.data
    details: dict[str, Any] = {}
    message = "Request failed."
    if isinstance(detail, dict) and "code" in detail and "message" in detail:
        code = str(detail["code"])
        message = str(detail["message"])
        details = detail.get("details", {}) if isinstance(detail.get("details", {}), dict) else {}
    elif isinstance(detail, dict) and "detail" in detail and response.status_code != 400:
        raw = detail["detail"]
        message = str(raw[0]) if isinstance(raw, list) and raw else str(raw)
        details = {}
    elif isinstance(detail, dict):
        details = {k: v if isinstance(v, list) else [str(v)] for k, v in detail.items()}
        if response.status_code == 400:
            message = "Validation failed."
    elif isinstance(detail, list) and detail:
        message = str(detail[0])
    else:
        message = str(detail)
    return Response(
        {
            "error": {
                "code": code,
                "message": message,
                "details": details,
                "request_id": _request_id(request),
            }
        },
        status=response.status_code,
        headers={k: v for k, v in response.headers.items() if k.lower() == "retry-after"},
    )
