"""Phase 15: 1,000-row list query-count tests for budgets app endpoints."""

from decimal import Decimal

import pytest

from apps.budgets.models import BudgetAllocation
from apps.projects.tests.helpers import client_for, make_project, make_user
from apps.requirements.models import Requirement, Room
from apps.requirements.tests.helpers import first_category
from tests.query_helpers import (
    QUERY_ROW_COUNT,
    assert_get_bounded,
    assert_paginated_list_bounded,
    seed_rows,
)


@pytest.mark.django_db
def test_list_budget_allocations_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-allocations-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    rooms = seed_rows(
        Room,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "name": f"QC Allocation Room {i:04d}",
            "room_type": "other",
        },
    )
    seed_rows(
        BudgetAllocation,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "scope": "room",
            "room": rooms[i],
            "amount": Decimal("100.00"),
            "contingency_amount": Decimal("0.00"),
            "updated_by": owner,
        },
    )
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/budget/allocations/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="budget allocations list",
    )


@pytest.mark.django_db
def test_budget_summary_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-budget-summary-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    category = first_category(project)
    room = Room.objects.create(project=project, name="QC Budget Room", room_type="kitchen")
    seed_rows(
        Requirement,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "category": category,
            "room": room,
            "name": f"QC Budget Requirement {i:04d}",
            "quantity": Decimal("1.000"),
            "status": "to_research",
            "estimated_unit_cost": Decimal("10.0000"),
        },
    )
    resp = assert_get_bounded(
        client,
        f"/api/v1/projects/{project.id}/budget/",
        max_queries=18,
        label="budget summary",
    )
    data = resp.json()
    assert data["project"]["estimated"] == "10000.00"
    assert data["unpriced_requirements"] == 0
