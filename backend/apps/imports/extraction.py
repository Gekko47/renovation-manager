"""Untrusted extraction of product URL suggestions (Phase 14, S26, ADR 0027).

Everything produced here is a suggestion only. It never mutates saved product
records and never fetches sub-resources (images are not downloaded). Text is
tag-stripped and capped; prices and currencies stay untrusted strings (never
floats or Decimal money) and malformed JSON-LD is tolerated.
"""

from __future__ import annotations

import html
import json
import re
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urljoin, urlsplit

# Caps aligned with the API/frontend ProductOption field limits so any
# suggestion can be applied via "Use this" and saved: name/manufacturer/sku
# CharField(200) and barcode max_length 64 (frontend optionSchema/isValidBarcode).
TITLE_MAX = 200
DESCRIPTION_MAX = 500
MANUFACTURER_MAX = 200
SKU_MAX = 200
GTIN_MAX = 64
PRICE_MAX = 64
URL_MAX = 2048
MAX_JSONLD_SCRIPTS = 20
MAX_JSONLD_CHARS = 256 * 1024
MAX_JSONLD_NODES = 20_000

_WS_RE = re.compile(r"\s+")
_TAG_RE = re.compile(r"<[^>]*>")


def clean_text(value: Any, max_len: int) -> str:
    """Strip tags/control noise, collapse whitespace, cap length."""
    if value is None or isinstance(value, (dict, list, bool)):
        return ""
    text = str(value)
    text = html.unescape(text)
    previous: str | None = None
    while previous != text:
        previous = text
        text = _TAG_RE.sub(" ", text)
    text = _WS_RE.sub(" ", text).strip()
    if len(text) > max_len:
        text = text[:max_len].strip()
    return text


def _safe_http_url(value: Any, base_url: str) -> str:
    """Resolve a display-only URL (never fetched), http(s) only, capped."""
    text = clean_text(value, URL_MAX)
    if not text:
        return ""
    if any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F for ch in text):
        return ""
    try:
        resolved = urljoin(base_url, text) if base_url else text
        parsed = urlsplit(resolved)
    except ValueError:
        return ""
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return ""
    if "@" in parsed.netloc:
        return ""
    normalized = f"{parsed.scheme.lower()}://{parsed.netloc}{parsed.path or '/'}"
    if parsed.query:
        normalized += f"?{parsed.query}"
    if len(normalized) > URL_MAX:
        return ""
    return normalized


class _SuggestionParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title_parts: list[str] = []
        self._in_title = False
        self.meta: dict[str, str] = {}
        self.jsonld_blocks: list[str] = []
        self._in_script = False
        self._script_parts: list[str] = []
        self._script_size = 0
        self._script_overflow = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        name = tag.lower()
        values = {key.lower(): (value or "") for key, value in attrs}
        if name == "title":
            self._in_title = True
        elif name == "meta":
            prop = (values.get("property") or values.get("name") or "").strip().lower()
            content = values.get("content")
            if prop in ("og:title", "og:description", "og:image") and content is not None:
                if prop not in self.meta:
                    self.meta[prop] = content
        elif name == "script":
            script_type = values.get("type", "").strip().lower()
            if (
                script_type == "application/ld+json"
                and len(self.jsonld_blocks) < MAX_JSONLD_SCRIPTS
            ):
                self._in_script = True
                self._script_parts = []
                self._script_size = 0
                self._script_overflow = False

    def handle_endtag(self, tag: str) -> None:
        name = tag.lower()
        if name == "title":
            self._in_title = False
        elif name == "script" and self._in_script:
            self._in_script = False
            if not self._script_overflow:
                block = "".join(self._script_parts)
                if block.strip():
                    self.jsonld_blocks.append(block)
            self._script_parts = []

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if self._in_script and not self._script_overflow:
            if self._script_size + len(data) > MAX_JSONLD_CHARS:
                self._script_overflow = True
                self._script_parts = []
                return
            self._script_parts.append(data)
            self._script_size += len(data)


def _is_product_type(value: Any) -> bool:
    types = value if isinstance(value, list) else [value]
    return any(isinstance(item, str) and item.strip().lower() == "product" for item in types)


def _find_first_product(data: Any) -> dict[str, Any] | None:
    queue: list[Any] = [data]
    index = 0
    visited = 0
    while index < len(queue) and visited < MAX_JSONLD_NODES:
        node = queue[index]
        index += 1
        visited += 1
        if isinstance(node, dict):
            if _is_product_type(node.get("@type")):
                return node
            for value in node.values():
                if isinstance(value, (dict, list)):
                    queue.append(value)
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, (dict, list)):
                    queue.append(item)
    return None


def _parse_jsonld_product(blocks: list[str]) -> dict[str, Any]:
    for block in blocks:
        try:
            # Keep numeric literals as strings so prices never become floats.
            data = json.loads(block, parse_float=str, parse_int=str)
        except (json.JSONDecodeError, ValueError, TypeError, RecursionError):
            continue
        product = _find_first_product(data)
        if product is not None:
            return product
    return {}


def _first_text(source: dict[str, Any], keys: tuple[str, ...], max_len: int) -> str:
    for key in keys:
        value = source.get(key)
        if isinstance(value, dict):
            value = value.get("name")
        if value is None:
            continue
        cleaned = clean_text(value, max_len)
        if cleaned:
            return cleaned
    return ""


def _offer_for(product: dict[str, Any]) -> dict[str, Any]:
    offers = product.get("offers")
    if isinstance(offers, dict):
        return offers
    if isinstance(offers, list):
        for item in offers:
            if isinstance(item, dict):
                return item
    return {}


def _empty_result() -> dict[str, Any]:
    return {
        "schema_version": 1,
        "title": "",
        "og": {"title": "", "description": "", "image_url": ""},
        "product": {
            "name": "",
            "brand": "",
            "sku": "",
            "gtin": "",
            "price": "",
            "price_currency": "",
        },
    }


def extract_suggestions(body: bytes, *, base_url: str = "") -> dict[str, Any]:
    """Extract page title, Open Graph fields and JSON-LD Product suggestions."""
    result = _empty_result()
    try:
        text = body.decode("utf-8", errors="replace")
    except Exception:
        return result
    parser = _SuggestionParser()
    try:
        parser.feed(text)
        parser.close()
    except Exception:
        # Malformed HTML is tolerated; keep whatever was parsed so far.
        pass
    result["title"] = clean_text("".join(parser.title_parts), TITLE_MAX)
    result["og"] = {
        "title": clean_text(parser.meta.get("og:title", ""), TITLE_MAX),
        "description": clean_text(parser.meta.get("og:description", ""), DESCRIPTION_MAX),
        "image_url": _safe_http_url(parser.meta.get("og:image", ""), base_url),
    }
    product = _parse_jsonld_product(parser.jsonld_blocks)
    offer = _offer_for(product)
    price_value = offer.get("price") if offer.get("price") is not None else product.get("price")
    currency_value = (
        offer.get("priceCurrency")
        if offer.get("priceCurrency") is not None
        else product.get("priceCurrency")
    )
    result["product"] = {
        "name": _first_text(product, ("name",), TITLE_MAX),
        "brand": _first_text(product, ("brand",), MANUFACTURER_MAX),
        "sku": _first_text(product, ("sku",), SKU_MAX),
        "gtin": _first_text(product, ("gtin", "gtin13", "gtin12", "gtin14", "gtin8"), GTIN_MAX),
        # Prices stay strings: suggestions only, never money records.
        "price": clean_text(price_value, PRICE_MAX),
        "price_currency": clean_text(currency_value, PRICE_MAX),
    }
    return result
