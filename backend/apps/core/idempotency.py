"""Idempotency-Key handling (plan 4.2/4.4, ADR 0022 A8).

Store only 2xx responses in the same transaction as the write; replay
verbatim on same user+key+method+path with the same request hash;
different body -> 409 idempotency_conflict; missing/oversized key -> 400.
"""

import hashlib
import json
from collections.abc import Callable
from typing import Any

from django.db import IntegrityError, transaction
from rest_framework.exceptions import APIException, ValidationError
from rest_framework.response import Response

from apps.core.models import IdempotencyKey

MAX_KEY_LENGTH = 100


class IdempotencyConflict(APIException):
    status_code = 409
    default_code = "idempotency_conflict"

    def __init__(self, message: str = "Idempotency key was used with a different request.") -> None:
        super().__init__(detail={"code": "idempotency_conflict", "message": message, "details": {}})


def canonical_hash(data: Any) -> str:
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode()).hexdigest()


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
    body = request.data if isinstance(request.data, dict) else {}
    request_hash = canonical_hash(body)
    user = request.user
    existing = IdempotencyKey.objects.filter(
        user=user, key=str(key), method=method, path=path
    ).first()
    if existing is not None:
        if existing.request_hash != request_hash:
            raise IdempotencyConflict()
        return Response(existing.response_body, status=existing.response_status)
    try:
        with transaction.atomic():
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
