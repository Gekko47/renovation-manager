"""Orders the places where a product can live, likeliest first (ADR 0070).

``rank_places`` is the one function to replace when a trained model should do
this instead. It gets plain data, writes nothing, and answers with reasons.
"""

from dataclasses import dataclass, field

from apps.ocr.kinds import kinds_in, related
from apps.requirements.models import CategoryKind
from apps.sorting.grouping import alike, code, squeezed

MAX_PLACES = 5
# Kind on the label -> type of item, where the words differ (CategoryKind).
_TYPES = {
    "carpet": "flooring",
    "underlay": "flooring",
    "rug": "flooring",
    "skirting": "flooring",
    "mattress": "bed",
    "armchair": "sofa",
    "chair": "sofa",
    "table": "sofa",
    "desk": "storage",
    "wardrobe": "storage",
    "drawers": "storage",
    "bedside": "storage",
    "sideboard": "storage",
    "shelving": "storage",
    "tap": "sink",
    "kitchen units": "units",
    "oven": "appliance",
    "fridge": "appliance",
    "dishwasher": "appliance",
    "washing machine": "appliance",
    "extractor": "appliance",
    "door": "doors",
    "handles": "doors",
    "window": "windows",
    "radiator": "heating",
    "fireplace": "heating",
    "decking": "garden",
}
SURE_SCORE = 40
SURE_LEAD = 20


@dataclass(frozen=True)
class Alternative:
    id: str
    name: str
    codes: tuple[str, ...] = ()


@dataclass(frozen=True)
class Item:
    id: str
    name: str
    room: str = ""
    room_id: str = ""
    category: str = ""
    is_decided: bool = False
    alternatives: list[Alternative] = field(default_factory=list)


@dataclass(frozen=True)
class Product:
    name: str = ""
    codes: tuple[str, ...] = ()
    kinds: tuple[str, ...] = ()
    # Of the photos taken just before and after; a weak hint.
    nearby_kinds: tuple[str, ...] = ()
    looking_for: str = ""


@dataclass(frozen=True)
class Place:
    item: Item
    alternative: Alternative | None
    score: int
    reason: str


def _known(product: Product, item: Item) -> tuple[Alternative, str] | None:
    codes = {code(value) for value in product.codes if value}
    for alternative in item.alternatives:
        if codes & {code(value) for value in alternative.codes if value}:
            return alternative, "Same article code"
    for alternative in item.alternatives:
        if len(squeezed(product.name)) > 3 and alike(product.name, alternative.name) >= 0.9:
            return alternative, "Same name"
    return None


def _score(product: Product, item: Item) -> Place:
    if known := _known(product, item):
        alternative, reason = known
        return Place(item, alternative, 100 if reason == "Same article code" else 80, reason)
    score, reason = 0, ""
    kinds = kinds_in([item.name]) or kinds_in([item.category])
    if set(product.kinds[:1]) & set(kinds):
        score, reason = 50, f"Looks like {product.kinds[0]}"
    elif set(product.kinds) & set(kinds) or any(
        related(one, other) for one in product.kinds for other in kinds
    ):
        score, reason = 25, f"Could be {product.kinds[0]}"
    elif not product.kinds and set(product.nearby_kinds) & set(kinds):
        score, reason = 20, f"Taken near photos of {product.nearby_kinds[0]}"
    if product.looking_for == item.id:
        score, reason = score + 30, reason or "You were looking for this"
    if item.is_decided:
        score -= 15
    return Place(item, None, score, reason)


def rank_places(product: Product, items: list[Item]) -> list[Place]:
    ranked = sorted((_score(product, item) for item in items), key=lambda place: -place.score)
    return [place for place in ranked if place.score > 0][:MAX_PLACES]


def is_sure(places: list[Place]) -> bool:
    if not places or places[0].score < SURE_SCORE:
        return False
    return len(places) == 1 or places[0].score - places[1].score >= SURE_LEAD


def type_of(kinds: tuple[str, ...]) -> str:
    """The type a new item would get; empty when the label does not say."""
    found = _TYPES.get(kinds[0], kinds[0]) if kinds else ""
    return found if found in CategoryKind.values else ""
