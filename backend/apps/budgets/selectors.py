"""Budgets read queries incl. visible_to(member) + budget_summary (ADR 0023).

All money maths is Python Decimal over bulk-fetched rows: never SQL Sum on
money, never float, never N+1. Line totals round once via core.money.
"""

from decimal import Decimal
from typing import Any

from django.db.models import QuerySet, Sum

from apps.budgets.models import BudgetAllocation, BudgetScope
from apps.core.money import line_total, order_totals, quantize_money
from apps.decisions.models import Decision
from apps.products import selectors as product_selectors
from apps.purchasing.models import PurchaseOrder, PurchaseOrderLine
from apps.requirements.models import Category, Requirement, Room

COMMITTED_ORDER_STATUSES = ["ordered", "partially_delivered", "delivered"]
ZERO = Decimal("0.00")


def visible_to(member: Any) -> QuerySet[Any]:
    return (
        BudgetAllocation.objects.filter(project_id=member.project_id)
        .select_related("category", "room", "updated_by")
        .order_by("scope", "created_at")
    )


def _empty_row() -> dict[str, Decimal]:
    return {
        "estimated": ZERO,
        "approved": ZERO,
        "committed_lines": ZERO,
    }


def budget_summary(member: Any, project: Any) -> dict[str, Any]:
    """Server-side budget summary (plan 4.4 table, ADR 0023 B1-B5)."""
    project_id = project.id
    currency = str(project.currency)
    basis = str(project.price_basis)
    default_rate = Decimal(project.default_tax_rate)

    requirements = list(
        Requirement.objects.filter(project_id=project_id, archived_at__isnull=True)
        .exclude(status="cancelled")
        .select_related("category", "room")
        .order_by("created_at")
    )
    req_ids = [r.id for r in requirements]

    categories = {
        c.id: c
        for c in Category.objects.filter(project_id=project_id).order_by("sort_order", "name")
    }
    rooms = {
        r.id: r for r in Room.objects.filter(project_id=project_id).order_by("sort_order", "name")
    }
    allocations = list(BudgetAllocation.objects.filter(project_id=project_id))
    alloc_by_project: BudgetAllocation | None = None
    alloc_by_category: dict[Any, BudgetAllocation] = {}
    alloc_by_room: dict[Any, BudgetAllocation] = {}
    for alloc in allocations:
        if alloc.scope == BudgetScope.PROJECT:
            alloc_by_project = alloc
        elif alloc.scope == BudgetScope.CATEGORY and alloc.category_id is not None:
            alloc_by_category[alloc.category_id] = alloc
        elif alloc.scope == BudgetScope.ROOM and alloc.room_id is not None:
            alloc_by_room[alloc.room_id] = alloc

    # Approved decisions for universe requirements (bulk).
    decisions = (
        list(
            Decision.objects.filter(
                project_id=project_id, state="approved", requirement_id__in=req_ids
            )
            .select_related("option")
            .order_by("created_at")
        )
        if req_ids
        else []
    )
    decisions_by_req: dict[Any, list[Decision]] = {}
    for decision in decisions:
        decisions_by_req.setdefault(decision.requirement_id, []).append(decision)

    # Ordered quantities per decision: committed statuses only (B2, no draft).
    ordered_by_decision: dict[Any, Decimal] = {}
    if decisions:
        rows = (
            PurchaseOrderLine.objects.filter(
                project_id=project_id,
                decision_id__in=[d.id for d in decisions],
                order__status__in=COMMITTED_ORDER_STATUSES,
            )
            .values("decision_id")
            .annotate(total=Sum("quantity"))
        )
        for row in rows:
            ordered_by_decision[row["decision_id"]] = Decimal(row["total"] or 0)

    # Current prices for preferred offers (one bulk helper call).
    preferred_ids = [
        d.option.preferred_offer_id for d in decisions if d.option.preferred_offer_id is not None
    ]
    prices = product_selectors.current_prices_for_offers(preferred_ids)

    # Committed orders + their universe lines (bulk).
    orders = list(
        PurchaseOrder.objects.filter(
            project_id=project_id, status__in=COMMITTED_ORDER_STATUSES
        ).order_by("created_at")
    )
    order_by_id = {o.id: o for o in orders}
    lines: list[PurchaseOrderLine] = []
    if orders and req_ids:
        lines = list(
            PurchaseOrderLine.objects.filter(
                project_id=project_id,
                order_id__in=list(order_by_id.keys()),
                requirement_id__in=req_ids,
            ).order_by("position", "created_at")
        )
    lines_by_order: dict[Any, list[PurchaseOrderLine]] = {}
    lines_by_req: dict[Any, list[PurchaseOrderLine]] = {}
    for line in lines:
        lines_by_order.setdefault(line.order_id, []).append(line)
        lines_by_req.setdefault(line.requirement_id, []).append(line)

    foreign_currency_prices = 0
    unpriced_req_ids: set[Any] = set()

    # Per-requirement portions.
    per_req: dict[Any, dict[str, Decimal]] = {}
    for req in requirements:
        portion = _empty_row()
        req_decisions = decisions_by_req.get(req.id, [])
        req_lines = lines_by_req.get(req.id, [])
        if req_decisions:
            for decision in req_decisions:
                ordered_qty = ordered_by_decision.get(decision.id, Decimal("0"))
                remainder = Decimal(decision.quantity) - ordered_qty
                if remainder <= 0:
                    continue
                price = prices.get(decision.option.preferred_offer_id)
                if price is None:
                    unpriced_req_ids.add(req.id)
                    continue
                if str(price.currency) != currency:
                    foreign_currency_prices += 1
                    continue
                rate = Decimal(price.tax_rate) if price.tax_rate is not None else default_rate
                portion["approved"] += line_total(
                    remainder, Decimal(price.amount), str(price.tax_basis), basis, rate
                )
        elif not req_lines:
            # Estimated only with no approved decision and no ordered lines (B4).
            if req.estimated_unit_cost is None:
                unpriced_req_ids.add(req.id)
            else:
                portion["estimated"] = quantize_money(
                    Decimal(req.quantity) * Decimal(req.estimated_unit_cost)
                )
        # Ordered-lines computed total (foreign lines excluded + counted).
        if req_lines:
            totals = order_totals(
                req_lines,
                project_currency=currency,
                project_basis=basis,
                delivery_charge=Decimal("0"),
                default_tax_rate=default_rate,
            )
            foreign_currency_prices += int(totals["foreign_currency_prices"])
            portion["committed_lines"] = Decimal(totals["subtotal"])
        per_req[req.id] = portion

    # Project committed / actual / forecast-effective / unallocated (B5).
    committed = ZERO
    actual = ZERO
    effective_sum = ZERO
    unallocated = ZERO
    for order_id, order_lines in lines_by_order.items():
        order = order_by_id[order_id]
        totals = order_totals(
            order_lines,
            project_currency=currency,
            project_basis=basis,
            delivery_charge=Decimal(order.delivery_charge or 0),
            actual_total=order.actual_total,
            default_tax_rate=default_rate,
        )
        computed = Decimal(totals["computed_total"])
        committed += computed
        unallocated += Decimal(order.delivery_charge or 0)
        if order.actual_total is not None:
            actual += Decimal(order.actual_total)
            effective_sum += Decimal(order.actual_total)
            unallocated += Decimal(order.actual_total) - computed
        else:
            effective_sum += computed

    total_estimated = sum((r["estimated"] for r in per_req.values()), ZERO)
    total_approved = sum((r["approved"] for r in per_req.values()), ZERO)
    project_forecast = quantize_money(total_estimated + total_approved + effective_sum)

    planned = Decimal(alloc_by_project.amount) if alloc_by_project else ZERO
    contingency = Decimal(alloc_by_project.contingency_amount) if alloc_by_project else ZERO
    project_row: dict[str, Any] = {
        "scope": BudgetScope.PROJECT,
        "category_id": None,
        "category_name": None,
        "room_id": None,
        "room_name": None,
        "allocation_id": alloc_by_project.id if alloc_by_project else None,
        "planned": quantize_money(planned),
        "estimated": quantize_money(total_estimated),
        "approved": quantize_money(total_approved),
        "committed": quantize_money(committed),
        "actual": quantize_money(actual),
        "forecast": project_forecast,
        "remaining": quantize_money(planned - project_forecast),
        "remaining_after_contingency": quantize_money(planned - contingency - project_forecast),
        "contingency_amount": quantize_money(contingency),
        "unallocated": quantize_money(unallocated),
    }

    def _scope_rows(kind: str) -> list[dict[str, Any]]:
        # Aggregate per-requirement portions by category / room (None = No room).
        agg: dict[Any, dict[str, Decimal]] = {}
        for req in requirements:
            key = req.category_id if kind == "category" else req.room_id
            bucket = agg.setdefault(key, _empty_row())
            portion = per_req[req.id]
            bucket["estimated"] += portion["estimated"]
            bucket["approved"] += portion["approved"]
            bucket["committed_lines"] += portion["committed_lines"]
        keys: set[Any] = set(agg.keys())
        if kind == "category":
            keys.update(alloc_by_category.keys())
        else:
            keys.update(alloc_by_room.keys())
        rows: list[dict[str, Any]] = []
        for key in keys:
            bucket = agg.get(key, _empty_row())
            alloc = alloc_by_category.get(key) if kind == "category" else alloc_by_room.get(key)
            forecast = quantize_money(
                bucket["estimated"] + bucket["approved"] + bucket["committed_lines"]
            )
            has_figure = bool(
                bucket["estimated"] or bucket["approved"] or bucket["committed_lines"] or forecast
            )
            if alloc is None and not has_figure:
                continue
            planned_amt = Decimal(alloc.amount) if alloc else ZERO
            if kind == "category":
                name = categories[key].name if key in categories else None
                row: dict[str, Any] = {
                    "scope": BudgetScope.CATEGORY,
                    "category_id": key,
                    "category_name": name,
                    "room_id": None,
                    "room_name": None,
                }
            else:
                row = {
                    "scope": BudgetScope.ROOM,
                    "category_id": None,
                    "category_name": None,
                    "room_id": key,
                    "room_name": rooms[key].name if key in rooms else "No room",
                }
            row.update(
                {
                    "allocation_id": alloc.id if alloc else None,
                    "planned": quantize_money(planned_amt),
                    "estimated": quantize_money(bucket["estimated"]),
                    "approved": quantize_money(bucket["approved"]),
                    "committed": quantize_money(bucket["committed_lines"]),
                    "actual": None,
                    "forecast": forecast,
                    "remaining": quantize_money(planned_amt - forecast),
                    "remaining_after_contingency": None,
                    "contingency_amount": ZERO,
                    "unallocated": None,
                }
            )
            rows.append(row)
        if kind == "category":
            rows.sort(
                key=lambda r: (
                    categories[r["category_id"]].sort_order
                    if r["category_id"] in categories
                    else 0,
                    r["category_name"] or "",
                )
            )
        else:
            rows.sort(
                key=lambda r: (
                    r["room_id"] is None,
                    rooms[r["room_id"]].sort_order if r["room_id"] in rooms else 0,
                    r["room_name"] or "",
                )
            )
        return rows

    return {
        "currency": currency,
        "price_basis": basis,
        "unpriced_requirements": len(unpriced_req_ids),
        "foreign_currency_prices": foreign_currency_prices,
        "project": project_row,
        "categories": _scope_rows("category"),
        "rooms": _scope_rows("room"),
    }
