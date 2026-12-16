"""System check: every scoped viewset action declares a capability (5.3).

Also registered under the ``production`` tag so the S23 startup gate runs it.
"""

from typing import Any

from django.core.checks import Error, register
from django.urls import get_resolver


def _iter_view_actions(patterns: Any) -> list[tuple[Any, str]]:
    found: list[tuple[Any, str]] = []
    for pattern in patterns:
        if hasattr(pattern, "url_patterns"):
            found.extend(_iter_view_actions(pattern.url_patterns))
        func = getattr(pattern, "callback", None)
        cls = getattr(func, "cls", None)
        actions = getattr(func, "actions", None)
        if cls is not None and isinstance(actions, dict):
            for action in actions.values():
                found.append((cls, str(action)))
    return found


@register("projects", "production")
def capability_map_checks(app_configs: Any = None, **kwargs: Any) -> list[Error]:
    errors: list[Error] = []
    try:
        resolver = get_resolver()
    except Exception:
        return errors
    seen: set[tuple[Any, str]] = set()
    for cls, action in _iter_view_actions(resolver.url_patterns):
        if (cls, action) in seen:
            continue
        seen.add((cls, action))
        capability_map = getattr(cls, "capability_map", None)
        if not capability_map or action not in capability_map:
            errors.append(
                Error(
                    f"{cls.__name__} action {action!r} has no capability_map entry.",
                    id="projects.E001",
                )
            )
    return errors
