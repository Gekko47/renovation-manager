"""Phase 10 budgets: scenario table (4.4), allocations, S02/S03/S05/S15 (ADR 0023)."""

import itertools
from collections.abc import Iterator
from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.accounts.tests.helpers import post
from apps.audit.models import AuditEvent
from apps.budgets import selectors, services
from apps.budgets.models import BudgetAllocation
from apps.decisions.models import Decision
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.projects.models import Membership, Role
from apps.projects.services import project_currency_locked
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user, patch
from apps.purchasing.models import PurchaseOrder, PurchaseOrderLine
from apps.requirements.models import Category, Requirement, Room
from apps.suppliers.models import Supplier

_counter = itertools.count(1)


@pytest.fixture(autouse=True)
def _clear() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


def _setup() -> tuple[Any, Any, Any]:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    return owner, project, client_for(owner)


def _category(project: Any, name: str | None = None) -> Category:
    if name:
        return Category.objects.create(project=project, name=name)
    category = Category.objects.filter(project=project).order_by("sort_order").first()
    assert category is not None
    return category


def _room(project: Any, name: str = "Kitchen") -> Room:
    return Room.objects.create(project=project, name=name, room_type="kitchen")


def _req(
    project: Any,
    category: Any,
    *,
    room: Any = None,
    qty: str = "2",
    est: str | None = None,
    status: str = "to_research",
    name: str = "Units",
    archived: bool = False,
) -> Requirement:
    req = Requirement.objects.create(
        project=project,
        category=category,
        room=room,
        name=name,
        quantity=qty,
        status=status,
        estimated_unit_cost=est,
    )
    if archived:
        Requirement.objects.filter(id=req.id).update(archived_at=timezone.now())
        req.refresh_from_db()
    return req


def _approved(
    project: Any,
    owner: Any,
    req: Requirement,
    *,
    qty: str = "2",
    price: str | None = "10.0000",
    currency: str = "GBP",
    tax_basis: str = "inclusive",
    tax_rate: str | None = "20.00",
    preferred: bool = True,
    exclusive: bool = True,
) -> tuple[ProductOption, Offer, Decision]:
    option = ProductOption.objects.create(
        project=project, requirement=req, name="Option A", status="approved"
    )
    supplier = Supplier.objects.create(project=project, name=f"Supplier {next(_counter)}")
    offer = Offer.objects.create(project=project, option=option, supplier=supplier)
    if price is not None:
        OfferPrice.objects.create(
            project=project,
            offer=offer,
            amount=price,
            currency=currency,
            tax_basis=tax_basis,
            tax_rate=tax_rate,
            captured_on=date(2026, 1, 1),
            created_by=owner,
        )
    if preferred:
        option.preferred_offer = offer
        option.save(update_fields=["preferred_offer", "updated_at"])
    decision = Decision.objects.create(
        project=project,
        requirement=req,
        option=option,
        quantity=qty,
        state="approved",
        is_exclusive=exclusive,
        proposed_by=owner,
        decided_by=owner,
    )
    return option, offer, decision


def _order(
    project: Any,
    owner: Any,
    *,
    status: str,
    lines: list[dict[str, Any]],
    delivery_charge: str = "0",
    actual_total: str | None = None,
) -> PurchaseOrder:
    supplier = lines[0]["offer"].supplier
    order = PurchaseOrder.objects.create(
        project=project,
        supplier=supplier,
        reference=f"PO-{next(_counter):04d}",
        status=status,
        delivery_charge=delivery_charge,
        actual_total=actual_total,
        created_by=owner,
    )
    for line in lines:
        PurchaseOrderLine.objects.create(
            project=project,
            order=order,
            decision=line["decision"],
            requirement=line["requirement"],
            offer=line["offer"],
            quantity=line.get("quantity", "1"),
            unit_price=line.get("unit_price", "10.0000"),
            currency=line.get("currency", "GBP"),
            tax_basis=line.get("tax_basis", "inclusive"),
            tax_rate=line.get("tax_rate", "20.00"),
            product_snapshot={"schema_version": 1},
        )
    return order


def _summary(client: Any, project: Any) -> dict[str, Any]:
    resp = client.get(f"/api/v1/projects/{project.id}/budget/")
    assert resp.status_code == 200, resp.content
    data: dict[str, Any] = resp.json()
    return data


def _alloc_url(project: Any) -> str:
    return f"/api/v1/projects/{project.id}/budget/allocations/"


# --- Scenario table (plan 4.4 / ADR 0023 B1-B5) ---


@pytest.mark.django_db
def test_scenario_estimate_only() -> None:
    owner, project, client = _setup()
    _req(project, _category(project), qty="2", est="10.0000")
    body = _summary(client, project)
    row = body["project"]
    assert row["estimated"] == "20.00"
    assert row["approved"] == "0.00"
    assert row["forecast"] == "20.00"
    assert row["planned"] == "0.00"
    assert row["allocation_id"] is None
    assert row["remaining"] == "-20.00"
    assert body["categories"][0]["estimated"] == "20.00"


@pytest.mark.django_db
def test_scenario_approved_only() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    _approved(project, owner, req, qty="2", price="10.0000")
    row = _summary(client, project)["project"]
    assert row["approved"] == "20.00"
    assert row["estimated"] == "0.00"
    assert row["forecast"] == "20.00"


@pytest.mark.django_db
def test_scenario_partial_order() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    _opt, offer, decision = _approved(project, owner, req, qty="2")
    _order(
        project,
        owner,
        status="ordered",
        lines=[{"decision": decision, "requirement": req, "offer": offer, "quantity": "1"}],
    )
    row = _summary(client, project)["project"]
    assert row["approved"] == "10.00"  # remainder 1 x 10
    assert row["committed"] == "10.00"
    assert row["forecast"] == "20.00"


@pytest.mark.django_db
def test_scenario_full_order() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    _opt, offer, decision = _approved(project, owner, req, qty="2")
    _order(
        project,
        owner,
        status="delivered",
        lines=[{"decision": decision, "requirement": req, "offer": offer, "quantity": "2"}],
    )
    row = _summary(client, project)["project"]
    assert row["approved"] == "0.00"
    assert row["committed"] == "20.00"
    assert row["forecast"] == "20.00"


@pytest.mark.django_db
def test_scenario_actual_override_and_unallocated() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    _opt, offer, decision = _approved(project, owner, req, qty="2")
    _order(
        project,
        owner,
        status="delivered",
        lines=[{"decision": decision, "requirement": req, "offer": offer, "quantity": "2"}],
        actual_total="25.00",
    )
    body = _summary(client, project)
    row = body["project"]
    assert row["committed"] == "20.00"  # computed, never effective (B5)
    assert row["actual"] == "25.00"
    assert row["forecast"] == "25.00"
    assert row["unallocated"] == "5.00"
    cat = body["categories"][0]
    assert cat["actual"] is None
    assert cat["unallocated"] is None
    assert cat["forecast"] == "20.00"
    # Identity: sum(cat forecasts) + unallocated == project forecast.
    cat_sum = sum(Decimal(c["forecast"]) for c in body["categories"])
    assert cat_sum + Decimal(row["unallocated"]) == Decimal(row["forecast"])


@pytest.mark.django_db
def test_scenario_delivery_charge_project_only() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    _opt, offer, decision = _approved(project, owner, req, qty="2")
    _order(
        project,
        owner,
        status="ordered",
        lines=[{"decision": decision, "requirement": req, "offer": offer, "quantity": "2"}],
        delivery_charge="5.00",
    )
    body = _summary(client, project)
    assert body["project"]["committed"] == "25.00"
    assert body["project"]["forecast"] == "25.00"
    assert body["project"]["unallocated"] == "5.00"
    cat = body["categories"][0]
    assert cat["committed"] == "20.00"  # excl delivery (B5)
    assert cat["forecast"] == "20.00"


@pytest.mark.django_db
def test_scenario_mixed_tax_bases() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    _approved(project, owner, req, qty="2", price="10.0000", tax_basis="exclusive")
    row = _summary(client, project)["project"]
    # Project basis inclusive: 2 x 10 ex-tax x 1.20 = 24.00.
    assert row["approved"] == "24.00"


@pytest.mark.django_db
def test_scenario_foreign_currency_not_unpriced() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    _approved(project, owner, req, qty="2", price="10.0000", currency="EUR")
    body = _summary(client, project)
    assert body["project"]["approved"] == "0.00"
    assert body["foreign_currency_prices"] == 1
    assert body["unpriced_requirements"] == 0


@pytest.mark.django_db
def test_scenario_cancelled_requirement_excluded() -> None:
    owner, project, client = _setup()
    _req(project, _category(project), qty="2", est="10.0000", status="cancelled")
    body = _summary(client, project)
    assert body["project"]["forecast"] == "0.00"
    assert body["categories"] == []


@pytest.mark.django_db
def test_scenario_archived_requirement_excluded_incl_delivered() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    _opt, offer, decision = _approved(project, owner, req, qty="2")
    _order(
        project,
        owner,
        status="delivered",
        lines=[{"decision": decision, "requirement": req, "offer": offer, "quantity": "2"}],
        delivery_charge="5.00",
        actual_total="30.00",
    )
    Requirement.objects.filter(id=req.id).update(archived_at=timezone.now())
    body = _summary(client, project)
    row = body["project"]
    assert row["committed"] == "0.00"
    assert row["actual"] == "0.00"
    assert row["forecast"] == "0.00"
    assert row["unallocated"] == "0.00"


@pytest.mark.django_db
def test_scenario_multi_selection() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    req.allow_multiple_selections = True
    req.save(update_fields=["allow_multiple_selections", "updated_at"])
    _approved(project, owner, req, qty="1", price="10.0000", exclusive=False)
    _approved(project, owner, req, qty="1", price="5.0000", exclusive=False)
    row = _summary(client, project)["project"]
    assert row["approved"] == "15.00"


@pytest.mark.django_db
def test_scenario_draft_and_cancelled_orders_ignored() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    _opt, offer, decision = _approved(project, owner, req, qty="2")
    _order(
        project,
        owner,
        status="draft",
        lines=[{"decision": decision, "requirement": req, "offer": offer, "quantity": "2"}],
    )
    _order(
        project,
        owner,
        status="cancelled",
        lines=[{"decision": decision, "requirement": req, "offer": offer, "quantity": "2"}],
    )
    row = _summary(client, project)["project"]
    assert row["approved"] == "20.00"  # draft does not reduce remainder (B2)
    assert row["committed"] == "0.00"
    assert row["forecast"] == "20.00"


@pytest.mark.django_db
def test_scenario_unpriced_approved_no_estimate_fallback() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2", est="99.0000")
    _approved(project, owner, req, qty="2", price=None, preferred=False)
    body = _summary(client, project)
    assert body["project"]["approved"] == "0.00"
    assert body["project"]["estimated"] == "0.00"
    assert body["unpriced_requirements"] == 1


@pytest.mark.django_db
def test_scenario_null_estimate_unpriced() -> None:
    owner, project, client = _setup()
    _req(project, _category(project), qty="2", est=None)
    body = _summary(client, project)
    assert body["project"]["estimated"] == "0.00"
    assert body["unpriced_requirements"] == 1


@pytest.mark.django_db
def test_scenario_no_room_bucket_and_independence() -> None:
    owner, project, client = _setup()
    category = _category(project)
    room = _room(project)
    _req(project, category, room=room, qty="2", est="10.0000", name="In room")
    _req(project, category, room=None, qty="1", est="10.0000", name="No room req")
    BudgetAllocation.objects.create(
        project=project, scope="category", category=category, amount="100.00", updated_by=owner
    )
    BudgetAllocation.objects.create(
        project=project, scope="room", room=room, amount="50.00", updated_by=owner
    )
    body = _summary(client, project)
    cat = body["categories"][0]
    assert cat["planned"] == "100.00"
    assert cat["forecast"] == "30.00"
    rooms = {r["room_id"]: r for r in body["rooms"]}
    assert rooms[str(room.id)]["planned"] == "50.00"
    assert rooms[str(room.id)]["forecast"] == "20.00"
    no_room = rooms[None]
    assert no_room["room_name"] == "No room"
    assert no_room["forecast"] == "10.00"
    assert no_room["planned"] == "0.00"


@pytest.mark.django_db
def test_scenario_contingency_and_planned_zero_no_allocation() -> None:
    owner, project, client = _setup()
    _req(project, _category(project), qty="2", est="10.0000")
    row = _summary(client, project)["project"]
    assert row["planned"] == "0.00"
    assert row["contingency_amount"] == "0.00"
    assert row["remaining_after_contingency"] == "-20.00"
    BudgetAllocation.objects.create(
        project=project,
        scope="project",
        amount="1000.00",
        contingency_amount="100.00",
        updated_by=owner,
    )
    row = _summary(client, project)["project"]
    assert row["planned"] == "1000.00"
    assert row["remaining"] == "980.00"
    assert row["remaining_after_contingency"] == "880.00"


@pytest.mark.django_db
def test_scenario_foreign_committed_line_excluded_and_counted() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    _opt, offer, decision = _approved(project, owner, req, qty="2")
    _order(
        project,
        owner,
        status="ordered",
        lines=[
            {
                "decision": decision,
                "requirement": req,
                "offer": offer,
                "quantity": "2",
                "currency": "EUR",
            }
        ],
    )
    body = _summary(client, project)
    row = body["project"]
    assert row["committed"] == "0.00"
    assert row["approved"] == "0.00"  # ordered qty counts regardless of currency (B2)
    assert row["forecast"] == "0.00"
    assert body["foreign_currency_prices"] == 1
    assert body["unpriced_requirements"] == 0


@pytest.mark.django_db
def test_scenario_partially_delivered_status_committed() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    _opt, offer, decision = _approved(project, owner, req, qty="2")
    _order(
        project,
        owner,
        status="partially_delivered",
        lines=[{"decision": decision, "requirement": req, "offer": offer, "quantity": "1"}],
    )
    row = _summary(client, project)["project"]
    assert row["approved"] == "10.00"
    assert row["committed"] == "10.00"
    assert row["forecast"] == "20.00"


@pytest.mark.django_db
def test_scenario_estimated_rounding_half_up() -> None:
    owner, project, client = _setup()
    # 1 x 2.345 = 2.345 -> 2.35 under ROUND_HALF_UP (not banker's 2.34).
    _req(project, _category(project), qty="1", est="2.3450")
    row = _summary(client, project)["project"]
    assert row["estimated"] == "2.35"
    assert row["forecast"] == "2.35"


@pytest.mark.django_db
def test_scenario_mixed_tax_committed_line() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    _opt, offer, decision = _approved(project, owner, req, qty="2", tax_basis="exclusive")
    _order(
        project,
        owner,
        status="ordered",
        lines=[
            {
                "decision": decision,
                "requirement": req,
                "offer": offer,
                "quantity": "2",
                "tax_basis": "exclusive",
            }
        ],
    )
    row = _summary(client, project)["project"]
    # Project basis inclusive: 2 x 10 ex-tax x 1.20 = 24.00 committed.
    assert row["committed"] == "24.00"
    assert row["forecast"] == "24.00"


@pytest.mark.django_db
def test_scenario_cancelled_requirement_with_delivered_order_excluded() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2", status="cancelled")
    _opt, offer, decision = _approved(project, owner, req, qty="2")
    _order(
        project,
        owner,
        status="delivered",
        lines=[{"decision": decision, "requirement": req, "offer": offer, "quantity": "2"}],
        delivery_charge="5.00",
        actual_total="30.00",
    )
    body = _summary(client, project)
    row = body["project"]
    assert row["committed"] == "0.00"
    assert row["actual"] == "0.00"
    assert row["forecast"] == "0.00"
    assert row["unallocated"] == "0.00"
    assert body["categories"] == []


@pytest.mark.django_db
def test_scenario_actual_plus_delivery_combined_identity() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    _opt, offer, decision = _approved(project, owner, req, qty="2")
    _order(
        project,
        owner,
        status="delivered",
        lines=[{"decision": decision, "requirement": req, "offer": offer, "quantity": "2"}],
        delivery_charge="5.00",
        actual_total="30.00",
    )
    body = _summary(client, project)
    row = body["project"]
    assert row["committed"] == "25.00"  # computed lines 20 + delivery 5
    assert row["actual"] == "30.00"
    assert row["forecast"] == "30.00"
    assert row["unallocated"] == "10.00"  # delivery 5 + (actual 30 - computed 25)
    cat_sum = sum(Decimal(c["forecast"]) for c in body["categories"])
    assert cat_sum + Decimal(row["unallocated"]) == Decimal(row["forecast"])


@pytest.mark.django_db
def test_scenario_per_decision_partial_order_multi_selection() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), qty="2")
    req.allow_multiple_selections = True
    req.save(update_fields=["allow_multiple_selections", "updated_at"])
    _opt_a, offer_a, decision_a = _approved(
        project, owner, req, qty="2", price="10.0000", exclusive=False
    )
    _approved(project, owner, req, qty="1", price="5.0000", exclusive=False)
    _order(
        project,
        owner,
        status="ordered",
        lines=[{"decision": decision_a, "requirement": req, "offer": offer_a, "quantity": "1"}],
    )
    row = _summary(client, project)["project"]
    # A remainder 1x10 + B untouched 1x5 = 15 approved; committed A line 10.
    assert row["approved"] == "15.00"
    assert row["committed"] == "10.00"
    assert row["forecast"] == "25.00"


@pytest.mark.django_db
def test_scenario_mixed_archived_active_order_pinned_attribution() -> None:
    # MAJOR-4 pinned behaviour (ADR 0023 B1/B5 clarification): line figures
    # are universe-filtered, but order-level delivery/actual are attributed
    # in full when the order has >=1 universe line. Identity must hold.
    owner, project, client = _setup()
    active_cat = _category(project)
    archived_cat = Category.objects.create(project=project, name="Archived cat")
    active_req = _req(project, active_cat, qty="1", name="Active")
    archived_req = _req(project, archived_cat, qty="1", name="Archived")
    _opt_a, offer_a, decision_a = _approved(project, owner, active_req, qty="1")
    _opt_b, offer_b, decision_b = _approved(project, owner, archived_req, qty="1")
    _order(
        project,
        owner,
        status="delivered",
        lines=[
            {"decision": decision_a, "requirement": active_req, "offer": offer_a, "quantity": "1"},
            {
                "decision": decision_b,
                "requirement": archived_req,
                "offer": offer_b,
                "quantity": "1",
            },
        ],
        delivery_charge="5.00",
        actual_total="100.00",
    )
    Requirement.objects.filter(id=archived_req.id).update(archived_at=timezone.now())
    body = _summary(client, project)
    row = body["project"]
    # Universe line computed = 10; committed = 10 + full delivery 5.
    assert row["committed"] == "15.00"
    assert row["actual"] == "100.00"
    assert row["forecast"] == "100.00"
    assert row["unallocated"] == "90.00"  # delivery 5 + (actual 100 - computed 15)
    # Archived category contributes no row/figure.
    assert [c["category_name"] for c in body["categories"]] == [active_cat.name]
    assert body["categories"][0]["forecast"] == "10.00"
    cat_sum = sum(Decimal(c["forecast"]) for c in body["categories"])
    assert cat_sum + Decimal(row["unallocated"]) == Decimal(row["forecast"])


# --- Allocation validation / services ---


@pytest.mark.django_db
def test_allocation_create_patch_and_audit_no_notes() -> None:
    owner, project, client = _setup()
    resp = post(
        client,
        _alloc_url(project),
        {
            "scope": "project",
            "amount": "500.00",
            "contingency_amount": "50.00",
            "notes": "secret-note-xyz",
        },
    )
    assert resp.status_code == 201, resp.content
    alloc_id = resp.json()["id"]
    assert resp.json()["updated_by"] == str(owner.id)
    patched = patch(
        client, f"{_alloc_url(project)}{alloc_id}/", {"amount": "600.00"}, format="json"
    )
    assert patched.status_code == 200, patched.content
    assert patched.json()["amount"] == "600.00"
    events = AuditEvent.objects.filter(
        project_id=project.id, event_type="budget.allocation_changed"
    )
    assert events.count() == 2
    for event in events:
        assert "secret-note-xyz" not in str(event.metadata)
        assert "notes" not in event.metadata
    last_event = events.order_by("created_at").last()
    assert last_event is not None
    assert last_event.metadata["old_amount"] == "500.00"


@pytest.mark.django_db
def test_allocation_scope_validation_400() -> None:
    owner, project, client = _setup()
    category = _category(project)
    room = _room(project)
    cases = [
        {"scope": "category", "amount": "10.00"},  # missing category
        {"scope": "category", "category": str(category.id), "room": str(room.id), "amount": "1.00"},
        {"scope": "project", "category": str(category.id), "amount": "1.00"},
        {
            "scope": "category",
            "category": str(category.id),
            "amount": "1.00",
            "contingency_amount": "5.00",
        },
        {"scope": "room", "room": str(room.id), "amount": "1.00", "contingency_amount": "5.00"},
        {"scope": "project", "amount": "-1.00"},
    ]
    for body in cases:
        resp = post(client, _alloc_url(project), body)
        assert resp.status_code == 400, (body, resp.content)


@pytest.mark.django_db
def test_s03_cross_project_and_archived_targets_400() -> None:
    owner, project, client = _setup()
    other_owner = make_user("other@example.com")
    other_project = make_project(other_owner, "Other")
    other_category = _category(other_project)
    resp = post(
        client,
        _alloc_url(project),
        {"scope": "category", "category": str(other_category.id), "amount": "1.00"},
    )
    assert resp.status_code == 400
    archived_category = Category.objects.create(project=project, name="Old")
    Category.objects.filter(id=archived_category.id).update(archived_at=timezone.now())
    resp = post(
        client,
        _alloc_url(project),
        {"scope": "category", "category": str(archived_category.id), "amount": "1.00"},
    )
    assert resp.status_code == 400


@pytest.mark.django_db
def test_allocation_duplicate_and_immutable_scope() -> None:
    owner, project, client = _setup()
    category = _category(project)
    first = post(
        client,
        _alloc_url(project),
        {"scope": "category", "category": str(category.id), "amount": "10.00"},
    )
    assert first.status_code == 201
    dup = post(
        client,
        _alloc_url(project),
        {"scope": "category", "category": str(category.id), "amount": "20.00"},
    )
    assert dup.status_code == 400
    alloc_id = first.json()["id"]
    # MAJOR-1: differing immutable fields via HTTP must be 400, not silently dropped.
    resp = patch(
        client,
        f"{_alloc_url(project)}{alloc_id}/",
        {"scope": "project", "amount": "30.00"},
        format="json",
    )
    assert resp.status_code == 400, resp.content
    alloc = BudgetAllocation.objects.get(id=alloc_id)
    assert alloc.scope == "category"
    assert str(alloc.category_id) == str(category.id)
    assert alloc.room_id is None
    assert str(alloc.amount) == "10.00"
    # Differing category also 400.
    other_category = Category.objects.create(project=project, name="Second category xyz")
    resp = patch(
        client,
        f"{_alloc_url(project)}{alloc_id}/",
        {"category": str(other_category.id)},
        format="json",
    )
    assert resp.status_code == 400, resp.content
    # Differing room also 400, row unchanged.
    room = _room(project)
    resp = patch(
        client,
        f"{_alloc_url(project)}{alloc_id}/",
        {"room": str(room.id)},
        format="json",
    )
    assert resp.status_code == 400, resp.content
    alloc.refresh_from_db()
    assert alloc.scope == "category"
    assert str(alloc.category_id) == str(category.id)
    assert alloc.room_id is None
    assert str(alloc.amount) == "10.00"
    # Same-value PATCH succeeds and leaves scope/category/room unchanged.
    resp = patch(
        client,
        f"{_alloc_url(project)}{alloc_id}/",
        {"scope": "category", "category": str(category.id), "room": None, "amount": "30.00"},
        format="json",
    )
    assert resp.status_code == 200, resp.content
    assert resp.json()["scope"] == "category"
    assert resp.json()["category"] == str(category.id)
    assert resp.json()["room"] is None
    assert resp.json()["amount"] == "30.00"
    # Service-level immutability guard.
    alloc.refresh_from_db()
    with pytest.raises(Exception):  # noqa: B017 - DRF ValidationError
        services.update_allocation(owner, project, alloc, {"scope": "project"})


@pytest.mark.django_db
def test_archived_project_allocation_409() -> None:
    owner, project, client = _setup()
    project.status = "archived"
    project.save(update_fields=["status", "updated_at"])
    resp = post(client, _alloc_url(project), {"scope": "project", "amount": "1.00"})
    assert resp.status_code == 409


@pytest.mark.django_db
def test_currency_lock_after_first_allocation() -> None:
    owner, project, client = _setup()
    assert project_currency_locked(project) is False
    resp = post(client, _alloc_url(project), {"scope": "project", "amount": "1.00"})
    assert resp.status_code == 201
    assert project_currency_locked(project) is True


# --- Access: S02 / S05 / S15 ---


@pytest.mark.django_db
def test_s02_anonymous_and_nonmember_budget() -> None:
    owner, project, client = _setup()
    from apps.projects.tests.helpers import anon_client

    assert anon_client().get(f"/api/v1/projects/{project.id}/budget/").status_code == 401
    outsider = make_user("outsider@example.com", can_create=False)
    assert client_for(outsider).get(f"/api/v1/projects/{project.id}/budget/").status_code == 404


@pytest.mark.django_db
def test_s05_builder_budget_flag_and_notes_redaction() -> None:
    owner, project, client = _setup()
    post(
        client,
        _alloc_url(project),
        {"scope": "project", "amount": "100.00", "notes": "internal only note"},
    )
    denied_user = make_user("denied@example.com", can_create=False)
    add_member(project, denied_user, Role.BUILDER, can_view_budget=False)
    assert client_for(denied_user).get(f"/api/v1/projects/{project.id}/budget/").status_code == 403

    builder = make_user("builder@example.com", can_create=False)
    add_member(project, builder, Role.BUILDER, can_view_budget=True, can_view_prices=False)
    builder_client = client_for(builder)
    resp = builder_client.get(f"/api/v1/projects/{project.id}/budget/")
    assert resp.status_code == 200, resp.content  # budget.view alone suffices (B7)
    allocs = builder_client.get(_alloc_url(project))
    assert allocs.status_code == 200
    assert "notes" not in allocs.json()["results"][0]
    # Editor has budget.view but not budget.manage -> PATCH 403.
    editor = make_user("editor@example.com", can_create=False)
    add_member(project, editor, Role.EDITOR)
    alloc_id = BudgetAllocation.objects.get(project=project).id
    resp = patch(
        client_for(editor),
        f"{_alloc_url(project)}{alloc_id}/",
        {"amount": "1.00"},
        format="json",
    )
    assert resp.status_code == 403


@pytest.mark.django_db
def test_s05_dashboard_budget_block_gated() -> None:
    # MAJOR-3 option (b): dashboard carries no budget block (no double
    # compute); the frontend block fetches the summary endpoint, which
    # remains budget.view-gated.
    owner, project, client = _setup()
    _req(project, _category(project), qty="1", est="10.0000")
    owner_resp = client.get(f"/api/v1/projects/{project.id}/dashboard/")
    assert owner_resp.status_code == 200
    assert "budget" not in owner_resp.json()
    viewer = make_user("viewer@example.com", can_create=False)
    add_member(project, viewer, Role.VIEWER, can_view_budget=False)
    resp = client_for(viewer).get(f"/api/v1/projects/{project.id}/dashboard/")
    assert "budget" not in resp.json()
    assert client_for(viewer).get(f"/api/v1/projects/{project.id}/budget/").status_code == 403


@pytest.mark.django_db
def test_s15_allocation_notes_inert_text() -> None:
    owner, project, client = _setup()
    resp = post(
        client,
        _alloc_url(project),
        {"scope": "project", "amount": "1.00", "notes": "<script>alert(1)</script>"},
    )
    assert resp.status_code == 201
    assert resp.json()["notes"] == "<script>alert(1)</script>"


@pytest.mark.django_db
def test_budget_summary_query_count_bounded() -> None:
    owner, project, client = _setup()
    category = _category(project)
    for i in range(5):
        req = _req(project, category, qty="1", est="10.0000", name=f"Req {i}")
        _approved(project, owner, req, qty="1")
    member = Membership.objects.get(project=project, user=owner)
    with CaptureQueriesContext(connection) as ctx:
        selectors.budget_summary(member, project)
    assert len(ctx.captured_queries) <= 15, len(ctx.captured_queries)


@pytest.mark.django_db
def test_budget_summary_query_count_bounded_with_orders_and_lines() -> None:
    owner, project, client = _setup()
    category = _category(project)
    for i in range(5):
        req = _req(project, category, qty="1", est="10.0000", name=f"Req {i}")
        _opt, offer, decision = _approved(project, owner, req, qty="1")
        _order(
            project,
            owner,
            status="ordered",
            lines=[{"decision": decision, "requirement": req, "offer": offer, "quantity": "1"}],
            delivery_charge="1.00",
        )
    member = Membership.objects.get(project=project, user=owner)
    with CaptureQueriesContext(connection) as ctx:
        selectors.budget_summary(member, project)
    # Same constant bound as the no-orders variant: orders/lines are bulk-fetched.
    assert len(ctx.captured_queries) <= 15, len(ctx.captured_queries)
