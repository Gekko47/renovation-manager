"""AssetLink target registry (plan 4.2, ADR 0017 ADR-2).

Maps each ``target_type`` to its model, resolved lazily via
``apps.get_model`` so ``media`` (layer 4) never imports the higher-layer apps
it serves. Owning apps register their types from ``AppConfig.ready()``;
Phase 4 registers ``room`` and ``requirement`` (requirements layer 5).
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from django.apps import apps

VisibilityHook = Callable[[Any, Any], bool]
RoomHook = Callable[[Any], Any]


@dataclass(frozen=True)
class TargetRegistration:
    app_label: str
    model_name: str
    visible_hook: VisibilityHook | None = None
    # Set for a place, where a photo can be only once (ADR 0071): its room id.
    room_hook: RoomHook | None = None


_REGISTRY: dict[str, TargetRegistration] = {}


def register_target(
    target_type: str,
    app_label: str,
    model_name: str,
    visible_hook: VisibilityHook | None = None,
    room_hook: RoomHook | None = None,
) -> None:
    _REGISTRY[target_type] = TargetRegistration(app_label, model_name, visible_hook, room_hook)


def unregister_target(target_type: str) -> None:
    _REGISTRY.pop(target_type, None)


def registered_targets() -> dict[str, TargetRegistration]:
    return dict(_REGISTRY)


def place_types() -> list[str]:
    return [name for name, registration in _REGISTRY.items() if registration.room_hook]


def room_of(target_type: str, target: Any) -> Any:
    """The room of a place; None when it has none or is not a place."""
    registration = _REGISTRY.get(target_type)
    return registration.room_hook(target) if registration and registration.room_hook else None


def get_target_model(target_type: str) -> type[Any] | None:
    registration = _REGISTRY.get(target_type)
    if registration is None:
        return None
    try:
        return apps.get_model(registration.app_label, registration.model_name)
    except LookupError:
        return None


def resolve_target(project_id: Any, target_type: str, target_id: UUID) -> Any | None:
    """Return the same-project, non-archived target object, or None."""
    model = get_target_model(target_type)
    if model is None:
        return None
    qs = model.objects.filter(id=target_id, project_id=project_id)
    if any(f.name == "archived_at" for f in model._meta.get_fields()):
        qs = qs.filter(archived_at__isnull=True)
    return qs.first()


def resolve_targets(project_id: Any, pairs: list[tuple[str, UUID]]) -> dict[tuple[str, UUID], Any]:
    """Bulk variant of ``resolve_target``: one query per target_type.

    Returns a mapping keyed by ``(target_type, target_id)``. Missing,
    cross-project and archived targets are absent, matching ``resolve_target``.
    """
    grouped: dict[str, set[UUID]] = {}
    for target_type, target_id in pairs:
        grouped.setdefault(target_type, set()).add(target_id)
    resolved: dict[tuple[str, UUID], Any] = {}
    for target_type, ids in grouped.items():
        model = get_target_model(target_type)
        if model is None:
            continue
        qs = model.objects.filter(id__in=ids, project_id=project_id)
        if any(f.name == "archived_at" for f in model._meta.get_fields()):
            qs = qs.filter(archived_at__isnull=True)
        for obj in qs:
            resolved[(target_type, obj.id)] = obj
    return resolved


def is_target_visible_to(member: Any, target_type: str, target: Any) -> bool:
    """External-visibility check for a linked target (registry hook).

    Fail closed (review M4): with no registration or no hook, an external
    member must NOT see the target. Internal members are unaffected (the
    default stays visible for them, preserving prior behaviour).
    """
    registration = _REGISTRY.get(target_type)
    if registration is None or registration.visible_hook is None:
        return not bool(getattr(member, "is_external", False))
    return bool(registration.visible_hook(member, target))
