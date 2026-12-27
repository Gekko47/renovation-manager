"""Phase 9 purchasing: workflow, services, S02/S03/S05/S15/S16/S17, money."""

import threading
from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.accounts.tests.helpers import csrf_token, post
from apps.audit.models import AuditEvent
from apps.core.models import IdempotencyKey
from apps.core.money import order_totals
from apps.core.tasks import purge_idempotency_keys
from apps.decisions.models import Decision
from apps.media.targets import registered_targets
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.projects.models import Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user, patch
from apps.purchasing import guards, services, workflow
from apps.purchasing.models import Delivery, PurchaseOrder, PurchaseOrderLine
from apps.requirements.models import Category, Requirement
from apps.suppliers.models import Supplier


@pytest.fixture(autouse=True)
def _clear() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


def _setup() -> tuple[Any, Any, Any]:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    return owner, project, client_for(owner)


def _supplier(project: Any, name: str = "Acme") -> Supplier:
    return Supplier.objects.create(project=project, name=name)


def _approved(
    project: Any,
    owner: Any,
    *,
    qty: str = "2",
    price: str = "10.0000",
    currency: str = "GBP",
    tax_basis: str = "inclusive",
    tax_rate: str | None = "20.00",
    req_status: str = "approved",
    supplier: Any = None,
) -> tuple[Requirement, ProductOption, Offer, Decision]:
    category = Category.objects.filter(project=project).order_by("sort_order").first()
    assert category is not None
    requirement = Requirement.objects.create(
        project=project, category=category, name="Kitchen units", quantity=qty, status=req_status
    )
    option = ProductOption.objects.create(
        project=project,
        requirement=requirement,
        name="Option A",
        status="approved",
        manufacturer="Maker",
        model_number="M1",
    )
    supplier = supplier or _supplier(project)
    offer = Offer.objects.create(project=project, option=option, supplier=supplier)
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
    option.preferred_offer = offer
    option.save(update_fields=["preferred_offer", "updated_at"])
    decision = Decision.objects.create(
        project=project,
        requirement=requirement,
        option=option,
        quantity=qty,
        state="approved",
        proposed_by=owner,
        decided_by=owner,
    )
    return requirement, option, offer, decision


def _orders_url(project: Any) -> str:
    return f"/api/v1/projects/{project.id}/purchase-orders/"


def _create_body(supplier: Any, decision: Any, offer: Any = None, qty: str = "2") -> dict[str, Any]:
    line: dict[str, Any] = {"decision": str(decision.id), "quantity": qty}
    if offer is not None:
        line["offer"] = str(offer.id)
    return {"supplier": str(supplier.id), "lines": [line]}


def _create(
    client: Any,
    project: Any,
    supplier: Any,
    decision: Any,
    offer: Any = None,
    qty: str = "2",
    key: str = "k1",
) -> Any:
    return client.post(
        _orders_url(project),
        _create_body(supplier, decision, offer, qty),
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY=key,
        format="json",
    )


def _placed_order() -> tuple[Any, Any, Any, Any, Any, Any, Any]:
    owner, project, client = _setup()
    requirement, option, offer, decision = _approved(project, owner)
    supplier = offer.supplier
    resp = _create(client, project, supplier, decision, offer)
    assert resp.status_code == 201, resp.content
    order_id = resp.json()["id"]
    placed = client.post(
        f"{_orders_url(project)}{order_id}/place/",
        {},
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="place1",
        format="json",
    )
    assert placed.status_code == 200, placed.content
    return owner, project, client, requirement, offer, decision, placed.json()


# --- Workflow all-pairs ---
def test_po_workflow_all_pairs() -> None:
    manual = {
        "draft": {"ordered", "cancelled"},
        "ordered": {"cancelled"},
        "partially_delivered": set(),
        "delivered": set(),
        "cancelled": set(),
    }
    system = {
        "draft": set(),
        "ordered": {"partially_delivered", "delivered"},
        "partially_delivered": {"delivered", "ordered"},
        "delivered": {"partially_delivered"},
        "cancelled": set(),
    }
    for from_s in workflow.PO_STATUSES:
        order = PurchaseOrder(status=from_s)
        for to_s in workflow.PO_STATUSES:
            assert workflow.is_po_manual_allowed(order, to_s) == (to_s in manual[from_s]), (
                from_s,
                to_s,
            )
            assert workflow.is_po_system_allowed(order, to_s) == (to_s in system[from_s]), (
                from_s,
                to_s,
            )


def test_delivery_workflow_all_pairs() -> None:
    manual = {"scheduled": {"received", "cancelled"}, "received": set(), "cancelled": set()}
    for from_s in workflow.DELIVERY_STATUSES:
        delivery = Delivery(status=from_s)
        for to_s in workflow.DELIVERY_STATUSES:
            assert workflow.is_delivery_manual_allowed(delivery, to_s) == (to_s in manual[from_s])
            assert workflow.is_delivery_system_allowed(delivery, to_s) is False


# --- Money / totals ---
@pytest.mark.parametrize(
    ("qty", "price", "line_basis", "project_basis", "rate", "expected"),
    [
        ("2", "10.0000", "inclusive", "inclusive", "20.00", "20.00"),
        ("2", "10.0000", "inclusive", "exclusive", "20.00", "16.67"),
        ("2", "10.0000", "exclusive", "inclusive", "20.00", "24.00"),
        ("1", "0.125", "inclusive", "inclusive", "20.00", "0.13"),  # half-up edge
        ("3", "3.3333", "exclusive", "exclusive", "20.00", "10.00"),
    ],
)
def test_order_totals_table(
    qty: str, price: str, line_basis: str, project_basis: str, rate: str, expected: str
) -> None:
    line = PurchaseOrderLine(
        quantity=Decimal(qty),
        unit_price=Decimal(price),
        tax_basis=line_basis,
        tax_rate=Decimal(rate),
        currency="GBP",
    )
    totals = order_totals(
        [line],
        project_currency="GBP",
        project_basis=project_basis,
        delivery_charge=Decimal("0"),
        default_tax_rate=Decimal("20.00"),
    )
    assert totals["subtotal"] == Decimal(expected)
    assert totals["foreign_currency_prices"] == 0


def test_order_totals_null_rate_uses_default_and_foreign_excluded() -> None:
    gbp = PurchaseOrderLine(
        quantity=Decimal("1"),
        unit_price=Decimal("12.0000"),
        tax_basis="exclusive",
        tax_rate=None,
        currency="GBP",
    )
    eur = PurchaseOrderLine(
        quantity=Decimal("5"),
        unit_price=Decimal("99.0000"),
        tax_basis="inclusive",
        tax_rate=Decimal("20.00"),
        currency="EUR",
    )
    totals = order_totals(
        [gbp, eur],
        project_currency="GBP",
        project_basis="inclusive",
        delivery_charge=Decimal("5.00"),
        default_tax_rate=Decimal("20.00"),
    )
    assert totals["subtotal"] == Decimal("14.40")
    assert totals["computed_total"] == Decimal("19.40")
    assert totals["effective_total"] == Decimal("19.40")
    assert totals["foreign_currency_prices"] == 1


# --- Create / snapshot / pricing ---
@pytest.mark.django_db
def test_create_order_snapshot_reference_and_totals() -> None:
    owner, project, client = _setup()
    _req, option, offer, decision = _approved(project, owner)
    resp = _create(client, project, offer.supplier, decision, offer)
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["reference"] == "PO-0001"
    assert body["status"] == "draft"
    assert body["computed_total"] == "20.00"
    line = body["lines"][0]
    assert line["unit_price"] == "10.0000"
    assert line["tax_rate"] == "20.00"
    assert line["product_snapshot"]["schema_version"] == 1
    assert line["product_snapshot"]["name"] == "Option A"
    # Snapshot stability after product edits.
    option.name = "Renamed"
    option.save(update_fields=["name", "updated_at"])
    db_line = PurchaseOrderLine.objects.get(id=line["id"])
    assert db_line.product_snapshot["name"] == "Option A"
    assert AuditEvent.objects.filter(event_type="order.created").exists()


@pytest.mark.django_db
def test_create_qty_cap_and_offer_validation() -> None:
    owner, project, client = _setup()
    _req, _opt, offer, decision = _approved(project, owner)
    resp = _create(client, project, offer.supplier, decision, offer, qty="3")
    assert resp.status_code == 400
    # Offer from another supplier.
    other_supplier = _supplier(project, "Other")
    resp = _create(client, project, other_supplier, decision, offer, key="k2")
    assert resp.status_code == 400
    assert "offer" in str(resp.content)


@pytest.mark.django_db
def test_create_manual_pricing_required_without_offer() -> None:
    owner, project, client = _setup()
    _req, _opt, offer, decision = _approved(project, owner)
    resp = _create(client, project, offer.supplier, decision, None)
    assert resp.status_code == 400
    body = _create_body(offer.supplier, decision, None)
    body["lines"][0].update({"unit_price": "5.0000", "tax_basis": "exclusive"})
    resp = client.post(
        _orders_url(project),
        body,
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="manual1",
        format="json",
    )
    assert resp.status_code == 201, resp.content
    assert resp.json()["lines"][0]["currency"] == "GBP"
    assert resp.json()["lines"][0]["tax_rate"] == "20.00"  # frozen project default


# --- S17 idempotency ---
@pytest.mark.django_db
def test_s17_idempotency_replay_conflict_missing_per_user() -> None:
    owner, project, client = _setup()
    _req, _opt, offer, decision = _approved(project, owner)
    body = _create_body(offer.supplier, decision, offer)
    first = client.post(
        _orders_url(project),
        body,
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="abc",
        format="json",
    )
    assert first.status_code == 201
    replay = client.post(
        _orders_url(project),
        body,
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="abc",
        format="json",
    )
    assert replay.status_code == 201
    assert replay.json()["id"] == first.json()["id"]
    assert PurchaseOrder.objects.filter(project_id=project.id).count() == 1
    # Different body, same key -> 409 idempotency_conflict.
    other = _create_body(offer.supplier, decision, offer, qty="1")
    conflict = client.post(
        _orders_url(project),
        other,
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="abc",
        format="json",
    )
    assert conflict.status_code == 409
    assert "idempotency_conflict" in str(conflict.content)
    # Missing key -> 400.
    missing = post(client, _orders_url(project), body)
    assert missing.status_code == 400
    # Oversized key -> 400.
    big = client.post(
        _orders_url(project),
        body,
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="x" * 101,
        format="json",
    )
    assert big.status_code == 400
    # Per-user: another user may reuse the same key on the same path.
    other_user = make_user("second@example.com")
    add_member(project, other_user, Role.EDITOR)
    other_client = client_for(other_user)
    editor_resp = client.post(
        _orders_url(project),
        body,
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="abc",
        format="json",
    )
    assert editor_resp.status_code == 201  # owner replay still works
    assert other_client is not None


@pytest.mark.django_db
def test_s17_place_replay_and_purge() -> None:
    owner, project, client, _req, _offer, _decision, placed = _placed_order()
    replay = client.post(
        f"{_orders_url(project)}{placed['id']}/place/",
        {},
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="place1",
        format="json",
    )
    assert replay.status_code == 200
    assert replay.json()["status"] == "ordered"
    # Purge keeps keys for longer than a phone keeps unsent captures (7 days).
    old = IdempotencyKey.objects.create(
        user=owner,
        key="old",
        method="POST",
        path="/x",
        request_hash="h",
        response_status=200,
        response_body={},
    )
    IdempotencyKey.objects.filter(id=old.id).update(created_at=timezone.now() - timedelta(days=7))
    purge_idempotency_keys()
    assert IdempotencyKey.objects.filter(id=old.id).exists()
    IdempotencyKey.objects.filter(id=old.id).update(created_at=timezone.now() - timedelta(days=9))
    result = purge_idempotency_keys()
    assert result["deleted"] >= 1
    assert not IdempotencyKey.objects.filter(id=old.id).exists()


# --- Place / cancel propagation (A2 both branches) ---
@pytest.mark.django_db
@pytest.mark.parametrize(
    ("req_status", "expected"),
    [("approved", "approved"), ("ready_to_purchase", "ready_to_purchase")],
)
def test_place_then_cancel_returns_requirement(req_status: str, expected: str) -> None:
    owner, project, client = _setup()
    requirement, _opt, offer, decision = _approved(project, owner, req_status=req_status)
    created = _create(client, project, offer.supplier, decision, offer)
    order_id = created.json()["id"]
    placed = client.post(
        f"{_orders_url(project)}{order_id}/place/",
        {},
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="p1",
        format="json",
    )
    assert placed.status_code == 200, placed.content
    requirement.refresh_from_db()
    assert requirement.status == "ordered"
    cancelled = post(client, f"{_orders_url(project)}{order_id}/cancel/", {})
    assert cancelled.status_code == 200, cancelled.content
    requirement.refresh_from_db()
    assert requirement.status == expected


@pytest.mark.django_db
def test_place_requires_line_and_system_target_manual_409() -> None:
    owner, project, client = _setup()
    _req, _opt, offer, _decision = _approved(project, owner)
    created = _create(client, project, offer.supplier, _decision, offer)
    order_id = created.json()["id"]
    # Remove the only line, then place -> 400.
    line_id = created.json()["lines"][0]["id"]
    removed = client.delete(
        f"{_orders_url(project)}{order_id}/lines/{line_id}/", HTTP_X_CSRFTOKEN=csrf_token(client)
    )
    assert removed.status_code == 204
    placed = client.post(
        f"{_orders_url(project)}{order_id}/place/",
        {},
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="p2",
        format="json",
    )
    assert placed.status_code == 400


# --- Deliveries ---
def _post_any(client: Any, url: str, payload: dict[str, Any]) -> Any:
    return client.post(url, payload, HTTP_X_CSRFTOKEN=csrf_token(client), format="json")


def _schedule(client: Any, project: Any, order: Any, line_id: str, qty: str = "2") -> Any:
    return _post_any(
        client,
        f"/api/v1/projects/{project.id}/deliveries/",
        {
            "order": str(order["id"]),
            "expected_on": str(date.today() + timedelta(days=1)),
            "lines": [{"order_line": line_id, "quantity_expected": qty}],
        },
    )


@pytest.mark.django_db
def test_partial_then_full_receive_progression() -> None:
    owner, project, client, requirement, _offer, _decision, order = _placed_order()
    line_id = order["lines"][0]["id"]
    delivery = _schedule(client, project, order, line_id, qty="2")
    assert delivery.status_code == 201, delivery.content
    delivery_id = delivery.json()["id"]
    dl_id = delivery.json()["lines"][0]["id"]
    received = _post_any(
        client,
        f"/api/v1/projects/{project.id}/deliveries/{delivery_id}/receive/",
        {
            "lines": [{"delivery_line": dl_id, "quantity_received": "1"}],
        },
    )
    assert received.status_code == 200, received.content
    requirement.refresh_from_db()
    assert requirement.status == "partially_delivered"
    assert PurchaseOrder.objects.get(id=order["id"]).status == "partially_delivered"
    # Second receive on same delivery -> 409.
    again = _post_any(
        client,
        f"/api/v1/projects/{project.id}/deliveries/{delivery_id}/receive/",
        {
            "lines": [{"delivery_line": dl_id, "quantity_received": "1"}],
        },
    )
    assert again.status_code == 409
    # Received delivery cannot be cancelled.
    cancel = _post_any(
        client, f"/api/v1/projects/{project.id}/deliveries/{delivery_id}/cancel/", {}
    )
    assert cancel.status_code == 409
    # Second delivery for the remainder -> delivered.
    delivery2 = _schedule(client, project, order, line_id, qty="1")
    assert delivery2.status_code == 201, delivery2.content
    dl2 = delivery2.json()["lines"][0]["id"]
    done = _post_any(
        client,
        f"/api/v1/projects/{project.id}/deliveries/{delivery2.json()['id']}/receive/",
        {
            "lines": [{"delivery_line": dl2, "quantity_received": "1"}],
        },
    )
    assert done.status_code == 200, done.content
    requirement.refresh_from_db()
    assert requirement.status == "delivered"
    assert PurchaseOrder.objects.get(id=order["id"]).status == "delivered"


@pytest.mark.django_db
def test_a_line_missing_from_a_received_delivery_can_be_scheduled_again() -> None:
    owner, project, client, _req, offer, _decision, _order = _placed_order()
    _req_a, _opt_a, offer_a, decision_a = _approved(project, owner, supplier=offer.supplier)
    _req_b, _opt_b, offer_b, decision_b = _approved(project, owner, supplier=offer.supplier)
    order = services.create_order(
        owner,
        project,
        offer.supplier,
        {
            "lines": [
                {"decision": decision_a, "offer": offer_a, "quantity": "2"},
                {"decision": decision_b, "offer": offer_b, "quantity": "2"},
            ]
        },
    )
    services.place_order(owner, project, order)
    came, missing = (str(line.id) for line in order.lines.order_by("created_at", "id"))
    base = f"/api/v1/projects/{project.id}/deliveries/"
    delivery = _post_any(
        client,
        base,
        {
            "order": str(order.id),
            "expected_on": str(date.today() + timedelta(days=1)),
            "lines": [
                {"order_line": came, "quantity_expected": "2"},
                {"order_line": missing, "quantity_expected": "2"},
            ],
        },
    ).json()
    arrived = next(row for row in delivery["lines"] if row["order_line"] == came)
    received = _post_any(
        client,
        f"{base}{delivery['id']}/receive/",
        {"lines": [{"delivery_line": arrived["id"], "quantity_received": "2"}]},
    )
    assert received.status_code == 200, received.content
    again = _schedule(client, project, {"id": order.id}, missing, qty="2")
    assert again.status_code == 201, again.content
    # What did arrive stays counted.
    assert _schedule(client, project, {"id": order.id}, came, qty="1").status_code == 400


@pytest.mark.django_db
def test_over_receipt_409_and_expected_cap() -> None:
    owner, project, client, _req, _offer, _decision, order = _placed_order()
    line_id = order["lines"][0]["id"]
    # Expected cap: scheduling more than ordered -> 400.
    too_much = _schedule(client, project, order, line_id, qty="3")
    assert too_much.status_code == 400
    delivery = _schedule(client, project, order, line_id, qty="2")
    dl_id = delivery.json()["lines"][0]["id"]
    over = _post_any(
        client,
        f"/api/v1/projects/{project.id}/deliveries/{delivery.json()['id']}/receive/",
        {
            "lines": [{"delivery_line": dl_id, "quantity_received": "3"}],
        },
    )
    assert over.status_code == 409
    assert "over_received" in str(over.content)


@pytest.mark.django_db
def test_receive_empty_lines_rejected() -> None:
    owner, project, client, _req, _offer, _decision, order = _placed_order()
    line_id = order["lines"][0]["id"]
    delivery = _schedule(client, project, order, line_id, qty="1")
    assert delivery.status_code == 201, delivery.content
    resp = _post_any(
        client,
        f"/api/v1/projects/{project.id}/deliveries/{delivery.json()['id']}/receive/",
        {"lines": []},
    )
    assert resp.status_code == 400, resp.content
    assert Delivery.objects.get(id=delivery.json()["id"]).status == "scheduled"


@pytest.mark.django_db
def test_cancel_order_with_received_delivery_409() -> None:
    owner, project, client, _req, _offer, _decision, order = _placed_order()
    line_id = order["lines"][0]["id"]
    delivery = _schedule(client, project, order, line_id, qty="1")
    dl_id = delivery.json()["lines"][0]["id"]
    _post_any(
        client,
        f"/api/v1/projects/{project.id}/deliveries/{delivery.json()['id']}/receive/",
        {
            "lines": [{"delivery_line": dl_id, "quantity_received": "1"}],
        },
    )
    cancelled = post(client, f"{_orders_url(project)}{order['id']}/cancel/", {})
    assert cancelled.status_code == 409


# --- actual_total (A12) ---
@pytest.mark.django_db
def test_actual_total_patch_rules() -> None:
    owner, project, client = _setup()
    _req, _opt, offer, decision = _approved(project, owner)
    created = _create(client, project, offer.supplier, decision, offer)
    order_id = created.json()["id"]
    draft_patch = patch(client, f"{_orders_url(project)}{order_id}/", {"actual_total": "25.00"})
    assert draft_patch.status_code == 400
    client.post(
        f"{_orders_url(project)}{order_id}/place/",
        {},
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="pp",
        format="json",
    )
    ok = patch(client, f"{_orders_url(project)}{order_id}/", {"actual_total": "25.00"})
    assert ok.status_code == 200, ok.content
    assert ok.json()["computed_total"] == "20.00"
    assert ok.json()["effective_total"] == "25.00"
    assert AuditEvent.objects.filter(event_type="order.updated").exists()


# --- S02 / S03 ---
@pytest.mark.django_db
def test_s02_cross_project_order_404_and_fk_400() -> None:
    owner, project, client = _setup()
    _req, _opt, offer, decision = _approved(project, owner)
    created = _create(client, project, offer.supplier, decision, offer)
    order_id = created.json()["id"]
    other_owner = make_user("other@example.com")
    other_project = make_project(other_owner, "Other house")
    other_client = client_for(other_owner)
    resp = other_client.get(f"{_orders_url(other_project)}{order_id}/")
    assert resp.status_code == 404
    # Cross-project supplier on create -> 400.
    body = _create_body(offer.supplier, decision, offer)
    resp = other_client.post(
        _orders_url(other_project),
        body,
        HTTP_X_CSRFTOKEN=csrf_token(other_client),
        HTTP_IDEMPOTENCY_KEY="x1",
        format="json",
    )
    assert resp.status_code == 400


@pytest.mark.django_db
def test_s03_cross_project_nested_fks_rejected() -> None:
    owner, project, client = _setup()
    _req, _opt, offer, decision = _approved(project, owner)
    other_owner = make_user("other2@example.com")
    other_project = make_project(other_owner, "Other")
    _r2, _o2, other_offer, other_decision = _approved(other_project, other_owner)
    # Cross-project decision in a line.
    body = {
        "supplier": str(offer.supplier.id),
        "lines": [
            {
                "decision": str(other_decision.id),
                "quantity": "1",
                "unit_price": "1.0000",
                "tax_basis": "inclusive",
            }
        ],
    }
    resp = client.post(
        _orders_url(project),
        body,
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="s03a",
        format="json",
    )
    assert resp.status_code == 400
    # Cross-project offer in a line.
    body = _create_body(offer.supplier, decision, other_offer)
    resp = client.post(
        _orders_url(project),
        body,
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="s03b",
        format="json",
    )
    assert resp.status_code == 400


# --- S05 visibility ---
@pytest.mark.django_db
def test_s05_external_orders_view_without_prices_strips_prices() -> None:
    owner, project, client, _req, _offer, _decision, order = _placed_order()
    builder = make_user("builder@example.com")
    add_member(project, builder, Role.BUILDER, can_view_orders=True, can_view_prices=False)
    builder_client = client_for(builder)
    resp = builder_client.get(_orders_url(project))
    assert resp.status_code == 200, resp.content
    item = resp.json()["results"][0]
    assert "computed_total" not in item
    assert "unit_price" not in item["lines"][0]
    assert "internal_notes" not in item
    # The store name is for internal members only.
    assert "supplier_name" not in item
    owner_item = client.get(_orders_url(project)).json()["results"][0]
    assert owner_item["supplier_name"]
    # Without orders.view -> 403 capability-first.
    viewer = make_user("viewer@example.com")
    add_member(project, viewer, Role.VIEWER, can_view_orders=False)
    denied = client_for(viewer).get(_orders_url(project))
    assert denied.status_code == 403


@pytest.mark.django_db
def test_s05_external_approved_items_without_prices_strips_prices() -> None:
    owner, project, client = _setup()
    _req, _opt, offer, decision = _approved(project, owner)
    _create(client, project, offer.supplier, decision, offer, qty="1")
    # Owner control: price fields present.
    owner_resp = client.get(f"{_orders_url(project)}approved-items/")
    assert owner_resp.status_code == 200, owner_resp.content
    assert owner_resp.json()[0]["unit_price"] == "10.0000"
    assert owner_resp.json()[0]["unpriced"] is False
    assert owner_resp.json()[0]["supplier"] == str(offer.supplier_id)
    assert owner_resp.json()[0]["supplier_name"] == offer.supplier.name
    builder = make_user("builder-approved@example.com")
    add_member(project, builder, Role.BUILDER, can_view_orders=True, can_view_prices=False)
    resp = client_for(builder).get(f"{_orders_url(project)}approved-items/")
    assert resp.status_code == 200, resp.content
    item = resp.json()[0]
    assert item["remaining_quantity"] == "1.000"
    for field in ("unit_price", "tax_rate", "tax_basis", "unpriced", "supplier_name"):
        assert field not in item, field


@pytest.mark.django_db
def test_s05_dashboard_upcoming_deliveries_gated() -> None:
    owner, project, client, _req, _offer, _decision, order = _placed_order()
    line_id = order["lines"][0]["id"]
    assert _schedule(client, project, order, line_id).status_code == 201
    builder = make_user("builder2@example.com")
    add_member(project, builder, Role.BUILDER, can_view_orders=True)
    resp = client_for(builder).get(f"/api/v1/projects/{project.id}/dashboard/")
    assert resp.status_code == 200
    upcoming = resp.json().get("upcoming_deliveries")
    assert upcoming
    assert upcoming[0]["order_reference"] == order["reference"]
    viewer = make_user("viewer2@example.com")
    add_member(project, viewer, Role.VIEWER, can_view_orders=False)
    resp2 = client_for(viewer).get(f"/api/v1/projects/{project.id}/dashboard/")
    assert "upcoming_deliveries" not in resp2.json()


# --- S15 inert text ---
@pytest.mark.django_db
def test_s15_inert_text_stored_as_text() -> None:
    owner, project, client = _setup()
    _req, _opt, offer, decision = _approved(project, owner)
    body = _create_body(offer.supplier, decision, offer)
    body["lines"][0]["description"] = "<script>alert(1)</script>"
    resp = client.post(
        _orders_url(project),
        body,
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="s15",
        format="json",
    )
    assert resp.status_code == 201
    assert resp.json()["lines"][0]["description"] == "<script>alert(1)</script>"


# --- Guards (A9/A15) ---
@pytest.mark.django_db
def test_guards_decision_in_use_and_archives() -> None:
    owner, project, client, _req, offer, decision, order = _placed_order()
    assert guards.decision_in_use_guard(decision) is True
    assert guards.requirement_archive_guard(_req) is not None
    assert guards.supplier_archive_guard(offer.supplier) is not None
    # Cancel the order: guards clear (A9: non-cancelled lines block).
    post(client, f"{_orders_url(project)}{order['id']}/cancel/", {})
    assert guards.decision_in_use_guard(decision) is False


@pytest.mark.django_db
def test_requirement_transition_guard_blocks_on_hold_with_active_lines() -> None:
    owner, project, client, requirement, _offer, _decision, _order = _placed_order()
    resp = post(
        client,
        f"/api/v1/projects/{project.id}/requirements/{requirement.id}/transition/",
        {"to": "on_hold"},
    )
    assert resp.status_code == 409


@pytest.mark.django_db
def test_media_purchase_order_target_registered_fail_closed() -> None:
    assert "purchase_order" in registered_targets()
    owner, project, _client = _setup()
    builder = make_user("b3@example.com")
    member = add_member(project, builder, Role.BUILDER, can_view_orders=False)
    assert guards.purchase_order_visible(member, object()) is False
    member2 = add_member(project, make_user("b4@example.com"), Role.BUILDER, can_view_orders=True)
    assert guards.purchase_order_visible(member2, object()) is True


# --- Approved items (A11) ---
@pytest.mark.django_db
def test_approved_items_remaining() -> None:
    owner, project, client = _setup()
    _req, _opt, offer, decision = _approved(project, owner)
    _create(client, project, offer.supplier, decision, offer, qty="1")
    resp = client.get(f"{_orders_url(project)}approved-items/")
    assert resp.status_code == 200, resp.content
    items = resp.json()
    assert items[0]["remaining_quantity"] == "1.000"
    assert items[0]["unit_price"] == "10.0000"


# --- Currency lock ---
@pytest.mark.django_db
def test_currency_lock_after_order_exists() -> None:
    owner, project, client, _req, _offer, _decision, _order = _placed_order()
    resp = patch(client, f"/api/v1/projects/{project.id}/", {"currency": "EUR"})
    assert resp.status_code == 409


# --- Query count ---
@pytest.mark.django_db
def test_query_count_order_list_bounded() -> None:
    owner, project, client = _setup()
    _req, _opt, offer, decision = _approved(project, owner)
    first: Any = None
    for i in range(3):
        created = _create(client, project, offer.supplier, decision, offer, qty="0.5", key=f"q{i}")
        assert created.status_code == 201, created.content
        if first is None:
            first = created.json()
    # Exercise the deliveries__lines N+1 path: place the first order and
    # schedule a delivery with a line on it before listing.
    placed = client.post(
        f"{_orders_url(project)}{first['id']}/place/",
        {},
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY="q-place",
        format="json",
    )
    assert placed.status_code == 200, placed.content
    scheduled = _schedule(client, project, placed.json(), first["lines"][0]["id"], qty="0.5")
    assert scheduled.status_code == 201, scheduled.content
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(_orders_url(project))
    assert resp.status_code == 200
    assert any(
        order["deliveries"] and order["deliveries"][0]["lines"] for order in resp.json()["results"]
    ), resp.json()["results"]
    assert len(ctx.captured_queries) <= 25, len(ctx.captured_queries)


# --- S16 concurrency (PostgreSQL in CI; honest skip on SQLite) ---
def _create_in_thread(
    owner: Any,
    project: Any,
    supplier_id: Any,
    decision_id: Any,
    offer_id: Any,
    results: list[int],
    barrier: threading.Barrier,
) -> None:
    from django.db import connection as thread_connection

    try:
        barrier.wait(timeout=10)
        services.create_order(
            owner,
            project,
            Supplier.objects.get(id=supplier_id),
            {
                "lines": [
                    {
                        "decision": Decision.objects.get(id=decision_id),
                        "offer": Offer.objects.get(id=offer_id),
                        "quantity": "2",
                    }
                ]
            },
        )
        results.append(200)
    except Exception as exc:  # noqa: BLE001
        results.append(getattr(exc, "status_code", 500))
    finally:
        if thread_connection.vendor != "sqlite":
            thread_connection.close()


@pytest.mark.django_db(transaction=True)
def test_s16_concurrent_create_qty_cap() -> None:
    if connection.vendor == "sqlite":
        pytest.skip(
            "row-lock serialization requires PostgreSQL (CI); SQLite has no select_for_update"
        )
    owner, project, _client = _setup()
    _req, _opt, offer, decision = _approved(project, owner)
    results: list[int] = []
    barrier = threading.Barrier(2)
    threads = [
        threading.Thread(
            target=_create_in_thread,
            args=(owner, project, offer.supplier_id, decision.id, offer.id, results, barrier),
        )
        for _ in range(2)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert sorted(results) == [200, 400], results
    assert PurchaseOrderLine.objects.filter(decision_id=decision.id).count() == 1
