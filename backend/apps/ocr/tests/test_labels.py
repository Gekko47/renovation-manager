"""Several products on one photo, and what sort of product each one is."""

from apps.ocr.kinds import KINDS, kinds_in, related
from apps.ocr.labels import products_on
from apps.ocr.mapper import Line


def _label(x: float, name: str, price: str, height: float = 40) -> list[Line]:
    return [
        Line(name, 95, 20, x, 0, 100),
        Line(price, 95, height, x, 40, 100),
    ]


def test_a_row_of_equal_labels_is_several_products() -> None:
    lines = _label(-400, "Cloud Mattress", "€109.00") + _label(300, "Meadow", "€169.00")
    first, second = products_on(lines)
    assert first["values"] == {"name": "Cloud Mattress", "amount": "109.00", "currency": "EUR"}
    assert second["values"]["name"] == "Meadow"
    # A label without a kind of its own gets the one the photo is about.
    assert (first["kinds"], second["kinds"]) == (["mattress"], ["mattress"])


def test_a_small_label_at_the_side_is_not_a_second_product() -> None:
    lines = _label(0, "Harbour Oak", "€23.99", 80) + _label(700, "Dune Oak", "€19.99", 30)
    (only,) = products_on(lines)
    assert only["values"]["name"] == "Harbour Oak"


def test_a_price_list_on_one_label_is_one_product() -> None:
    lines = [
        Line("ROWAN SOFA", 95, 40, 0, 0, 200),
        *(Line(f"€{899 - 100 * row}.00", 95, 25, 0, 60 + 40 * row, 90) for row in range(3)),
    ]
    assert len(products_on(lines)) == 1


def test_a_photo_without_text_is_one_unknown_product() -> None:
    assert products_on([]) == [
        {"values": {}, "names": [], "prices": [], "confidence": 0, "kinds": []}
    ]


def test_kinds() -> None:
    assert kinds_in(["Rowan 3 seater sofa"]) == ["sofa"]
    # Oak hints at a floor, but only when nothing better is named.
    assert kinds_in(["Harbour Oak"]) == ["flooring"]
    assert kinds_in(["Oak dining table"]) == ["table"]
    assert kinds_in(["Carpets, beds, floors & more"]) == []
    assert kinds_in(["Hello"]) == []
    assert related("carpet", "flooring") and not related("carpet", "sofa")
    words = [word for named, hints in KINDS.values() for word in f"{named} {hints}".split()]
    assert len(words) == len(set(words))


def test_large_prices_side_by_side_do_not_join_their_labels() -> None:
    """Measured on a drawn photo: the space between the labels is under two price heights."""
    lines = [
        Line("Harbour Oak Floor", 99, 61, -408, -328, 595),
        Line("€23.99", 99, 134, -455, -158, 528),
        Line("SKU: HO-6147", 99, 50, -528, 23, 358),
        Line("Dune Ash Floor", 99, 61, 322, -328, 493),
        Line("€19.99", 99, 135, 324, -157, 531),
        Line("SKU: DA-2210", 99, 51, 251, 23, 354),
    ]
    assert [
        (product["values"]["name"], product["values"]["amount"], product["values"]["sku"])
        for product in products_on(lines)
    ] == [("Harbour Oak Floor", "23.99", "HO-6147"), ("Dune Ash Floor", "19.99", "DA-2210")]
