from decimal import Decimal
from typing import Any

from apps.products.models import Offer, OfferPrice, ProductOption
from apps.requirements.tests.helpers import first_category, make_requirement
from apps.suppliers.tests.helpers import make_branch, make_supplier  # noqa: F401


def make_option(
    project: Any, requirement: Any = None, name: str = "Option A", **kwargs: Any
) -> ProductOption:
    if requirement is None and not kwargs.get("is_draft"):
        requirement = make_requirement(project)
    kwargs.setdefault("status", "candidate")
    return ProductOption.objects.create(
        project=project, requirement=requirement, name=name, **kwargs
    )


def make_offer(project: Any, option: Any, supplier: Any = None, **kwargs: Any) -> Offer:
    if supplier is None:
        supplier = make_supplier(project)
    return Offer.objects.create(project=project, option=option, supplier=supplier, **kwargs)


def make_price(project: Any, offer: Any, actor: Any, **kwargs: Any) -> OfferPrice:
    kwargs.setdefault("amount", Decimal("10.0000"))
    kwargs.setdefault("currency", "GBP")
    kwargs.setdefault("tax_basis", "inclusive")
    kwargs.setdefault("captured_on", "2026-01-01")
    return OfferPrice.objects.create(project=project, offer=offer, created_by=actor, **kwargs)


def approved_option_with_offer(
    project: Any, owner: Any, requirement: Any = None, **price_kwargs: Any
) -> tuple[ProductOption, Offer, OfferPrice]:
    """Factory-approved option + preferred offer + current price (S05)."""
    option = make_option(project, requirement=requirement, status="approved", name="ApprovedOpt")
    offer = make_offer(project, option)
    option.preferred_offer = offer
    option.save(update_fields=["preferred_offer", "updated_at"])
    price = make_price(project, offer, owner, **price_kwargs)
    return option, offer, price


__all__ = [
    "first_category",
    "make_branch",
    "make_offer",
    "make_option",
    "make_price",
    "make_supplier",
    "approved_option_with_offer",
]
