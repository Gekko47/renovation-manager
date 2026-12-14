"""Dashboard read queries: aggregated counts from visible requirements."""

from typing import Any

from django.db.models import Count

from apps.requirements import selectors as requirement_selectors
from apps.requirements.models import Requirement
from apps.requirements.workflow import ALL_STATUSES


def dashboard_counts(member: Any) -> tuple[dict[str, int], list[dict[str, Any]]]:
    qs = requirement_selectors.visible_to(member, Requirement).filter(archived_at__isnull=True)
    by_status: dict[str, int] = {status: 0 for status in ALL_STATUSES}
    for row in qs.values("status").annotate(n=Count("id")):
        by_status[str(row["status"])] = int(row["n"])
    by_room: list[dict[str, Any]] = []
    for row in qs.values("room_id", "room__name").annotate(n=Count("id")).order_by("room__name"):
        by_room.append(
            {
                "room_id": str(row["room_id"]) if row["room_id"] else None,
                "room_name": row["room__name"] or "No room",
                "count": int(row["n"]),
            }
        )
    return by_status, by_room
