"""Phase 15: 1,000-row list query-count tests for purchasing app endpoints."""

from datetime import date
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.decisions.models import Decision
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.projects.tests.helpers import client_for, make_project, make_user
from apps.purchasing.models import Delivery, PurchaseOrder
from apps.requirements.models import Category, Requirement
from apps.suppliers.models import Supplier
from tests.query_helpers import (
    QUERY_ROW_COUNT,
    assert_paginated_list_bounded,
    assert_unpaginated_list_bounded,
    seed_rows,
)


@pytest.mark.django_db
def test_list_purchase_orders_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-orders-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    supplier = Supplier.objects.create(project=project, name="QC Order Supplier")
    seed_rows(
        PurchaseOrder,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "supplier": supplier,
            "reference": f"QC-PO-{i:05d}",
            "status": "draft",
            "created_by": owner,
        },
    )
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/purchase-orders/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=18,
        label="purchase orders list",
    )


@pytest.mark.django_db
def test_approved_items_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-approved-items-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    category = Category.objects.filter(project=project).order_by("sort_order").first()
    assert category is not None
    requirements = seed_rows(
        Requirement,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "category": category,
            "name": f"QC Approved Requirement {i:04d}",
            "quantity": Decimal("2.000"),
            "status": "approved",
        },
    )
    options = seed_rows(
        ProductOption,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "requirement": requirements[i],
            "name": f"QC Approved Option {i:04d}",
            "status": "approved",
            "is_draft": False,
        },
    )
    supplier = Supplier.objects.create(project=project, name="QC Approved Supplier")
    offers = seed_rows(
        Offer,
        QUERY_ROW_COUNT,
        lambda i: {"project": project, "option": options[i], "supplier": supplier},
    )
    for option, offer in zip(options, offers, strict=True):
        option.preferred_offer = offer
    ProductOption.objects.bulk_update(options, ["preferred_offer"], batch_size=200)
    seed_rows(
        OfferPrice,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "offer": offers[i],
            "amount": Decimal("10.0000"),
            "currency": "GBP",
            "tax_basis": "inclusive",
            "tax_rate": Decimal("20.00"),
            "captured_on": date(2026, 1, 1),
            "created_by": owner,
        },
    )
    now = timezone.now()
    seed_rows(
        Decision,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "requirement": requirements[i],
            "option": options[i],
            "quantity": Decimal("2.000"),
            "state": "approved",
            "is_exclusive": True,
            "proposed_by": owner,
            "decided_by": owner,
            "proposed_at": now,
            "decided_at": now,
        },
    )
    items = assert_unpaginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/purchase-orders/approved-items/",
        expected_length=QUERY_ROW_COUNT,
        max_queries=15,
        label="approved items",
    )
    assert items[0]["unit_price"] == "10.0000"


@pytest.mark.django_db
def test_list_deliveries_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-deliveries-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    supplier = Supplier.objects.create(project=project, name="QC Delivery Supplier")
    order = PurchaseOrder.objects.create(
        project=project,
        supplier=supplier,
        reference="QC-DELIVERY-PO",
        status="ordered",
        created_by=owner,
    )
    seed_rows(
        Delivery,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "order": order,
            "expected_on": date(2030, 1, 1),
            "status": "scheduled",
        },
    )
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/deliveries/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="deliveries list",
    )
