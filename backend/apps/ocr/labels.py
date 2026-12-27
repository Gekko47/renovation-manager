"""Splits one photo into the products whose labels it shows (ADR 0070)."""

from collections.abc import Iterable
from typing import Any

from apps.ocr.kinds import kinds_in
from apps.ocr.mapper import Line, _gap, _prices, _squeezed, suggestions_for
from apps.ocr.models import OcrTarget

MAX_PRODUCTS = 12

Product = dict[str, Any]


def _labels(lines: list[Line]) -> list[list[Line]]:
    """Groups of lines printed close together."""
    groups: list[list[Line]] = []
    for line in lines:
        near = [
            group
            for group in groups
            if any(
                across < 1.5 * min(line.height, other.height)
                and down < 2.5 * min(line.height, other.height)
                for other in group
                for across, down in [_gap(line, other)]
            )
        ]
        groups = [group for group in groups if group not in near]
        groups.append([line, *(other for group in near for other in group)])
    return [sorted(group, key=lambda line: (line.y, line.x)) for group in groups]


def is_store(text: str, store: str) -> bool:
    name = _squeezed(store)
    return len(name) > 3 and name in _squeezed(text)


def _product(lines: list[Line], stores: list[str]) -> Product:
    suggestions = suggestions_for(OcrTarget.PRODUCT, lines, stores)
    values: dict[str, str] = {}
    for item in suggestions:
        if item["kind"] in ("name", "price", "sku", "model_number", "barcode", "size"):
            for field, value in item["values"].items():
                values.setdefault(field, value)
    return {
        "values": values,
        "names": [item["values"]["name"] for item in suggestions if item["kind"] == "name"],
        "prices": [item["values"]["amount"] for item in suggestions if item["kind"] == "price"],
        "confidence": min(
            (item["confidence"] for item in suggestions if item["kind"] == "name"), default=0
        ),
        # "Tile Depot" sells more than tiles.
        "kinds": kinds_in(
            line.text for line in lines if not any(is_store(line.text, name) for name in stores)
        ),
    }


def products_on(lines: list[Line], stores: Iterable[str] = ()) -> list[Product]:
    """One entry per product, left to right; one for the whole photo when unsure.

    Only a row of equal labels, each with its own name and price, is split. A
    neighbour's label at the edge of the photo is not another product.
    """
    stores = list(stores)
    whole = _product(lines, stores)
    found: list[tuple[float, float, Product]] = []
    for label in _labels(lines):
        prices = _prices(label)
        product = _product(label, stores)
        if len(prices) == 1 and product["values"].get("name"):
            found.append((prices[0].line.height, prices[0].line.x, product))
    largest = max((height for height, _, _ in found), default=0)
    alike = [item for item in found if item[0] > 0.6 * largest]
    different = {
        (product["values"]["name"].lower(), product["values"]["amount"]) for _, _, product in alike
    }
    if len(different) < 2 or len(different) != len(alike):
        return [whole]
    alike.sort(key=lambda item: item[1])
    products = [product for _, _, product in alike[:MAX_PRODUCTS]]
    for product in products:
        product["kinds"] = product["kinds"] or whole["kinds"]
    return products
