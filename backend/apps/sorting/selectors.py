"""Photos to sort, arranged into products with likely places (ADR 0070)."""

from typing import Any

from django.db.models import Prefetch, QuerySet

from apps.products.models import OptionStatus, ProductOption
from apps.requirements.models import Requirement, RequirementStatus
from apps.sorting.grouping import Group, Seen, group
from apps.sorting.models import SortPhoto, SortStatus
from apps.sorting.ranking import Alternative, Item, Place, Product, is_sure, rank_places

_DECIDED = {
    RequirementStatus.APPROVED,
    RequirementStatus.READY_TO_PURCHASE,
    RequirementStatus.ORDERED,
    RequirementStatus.PARTIALLY_DELIVERED,
    RequirementStatus.DELIVERED,
    RequirementStatus.INSTALLED,
}
# Below this the reader was unsure of the name itself.
SURE_NAME = 90
EMPTY = {"values": {}, "names": [], "prices": [], "confidence": 0, "kinds": []}


def visible_to(member: Any) -> QuerySet[SortPhoto]:
    if getattr(member, "is_external", True):
        return SortPhoto.objects.none()
    return SortPhoto.objects.filter(project_id=member.project_id).exclude(status=SortStatus.DONE)


def _items(project_id: Any) -> list[Item]:
    options = ProductOption.objects.filter(archived_at__isnull=True, is_draft=False).exclude(
        status=OptionStatus.REJECTED
    )
    requirements = (
        Requirement.objects.filter(project_id=project_id, archived_at__isnull=True)
        .exclude(status=RequirementStatus.CANCELLED)
        .select_related("room", "category")
        .prefetch_related(Prefetch("product_options", queryset=options, to_attr="alternatives"))
        .order_by("name")
    )
    return [
        Item(
            id=str(item.id),
            name=item.name,
            room=item.room.name if item.room else "",
            category=item.category.name,
            is_decided=item.status in _DECIDED,
            alternatives=[
                Alternative(str(option.id), option.name, (option.sku, option.barcode))
                for option in item.alternatives
            ],
        )
        for item in requirements
    ]


def products_of(photo: SortPhoto) -> list[dict[str, Any]]:
    """A photo that could not be read still shows one product, without details."""
    return photo.products or [EMPTY]


def _seen(photos: list[SortPhoto]) -> list[Seen]:
    found = []
    for place, photo in enumerate(photos):
        if photo.status == SortStatus.WAITING:
            continue
        products = products_of(photo)
        for index, product in enumerate(products):
            if index in photo.placed:
                continue
            found.append(
                Seen(
                    photo=str(photo.id),
                    index=index,
                    place=place,
                    taken_at=photo.taken_at,
                    alone=len(products) == 1,
                    matches=photo.matches,
                    **{key: product[key] for key in EMPTY},
                )
            )
    return found


def _kinds(found: Group) -> tuple[str, ...]:
    return tuple(dict.fromkeys(kind for seen in found.seen for kind in seen.kinds))


def _unique(lists: list[list[str]]) -> list[str]:
    return list(dict.fromkeys(value for values in lists for value in values))[:3]


def _place(place: Place) -> dict[str, Any]:
    return {
        "requirement": place.item.id,
        "item_name": place.item.name,
        "room_name": place.item.room,
        "option": place.alternative.id if place.alternative else None,
        "option_name": place.alternative.name if place.alternative else "",
        "reason": place.reason,
    }


def _describe(
    found: Group, nearby: tuple[str, ...], items: list[Item], photos: dict[str, SortPhoto]
) -> dict[str, Any]:
    # The photo that shows most of the label leads; the others fill the gaps.
    by_detail = sorted(
        found.seen, key=lambda seen: (len(seen.values), seen.confidence), reverse=True
    )
    values: dict[str, str] = {}
    for seen in by_detail:
        # Currency and unit belong to their number, so take these together.
        for keys in (
            ("name",),
            ("amount", "currency"),
            ("sku",),
            ("model_number",),
            ("barcode",),
            ("width", "height", "depth", "dimension_unit"),
        ):
            if not any(key in values for key in keys):
                values.update({key: seen.values[key] for key in keys if key in seen.values})
    kinds = _kinds(found)
    chosen = [photos[seen.photo] for seen in found.seen]
    places = rank_places(
        Product(
            name=values.get("name", ""),
            codes=(values.get("sku", ""), values.get("barcode", "")),
            kinds=kinds,
            nearby_kinds=nearby,
            looking_for=next((str(p.requirement_id) for p in chosen if p.requirement_id), ""),
        ),
        items,
    )
    is_alone = all(seen.alone for seen in found.seen)
    question = ""
    if not is_alone:
        question = "several_products"
    elif not found.sure:
        question = "same_product"
    elif not is_sure(places):
        question = "place"
    elif not values.get("name") or by_detail[0].confidence < SURE_NAME:
        question = "name"
    return {
        "id": f"{found.seen[0].photo}:{found.seen[0].index}",
        "photos": [
            {
                "photo": seen.photo,
                "index": seen.index,
                "asset": str(photos[seen.photo].asset_id),
                "products_on_photo": len(products_of(photos[seen.photo])),
            }
            for seen in found.seen
        ],
        "question": question,
        "values": values,
        "names": _unique([seen.names for seen in by_detail]),
        "prices": _unique([seen.prices for seen in by_detail]),
        "kind": kinds[0] if kinds else "",
        "supplier": next((str(p.supplier_id) for p in chosen if p.supplier_id), None),
        "places": [_place(place) for place in places],
    }


def arrange(member: Any) -> dict[str, Any]:
    """Worked out afresh each time, so it always fits the current items."""
    photos = list(visible_to(member).order_by("taken_at", "created_at"))
    groups = group(_seen(photos))
    items = _items(member.project_id) if groups else []
    by_id = {str(photo.id): photo for photo in photos}
    described = []
    for number, found in enumerate(groups):
        neighbours = groups[max(0, number - 1) : number] + groups[number + 1 : number + 2]
        nearby = tuple(kind for other in neighbours for kind in _kinds(other)[:1])
        described.append(_describe(found, nearby, items, by_id))
    return {
        "waiting": sum(photo.status == SortStatus.WAITING for photo in photos),
        "groups": described,
    }
