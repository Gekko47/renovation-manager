"""Purchase-order and delivery workflows (plan 4.3, ADR 0022)."""

from typing import Any

from rest_framework.exceptions import APIException

PO_STATUSES = ("draft", "ordered", "partially_delivered", "delivered", "cancelled")
DELIVERY_STATUSES = ("scheduled", "received", "cancelled")

# Manual: draft->ordered, draft->cancelled, ordered->cancelled (service
# additionally requires no received delivery).
PO_MANUAL_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": ("ordered", "cancelled"),
    "ordered": ("cancelled",),
    "partially_delivered": (),
    "delivered": (),
    "cancelled": (),
}

# System-derived from received quantities (delivery service only).
PO_SYSTEM_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "draft": (),
    "ordered": ("partially_delivered", "delivered"),
    "partially_delivered": ("delivered", "ordered"),
    "delivered": ("partially_delivered",),
    "cancelled": (),
}

DELIVERY_MANUAL_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "scheduled": ("received", "cancelled"),
    "received": (),
    "cancelled": (),
}
DELIVERY_SYSTEM_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "scheduled": (),
    "received": (),
    "cancelled": (),
}


class InvalidTransition(APIException):
    status_code = 409
    default_code = "invalid_transition"

    def __init__(self, message: str = "Invalid status transition.") -> None:
        super().__init__(detail={"code": "invalid_transition", "message": message, "details": {}})


def _status_of(obj: Any) -> str:
    return str(obj.status) if hasattr(obj, "status") else str(obj)


def is_po_manual_allowed(order: Any, to_status: str) -> bool:
    return to_status in PO_MANUAL_TRANSITIONS.get(_status_of(order), ())


def is_po_system_allowed(order: Any, to_status: str) -> bool:
    return to_status in PO_SYSTEM_TRANSITIONS.get(_status_of(order), ())


def is_delivery_manual_allowed(delivery: Any, to_status: str) -> bool:
    return to_status in DELIVERY_MANUAL_TRANSITIONS.get(_status_of(delivery), ())


def is_delivery_system_allowed(delivery: Any, to_status: str) -> bool:
    return to_status in DELIVERY_SYSTEM_TRANSITIONS.get(_status_of(delivery), ())
