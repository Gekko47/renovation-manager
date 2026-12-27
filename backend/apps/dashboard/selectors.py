"""Dashboard read queries: aggregated counts from visible requirements."""

from typing import Any

from django.db.models import Count, Q

from apps.requirements import selectors as requirement_selectors
from apps.requirements.models import Requirement
from apps.requirements.workflow import ALL_STATUSES, DECIDED_STATUSES, STATUS_GROUPS


def dashboard_counts(member: Any) -> tuple[dict[str, int], list[dict[str, Any]]]:
    qs = requirement_selectors.visible_to(member, Requirement).filter(archived_at__isnull=True)
    # visible_to() joins the alternatives, so every count has to be distinct.
    by_status: dict[str, int] = {status: 0 for status in ALL_STATUSES}
    for row in qs.values("status").annotate(n=Count("id", distinct=True)):
        by_status[str(row["status"])] = int(row["n"])
    by_room: list[dict[str, Any]] = []
    rows = qs.values("room_id", "room__name").annotate(
        n=Count("id", distinct=True),
        # Cancelled items are not progress, so they are left out of the total.
        total=Count("id", filter=~Q(status="cancelled"), distinct=True),
        decided=Count("id", filter=Q(status__in=DECIDED_STATUSES), distinct=True),
        needs_decision=Count(
            "id", filter=Q(status__in=STATUS_GROUPS["needs_decision"]), distinct=True
        ),
    )
    for row in rows.order_by("room__sort_order", "room__name"):
        by_room.append(
            {
                "room_id": str(row["room_id"]) if row["room_id"] else None,
                "room_name": row["room__name"] or "No room",
                "count": int(row["n"]),
                "total": int(row["total"]),
                "decided": int(row["decided"]),
                "needs_decision": int(row["needs_decision"]),
            }
        )
    return by_status, by_room
