"""Idempotency-Key handling (plan 4.2/4.4, ADR 0022 A8).

Store only 2xx responses in the same transaction as the write; replay
verbatim on same user+key+method+path with the same request hash;
different body -> 409 idempotency_conflict; missing/oversized key -> 400.

Same-key requests are serialised with a transaction-scoped advisory lock, so a
retry that overlaps the original waits for it and replays its response instead
of repeating the write (ADR 0066).
"""

import hashlib
import json
from collections.abc import Callable
from typing import Any

from django.core.files.uploadedfile import UploadedFile
from django.db import IntegrityError, connection, transaction
from drf_spectacular.utils import OpenApiParameter
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

from apps.core.models import IdempotencyKey

MAX_KEY_LENGTH = 100

# Declared on writes the phone's upload queue replays (ADR 0058/0066).
OPTIONAL_KEY_PARAMETER = OpenApiParameter(
    name="Idempotency-Key",
    type=str,
    location=OpenApiParameter.HEADER,
    required=False,
    description=(
        "Optional client-generated key. Repeating the same request with the same key "
        "returns the first response; a different body returns 409 idempotency_conflict."
    ),
)


class IdempotencyConflict(APIException):
    status_code = 409
    default_code = "idempotency_conflict"

    def __init__(self, message: str = "Idempotency key was used with a different request.") -> None:
        super().__init__(detail={"code": "idempotency_conflict", "message": message, "details": {}})


def canonical_hash(data: Any) -> str:
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


def _file_digest(upload: "UploadedFile[Any]") -> str:
    digest = hashlib.sha256()
    upload.seek(0)
    for chunk in upload.chunks():
        digest.update(chunk)
    upload.seek(0)
    return digest.hexdigest()


def _request_body(request: Any) -> dict[str, Any]:
    """The request body to hash; files count by content, not by name."""
    body = request.data if isinstance(request.data, dict) else {}
    if not request.FILES:
        return body
    return {
        name: _file_digest(value) if isinstance(value, UploadedFile) else value
        for name, value in body.items()
    }


def _lock_key(*parts: str) -> None:
    """Hold a lock for this key until the surrounding transaction ends."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", ["|".join(parts)])


def _jsonable(data: Any) -> Any:
    return json.loads(json.dumps(data, default=str))


def execute_idempotent(request: Any, fn: Callable[[], Response]) -> Response:
    """Run ``fn`` idempotently for this request (must be called in a view)."""
    key = request.headers.get("Idempotency-Key") or request.headers.get("idempotency-key")
    if not key:
        raise ValidationError({"idempotency_key": ["Idempotency-Key header is required."]})
    if len(str(key)) > MAX_KEY_LENGTH:
        raise ValidationError({"idempotency_key": ["Idempotency-Key is too long."]})
    method = str(request.method or "").upper()
    path = str(request.path)
    request_hash = canonical_hash(_request_body(request))
    user = request.user
    try:
        with transaction.atomic():
            _lock_key("idempotency", str(user.pk), method, path, str(key))
            existing = IdempotencyKey.objects.filter(
                user=user, key=str(key), method=method, path=path
            ).first()
            if existing is not None:
                if existing.request_hash != request_hash:
                    raise IdempotencyConflict()
                return Response(existing.response_body, status=existing.response_status)
            response = fn()
            if 200 <= response.status_code < 300:
                IdempotencyKey.objects.create(
                    user=user,
                    key=str(key),
                    method=method,
                    path=path,
                    request_hash=request_hash,
                    response_status=response.status_code,
                    response_body=_jsonable(response.data),
                )
            return response
    except IntegrityError:
        raise IdempotencyConflict() from None


def execute_with_optional_key(request: Any, fn: Callable[[], Response]) -> Response:
    """Idempotent when the client sends a key; otherwise an ordinary write."""
    if not request.headers.get("Idempotency-Key"):
        return fn()
    return execute_idempotent(request, fn)
