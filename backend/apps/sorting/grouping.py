"""Decides which photos show the same product (ADR 0070). No database, no writes."""

from dataclasses import dataclass, field
from datetime import datetime
from difflib import SequenceMatcher
from typing import Any

# Measured on real photos: unrelated ones share at most 17 points.
MATCHING_POINTS = 25
# Photos of one product are taken right after each other.
MOMENTS = 15
CLOSE_BY = 3


@dataclass(frozen=True)
class Seen:
    """One product on one photo."""

    photo: str
    index: int
    place: int
    taken_at: datetime
    alone: bool
    values: dict[str, str]
    names: list[str] = field(default_factory=list)
    prices: list[str] = field(default_factory=list)
    confidence: int = 0
    kinds: list[str] = field(default_factory=list)
    matches: dict[str, Any] = field(default_factory=dict)

    @property
    def has_label(self) -> bool:
        return any(self.values.get(key) for key in ("amount", "sku", "barcode"))


@dataclass
class Group:
    seen: list[Seen]
    # False when only the time suggests that the photos belong together.
    sure: bool = True


def squeezed(text: str) -> str:
    return "".join(char for char in text.lower() if char.isalnum())


def code(text: str) -> str:
    """Readers mix up these characters, so "DK16096" and "DKI6096" are one code."""
    return squeezed(text).translate(str.maketrans("oil", "011"))


def alike(one: str, other: str) -> float:
    return SequenceMatcher(None, squeezed(one), squeezed(other)).ratio()


def _codes(seen: Seen) -> dict[str, str]:
    return {key: code(seen.values[key]) for key in ("sku", "barcode") if seen.values.get(key)}


def differ(one: Seen, other: Seen) -> bool:
    """The labels say these are two products, whatever the pictures look like."""
    mine, theirs = _codes(one), _codes(other)
    shared = mine.keys() & theirs.keys()
    if shared:
        return any(mine[key] != theirs[key] for key in shared)
    prices = one.values.get("amount"), other.values.get("amount")
    return all(prices) and prices[0] != prices[1]


def _same_codes(one: Seen, other: Seen) -> bool:
    mine, theirs = _codes(one), _codes(other)
    return any(mine[key] == theirs[key] for key in mine.keys() & theirs.keys())


def _same_name(one: Seen, other: Seen) -> bool:
    names = one.values.get("name", ""), other.values.get("name", "")
    return all(names) and alike(*names) >= 0.9


def _same_name_and_price(one: Seen, other: Seen) -> bool:
    price = one.values.get("amount")
    return bool(price) and price == other.values.get("amount") and _same_name(one, other)


def _same_label(one: Seen, other: Seen) -> bool:
    return (
        _same_codes(one, other)
        or _same_name_and_price(one, other)
        # A name alone is often a brand, so it only counts for photos close by.
        or (abs(one.place - other.place) <= CLOSE_BY and _same_name(one, other))
    )


def is_settled(one: Seen, other: Seen) -> bool:
    """The labels alone decide, wherever the photos end up in the list, so comparing
    the pictures cannot change anything."""
    return differ(one, other) or _same_codes(one, other) or _same_name_and_price(one, other)


def _same_picture(one: Seen, other: Seen) -> bool:
    if not (one.alone and other.alone):
        return False
    found = other.matches.get(one.photo) or one.matches.get(other.photo)
    return found is not None and int(found[0]) >= MATCHING_POINTS


def _other_name(one: Seen, other: Seen) -> bool:
    """Pages of one brochure look alike while each shows another product."""
    names = one.values.get("name", ""), other.values.get("name", "")
    return all(names) and alike(*names) < 0.6


def _same_moment(one: Seen, other: Seen) -> bool:
    return (
        one.alone
        and other.alone
        and abs(one.place - other.place) == 1
        and abs((one.taken_at - other.taken_at).total_seconds()) <= MOMENTS
        and one.has_label != other.has_label
    )


def group(everything: list[Seen]) -> list[Group]:
    groups = {(seen.photo, seen.index): Group([seen]) for seen in everything}
    pairs = [
        (one, other)
        for position, one in enumerate(everything)
        for other in everything[position + 1 :]
        if one.photo != other.photo
    ]
    for rule, is_sure in ((_same_label, True), (_same_picture, True), (_same_moment, False)):
        for one, other in pairs:
            mine, theirs = groups[one.photo, one.index], groups[other.photo, other.index]
            if mine is theirs or not rule(one, other):
                continue
            if any(differ(a, b) for a in mine.seen for b in theirs.seen):
                continue
            if not is_sure and len(mine.seen) + len(theirs.seen) > 2:
                continue
            mine.seen = sorted(mine.seen + theirs.seen, key=lambda seen: (seen.place, seen.index))
            agree = rule is not _same_picture or not _other_name(one, other)
            mine.sure = mine.sure and theirs.sure and is_sure and agree
            for seen in theirs.seen:
                groups[seen.photo, seen.index] = mine
    different = {id(found): found for found in groups.values()}
    return sorted(different.values(), key=lambda found: (found.seen[0].place, found.seen[0].index))
