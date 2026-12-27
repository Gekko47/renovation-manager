"""Turns recognised words into suggestions with fixed rules (S47, ADR 0068).

No language model and no arithmetic. Everything that comes out is short, plain
text that a person still has to accept field by field.
"""

import re
from dataclasses import dataclass
from statistics import median
from typing import Any

from apps.ocr.models import OcrTarget

MAX_ROWS = 5000
MAX_LINE = 200
MIN_WORD_CONFIDENCE = 30

Suggestion = dict[str, Any]


@dataclass(frozen=True)
class Line:
    text: str
    confidence: int
    height: int
    top: int


def read_lines(tsv: str) -> list[Line]:
    """Group Tesseract's word rows into lines, top to bottom."""
    groups: dict[tuple[str, ...], list[tuple[str, float, int, int]]] = {}
    for row in tsv.split("\n")[1 : MAX_ROWS + 1]:
        cells = row.rstrip("\r").split("\t")
        if len(cells) != 12 or cells[0] != "5":
            continue
        word = "".join(char for char in cells[11] if char.isprintable()).strip()
        try:
            top, height, confidence = int(cells[7]), int(cells[9]), float(cells[10])
        except ValueError:
            continue
        if word and confidence >= MIN_WORD_CONFIDENCE:
            groups.setdefault(tuple(cells[1:5]), []).append((word, confidence, height, top))
    lines = [
        Line(
            text=" ".join(word[0] for word in words)[:MAX_LINE],
            confidence=round(sum(word[1] for word in words) / len(words)),
            height=round(median(word[2] for word in words)),
            top=min(word[3] for word in words),
        )
        for words in groups.values()
    ]
    return sorted(lines, key=lambda line: line.top)


def _suggest(kind: str, values: dict[str, str], line: Line, penalty: int = 0) -> Suggestion:
    return {
        "kind": kind,
        "values": values,
        "source_text": line.text,
        "confidence": max(0, min(100, line.confidence - penalty)),
    }


# --- Prices ------------------------------------------------------------------

_CURRENCIES = {"€": "EUR", "£": "GBP", "EUR": "EUR", "GBP": "GBP", "USD": "USD", "$": ""}
_SYMBOL = r"[€£$]|\b(?:EUR|GBP|USD)\b"
_PRICE = re.compile(
    rf"(?:(?P<before>{_SYMBOL})\s*)?"
    r"(?<![\d.,])(?P<whole>\d{1,3}(?:[., ]\d{3})+|\d{1,6})"
    r"(?:(?P<separator>[.,]|\s)(?P<cents>\d{2}))?"
    r"(?![\d]|[.,]\d)"
    rf"(?:\s*(?P<after>{_SYMBOL}))?",
    re.IGNORECASE,
)
_OLD_PRICE = re.compile(r"\b(?:was|rrp|save|saving|before|deposit)\b", re.IGNORECASE)
_NEW_PRICE = re.compile(r"\b(?:now|only|sale|offer|our price)\b", re.IGNORECASE)
_PRICE_WORDS = re.compile(
    r"(?:(?:now|only|sale|offer|our|price|special|clearance)\W*)+", re.IGNORECASE
)
_MEASURE = re.compile(r"\s*(?:mm|cm|m|kg|g|l|ml|w|kw|v|%|x|×)\b|\s*[%×]", re.IGNORECASE)


def _price(lines: list[Line]) -> tuple[Suggestion, Line] | None:
    best: tuple[tuple[int, ...], Suggestion, Line] | None = None
    for line in lines:
        end = 0
        for match in _PRICE.finditer(line.text):
            before_text, end = line.text[end : match.start()], match.end()
            symbol = (match["before"] or match["after"] or "").upper()
            cents = match["cents"]
            if not symbol and (not cents or match["separator"].isspace()):
                continue
            if not symbol and _MEASURE.match(line.text, match.end()):
                continue
            if _OLD_PRICE.search(before_text):
                continue
            whole = re.sub(r"\D", "", match["whole"]).lstrip("0") or "0"
            amount = f"{whole}.{cents or '00'}"
            if not amount.strip("0."):
                continue
            values = {"amount": amount}
            if _CURRENCIES.get(symbol):
                values["currency"] = _CURRENCIES[symbol]
            # Cents set apart by a space, or no currency sign: less certain.
            guess = 0 if symbol and not (cents and match["separator"].isspace()) else 20
            rank = (int(bool(symbol)), int(bool(_NEW_PRICE.search(before_text))), line.height)
            if best is None or rank > best[0]:
                best = (rank, _suggest("price", values, line, guess), line)
    return (best[1], best[2]) if best else None


# --- Codes and sizes ---------------------------------------------------------

_CODE = r"[:#.]?\s*(?P<code>(?=[A-Z0-9./-]*\d)[A-Z0-9][A-Z0-9./-]{2,39})"
_MODEL = re.compile(rf"\bmodel\s*(?:no|nr|number|code)?\b\.?\s*{_CODE}", re.IGNORECASE)
_SKU = re.compile(
    r"\b(?:sku|item|art|article|product|stock|ref)\b\.?\s*(?:no|nr|number|code)?\b\.?\s*" + _CODE,
    re.IGNORECASE,
)
_DIGITS = re.compile(r"(?<!\d)\d(?: ?\d){7,12}(?!\d)")
_NUMBER = r"\d{1,5}(?:[.,]\d{1,2})?"
_UNIT = r"(?:mm|cm|m)\b"
_SIZE = re.compile(
    rf"(?P<a>{_NUMBER})\s*(?:{_UNIT})?\s*[x×*]\s*(?P<b>{_NUMBER})\s*(?:{_UNIT})?"
    rf"(?:\s*[x×*]\s*(?P<c>{_NUMBER}))?\s*(?P<unit>mm|cm|m)\b(?!²|2)",
    re.IGNORECASE,
)
_LETTER_SIZE = re.compile(rf"\b(?P<side>[WHDL])\s*:?\s*(?P<value>{_NUMBER})(?!\d)", re.IGNORECASE)
_SIDES = {"W": "width", "H": "height", "D": "depth", "L": "width"}


def _valid_barcode(code: str) -> bool:
    if len(code) not in (8, 12, 13):
        return False
    digits = [int(char) for char in reversed(code)]
    return (sum(digits[0::2]) + 3 * sum(digits[1::2])) % 10 == 0


def _barcode(lines: list[Line]) -> tuple[Suggestion, Line] | None:
    for line in lines:
        for match in _DIGITS.finditer(line.text):
            code = match[0].replace(" ", "")
            # Eight digits can also be a date or a phone number.
            if _valid_barcode(code) and (len(code) > 8 or line.text.strip() == match[0]):
                return _suggest("barcode", {"barcode": code}, line), line
    return None


def _code(kind: str, pattern: re.Pattern[str], lines: list[Line]) -> tuple[Suggestion, Line] | None:
    for line in lines:
        match = pattern.search(line.text)
        if match:
            return _suggest(kind, {kind: match["code"].rstrip("./-")}, line), line
    return None


def _size(lines: list[Line]) -> tuple[Suggestion, Line] | None:
    for line in lines:
        letters: dict[str, str] = {}
        for match in _LETTER_SIZE.finditer(line.text):
            side = _SIDES[match["side"].upper()]
            # "L 3000 W 620": the longer side is the width, the other the depth.
            if side in letters:
                side = "depth" if "depth" not in letters else "height"
            letters.setdefault(side, match["value"].replace(",", "."))
        unit = re.search(r"(mm|cm|m)\b", line.text, re.IGNORECASE)
        if len(letters) >= 2 and unit:
            values = {**letters, "dimension_unit": unit[1].lower()}
            return _suggest("size", values, line, 10), line
        sizes = _SIZE.search(line.text)
        if sizes:
            values = {
                name: sizes[group].replace(",", ".")
                for name, group in (("width", "a"), ("height", "b"), ("depth", "c"))
                if sizes[group]
            }
            values["dimension_unit"] = sizes["unit"].lower()
            # Which side is the width is a convention, not something we read.
            return _suggest("size", values, line, 10), line
    return None


# --- Contact details ---------------------------------------------------------

_EMAIL = re.compile(r"[A-Z0-9._%+-]{1,64}@[A-Z0-9-]+(?:\.[A-Z0-9-]+)+", re.IGNORECASE)
_WEBSITE = re.compile(
    r"(?<![@\w.])(?:https?://\S{4,190}|www\.[A-Z0-9-]+(?:\.[A-Z0-9-]+)+(?:/[^\s,;]*)?)",
    re.IGNORECASE,
)
_PHONE = re.compile(r"(?<!\w)\+?\(?\d[\d ()./-]{6,22}\d(?!\w)")
_FAX = re.compile(r"\bfax\b|\bf:", re.IGNORECASE)


def _contacts(lines: list[Line]) -> list[tuple[Suggestion, Line]]:
    found: dict[str, tuple[Suggestion, Line]] = {}
    for line in lines:
        if match := _EMAIL.search(line.text):
            found.setdefault("email", (_suggest("email", {"email": match[0].lower()}, line), line))
        if match := _WEBSITE.search(line.text):
            address = match[0].rstrip(".,;)")
            if not address.lower().startswith("http"):
                address = f"https://{address.lower()}"
            found.setdefault("website", (_suggest("website", {"website": address}, line), line))
        match = _PHONE.search(line.text)
        if match and not _FAX.search(line.text) and 7 <= len(re.sub(r"\D", "", match[0])) <= 15:
            found.setdefault("phone", (_suggest("phone", {"phone": match[0].strip()}, line), line))
    return list(found.values())


# --- Name --------------------------------------------------------------------

_LETTERS = re.compile(r"[^\W\d_]{3,}")


def _name(lines: list[Line], used: list[Line]) -> Suggestion | None:
    """The largest line that is words and was not read as something else."""
    candidates = [
        line
        for line in lines
        if line not in used
        and _LETTERS.search(line.text)
        and not _OLD_PRICE.search(line.text)
        and not _PRICE_WORDS.fullmatch(line.text)
    ]
    if not candidates:
        return None
    line = max(candidates, key=lambda item: (item.height, -item.top))
    return _suggest("name", {"name": line.text}, line)


def suggestions_for(target: str, lines: list[Line]) -> list[Suggestion]:
    if target == OcrTarget.STORE:
        found = _contacts(lines)
    else:
        found = [
            item
            for item in (
                _price(lines),
                _code("model_number", _MODEL, lines),
                _code("sku", _SKU, lines),
                _barcode(lines),
                _size(lines),
            )
            if item
        ]
    name = _name(lines, [line for _, line in found])
    return ([name] if name else []) + [suggestion for suggestion, _ in found]
