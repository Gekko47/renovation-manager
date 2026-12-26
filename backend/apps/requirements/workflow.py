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

# What the owner has to do next, as shown on the room screen (docs/UX_GUIDE.md).
# Research, on hold and cancelled belong to no group.
STATUS_GROUPS: dict[str, tuple[str, ...]] = {
    "needs_decision": ("options_available", "shortlisted", "awaiting_decision"),
    "to_buy": ("approved", "ready_to_purchase"),
    "on_the_way": ("ordered", "partially_delivered"),
    "done": ("delivered", "installed"),
}
DECIDED_STATUSES = (
    *STATUS_GROUPS["to_buy"],
    *STATUS_GROUPS["on_the_way"],
    *STATUS_GROUPS["done"],
)


def status_group(status: str) -> str:
    return next((group for group, members in STATUS_GROUPS.items() if status in members), "other")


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


# --- System transitions (ADR 0021 B2 + ADR 0022 A1): decision/purchasing only ---
SYSTEM_TRANSITIONS: dict[str, tuple[str, ...]] = {
    # No self-loops: awaiting_decision -> awaiting_decision is excluded.
    **{
        s: tuple(t for t in ("awaiting_decision", "approved") if t != s) for s in PRE_DECISION_GROUP
    },
    "approved": ("awaiting_decision", "ordered"),
    "ready_to_purchase": ("approved", "awaiting_decision", "ordered"),
    "ordered": ("partially_delivered", "delivered", "approved", "ready_to_purchase"),
    "partially_delivered": ("delivered", "ordered"),
    "delivered": ("partially_delivered",),
    "installed": (),
    "on_hold": (),
    "cancelled": (),
}


def is_system_transition_allowed(requirement: Any, to_status: str) -> bool:
    if getattr(requirement, "archived_at", None) is not None:
        return False
    return to_status in SYSTEM_TRANSITIONS.get(str(requirement.status), ())


# --- Manual-transition guard registry (ADR 0022 A15) ---
# Guard signature: fn(requirement, to_status) -> str | None (veto message).
RequirementTransitionGuard = Callable[[Any, str], Any]
_requirement_transition_guards: list[RequirementTransitionGuard] = []


def register_requirement_transition_guard(
    fn: RequirementTransitionGuard,
) -> RequirementTransitionGuard:
    if fn not in _requirement_transition_guards:
        _requirement_transition_guards.append(fn)
    return fn


def unregister_requirement_transition_guard(fn: RequirementTransitionGuard) -> None:
    if fn in _requirement_transition_guards:
        _requirement_transition_guards.remove(fn)


def registered_requirement_transition_guards() -> list[RequirementTransitionGuard]:
    return list(_requirement_transition_guards)


def requirement_transition_veto(requirement: Any, to_status: str) -> str | None:
    """Return a veto message if any guard blocks the manual transition."""
    for fn in list(_requirement_transition_guards):
        result = fn(requirement, to_status)
        if isinstance(result, str) and result:
            return result
        if result is False:
            return "Requirement cannot be transitioned."
    return None


# --- Update guard registry (ADR 0021 M6) ---
# Guard signature: fn(requirement, data) -> str | None (veto message).
RequirementUpdateGuard = Callable[[Any, Any], Any]
_requirement_update_guards: list[RequirementUpdateGuard] = []


def register_requirement_update_guard(fn: RequirementUpdateGuard) -> RequirementUpdateGuard:
    if fn not in _requirement_update_guards:
        _requirement_update_guards.append(fn)
    return fn


def unregister_requirement_update_guard(fn: RequirementUpdateGuard) -> None:
    if fn in _requirement_update_guards:
        _requirement_update_guards.remove(fn)


def registered_requirement_update_guards() -> list[RequirementUpdateGuard]:
    return list(_requirement_update_guards)


def requirement_update_veto(requirement: Any, data: Any) -> str | None:
    """Return a veto message if any update guard blocks the change."""
    for fn in list(_requirement_update_guards):
        result = fn(requirement, data)
        if isinstance(result, str) and result:
            return result
        if result is False:
            return "Requirement cannot be updated."
    return None
