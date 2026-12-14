"""Decision state workflow (plan 4.3, ADR 0021): single transition table.

proposed -> approved | declined; approved -> superseded | revoked.
No other transitions.
"""

from typing import Any

from rest_framework.exceptions import APIException

ALL_STATES = ("proposed", "approved", "declined", "superseded", "revoked")

TRANSITIONS: dict[str, tuple[str, ...]] = {
    "proposed": ("approved", "declined"),
    "approved": ("superseded", "revoked"),
    "declined": (),
    "superseded": (),
    "revoked": (),
}


class InvalidTransition(APIException):
    status_code = 409
    default_code = "invalid_transition"

    def __init__(self, message: str = "Invalid decision transition.") -> None:
        super().__init__(detail={"code": "invalid_transition", "message": message, "details": {}})


def allowed_targets(decision: Any) -> list[str]:
    return list(TRANSITIONS.get(str(getattr(decision, "state", "")), ()))


def is_transition_allowed(decision: Any, to_state: str) -> bool:
    return to_state in allowed_targets(decision)
