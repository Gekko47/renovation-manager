"""Product read queries incl. visible_to(member) (plan 5.2, ADR 0019)."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from django.db.models import Case, F, Q, QuerySet, Value, When

from apps.core.money import convert, line_total
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.requirements import workflow as req_workflow

_STATUS_RANK = {"approved": 0, "shortlisted": 1, "candidate": 2, "rejected": 3}


def _requirement_external_q() -> Q:
    return Q(
        requirement__archived_at__isnull=True,
        requirement__status__in=list(req_workflow.EXTERNAL_VISIBLE),
    ) | Q(
        requirement__archived_at__isnull=True,
        requirement__status="on_hold",
        requirement__status_before_pause__in=list(req_workflow.EXTERNAL_VISIBLE),
    )


def visible_to(
    member: Any,
    model: type[Any] | None = None,
    option_id: Any = None,
    offer_id: Any = None,
) -> QuerySet[Any]:
    target = model or ProductOption
    if target is OfferPrice:
        qs: QuerySet[Any] = OfferPrice.objects.filter(project_id=member.project_id)
        if offer_id is not None:
            qs = qs.filter(offer_id=offer_id)
        if member.is_external:
            qs = qs.filter(
                offer__archived_at__isnull=True,
                offer__option__archived_at__isnull=True,
                offer__option__is_draft=False,
                offer__option__status="approved",
                offer__option__preferred_offer_id=F("offer_id"),
            ).filter(_requirement_external_q_for_option())
        return qs.select_related("offer", "created_by").order_by("-captured_on", "-created_at")
    if target is Offer:
        qs = Offer.objects.filter(project_id=member.project_id)
        if option_id is not None:
            qs = qs.filter(option_id=option_id)
        if member.is_external:
            qs = qs.filter(
                archived_at__isnull=True,
                option__archived_at__isnull=True,
                option__is_draft=False,
                option__status="approved",
            ).filter(_requirement_external_q_for_offer())
            # External members see only the preferred offer (ADR 0019 B5/M7).
            qs = qs.filter(option__preferred_offer_id__isnull=False)
            # Narrow to preferred offer only.
            qs = qs.filter(option__preferred_offer_id=F("id"))
        return qs.select_related("option", "supplier", "branch").order_by("created_at")
    qs = ProductOption.objects.filter(project_id=member.project_id)
    if member.is_external:
        qs = qs.filter(
            archived_at__isnull=True,
            is_draft=False,
            status="approved",
            requirement__isnull=False,
        ).filter(_requirement_external_q())
    return qs.select_related("requirement", "preferred_offer").order_by("-created_at")


def _requirement_external_q_for_offer() -> Q:
    return Q(
        option__requirement__archived_at__isnull=True,
        option__requirement__status__in=list(req_workflow.EXTERNAL_VISIBLE),
    ) | Q(
        option__requirement__archived_at__isnull=True,
        option__requirement__status="on_hold",
        option__requirement__status_before_pause__in=list(req_workflow.EXTERNAL_VISIBLE),
    )


def _requirement_external_q_for_option() -> Q:
    return Q(
        offer__option__requirement__archived_at__isnull=True,
        offer__option__requirement__status__in=list(req_workflow.EXTERNAL_VISIBLE),
    ) | Q(
        offer__option__requirement__archived_at__isnull=True,
        offer__option__requirement__status="on_hold",
        offer__option__requirement__status_before_pause__in=list(req_workflow.EXTERNAL_VISIBLE),
    )


def current_price(offer: Any) -> OfferPrice | None:
    return (
        OfferPrice.objects.filter(offer_id=offer.id).order_by("-captured_on", "-created_at").first()
    )


def current_prices_for_offers(offer_ids: list[Any]) -> dict[Any, OfferPrice]:
    """One query: latest (captured_on, created_at) price per offer."""
    if not offer_ids:
        return {}
    rows = (
        OfferPrice.objects.filter(offer_id__in=offer_ids)
        .order_by("-captured_on", "-created_at")
        .values("offer_id", "id")
    )
    # Pick first id per offer in Python from the ordered stream, then fetch.
    chosen: dict[Any, Any] = {}
    for row in rows:
        chosen.setdefault(row["offer_id"], row["id"])
    prices = OfferPrice.objects.filter(id__in=list(chosen.values()))
    return {price.offer_id: price for price in prices}


def effective_tax_rate(price: Any, project: Any) -> Decimal:
    if price.tax_rate is not None:
        return Decimal(price.tax_rate)
    return Decimal(project.default_tax_rate)


def converted_unit_price(price: Any, project: Any) -> Decimal:
    """Tax-basis conversion only (never currency), quantized 4dp."""
    rate = effective_tax_rate(price, project)
    converted = convert(Decimal(price.amount), str(price.tax_basis), str(project.price_basis), rate)
    return converted.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def option_unit_price(option: Any, project: Any, price: OfferPrice | None = None) -> dict[str, Any]:
    """Unit-price helper (plan 4.4): preferred offer's current price.

    Returns dict with keys: price (OfferPrice|None), converted_unit_price
    (Decimal|None), unpriced (bool). Unpriced when no preferred offer, no
    current price, or currency mismatch with the project.
    """
    preferred_id = getattr(option, "preferred_offer_id", None)
    if preferred_id is None:
        return {"price": None, "converted_unit_price": None, "unpriced": True}
    if price is None:
        offer = getattr(option, "preferred_offer", None)
        if offer is None:
            return {"price": None, "converted_unit_price": None, "unpriced": True}
        price = current_price(offer)
    if price is None:
        return {"price": None, "converted_unit_price": None, "unpriced": True}
    if str(price.currency) != str(project.currency):
        return {"price": price, "converted_unit_price": None, "unpriced": True}
    return {
        "price": price,
        "converted_unit_price": converted_unit_price(price, project),
        "unpriced": False,
    }


def _supplier_summary(supplier: Any) -> dict[str, Any] | None:
    if supplier is None:
        return None
    return {
        "id": supplier.id,
        "name": supplier.name,
        "website": supplier.website,
        "phone": supplier.phone,
        "email": supplier.email,
    }


def _branch_summary(branch: Any) -> dict[str, Any] | None:
    if branch is None:
        return None
    return {"id": branch.id, "name": branch.name, "address": branch.address}


def comparison(
    member: Any, project: Any, requirement: Any, include_rejected: bool = False
) -> dict[str, Any]:
    """Side-by-side comparison data (ADR 0019 B5). Bounded queries."""
    qs = ProductOption.objects.filter(
        project_id=project.id,
        requirement_id=requirement.id,
        is_draft=False,
        archived_at__isnull=True,
    )
    if member.is_external:
        qs = qs.filter(status="approved")
    elif not include_rejected:
        qs = qs.exclude(status="rejected")
    rank = Case(
        *[When(status=s, then=Value(r)) for s, r in _STATUS_RANK.items()],
        default=Value(99),
    )
    qs = qs.annotate(_rank=rank).order_by("_rank", "created_at")
    qs = qs.select_related(
        "preferred_offer",
        "preferred_offer__supplier",
        "preferred_offer__branch",
    )
    options = list(qs)
    preferred_ids = [o.preferred_offer_id for o in options if o.preferred_offer_id is not None]
    prices = current_prices_for_offers(preferred_ids)
    show_prices = not member.is_external or "prices.view" in _capabilities(member)
    foreign_count = 0
    entries: list[dict[str, Any]] = []
    for option in options:
        price = prices.get(option.preferred_offer_id) if option.preferred_offer_id else None
        unit = option_unit_price(option, project, price=price)
        # Without prices.view the price-status signals must be neutral
        # (MAJOR 5): no truthful unpriced flag, no foreign-currency count.
        if show_prices and price is not None and str(price.currency) != str(project.currency):
            foreign_count += 1
        entry: dict[str, Any] = {
            "option": option,
            "supplier": _supplier_summary(
                option.preferred_offer.supplier if option.preferred_offer else None
            ),
            "branch": _branch_summary(
                option.preferred_offer.branch if option.preferred_offer else None
            ),
            "preferred_offer_id": option.preferred_offer_id,
            # Neutral False without prices.view: never leak price status.
            "unpriced": bool(unit["unpriced"]) if show_prices else False,
            "price": None,
            "converted_unit_price": None,
            "line_total": None,
        }
        if show_prices:
            if price is not None:
                entry["price"] = {
                    "amount": price.amount,
                    "currency": price.currency,
                    "tax_basis": price.tax_basis,
                    "tax_rate": effective_tax_rate(price, project),
                    "captured_on": price.captured_on,
                    "valid_until": price.valid_until,
                    "source": price.source,
                }
            if unit["converted_unit_price"] is not None and price is not None:
                entry["converted_unit_price"] = unit["converted_unit_price"]
                # Round once at line level from the raw amount (plan 4.4).
                entry["line_total"] = line_total(
                    Decimal(requirement.quantity),
                    Decimal(price.amount),
                    str(price.tax_basis),
                    str(project.price_basis),
                    effective_tax_rate(price, project),
                )
        entries.append(entry)
    return {
        "requirement": requirement,
        "project_currency": project.currency,
        "price_basis": project.price_basis,
        "foreign_currency_prices": foreign_count,
        "options": entries,
    }


def _capabilities(member: Any) -> list[str]:
    from apps.projects.capabilities import capabilities_for

    return capabilities_for(member)
