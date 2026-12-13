from decimal import Decimal

import pytest

from apps.core.csv_safe import csv_safe


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("=2+5", "'=2+5"),
        ("+cmd", "'+cmd"),
        ("-2+3", "'-2+3"),
        ("@SUM(A1)", "'@SUM(A1)"),
        ("\t=cmd", "'\t=cmd"),
        ("\r=cmd", "'\r=cmd"),
        ("hello", "hello"),
        ("", ""),
        (" =cmd", " =cmd"),  # leading space: not a formula prefix per literal spec
        ("a=b", "a=b"),
    ],
)
def test_csv_safe_strings(raw: str, expected: str) -> None:
    assert csv_safe(raw) == expected


@pytest.mark.parametrize("value", [Decimal("-5.00"), -5, 0, 3.14, None])
def test_csv_safe_non_strings_unchanged(value: object) -> None:
    assert csv_safe(value) == value
