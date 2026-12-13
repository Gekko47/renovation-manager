"""Money helpers (plan 4.4). Decimal only, never float."""

from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")
HUNDRED = Decimal("100")


def quantize_money(x: Decimal) -> Decimal:
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def convert(amount: Decimal, from_basis: str, to_basis: str, rate: Decimal) -> Decimal:
    if from_basis == to_basis:
        return amount
    if from_basis == "inclusive" and to_basis == "exclusive":
        return amount / (Decimal("1") + rate / HUNDRED)
    if from_basis == "exclusive" and to_basis == "inclusive":
        return amount * (Decimal("1") + rate / HUNDRED)
    raise ValueError(f"Unknown tax basis conversion: {from_basis!r} -> {to_basis!r}")


def line_total(
    quantity: Decimal, unit_amount: Decimal, line_basis: str, target_basis: str, rate: Decimal
) -> Decimal:
    """Round once, at line level, after multiplying and converting."""
    return quantize_money(convert(quantity * unit_amount, line_basis, target_basis, rate))
