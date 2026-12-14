"""Product option status workflow (plan 4.3, ADR 0019 B6, ADR 0021 B2/B3).

Manual transitions allowed exactly: candidate->shortlisted,
shortlisted->candidate, candidate->rejected, shortlisted->rejected,
rejected->candidate. Approved is system-only (Phase 8 decisions): every
manual transition to/from approved is rejected 409. System transitions
(ADR 0021 B2) are validated against SYSTEM_TRANSITIONS and performed only by
``set_option_status_system`` in services. Reject/archive hooks (ADR 0021 B3)
are registries here; the decisions app registers its hooks from ``ready()``.
"""

from collections.abc import Callable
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


# --- System transitions (ADR 0021 B2): decision service only ---
SYSTEM_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "candidate": ("approved",),
    "shortlisted": ("approved",),
    "rejected": (),
    "approved": ("shortlisted",),
}


def is_system_transition_allowed(option: Any, to_status: str) -> bool:
    if getattr(option, "archived_at", None) is not None:
        return False
    if getattr(option, "is_draft", False):
        return False
    return to_status in SYSTEM_TRANSITIONS.get(str(option.status), ())


# --- Reject hook registry (ADR 0021 B3) ---
# Hook signature: fn(actor, project, option, reason, request_id) -> None.
# Invoked inside the reject transaction in change_option_status.
OptionRejectHook = Callable[..., None]
_option_reject_hooks: list[OptionRejectHook] = []


def register_option_reject_hook(fn: OptionRejectHook) -> OptionRejectHook:
    if fn not in _option_reject_hooks:
        _option_reject_hooks.append(fn)
    return fn


def unregister_option_reject_hook(fn: OptionRejectHook) -> None:
    if fn in _option_reject_hooks:
        _option_reject_hooks.remove(fn)


def registered_option_reject_hooks() -> list[OptionRejectHook]:
    return list(_option_reject_hooks)


def run_option_reject_hooks(
    actor: Any, project: Any, option: Any, reason: str, request_id: str
) -> None:
    for fn in list(_option_reject_hooks):
        fn(actor, project, option, reason, request_id)


# --- Archive guard registry (ADR 0021 B3) ---
OptionArchiveGuard = Callable[[Any], Any]
_option_archive_guards: list[OptionArchiveGuard] = []


def register_option_archive_guard(fn: OptionArchiveGuard) -> OptionArchiveGuard:
    if fn not in _option_archive_guards:
        _option_archive_guards.append(fn)
    return fn


def unregister_option_archive_guard(fn: OptionArchiveGuard) -> None:
    if fn in _option_archive_guards:
        _option_archive_guards.remove(fn)


def registered_option_archive_guards() -> list[OptionArchiveGuard]:
    return list(_option_archive_guards)


def option_archive_veto(option: Any) -> str | None:
    """Return a veto message if any guard blocks archiving, else None."""
    for fn in list(_option_archive_guards):
        result = fn(option)
        if isinstance(result, str) and result:
            return result
        if result is False:
            return "Option cannot be archived."
    return None
