"""Rules that turn recognised words into suggestions."""

from typing import Any

import pytest

from apps.ocr.mapper import Line, read_lines, suggestions_for


def _found(target: str, *texts: str | tuple[str, int]) -> dict[str, dict[str, str]]:
    lines = [
        Line(text=text, confidence=90, height=height, top=index * 50)
        for index, (text, height) in enumerate(
            item if isinstance(item, tuple) else (item, 20) for item in texts
        )
    ]
    return {item["kind"]: item["values"] for item in suggestions_for(target, lines)}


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


def _tsv(*rows: Any) -> str:
    header = "level\tpage\tblock\tpar\tline\tword\tleft\ttop\twidth\theight\tconf\ttext"
    return "\n".join([header, *("\t".join(str(cell) for cell in row) for row in rows)])


def test_s47_words_are_untrusted_and_capped() -> None:
    long = "A" * 150
    lines = read_lines(
        _tsv(
            (4, 1, 1, 1, 1, 0, 0, 0, 9, 9, -1, ""),
            (5, 1, 1, 1, 1, 1, 0, 10, 9, 20, 91.5, "Oak\x00\x1b[31m"),
            (5, 1, 1, 1, 1, 2, 0, 12, 9, 22, 12, "noise"),
            (5, 1, 2, 1, 1, 1, 0, 90, 9, 20, 80, long),
            (5, 1, 2, 1, 1, 2, 0, 90, 9, 20, 80, long),
            (5, 1, 3, 1, 1, 1, 0, "x", 9, 20, 80, "broken"),
            ("short", "row"),
        )
    )
    assert [line.text for line in lines] == ["Oak[31m", f"{long} {long}"[:200]]
    assert lines[0].confidence == 92
    many = _tsv(*((5, 1, 1, 1, n, 1, 0, n, 9, 20, 90, "w") for n in range(6000)))
    assert len(read_lines(many)) == 5000


@pytest.mark.parametrize("text", ["9" * 200, "1 " * 100, "w" * 200, "1x" * 100, "a@" * 100])
def test_s47_hostile_lines_stay_quick(text: str) -> None:
    import time

    started = time.monotonic()
    for _ in range(200):
        _found("product", text)
        _found("store", text)
    assert time.monotonic() - started < 5
