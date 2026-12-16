"""External-member redaction sets (plan 5.2). Classify new fields here."""

INTERNAL_ONLY_FIELDS = {"internal_notes", "notes"}

PRICE_FIELDS = {
    "computed_total",
    "effective_total",
    "unit_price",
    "amount",
    "line_total",
    "estimated_unit_cost",
    "tax_rate",
    "default_tax_rate",
    "tax_basis",
    "price_basis",
    "delivery_charge",
    "actual_total",
    "prices",
    "current_price",
    "subtotal",
    "total",
    "contingency_amount",
    # Phase 6 comparison/price fields (ADR 0019 B5).
    "converted_unit_price",
    "effective_tax_rate",
    "foreign_currency_prices",
    "price",
    "price_currency",
    "priceCurrency",
    "unpriced",
    # Per-member flag fields contain price/budget substrings; classified here
    # for the guard test but never redacted (see FLAG_FIELDS).
    "can_view_prices",
    "can_view_budget",
    "can_view_orders",
    # Phase 10 dashboard budget headline key (ADR 0023).
    "budget",
    "unpriced_requirements",
    # Phase 11: boolean flag; the revision gate itself enforces price
    # visibility (ADR 0024 MAJOR-5), the name is allowlisted here.
    "include_prices",
}

FLAG_FIELDS = {"can_view_prices", "can_view_budget", "can_view_orders"}

SHAREABLE_NOTES_FIELDS = {"description", "installation_notes", "technical_notes"}
