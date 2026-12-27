"""Which accounts get the shorter session limit (ADR 0059 C3, ADR 0067).

Accounts is the bottom layer and knows nothing about projects, so the projects
app registers the rule at start-up.
"""

from collections.abc import Callable
from typing import Any

_external_only: Callable[[Any], bool] | None = None


def register_external_only(rule: Callable[[Any], bool]) -> None:
    global _external_only
    _external_only = rule


def is_external_only(user: Any) -> bool:
    """True when the account is only a guest (builder or viewer) everywhere."""
    if user.can_create_projects or _external_only is None:
        return False
    return _external_only(user)
