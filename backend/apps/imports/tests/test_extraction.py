"""Phase 14 extraction: untrusted title/OG/JSON-LD suggestions (S26, ADR 0027)."""

from __future__ import annotations

from typing import Any

from apps.imports.extraction import (
    DESCRIPTION_MAX,
    GTIN_MAX,
    MANUFACTURER_MAX,
    PRICE_MAX,
    SKU_MAX,
    TITLE_MAX,
    extract_suggestions,
)

FULL_HTML = b"""<!doctype html>
<html><head>
<title>  Acme <b>Kettle</b>  & Co </title>
<meta property="og:title" content="OG <i>Kettle</i>">
<meta property="og:description" content="A  great
   kettle & more">
<meta property="og:image" content="/img/kettle.png">
<script type="application/ld+json">
{"@context": "https://schema.org", "@type": "Product",
"name": "Acme Kettle <b>Pro</b>",
 "brand": {"@type": "Brand", "name": "Acme"},
 "sku": "AK-1",
 "gtin13": "4006381333931",
 "offers": [{"@type": "Offer", "price": 19.99, "priceCurrency": "GBP"}]}
</script>
</head><body><p>ignored</p></body></html>"""


def test_extract_title_og_and_jsonld_product() -> None:
    result = extract_suggestions(FULL_HTML, base_url="https://shop.example.com/p/1")
    assert result["schema_version"] == 1
    assert result["title"] == "Acme Kettle & Co"
    assert result["og"]["title"] == "OG Kettle"
    assert result["og"]["description"] == "A great kettle & more"
    assert result["og"]["image_url"] == "https://shop.example.com/img/kettle.png"
    assert result["product"] == {
        "name": "Acme Kettle Pro",
        "brand": "Acme",
        "sku": "AK-1",
        "gtin": "4006381333931",
        "price": "19.99",
        "price_currency": "GBP",
    }


def test_extract_price_stays_untrusted_string_never_float() -> None:
    html = (
        b'<script type="application/ld+json">'
        b'{"@type":"Product","name":"X","price":0.10,"priceCurrency":"EUR"}'
        b"</script>"
    )
    result = extract_suggestions(html)
    price = result["product"]["price"]
    assert isinstance(price, str)
    assert price == "0.10"  # exact literal preserved as string


def test_extract_strips_tags_and_caps_lengths() -> None:
    long_title = "T" * (TITLE_MAX + 50)
    long_desc = "D" * (DESCRIPTION_MAX + 50)
    long_name = "N" * (TITLE_MAX + 50)
    long_brand = "B" * (MANUFACTURER_MAX + 50)
    long_sku = "S" * (SKU_MAX + 50)
    long_gtin = "4" * (GTIN_MAX + 50)
    long_price = "9" * (PRICE_MAX + 50)
    html = f"""<html><head><title>{long_title}</title>
    <meta property="og:title" content="<b>{"O" * 300}</b>">
    <meta property="og:description" content="{long_desc}">
    <script type="application/ld+json">{{
      "@type": "Product", "name": "{long_name}", "brand": "{long_brand}",
      "sku": "{long_sku}", "gtin": "{long_gtin}",
      "offers": {{"price": "{long_price}", "priceCurrency": "USD"}}
    }}</script></head></html>""".encode()
    result = extract_suggestions(html)
    assert len(result["title"]) == TITLE_MAX
    assert len(result["og"]["title"]) == TITLE_MAX
    assert len(result["og"]["description"]) == DESCRIPTION_MAX
    assert len(result["product"]["name"]) == TITLE_MAX
    assert len(result["product"]["brand"]) == MANUFACTURER_MAX
    assert len(result["product"]["sku"]) == SKU_MAX
    assert len(result["product"]["gtin"]) == GTIN_MAX
    assert len(result["product"]["price"]) == PRICE_MAX


def test_extract_caps_align_with_product_option_api_limits() -> None:
    # ProductOption API/frontend limits: name 200, manufacturer 200, sku 200,
    # barcode max_length 64 (optionSchema/isValidBarcode), description text.
    assert TITLE_MAX == 200
    assert MANUFACTURER_MAX == 200
    assert SKU_MAX == 200
    assert GTIN_MAX == 64
    # Exact boundary values are preserved so a suggestion can be saved.
    name = "N" * TITLE_MAX
    brand = "B" * MANUFACTURER_MAX
    sku = "S" * SKU_MAX
    gtin = "4" * GTIN_MAX
    html = (
        '{"@type": "Product", "name": "'
        + name
        + '", "brand": "'
        + brand
        + '", "sku": "'
        + sku
        + '", "gtin": "'
        + gtin
        + '"}'
    ).encode()
    result = extract_suggestions(b'<script type="application/ld+json">' + html + b"</script>")
    assert result["product"]["name"] == name
    assert result["product"]["brand"] == brand
    assert result["product"]["sku"] == sku
    assert result["product"]["gtin"] == gtin
    # One character over each limit is truncated to the exact API/frontend cap.
    over_gtin = "4" * 100
    over_sku = "S" * (SKU_MAX + 1)
    over_brand = "B" * (MANUFACTURER_MAX + 1)
    over_html = (
        '{"@type": "Product", "brand": "'
        + over_brand
        + '", "sku": "'
        + over_sku
        + '", "gtin": "'
        + over_gtin
        + '"}'
    ).encode()
    over = extract_suggestions(b'<script type="application/ld+json">' + over_html + b"</script>")
    assert len(over["product"]["gtin"]) == GTIN_MAX
    assert len(over["product"]["sku"]) == SKU_MAX
    assert len(over["product"]["brand"]) == MANUFACTURER_MAX


def test_extract_malformed_jsonld_tolerated_then_valid_block_used() -> None:
    html = b"""<html><head>
    <script type="application/ld+json">{"@type": "Product", "name": broken</script>
    <script type="Application/LD+JSON">
    {"@graph": [{"@type": "WebPage"},
      {"@type": ["Product"], "name": "Recovered",
       "offers": {"price": "12.50", "priceCurrency": "GBP"}}]}
    </script></head></html>"""
    result = extract_suggestions(html)
    assert result["product"]["name"] == "Recovered"
    assert result["product"]["price"] == "12.50"
    assert result["product"]["price_currency"] == "GBP"


def test_extract_malformed_html_and_empty_body_never_raise() -> None:
    for body in (b"", b"\xff\xfe\x00bad", b"<html><head><title>unclosed", b"not html"):
        result = extract_suggestions(body)
        assert result["schema_version"] == 1
        assert set(result) == {"schema_version", "title", "og", "product"}
        assert set(result["og"]) == {"title", "description", "image_url"}
        assert set(result["product"]) == {
            "name",
            "brand",
            "sku",
            "gtin",
            "price",
            "price_currency",
        }


def test_extract_og_image_relative_and_unsafe_schemes() -> None:
    base = "https://shop.example.com/product/1"
    relative = extract_suggestions(b'<meta property="og:image" content="img/a.png">', base_url=base)
    assert relative["og"]["image_url"] == "https://shop.example.com/product/img/a.png"
    unsafe = extract_suggestions(
        b'<meta property="og:image" content="javascript:alert(1)">', base_url=base
    )
    assert unsafe["og"]["image_url"] == ""
    data_url = extract_suggestions(
        b'<meta property="og:image" content="data:image/png;base64,AAAA">', base_url=base
    )
    assert data_url["og"]["image_url"] == ""
    no_base = extract_suggestions(b'<meta property="og:image" content="/x.png">')
    assert no_base["og"]["image_url"] == ""


def test_extract_script_oversized_or_excessive_blocks_skipped() -> None:
    huge = "{" + '"@type":"Product","name":"' + ("A" * 300_000) + '"}'
    html = f'<script type="application/ld+json">{huge}</script>'.encode()
    assert extract_suggestions(html)["product"]["name"] == ""
    blocks = [
        f'<script type="application/ld+json">{{"@type":"Product","name":"P{i}"}}</script>'
        for i in range(25)
    ]
    result = extract_suggestions("".join(blocks).encode())
    assert result["product"]["name"] == "P0"  # capped at 20 blocks; first kept


def test_extract_first_product_and_missing_product_defaults() -> None:
    html = b"""<script type="application/ld+json">
    {"@type": "Product", "name": "First", "brand": "BrandA", "sku": "S1",
     "gtin": "00012345678905", "offers": {"price": "5.00", "priceCurrency": "GBP"}}
    </script>"""
    result = extract_suggestions(html)
    assert result["product"]["gtin"] == "00012345678905"
    none = extract_suggestions(b"<html><head><title>No product</title></head></html>")
    assert none["product"] == {
        "name": "",
        "brand": "",
        "sku": "",
        "gtin": "",
        "price": "",
        "price_currency": "",
    }


def test_extract_meta_name_fallback_and_tag_stripping_in_jsonld() -> None:
    html = b"""<html><head>
    <meta name="og:title" content="Fallback">
    <script type="application/ld+json">
    {"@type":"Product","name":"<b>Bold</b> & <i>Italic</i>","brand":"<b>B</b>"}
    </script></head></html>"""
    result = extract_suggestions(html)
    assert result["og"]["title"] == "Fallback"
    assert result["product"]["name"] == "Bold & Italic"
    assert result["product"]["brand"] == "B"


def test_nested_price_keys_are_classified_for_visibility() -> None:
    from apps.projects.visibility import PRICE_FIELDS

    result: dict[str, Any] = extract_suggestions(FULL_HTML)
    product = result["product"]
    assert {"price", "price_currency"} <= set(product)
    assert {"price", "price_currency"} <= PRICE_FIELDS
