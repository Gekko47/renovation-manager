"""Product option status workflow (plan 4.3, ADR 0019 B6): single table.

Manual transitions allowed exactly: candidate->shortlisted,
shortlisted->candidate, candidate->rejected, shortlisted->rejected,
rejected->candidate. Approved is system-only (Phase 8 decisions): every
manual transition to/from approved is rejected 409. Auto-decline of proposed
decisions is a documented stub until Phase 8 — no cross-app code here.
"""

from typing import Any

from rest_framework.exceptions import APIException

ALL_STATUSES = ("candidate", "shortlisted", "rejected", "approved")

EXTERNAL_VISIBLE = {"approved"}

MANUAL_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "candidate": ("shortlisted", "rejected"),
    "shortlisted": ("candidate", "rejected"),
    "rejected": ("candidate",),
    "approved": (),
}


class InvalidTransition(APIException):
    status_code = 409
    default_code = "invalid_transition"

    def __init__(self, message: str = "Invalid status transition.") -> None:
        super().__init__(detail={"code": "invalid_transition", "message": message, "details": {}})


def allowed_manual_targets(option: Any) -> list[str]:
    if getattr(option, "archived_at", None) is not None:
        return []
    if getattr(option, "is_draft", False):
        return []
    return list(MANUAL_TRANSITIONS.get(str(option.status), ()))


def is_manual_transition_allowed(option: Any, to_status: str) -> bool:
    return to_status in allowed_manual_targets(option)
