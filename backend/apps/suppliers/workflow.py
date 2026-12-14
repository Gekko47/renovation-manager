"""Supplier archive-guard registry (ADR 0018 ADR-3).

Mirrors requirements/workflow.py: later phases (Phase 9 purchasing) register
guards that can veto archiving a supplier (e.g. open orders). No guards are
registered in Phase 5, so archive_guard_veto() returns None (stub).
"""

from collections.abc import Callable
from typing import Any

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


def archive_guard_veto(supplier: Any) -> str | None:
    """Return a veto message if any guard blocks archiving, else None."""
    for fn in list(_archive_guards):
        result = fn(supplier)
        if isinstance(result, str) and result:
            return result
        if result is False:
            return "Supplier cannot be archived."
    return None
