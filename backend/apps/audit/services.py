"""audit.record() — call inside the same transaction as the change (4.5)."""

import re
import uuid
from typing import Any

from django.db import transaction

from apps.audit.models import AuditEvent

_FORBIDDEN_KEY_PARTS = ("token", "password", "secret", "notes", "email", "body", "cookie")
_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def _validate_value(value: Any, key: str) -> None:
    if isinstance(value, dict):
        for sub_key, sub_value in value.items():
            if (
                not isinstance(sub_key, str)
                or not _KEY_RE.match(sub_key)
                or any(part in sub_key for part in _FORBIDDEN_KEY_PARTS)
            ):
                raise ValueError(f"Forbidden audit metadata key: {sub_key}")
            _validate_value(sub_value, sub_key)
        return
    if isinstance(value, list):
        for item in value:
            _validate_value(item, key)
        return
    if isinstance(value, str):
        if "://" in value:
            raise ValueError(f"Forbidden audit metadata value for key: {key}")
        if "@" in value:
            local, _, domain = value.partition("@")
            if local and "." in domain:
                raise ValueError(f"Forbidden audit metadata value for key: {key}")
        return
    if not isinstance(value, (int, float, bool, type(None))):
        raise ValueError(f"Unsupported audit metadata value for key: {key}")


def _validate_metadata(metadata: dict[str, Any]) -> None:
    for key, value in metadata.items():
        if (
            not isinstance(key, str)
            or not _KEY_RE.match(key)
            or any(part in key for part in _FORBIDDEN_KEY_PARTS)
        ):
            raise ValueError(f"Forbidden audit metadata key: {key}")
        _validate_value(value, key)


@transaction.atomic
def record(
    project_id: uuid.UUID,
    actor: Any,
    event_type: str,
    target_type: str = "",
    target_id: uuid.UUID | None = None,
    metadata: dict[str, Any] | None = None,
    request_id: str = "",
) -> AuditEvent:
    meta = metadata or {}
    _validate_metadata(meta)
    return AuditEvent.objects.create(
        project_id=project_id,
        actor=actor,
        event_type=event_type,
        target_type=target_type,
        target_id=target_id,
        metadata=meta,
        request_id=request_id[:64],
    )
