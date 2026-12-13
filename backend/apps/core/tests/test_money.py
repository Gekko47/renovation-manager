from decimal import Decimal

import pytest

from apps.core.money import convert, line_total, quantize_money


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("1.005", "1.01"),
        ("1.004", "1.00"),
        ("2.675", "2.68"),
        ("-1.005", "-1.01"),
        ("0", "0.00"),
        ("10", "10.00"),
    ],
)
def test_quantize_money_half_up(raw: str, expected: str) -> None:
    assert quantize_money(Decimal(raw)) == Decimal(expected)


def test_convert_same_basis_unchanged() -> None:
    assert convert(Decimal("120.00"), "inclusive", "inclusive", Decimal("20")) == Decimal("120.00")


def test_convert_inclusive_to_exclusive() -> None:
    assert convert(Decimal("120"), "inclusive", "exclusive", Decimal("20")) == Decimal("100")


def test_convert_exclusive_to_inclusive() -> None:
    assert convert(Decimal("100"), "exclusive", "inclusive", Decimal("20")) == Decimal("120")


def test_convert_zero_rate() -> None:
    assert convert(Decimal("50"), "inclusive", "exclusive", Decimal("0")) == Decimal("50")


def test_line_total_rounds_once() -> None:
    # 3 * 10.005 = 30.015 -> convert ex->in at 20% = 36.018 -> 36.02
    assert line_total(
        Decimal("3"), Decimal("10.005"), "exclusive", "inclusive", Decimal("20")
    ) == Decimal("36.02")


def test_convert_unknown_basis_raises() -> None:
    with pytest.raises(ValueError):
        convert(Decimal("1"), "inclusive", "bogus", Decimal("20"))
