"""Rules that turn recognised words into suggestions."""

import json
from typing import Any

import pytest

from apps.ocr.mapper import Line, read_lines, suggestions_for


def _found(target: str, *texts: str | tuple[str, int]) -> dict[str, dict[str, str]]:
    lines = [
        Line(text=text, confidence=90, height=height, y=index * 50, width=200)
        for index, (text, height) in enumerate(
            item if isinstance(item, tuple) else (item, 20) for item in texts
        )
    ]
    first: dict[str, dict[str, str]] = {}
    for item in suggestions_for(target, lines):
        first.setdefault(item["kind"], item["values"])
    return first


def _price(*texts: str | tuple[str, int]) -> dict[str, str] | None:
    return _found("product", *texts).get("price")


@pytest.mark.parametrize(
    ("text", "amount", "currency"),
    [
        ("€24.95", "24.95", "EUR"),
        ("€ 24,95 per m²", "24.95", "EUR"),
        ("24,95 €", "24.95", "EUR"),
        ("£1,299.00", "1299.00", "GBP"),
        ("€1.299,00", "1299.00", "EUR"),
        ("€1.299", "1299.00", "EUR"),
        ("£5", "5.00", "GBP"),
        ("£24 99", "24.99", "GBP"),
        ("GBP 12.50", "12.50", "GBP"),
        ("Was €29.95 Now €24.95", "24.95", "EUR"),
    ],
)
def test_price_formats(text: str, amount: str, currency: str) -> None:
    assert _price(text) == {"amount": amount, "currency": currency}


def test_price_without_a_certain_currency() -> None:
    # A dollar sign belongs to many countries, so only the amount is suggested.
    assert _price("$19.99") == {"amount": "19.99"}
    assert _price("19.99") == {"amount": "19.99"}


@pytest.mark.parametrize(
    "text",
    [
        "Was €29.95",
        "Save £10",
        "RRP £45.00",
        "12.50 mm",
        "2.50 x 1.20 m",
        "Aisle 24",
        "€0.00",
        "2026",
    ],
)
def test_not_a_price(text: str) -> None:
    assert _price(text) is None


def test_the_current_price_wins_over_a_larger_old_one() -> None:
    assert _price(("€40.00", 90), ("Now €24.95", 30)) == {"amount": "24.95", "currency": "EUR"}
    assert _price(("€4.99", 20), ("€24.95", 90)) == {"amount": "24.95", "currency": "EUR"}


def test_codes_and_barcode_checksum() -> None:
    found = _found("product", "Model No. OW-40/3000", "SKU: MW-1020", "5 012345 678900")
    assert found["model_number"] == {"model_number": "OW-40/3000"}
    assert found["sku"] == {"sku": "MW-1020"}
    assert found["barcode"] == {"barcode": "5012345678900"}
    assert "barcode" not in _found("product", "5012345678901")
    # Words after "Model" are not a code.
    assert "model_number" not in _found("product", "Model shown differs")


def test_sizes() -> None:
    assert _found("product", "200 x 100 mm")["size"] == {
        "width": "200",
        "height": "100",
        "dimension_unit": "mm",
    }
    assert _found("product", "60 × 60 × 1,5 cm")["size"]["depth"] == "1.5"
    assert _found("product", "W600 H300 D40 mm")["size"] == {
        "width": "600",
        "height": "300",
        "depth": "40",
        "dimension_unit": "mm",
    }
    assert "size" not in _found("product", "Pack of 4 x 2")


def test_name_is_the_largest_line_that_is_words() -> None:
    found = _found("product", ("NOW ONLY", 60), ("€24.95", 90), ("Metro White", 40), ("Gloss", 20))
    assert found["name"] == {"name": "Metro White"}
    assert _found("product", "12 34") == {}


def test_business_card() -> None:
    found = _found(
        "store",
        ("Tile Depot Ltd", 50),
        "Fax: 01 555 0199",
        "Tel: 01 555 0100",
        "Sales@TileDepot.example",
        "www.tiledepot.example",
    )
    assert found == {
        "name": {"name": "Tile Depot Ltd"},
        "phone": {"phone": "01 555 0100"},
        "email": {"email": "sales@tiledepot.example"},
        "website": {"website": "https://www.tiledepot.example"},
    }


def _row(text: Any, x: float = 0, y: float = 0, w: float = 100, h: float = 20) -> dict[str, Any]:
    return {"text": text, "score": 0.95, "x": x, "y": y, "w": w, "h": h}


def _label(*rows: dict[str, Any], stores: tuple[str, ...] = ()) -> dict[str, list[str]]:
    """What is offered for a label, by kind and best first."""
    found: dict[str, list[str]] = {}
    for item in suggestions_for("product", read_lines(json.dumps(rows)), stores):
        found.setdefault(item["kind"], []).append(next(iter(item["values"].values())))
    return found


def test_old_and_new_price_under_their_headings() -> None:
    found = _label(
        _row("FAIRHILL", y=0, h=27),
        _row("COLLECTION", y=26, h=27),
        _row("RRP:", x=-30, y=60, w=30, h=12),
        _row("€96.99m²", y=90, w=130, h=45),
        _row("XY+ Price", y=140, h=30),
        _row("€67.99", y=200, w=170, h=70),
    )
    assert found["price"] == ["67.99"]
    assert found["name"] == ["FAIRHILL COLLECTION"]


def test_two_prices_without_a_readable_heading() -> None:
    # Beside each other, also when they were read as one line.
    assert _label(_row("€45.99m²|€36.99m²", w=200))["price"] == ["36.99"]
    # Above each other.
    assert _label(_row("€25.99", y=0), _row("C19.99", y=30))["price"] == ["19.99"]
    # A list has a price for each product, so all of them stay and the first leads.
    rows = [
        _row(f"€{amount}", y=index * 30, h=20 + index)
        for index, amount in enumerate((899, 1199, 1299))
    ]
    assert _label(*rows)["price"] == ["899.00", "1299.00", "1199.00"]


def test_the_label_nearest_the_middle_comes_first() -> None:
    def tag(x: int, code: str, price: str) -> list[dict[str, Any]]:
        return [_row(code, x=x, y=0), _row(price, x=x, y=100)]

    found = _label(*tag(600, "ABC7037", "€46.99"), *tag(-250, "ABC7041", "€36.99"))
    assert found["price"] == ["36.99", "46.99"]
    assert found["sku"] == ["ABC7041"]
    # No name could be read: the code is better than nothing.
    assert found["name"] == ["ABC7041"]


def test_store_logo_and_label_words_are_not_the_name() -> None:
    found = _label(
        _row("tile depot", y=0, h=60),
        _row("Barn Oak", y=50, h=20),
        _row("Underfioar", y=80, h=25),
        _row("€26.99", y=110, h=30),
        _row("We supply and fit it", y=160, h=28),
        stores=("Tile Depot Ltd",),
    )
    assert found["name"][0] == "Barn Oak"
    assert "tile depot" not in found["name"] and "Underfioar" not in found["name"]


def test_values_in_the_next_column_and_a_loose_currency_sign() -> None:
    found = _label(
        _row("PRODUCT CODE:", x=0, y=0),
        _row("C2600026", x=130, y=1),
        _row("€", x=0, y=60, w=20),
        _row("109", x=50, y=60, w=60),
    )
    assert found["sku"] == ["C2600026"]
    assert found["price"] == ["109.00"]


def test_measurements_and_half_a_price_are_not_prices() -> None:
    assert "price" not in _label(_row("11.00", y=0), _row("19.80", y=40), _row("3.64", y=80))
    assert "price" not in _label(_row("€49."))
    assert "sku" not in _label(_row("EN14041"), _row("BS7976"))


def test_s47_text_is_untrusted_and_capped() -> None:
    lines = read_lines(
        json.dumps(
            [
                _row("Oak\x00\x1b[31m"),
                {**_row("noise"), "score": 0.4},
                _row("A" * 500, y=50),
                _row("broken", y="x"),  # type: ignore[arg-type]
                {**_row("huge"), "score": 1e999},
                "short",
                {"text": "no place"},
            ]
        )
    )
    assert [line.text for line in lines] == ["Oak[31m", "A" * 200]
    assert lines[0].confidence == 95
    assert len(read_lines(json.dumps([_row("word", y=n) for n in range(3000)]))) == 1000
    for hostile in ("", "not json", "{}", "null", "[[]]", "[" * 5000):
        assert read_lines(hostile) == []


def test_s47_a_photo_full_of_text_stays_quick() -> None:
    import time

    rows = [_row(f"€{n}.99 Oak Name", x=n % 30 * 50, y=n // 30 * 20) for n in range(1000)]
    started = time.monotonic()
    _label(*rows)
    assert time.monotonic() - started < 10


@pytest.mark.parametrize("text", ["9" * 200, "1 " * 100, "w" * 200, "1x" * 100, "a@" * 100])
def test_s47_hostile_lines_stay_quick(text: str) -> None:
    import time

    started = time.monotonic()
    for _ in range(200):
        _found("product", text)
        _found("store", text)
    assert time.monotonic() - started < 5
