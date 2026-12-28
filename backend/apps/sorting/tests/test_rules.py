"""Which photos belong together, and where a product probably lives."""

from datetime import UTC, datetime, timedelta
from typing import Any

from apps.sorting.grouping import Seen, group, is_settled
from apps.sorting.ranking import Alternative, Item, Product, is_sure, rank_places

START = datetime(2026, 1, 5, 12, tzinfo=UTC)


def _seen(place: int, seconds: int, index: int = 0, **extra: Any) -> Seen:
    values: dict[str, str] = {
        key: extra.pop(key) for key in ("name", "amount", "sku") if key in extra
    }
    return Seen(
        photo=f"p{place}",
        index=index,
        place=place,
        taken_at=START + timedelta(seconds=seconds),
        alone=extra.pop("alone", True),
        values=values,
        **extra,
    )


def _groups(*seen: Seen) -> list[tuple[list[str], bool]]:
    return [([one.photo for one in found.seen], found.sure) for found in group(list(seen))]


def test_a_close_up_joins_the_wide_photo_it_was_cut_from() -> None:
    wide = _seen(0, 0)
    label = _seen(1, 60, name="Harbour Oak", sku="HB100", matches={"p0": [44, 2.7]})
    assert _groups(wide, label) == [(["p0", "p1"], True)]


def test_too_few_matching_points_do_not_count() -> None:
    label = _seen(1, 60, name="Harbour Oak", matches={"p0": [17, 1.1]})
    assert _groups(_seen(0, 0), label) == [(["p0"], True), (["p1"], True)]


def test_neighbours_that_look_alike_stay_apart_when_their_labels_differ() -> None:
    one = _seen(0, 0, name="Harbour Oak", sku="HB100", amount="17.99")
    other = _seen(1, 3, name="Dune Oak", sku="HB200", amount="26.99", matches={"p0": [90, 1]})
    assert len(_groups(one, other)) == 2


def test_pictures_are_compared_only_while_the_labels_leave_it_open() -> None:
    label = _seen(1, 3, name="Harbour Oak", sku="HB100", amount="17.99")
    assert is_settled(label, _seen(0, 0, sku="HB200"))
    assert is_settled(label, _seen(0, 0, sku="HB100"))
    assert is_settled(label, _seen(0, 0, name="Harbour Oak", amount="17.99"))
    # Only a name, or nothing at all: that depends on the list or on the picture.
    assert not is_settled(label, _seen(0, 0, name="Harbour Oak"))
    assert not is_settled(label, _seen(0, 0))


def test_a_misread_code_is_still_the_same_code() -> None:
    assert _groups(_seen(0, 0, sku="ABI6096"), _seen(9, 3000, sku="AB16096")) == [
        (["p0", "p9"], True)
    ]


def test_the_same_name_and_price_later_on_is_the_same_product() -> None:
    names: Any = {"name": "Cloud", "amount": "49.99"}
    assert len(_groups(_seen(0, 0, **names), _seen(9, 3600, **names))) == 1
    # A name alone is often a brand.
    assert len(_groups(_seen(0, 0, name="Cloud"), _seen(9, 3600, name="Cloud"))) == 2


def test_only_the_moment_connects_them_so_a_person_decides() -> None:
    label = _seen(1, 5, name="Harbour Oak", amount="23.99")
    assert _groups(_seen(0, 0), label) == [(["p0", "p1"], False)]
    later = _seen(1, 60, name="Harbour Oak", amount="23.99")
    assert len(_groups(_seen(0, 0), later)) == 2


def test_pages_of_one_brochure_are_a_question() -> None:
    page = _seen(1, 5, name="Dune", matches={"p0": [146, 1]})
    assert _groups(_seen(0, 0, name="Harbour"), page) == [(["p0", "p1"], False)]


def test_products_on_one_photo_are_never_joined() -> None:
    row = [_seen(0, 0, index=n, alone=False, name=f"Bed {n}", amount="99.00") for n in range(3)]
    assert len(group(row)) == 3


CARPET = Item("1", "Bedroom carpet", "Bedroom", "Flooring")
FLOOR = Item("2", "Hall floor", "Hall", "Flooring")
SOFA = Item(
    "3", "Sofa", "Living room", "Furniture", alternatives=[Alternative("a", "Rowan", ("RW-1",))]
)
ITEMS = [SOFA, FLOOR, CARPET]


def _names(product: Product, items: list[Item] = ITEMS) -> list[str]:
    return [place.item.name for place in rank_places(product, items)]


def test_the_kind_of_product_decides_and_related_items_follow() -> None:
    places = rank_places(Product(kinds=("carpet",)), ITEMS)
    assert [place.item.name for place in places] == ["Bedroom carpet", "Hall floor"]
    assert places[0].reason == "Looks like carpet" and places[0].alternative is None
    assert is_sure(places)


def test_a_known_code_or_name_finds_the_alternative() -> None:
    by_code = rank_places(Product(name="Something", codes=("RW 1",)), ITEMS)[0]
    by_name = rank_places(Product(name="ROWAN"), ITEMS)[0]
    assert by_code.alternative == by_name.alternative == SOFA.alternatives[0]
    assert (by_code.reason, by_name.reason) == ("Same article code", "Same name")


def test_two_equal_items_are_a_question_until_one_is_looked_for() -> None:
    items = [CARPET, Item("4", "Hall carpet", "Hall", "Flooring")]
    assert not is_sure(rank_places(Product(kinds=("carpet",)), items))
    looking = rank_places(Product(kinds=("carpet",), looking_for="4"), items)
    assert looking[0].item.name == "Hall carpet" and is_sure(looking)


def test_weak_hints_are_never_sure() -> None:
    assert not is_sure(rank_places(Product(nearby_kinds=("sofa",)), ITEMS))
    assert _names(Product()) == []


def test_an_item_that_is_decided_comes_after_an_open_one() -> None:
    decided = Item("5", "Lounge carpet", is_decided=True)
    assert _names(Product(kinds=("carpet",)), [decided, CARPET])[0] == "Bedroom carpet"
