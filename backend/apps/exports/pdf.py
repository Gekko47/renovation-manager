"""ReportLab PDF rendering from the snapshot only (ADR 0024).

All user text is XML-escaped and length-capped before it reaches a
Paragraph; thumbnails come from a caller-supplied resolver (asset id ->
bytes|None) so a missing/corrupt thumb degrades to a placeholder.
"""

import io
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

FONTS_DIR = Path(__file__).resolve().parent / "fonts"
MAX_CELL = 300

ThumbResolver = Callable[[str], bytes | None]


def _register_fonts() -> None:
    if "DejaVuSans" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("DejaVuSans", str(FONTS_DIR / "DejaVuSans.ttf")))
    if "DejaVuSans-Bold" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("DejaVuSans-Bold", str(FONTS_DIR / "DejaVuSans-Bold.ttf")))


def _text(value: Any) -> str:
    raw = str(value if value is not None else "")[:MAX_CELL]
    return escape(raw)


def _styles() -> dict[str, ParagraphStyle]:
    return {
        "title": ParagraphStyle("title", fontName="DejaVuSans-Bold", fontSize=16, leading=20),
        "h2": ParagraphStyle("h2", fontName="DejaVuSans-Bold", fontSize=12, leading=15),
        "cell": ParagraphStyle("cell", fontName="DejaVuSans", fontSize=8, leading=10),
        "cellb": ParagraphStyle("cellb", fontName="DejaVuSans-Bold", fontSize=8, leading=10),
        "meta": ParagraphStyle("meta", fontName="DejaVuSans", fontSize=9, leading=12),
    }


def _footer(canvas: Any, doc: Any) -> None:
    canvas.saveState()
    canvas.setFont("DejaVuSans", 8)
    canvas.drawRightString(doc.pagesize[0] - 15 * mm, 10 * mm, f"Page {doc.page}")
    canvas.restoreState()


def schedule_pdf_bytes(
    snapshot: dict[str, Any], thumb_resolver: ThumbResolver | None = None
) -> bytes:
    _register_fonts()
    styles = _styles()
    project = snapshot["project"]
    revision = snapshot["revision"]
    include_prices = bool(snapshot.get("include_prices"))
    basis_label = "inc. tax" if project["price_basis"] == "inclusive" else "ex. tax"
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(A4),
        leftMargin=12 * mm,
        rightMargin=12 * mm,
        topMargin=12 * mm,
        bottomMargin=14 * mm,
        title=f"Schedule revision {revision['number']}",
    )
    story: list[Any] = [
        Paragraph(_text(project["name"]), styles["title"]),
        Spacer(1, 3 * mm),
        Paragraph(
            f"Schedule revision {_text(revision['number'])} — {_text(revision['title'])}",
            styles["h2"],
        ),
        Paragraph(
            f"Issued {_text(str(revision['issued_at'])[:10])} by "
            f"{_text(revision['issued_by_name'])} · Currency {_text(project['currency'])}"
            + (f" · Prices {basis_label}" if include_prices else " · Prices not included"),
            styles["meta"],
        ),
        Spacer(1, 4 * mm),
    ]
    header = ["Requirement", "Category", "Product", "Supplier", "Qty", "Photo"]
    if include_prices:
        header = [
            "Requirement",
            "Category",
            "Product",
            "Supplier",
            "Qty",
            "Unit price",
            "Line total",
            "Photo",
        ]
    # Group rows by room (snapshot order is already room-sorted).
    rooms: list[str] = []
    for row in snapshot["rows"]:
        if row["room"] not in rooms:
            rooms.append(row["room"])
    grand_total = Decimal("0")
    for room in rooms:
        story.append(Paragraph(_text(room), styles["h2"]))
        story.append(Spacer(1, 2 * mm))
        table_rows: list[list[Any]] = [[Paragraph(_text(col), styles["cellb"]) for col in header]]
        room_total = Decimal("0")
        for row in snapshot["rows"]:
            if row["room"] != room:
                continue
            product = " ".join(
                part for part in (row["manufacturer"], row["model"], row["sku"]) if part
            )
            cells: list[Any] = [
                Paragraph(_text(row["requirement"]), styles["cell"]),
                Paragraph(_text(row["category"]), styles["cell"]),
                Paragraph(_text(product), styles["cell"]),
                Paragraph(_text(row["supplier"]), styles["cell"]),
                Paragraph(_text(row["quantity"]), styles["cell"]),
            ]
            if include_prices:
                unit_price = row.get("unit_price", "")
                currency = row.get("currency", "")
                cells.append(Paragraph(_text(f"{unit_price} {currency}".strip()), styles["cell"]))
                cells.append(Paragraph(_text(row.get("line_total", "")), styles["cell"]))
                if row.get("line_total"):
                    room_total += Decimal(str(row["line_total"]))
            thumb: Any = Paragraph(_text("[no photo]"), styles["cell"])
            photo_id = str(row.get("reference_photo_id") or "")
            if photo_id and thumb_resolver is not None:
                try:
                    data = thumb_resolver(photo_id)
                except Exception:
                    data = None
                if data:
                    try:
                        thumb = Image(io.BytesIO(data), width=18 * mm, height=18 * mm)
                    except Exception:
                        thumb = Paragraph(_text("[no photo]"), styles["cell"])
            cells.append(thumb)
            table_rows.append(cells)
        if include_prices:
            grand_total += room_total
            table_rows.append(
                [
                    Paragraph(_text("Room total"), styles["cellb"]),
                    "",
                    "",
                    "",
                    "",
                    "",
                    Paragraph(_text(str(room_total)), styles["cellb"]),
                    "",
                ]
            )
        table = Table(table_rows, repeatRows=1)
        table.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey),
                ]
            )
        )
        story.append(table)
        story.append(Spacer(1, 5 * mm))
    if include_prices:
        story.append(
            Paragraph(
                f"Total (project currency, {basis_label}): {_text(grand_total)} "
                f"{_text(project['currency'])}",
                styles["h2"],
            )
        )
    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return buffer.getvalue()
