"""Turns recognised text into suggestions with fixed rules (S47, ADR 0068, 0069).

No language model and no arithmetic. Everything that comes out is short, plain
text that a person still has to accept field by field.
"""

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, replace
from difflib import get_close_matches
from functools import lru_cache
from typing import Any

from apps.ocr.models import OcrTarget

MAX_LINES = 1000
MAX_LINE = 200
MIN_CONFIDENCE = 60
# A photo often shows several labels or prices; the person picks the right one.
MAX_CHOICES = 3

Suggestion = dict[str, Any]


@dataclass(frozen=True)
class Line:
    """One line of text; x and y are its middle, counted from the middle of the photo."""

    text: str
    confidence: int
    height: float
    x: float = 0
    y: float = 0
    width: float = 0


# Texture is sometimes read as Chinese characters.
_NOT_LATIN = re.compile(r"[\u3000-\u9fff]")
_ONLY_SYMBOL = re.compile(r"[€£$]")
# The euro sign is sometimes read as a C.
_EURO_AS_C = re.compile(r"^C(?=\d{1,5}[.,]\d{2}(?!\d))")


def _gap(one: Line, other: Line) -> tuple[float, float]:
    """Free space between two lines, across and down; negative when they overlap."""
    across = abs(one.x - other.x) - (one.width + other.width) / 2
    down = abs(one.y - other.y) - (one.height + other.height) / 2
    return across, down


def _prominence(line: Line) -> float:
    """Large text counts most; among equals, the label nearest the middle wins."""
    return line.height * (1 - min(abs(line.x) / 1600, 0.5))


def _right_of(line: Line, lines: list[Line], reach: float) -> Line | None:
    """The next text in the same row, at most ``reach`` line heights away."""
    row = [
        other
        for other in lines
        if other.x > line.x
        and abs(other.y - line.y) < max(line.height, other.height) / 2
        and _gap(line, other)[0] < reach * max(line.height, other.height)
    ]
    return min(row, key=lambda other: other.x, default=None)


def read_lines(raw: str) -> list[Line]:
    """The reader's answer as lines, top to bottom. Never trusted."""
    try:
        rows = json.loads(raw)
    except ValueError:
        return []
    lines: list[Line] = []
    for row in rows[:MAX_LINES] if isinstance(rows, list) else []:
        try:
            text = "".join(char for char in str(row["text"]) if char.isprintable())[:MAX_LINE]
            score, x, y, width, height = (
                float(row[name]) for name in ("score", "x", "y", "w", "h")
            )
            confidence = round(score * 100)
        except (KeyError, TypeError, ValueError, OverflowError):
            continue
        if not text.strip() or confidence < MIN_CONFIDENCE or _NOT_LATIN.search(text):
            continue
        # Two prices beside each other are often read as one line.
        parts, start = text.split("|"), 0
        for part in parts:
            middle = (start + len(part) / 2) / len(text)
            start += len(part) + 1
            if part.strip():
                lines.append(
                    Line(
                        text=_EURO_AS_C.sub("€", part.strip()),
                        confidence=min(confidence, 100),
                        height=height,
                        x=x + (middle - 0.5) * width,
                        y=y,
                        width=width * len(part) / len(text),
                    )
                )
    symbols = [line for line in lines if _ONLY_SYMBOL.fullmatch(line.text)]
    for symbol in symbols:
        lines.remove(symbol)
        if amount := _right_of(symbol, lines, 1):
            lines[lines.index(amount)] = replace(amount, text=symbol.text + amount.text)
    return sorted(lines, key=lambda line: (line.y, line.x))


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
    r"(?![\d]|[.,]\d|[.,]$)"
    rf"(?:\s*(?P<after>{_SYMBOL}))?",
    re.IGNORECASE,
)
_OLD_PRICE = re.compile(r"\b(?:was|rrp|save|saving|before|deposit)\b", re.IGNORECASE)
_NEW_PRICE = re.compile(r"\b(?:now|only|sale|offer|price)\b", re.IGNORECASE)
_MEASURE = re.compile(r"\s*(?:mm|cm|m|kg|g|l|ml|w|kw|v|%|x|×)\b|\s*[%×]", re.IGNORECASE)


@dataclass(frozen=True)
class _Price:
    suggestion: Suggestion
    line: Line
    has_symbol: bool
    is_new: bool


def _heading(line: Line, lines: list[Line]) -> str:
    """ "RRP" or "Now" printed just above a price; empty when there is none."""
    above = [
        other
        for other in lines
        if other.y < line.y
        and not re.search(r"\d", other.text)
        and (_OLD_PRICE.search(other.text) or _NEW_PRICE.search(other.text))
        and _gap(line, other)[0] < 0
        and _gap(line, other)[1] < 1.5 * line.height
    ]
    return max(above, key=lambda other: other.y).text if above else ""


def _prices_on(line: Line, lines: list[Line]) -> Iterable[_Price]:
    end = 0
    for match in _PRICE.finditer(line.text):
        before_text, end = line.text[end : match.start()], match.end()
        symbol = (match["before"] or match["after"] or "").upper()
        cents = match["cents"]
        if not symbol and (not cents or match["separator"].isspace()):
            continue
        if not symbol and _MEASURE.match(line.text, match.end()):
            continue
        label = before_text if before_text.strip() else _heading(line, lines)
        if _OLD_PRICE.search(label):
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
        yield _Price(
            _suggest("price", values, line, guess),
            line,
            bool(symbol),
            bool(_NEW_PRICE.search(label)),
        )


def _neighbours(price: _Price, prices: list[_Price]) -> list[_Price]:
    """Prices directly beside, above or below this one."""
    near = []
    for other in prices:
        across, down = _gap(price.line, other.line)
        beside = down < 0 and across < price.line.width
        stacked = across < 0 and down < 1.5 * price.line.height
        if other.line is not price.line and (beside or stacked):
            near.append(other)
    return near


def _is_old_one_of_a_pair(price: _Price, prices: list[_Price]) -> bool:
    """Two prices together without a heading: the higher one is the old one.

    Three or more are a price list, where each belongs to another product.
    """
    near = _neighbours(price, prices)
    if len(near) != 1 or price.is_new or len(_neighbours(near[0], prices)) != 1:
        return False
    mine, theirs = _cents(price), _cents(near[0])
    return theirs < mine <= 3 * theirs


def _cents(price: _Price) -> int:
    return int(price.suggestion["values"]["amount"].replace(".", ""))


def _prices(lines: list[Line]) -> list[_Price]:
    found = [price for line in lines for price in _prices_on(line, lines)]
    found = [price for price in found if not _is_old_one_of_a_pair(price, found)]
    found.sort(
        key=lambda price: (price.has_symbol, price.is_new, _prominence(price.line)), reverse=True
    )
    if found:
        # In a price list the first line leads, not the one that measures a pixel taller.
        leader = found[0]
        column = [
            price
            for price in found
            if (price.has_symbol, price.is_new) == (leader.has_symbol, leader.is_new)
            and price.line.height > 0.8 * leader.line.height
            and _gap(price.line, leader.line)[0] < 0
        ]
        first = min(column, key=lambda price: price.line.y)
        found.remove(first)
        found.insert(0, first)
    different: dict[str, _Price] = {}
    for price in found:
        different.setdefault(price.suggestion["values"]["amount"], price)
    best = [price for price in different.values() if price.has_symbol]
    # One bare "24.95" is probably the price; several are a table of measurements.
    if not best and len(different) == 1:
        best = list(different.values())
    return best[:MAX_CHOICES]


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
        # "PRODUCT CODE:" and the code itself can be two columns.
        value = _right_of(line, lines, 8) if line.text.endswith(":") else None
        match = pattern.search(f"{line.text} {value.text}" if value else line.text)
        if match:
            return _suggest(kind, {kind: match["code"].rstrip("./-")}, line), value or line
    return None


# A code printed on its own, such as "DKI6147", but not a standard ("EN 14041").
_BARE_CODE = re.compile(r"(?!BS|EN|ISO|DIN)[A-Z]{2,6}\d{3,}[A-Z0-9]*(?=\s|$)")


def _bare_code(lines: list[Line], near: Line | None) -> tuple[Suggestion, Line] | None:
    codes = [(match[0], line) for line in lines if (match := _BARE_CODE.match(line.text))]
    if not codes:
        return None
    code, line = min(codes, key=lambda item: _distance(item[1], near)) if near else codes[0]
    return _suggest("sku", {"sku": code}, line, 10), line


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

MAX_NAME = 60
_LETTERS = re.compile(r"[^\W\d_]{3,}")
_NOT_A_NAME = re.compile(
    r":$|@|www\.|\bout of\b|\b(?:was|rrp|save|saving|deposit|stock)\b", re.IGNORECASE
)
# Words that labels print beside the name. A line of only these is not a name.
_LABEL_WORDS = frozenset(
    """
    ac acs and aqua ask available away backing beds board by carpets clearance click code
    colour construction content delivery details email fax fibre finish fitted fitting
    flooring floors for free from groove heating home in instock interiors lacquered made matt
    more new non now offer only other our pack phone price product qty rating resistant rrp
    sale save size sizes special staff stock stocked suitability supplied surface
    sustainability system take tel thickness today tog tongue underfloor uv warranty was water
    waterproof width widths yarn year years
    """.split()
)


def _squeezed(text: str) -> str:
    return re.sub(r"[^a-z0-9]", "", text.lower())


def _distance(one: Line, other: Line) -> float:
    return sum(max(0.0, gap) for gap in _gap(one, other)) / max(other.height, 1)


@lru_cache(maxsize=4096)
def _is_label_word(word: str) -> bool:
    """Also when a part is hidden ("RESISTAN") or a letter is misread ("Underfioor")."""
    if word in _LABEL_WORDS or (len(word) > 3 and any(word in known for known in _LABEL_WORDS)):
        return True
    return len(word) > 5 and bool(get_close_matches(word, _LABEL_WORDS, n=1, cutoff=0.8))


def _can_be_name(line: Line, stores: list[str]) -> bool:
    words = [word.lower() for word in _LETTERS.findall(line.text)]
    if not words or len(line.text) > MAX_NAME or _NOT_A_NAME.search(line.text):
        return False
    if _BARE_CODE.match(line.text) or all(map(_is_label_word, words)):
        return False
    if _NEW_PRICE.search(line.text) and len(words) < 3:
        return False
    # The store's own logo is often the largest text on its labels.
    text = _squeezed(line.text)
    return not any(text in store or (store and store in text) for store in stores)


def _joined(lines: list[Line]) -> list[Line]:
    """A name printed over two or three rows of the same size is one name."""
    names: list[Line] = []
    rows: list[int] = []
    for line in lines:
        for index, name in enumerate(names):
            across, down = _gap(name, line)
            size = min(line.height, name.height / rows[index])
            if (
                rows[index] < 3
                and across < -0.3 * min(line.width, name.width)
                and -0.5 * size < down < 0.7 * size
                and line.y > name.y
                and 0.75 < line.height * rows[index] / name.height < 1.35
            ):
                bottom = line.y + line.height / 2
                top = name.y - name.height / 2
                left = min(line.x - line.width / 2, name.x - name.width / 2)
                right = max(line.x + line.width / 2, name.x + name.width / 2)
                names[index] = Line(
                    text=f"{name.text} {line.text}"[:MAX_LINE],
                    confidence=min(name.confidence, line.confidence),
                    height=bottom - top,
                    x=(left + right) / 2,
                    y=(top + bottom) / 2,
                    width=right - left,
                )
                rows[index] += 1
                break
        else:
            names.append(line)
            rows.append(1)
    # Back to the height of one row, which says how prominent the name is.
    return [
        replace(name, height=name.height / count) for name, count in zip(names, rows, strict=True)
    ]


def _names(
    lines: list[Line], used: list[Line], near: Line | None, stores: list[str]
) -> list[Suggestion]:
    """Large text first; with a price, text on the same label first."""

    def prominence(line: Line) -> float:
        # Half-read words come with a low confidence.
        doubt = (100 - line.confidence) / 40
        if near is None:
            return _prominence(line) * (1 - doubt / 2)
        # Labels print the name above the price, and advertising below it.
        below = 1 if line.y > near.y + near.height else 0
        return (
            min(line.height / max(near.height, 1), 1) - 0.12 * _distance(line, near) - below - doubt
        )

    names = _joined([line for line in lines if line not in used and _can_be_name(line, stores)])
    if near is not None:
        names = [name for name in names if _distance(name, near) < 14]
    names.sort(key=lambda line: (prominence(line), -line.y), reverse=True)
    different: dict[str, Line] = {}
    for name in names:
        different.setdefault(_squeezed(name.text), name)
    return [_suggest("name", {"name": line.text}, line) for line in different.values()][
        :MAX_CHOICES
    ]


def suggestions_for(target: str, lines: list[Line], stores: Iterable[str] = ()) -> list[Suggestion]:
    """Best first. ``name`` and ``price`` can have up to three choices.

    ``stores`` are names the project already knows, so they are not taken for
    the name of a product.
    """
    if target == OcrTarget.STORE:
        found = _contacts(lines)
        names = _names(lines, [line for _, line in found], None, [])
        return names + [suggestion for suggestion, _ in found]
    prices = _prices(lines)
    near = prices[0].line if prices else None
    found = [
        item
        for item in (
            _code("model_number", _MODEL, lines),
            _code("sku", _SKU, lines) or _bare_code(lines, near),
            _barcode(lines),
            _size(sorted(lines, key=lambda line: _distance(line, near)) if near else lines),
        )
        if item
    ]
    used = [line for _, line in found] + [price.line for price in prices]
    names = _names(lines, used, near, [name for name in map(_squeezed, stores) if len(name) > 2])
    if not names and (code := next((item for item in found if item[0]["kind"] == "sku"), None)):
        # Better than an empty name, and it is what the store will ask for.
        names = [_suggest("name", {"name": code[0]["values"]["sku"]}, code[1], 10)]
    return names + [price.suggestion for price in prices] + [item for item, _ in found]
