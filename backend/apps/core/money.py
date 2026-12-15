"""Money helpers (plan 4.4). Decimal only, never float."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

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


def order_totals(
    lines: Any,
    *,
    project_currency: str,
    project_basis: str,
    delivery_charge: Decimal = Decimal("0"),
    actual_total: Decimal | None = None,
    default_tax_rate: Decimal | None = None,
) -> dict[str, Any]:
    """Order totals (ADR 0022 A4/A12): foreign lines excluded + counted.

    Per-line: quantize_money(convert(qty x unit_price, line_basis,
    project_basis, effective_rate)) rounded once at line level. Effective
    rate is the line's frozen tax_rate, else the project default.
    """
    subtotal = Decimal("0.00")
    foreign = 0
    line_totals: list[Decimal | None] = []
    for line in lines:
        if str(getattr(line, "currency", project_currency)) != str(project_currency):
            foreign += 1
            line_totals.append(None)
            continue
        rate = line.tax_rate
        if rate is None:
            rate = default_tax_rate if default_tax_rate is not None else Decimal("0")
        total = line_total(
            Decimal(line.quantity),
            Decimal(line.unit_price),
            str(line.tax_basis),
            str(project_basis),
            Decimal(rate),
        )
        line_totals.append(total)
        subtotal += total
    subtotal = quantize_money(subtotal)
    computed = quantize_money(subtotal + Decimal(delivery_charge or Decimal("0")))
    effective = quantize_money(Decimal(actual_total)) if actual_total is not None else computed
    return {
        "subtotal": subtotal,
        "computed_total": computed,
        "effective_total": effective,
        "total": effective,
        "foreign_currency_prices": foreign,
        "line_totals": line_totals,
    }
