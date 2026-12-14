from decimal import Decimal
from typing import Any

from apps.requirements.models import Category, Requirement, Room


def first_category(project: Any) -> Category:
    category = Category.objects.filter(project=project).order_by("sort_order", "name").first()
    assert category is not None
    return category


def make_room(project: Any, name: str = "Kitchen", **kwargs: Any) -> Room:
    return Room.objects.create(project=project, name=name, room_type="kitchen", **kwargs)


def make_requirement(project: Any, owner: Any = None, **kwargs: Any) -> Requirement:
    kwargs.setdefault("category", first_category(project))
    kwargs.setdefault("name", "Worktop")
    kwargs.setdefault("quantity", Decimal("1"))
    return Requirement.objects.create(project=project, **kwargs)
