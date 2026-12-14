"""S05 guard (Phase 2 slice): serializer field classification + FK scan (S03)."""

import importlib
import pkgutil
import re
from typing import Any

from django.apps import apps
from rest_framework import serializers

from apps.projects.visibility import (
    INTERNAL_ONLY_FIELDS,
    PRICE_FIELDS,
    SHAREABLE_NOTES_FIELDS,
)

PRICE_RE = re.compile(r"price|cost|amount|total|budget")


def _all_serializers() -> list[type[Any]]:
    found: list[type[Any]] = []
    for app_config in apps.get_app_configs():
        module_name = f"{app_config.name}.serializers"
        try:
            module = importlib.import_module(module_name)
        except ModuleNotFoundError:
            continue
        for _, name, _ in pkgutil.iter_modules(
            module.__path__ if hasattr(module, "__path__") else []
        ):
            sub = importlib.import_module(f"{module_name}.{name}")
            for attr in vars(sub).values():
                if isinstance(attr, type) and issubclass(attr, serializers.Serializer):
                    found.append(attr)
        for attr in vars(module).values():
            if isinstance(attr, type) and issubclass(attr, serializers.Serializer):
                found.append(attr)
    # De-duplicate preserving order
    seen: set[int] = set()
    unique: list[type[Any]] = []
    for cls in found:
        if id(cls) not in seen:
            seen.add(id(cls))
            unique.append(cls)
    return unique


def test_s05_every_price_or_notes_field_is_classified() -> None:
    failures: list[str] = []
    for cls in _all_serializers():
        try:
            fields = cls().fields  # type: ignore[operator]
        except Exception:
            continue
        for field_name in fields:
            if PRICE_RE.search(field_name) and field_name not in PRICE_FIELDS:
                failures.append(f"{cls.__name__}.{field_name} must be in PRICE_FIELDS")
            if "notes" in field_name and field_name not in SHAREABLE_NOTES_FIELDS:
                if field_name not in INTERNAL_ONLY_FIELDS:
                    failures.append(f"{cls.__name__}.{field_name} must be in INTERNAL_ONLY_FIELDS")
    assert not failures, "\n".join(failures)


def test_s03_no_plain_pk_field_on_project_owned_relation() -> None:
    failures: list[str] = []
    for cls in _all_serializers():
        meta = getattr(cls, "Meta", None)
        model = getattr(meta, "model", None) if meta else None
        if model is None:
            continue
        try:
            fields = cls().fields  # type: ignore[operator]
        except Exception:
            continue
        for field_name, field in fields.items():
            if type(field) is not serializers.PrimaryKeyRelatedField:
                continue
            # Resolve the model FK behind this serializer field, if any.
            model_field = None
            for candidate in model._meta.get_fields():
                if getattr(candidate, "name", None) == field_name:
                    model_field = candidate
                    break
            if model_field is None or not getattr(model_field, "related_model", None):
                continue
            related = model_field.related_model
            if any(f.name == "project" for f in related._meta.get_fields()):
                failures.append(
                    f"{cls.__name__}.{field_name} is a plain PrimaryKeyRelatedField "
                    "on a project-owned relation; use ProjectScopedPrimaryKeyRelatedField"
                )
    assert not failures, "\n".join(failures)
