"""Visit read queries incl. visible_to(member) (plan 5.2, ADR 0020)."""

from typing import Any

from django.db.models import Count, Exists, F, IntegerField, Max, OuterRef, Q, QuerySet, Subquery
from django.db.models.functions import Coalesce

from apps.media import selectors as media_selectors
from apps.products import selectors as product_selectors
from apps.products.models import Offer, ProductOption
from apps.projects.capabilities import capabilities_for
from apps.suppliers import selectors as supplier_selectors
from apps.suppliers.models import Supplier
from apps.visits.models import SupplierVisit, VisitAction


def visible_to(member: Any, model: type[Any] | None = None, visit_id: Any = None) -> QuerySet[Any]:
    target = model or SupplierVisit
    if target is VisitAction:
        qs: QuerySet[Any] = VisitAction.objects.filter(project_id=member.project_id)
        if visit_id is not None:
            qs = qs.filter(visit_id=visit_id)
        if member.is_external:
            # Defence in depth: visits are internal-only (ADR 0020 §1); the
            # capability check fires first (403), this keeps the queryset
            # empty even if a caller bypasses it.
            qs = qs.none()
        return qs.select_related("visit", "completed_by").order_by("due_on", "created_at")
    qs = SupplierVisit.objects.filter(project_id=member.project_id)
    if member.is_external:
        qs = qs.none()
    return (
        qs.select_related("supplier", "branch", "visited_by")
        .prefetch_related("requirements", "options")
        .order_by("-visited_on", "-created_at")
    )


def _products_at(member: Any, supplier: Any) -> QuerySet[Any]:
    """Live products with an offer from the store or seen on a visit there."""
    offered = Offer.objects.filter(
        option=OuterRef("pk"), supplier=supplier, archived_at__isnull=True
    )
    seen = SupplierVisit.options.through.objects.filter(
        productoption_id=OuterRef("pk"),
        suppliervisit__supplier=supplier,
        suppliervisit__archived_at__isnull=True,
    )
    qs: QuerySet[Any] = product_selectors.visible_to(member, ProductOption).filter(
        archived_at__isnull=True, requirement__archived_at__isnull=True
    )
    return qs.filter(Q(Exists(offered)) | Q(Exists(seen)))


def supplier_overviews(member: Any) -> QuerySet[Any]:
    """Every store with its visits and products counted."""
    live = Q(visits__archived_at__isnull=True)
    qs: QuerySet[Any] = supplier_selectors.visible_to(member, Supplier)
    if member.is_external:
        return qs.none()
    products = (
        _products_at(member, OuterRef(OuterRef("pk")))
        .order_by()
        .values("project_id")
        .annotate(total=Count("pk"))
        .values("total")
    )
    rows: QuerySet[Any] = qs.annotate(
        visit_count=Count("visits", filter=live),
        last_visited_on=Max("visits__visited_on", filter=live),
        product_count=Coalesce(Subquery(products, output_field=IntegerField()), 0),
    )
    return rows


def supplier_products_queryset(member: Any, supplier: Any) -> QuerySet[Any]:
    """Products at one store, room by room; those without an item come last."""
    qs = _products_at(member, supplier.id)
    if member.is_external:
        qs = qs.none()
    return qs.select_related("requirement__room").order_by(
        F("requirement__room__sort_order").asc(nulls_last=True),
        F("requirement__room__name").asc(nulls_last=True),
        F("requirement__name").asc(nulls_last=True),
        "name",
        "id",
    )


def supplier_products(
    member: Any, project: Any, supplier: Any, options: list[Any]
) -> list[dict[str, Any]]:
    """One row per product with this store's price, a picture and the last visit."""
    ids = [option.id for option in options]
    offers: dict[Any, list[Any]] = {}
    for offer in product_selectors.visible_to(member, Offer).filter(
        option__in=ids, supplier=supplier, archived_at__isnull=True
    ):
        offers.setdefault(offer.option_id, []).append(offer)
    show_prices = "prices.view" in capabilities_for(member)
    prices = (
        product_selectors.current_prices_for_offers(
            [o.id for rows in offers.values() for o in rows]
        )
        if show_prices
        else {}
    )
    seen = dict(
        SupplierVisit.options.through.objects.filter(
            productoption_id__in=ids,
            suppliervisit__supplier=supplier,
            suppliervisit__archived_at__isnull=True,
        )
        .values_list("productoption_id")
        .annotate(last=Max("suppliervisit__visited_on"))
    )
    covers = media_selectors.cover_asset_ids(member, {"product_option": ids})

    def unit_price(option: Any) -> Any:
        # The preferred offer first, then the newest one that has a usable price.
        rows = sorted(
            offers.get(option.id, []),
            key=lambda offer: (offer.id == option.preferred_offer_id, offer.created_at),
            reverse=True,
        )
        for offer in rows:
            price = prices.get(offer.id)
            if price is not None and str(price.currency) == str(project.currency):
                return product_selectors.converted_unit_price(price, project)
        return None

    return [
        {
            "option": option,
            "converted_unit_price": unit_price(option),
            "last_seen_on": seen.get(option.id),
            "cover_asset_id": covers.get(("product_option", option.id)),
        }
        for option in options
    ]
