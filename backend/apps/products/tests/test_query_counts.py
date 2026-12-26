"""Phase 15: 1,000-row list query-count tests for products app endpoints."""

from datetime import date
from decimal import Decimal

import pytest

from apps.products.models import Offer, OfferPrice, ProductOption
from apps.products.tests.helpers import make_offer, make_option, make_supplier
from apps.projects.tests.helpers import client_for, make_project, make_user
from apps.requirements.models import Requirement
from apps.requirements.tests.helpers import first_category, make_requirement, make_room
from apps.suppliers.tests.helpers import make_branch
from tests.query_helpers import (
    QUERY_ROW_COUNT,
    assert_get_bounded,
    assert_paginated_list_bounded,
    seed_rows,
)


@pytest.mark.django_db
def test_list_options_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-options-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    requirement = make_requirement(project)
    seed_rows(
        ProductOption,
        QUERY_ROW_COUNT // 2,
        lambda i: {
            "project": project,
            "requirement": requirement,
            "name": f"QC Candidate {i:04d}",
            "status": "candidate",
            "is_draft": False,
        },
    )
    seed_rows(
        ProductOption,
        QUERY_ROW_COUNT // 2,
        lambda i: {
            "project": project,
            "requirement": requirement,
            "name": f"QC Rejected {i:04d}",
            "status": "rejected",
            "is_draft": False,
        },
    )
    url = f"/api/v1/projects/{project.id}/options/"
    # Default list hides rejected options; include_rejected=true returns all 1,000.
    assert_paginated_list_bounded(
        client,
        url,
        expected_count=QUERY_ROW_COUNT // 2,
        max_queries=15,
        label="options list (default)",
    )
    assert_paginated_list_bounded(
        client,
        url + "?include_rejected=true",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="options list (include_rejected)",
    )


@pytest.mark.django_db
def test_list_offers_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-offers-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    requirement = make_requirement(project)
    option = make_option(project, requirement=requirement, name="QC Offer Option")
    supplier = make_supplier(project, name="QC Offer Supplier")
    branch = make_branch(project, supplier, name="QC Offer Branch")
    seed_rows(
        Offer,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "option": option,
            "supplier": supplier,
            "branch": branch,
        },
    )
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/options/{option.id}/offers/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="offers list",
    )


@pytest.mark.django_db
def test_list_offer_prices_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-prices-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    requirement = make_requirement(project)
    option = make_option(project, requirement=requirement, name="QC Price Option")
    offer = make_offer(project, option)
    seed_rows(
        OfferPrice,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "offer": offer,
            "amount": Decimal("10.0000"),
            "currency": "GBP",
            "tax_basis": "inclusive",
            "captured_on": date(2026, 1, 1),
            "created_by": owner,
        },
    )
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/options/{option.id}/offers/{offer.id}/prices/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="offer prices list",
    )


@pytest.mark.django_db
def test_requirement_comparison_1000_options_query_count_bounded() -> None:
    owner = make_user("qc-comparison-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    requirement = make_requirement(project, name="QC Comparison Requirement")
    options = seed_rows(
        ProductOption,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "requirement": requirement,
            "name": f"QC Comparison Option {i:04d}",
            "status": "candidate",
            "is_draft": False,
        },
    )
    # Give every option a preferred offer + current price so the price path is
    # exercised with 1,000 rows (the bulk helper must stay constant-query).
    supplier = make_supplier(project, name="QC Comparison Supplier")
    branch = make_branch(project, supplier, name="QC Comparison Branch")
    offers = seed_rows(
        Offer,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "option": options[i],
            "supplier": supplier,
            "branch": branch,
        },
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
    resp = assert_get_bounded(
        client,
        f"/api/v1/projects/{project.id}/requirements/{requirement.id}/comparison/",
        max_queries=15,
        label="requirement comparison",
    )
    assert len(resp.json()["options"]) == QUERY_ROW_COUNT


@pytest.mark.django_db
def test_room_items_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-room-owner@example.com")
    project = make_project(owner)
    room = make_room(project)
    category = first_category(project)
    supplier = make_supplier(project)
    items = seed_rows(
        Requirement,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "room": room,
            "category": category,
            "name": f"QC Item {i:04d}",
            "quantity": Decimal("1"),
            "status": "approved",
        },
    )
    options = seed_rows(
        ProductOption,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "requirement": items[i],
            "name": f"QC Chosen {i:04d}",
            "status": "approved",
        },
    )
    offers = seed_rows(
        Offer,
        QUERY_ROW_COUNT,
        lambda i: {"project": project, "option": options[i], "supplier": supplier},
    )
    for option, offer in zip(options, offers, strict=True):
        option.preferred_offer = offer
    ProductOption.objects.bulk_update(options, ["preferred_offer"])
    seed_rows(
        OfferPrice,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "offer": offers[i],
            "amount": Decimal("10.0000"),
            "currency": "GBP",
            "tax_basis": "inclusive",
            "captured_on": date(2026, 1, 1),
            "created_by": owner,
        },
    )
    assert_paginated_list_bounded(
        client_for(owner),
        f"/api/v1/projects/{project.id}/room-items/?room={room.id}",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="room items",
    )
