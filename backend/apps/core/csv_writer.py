"""Shared CSV writer helper (S19): the ONLY csv.writer user in the project.

Every string cell passes through ``core.csv_safe.csv_safe()``; numeric
Decimal/int cells are written untouched. Callers choose UTF-8 or UTF-8 BOM
(exports use BOM; read-only audit reports use plain UTF-8).
"""

from __future__ import annotations

import csv
import io
from typing import Any

from apps.core.csv_safe import csv_safe


def render_csv(
    header: list[str] | tuple[str, ...],
    rows: list[list[Any]] | Any,
    *,
    bom: bool = False,
) -> bytes:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(list(header))
    for row in rows:
        writer.writerow([csv_safe(cell) if isinstance(cell, str) else cell for cell in row])
    return buffer.getvalue().encode("utf-8-sig" if bom else "utf-8")
