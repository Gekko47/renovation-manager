"""Project-created hooks registry (plan Phase 2).

Higher-layer apps register callables here (e.g. Phase 3 category seeding).
Hooks run inside the create_project transaction, after the owner membership.
"""

from collections.abc import Callable
from typing import Any

Hook = Callable[..., Any]

_hooks: list[Hook] = []


def register_project_created_hook(fn: Hook) -> Hook:
    if fn not in _hooks:
        _hooks.append(fn)
    return fn


def registered_hooks() -> list[Hook]:
    return list(_hooks)


def run_project_created_hooks(project: Any, actor: Any) -> None:
    for fn in list(_hooks):
        fn(project, actor)
