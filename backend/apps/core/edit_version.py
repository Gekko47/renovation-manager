"""Edit conflicts: ``ETag`` out, ``If-Match`` in (decision E5, ADR 0067).

The version is the record's ``updated_at``, exactly as the API returns it, in
quotes. A client can therefore build ``If-Match`` from the record it loaded. The
header is optional; without it the last write wins, as before.
"""

from datetime import datetime
from typing import Any

from django.utils.dateparse import parse_datetime
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter
from rest_framework import serializers
from rest_framework.exceptions import APIException

IF_MATCH_PARAMETER = OpenApiParameter(
    name="If-Match",
    type=OpenApiTypes.STR,
    location=OpenApiParameter.HEADER,
    required=False,
    description=(
        "The record's `updated_at` in double quotes, as last read. When the record "
        "changed since then, nothing is saved and the answer is 412 `edit_conflict`."
    ),
)


class EditConflict(APIException):
    status_code = 412
    default_code = "edit_conflict"

    def __init__(self) -> None:
        super().__init__(
            detail={
                "code": "edit_conflict",
                "message": "Someone else changed this while you were editing.",
                "details": {},
            }
        )


def etag_for(updated_at: datetime) -> str:
    return f'"{serializers.DateTimeField().to_representation(updated_at)}"'


def ensure_unchanged(if_match: str | None, record: Any) -> None:
    """Raise 412 unless ``record`` is still the version in ``if_match``.

    ``record`` must be locked (``select_for_update``) and freshly read, or a
    concurrent save can slip between this check and the write.
    """
    if if_match is None or if_match.strip() == "*":
        return
    # A proxy that compresses may turn the ETag we sent into a weak one.
    value = if_match.strip().removeprefix("W/").strip('"')
    try:
        expected = parse_datetime(value)
    except ValueError:
        expected = None
    # Unreadable or without a time zone: never the version we handed out.
    if expected is None or expected.tzinfo is None or expected != record.updated_at:
        raise EditConflict()
