"""Requirement status workflow (plan 4.3): single transition table.

Manual transitions are table-driven. System-only targets (set by later
approval/order/delivery services) are rejected manually with 409.
`on_hold`/`cancelled` restore dynamically to `status_before_pause`.
"""

from collections.abc import Callable
from typing import Any

from rest_framework.exceptions import APIException

PRE_DECISION_GROUP = (
    "to_research",
    "researching",
    "options_available",
    "shortlisted",
    "awaiting_decision",
)

ALL_STATUSES = (
    *PRE_DECISION_GROUP,
    "approved",
    "ready_to_purchase",
    "ordered",
    "partially_delivered",
    "delivered",
    "installed",
    "on_hold",
    "cancelled",
)

EXTERNAL_VISIBLE = {
    "approved",
    "ready_to_purchase",
    "ordered",
    "partially_delivered",
    "delivered",
    "installed",
}

# Static manual targets per from-status. on_hold/cancelled are dynamic
# (restore to status_before_pause) and handled in allowed_manual_targets.
MANUAL_TRANSITIONS: dict[str, tuple[str, ...]] = {
    **{
        s: tuple(x for x in PRE_DECISION_GROUP if x != s) + ("on_hold", "cancelled")
        for s in PRE_DECISION_GROUP
    },
    "approved": ("ready_to_purchase", "on_hold", "cancelled"),
    "ready_to_purchase": ("approved", "on_hold", "cancelled"),
    # Plan 4.3 conditions ordered -> on_hold/cancelled on "no active order
    # lines". No purchasing app exists in Phase 3 and the speculative
    # apps.get_model lookup was removed in the Phase 3 review fix (F7,
    # ADR 0016 addendum): Phase 8 registers that guard. Until then this
    # table alone governs manual transitions.
    "ordered": ("on_hold", "cancelled"),
    "partially_delivered": (),
    "delivered": ("installed",),
    "installed": ("delivered",),
    "on_hold": (),
    "cancelled": (),
}

PAUSE_STATUSES = {"on_hold", "cancelled"}


class InvalidTransition(APIException):
    status_code = 409
    default_code = "invalid_transition"

    def __init__(self, message: str = "Invalid status transition.") -> None:
        super().__init__(detail={"code": "invalid_transition", "message": message, "details": {}})


def allowed_manual_targets(requirement: Any) -> list[str]:
    """Manual targets for a requirement instance (dynamic for pause states)."""
    if getattr(requirement, "archived_at", None) is not None:
        return []
    status = str(requirement.status)
    if status in PAUSE_STATUSES:
        before = getattr(requirement, "status_before_pause", None)
        return [str(before)] if before else []
    return list(MANUAL_TRANSITIONS.get(status, ()))


def is_manual_transition_allowed(requirement: Any, to_status: str) -> bool:
    return to_status in allowed_manual_targets(requirement)


# --- Archive guard registry (empty in Phase 3; later phases register) ---
ArchiveGuard = Callable[[Any], Any]
_archive_guards: list[ArchiveGuard] = []


def register_archive_guard(fn: ArchiveGuard) -> ArchiveGuard:
    if fn not in _archive_guards:
        _archive_guards.append(fn)
    return fn


def unregister_archive_guard(fn: ArchiveGuard) -> None:
    if fn in _archive_guards:
        _archive_guards.remove(fn)


def registered_archive_guards() -> list[ArchiveGuard]:
    return list(_archive_guards)


def archive_guard_veto(requirement: Any) -> str | None:
    """Return a veto message if any guard blocks archiving, else None."""
    for fn in list(_archive_guards):
        result = fn(requirement)
        if isinstance(result, str) and result:
            return result
        if result is False:
            return "Requirement cannot be archived."
    return None
