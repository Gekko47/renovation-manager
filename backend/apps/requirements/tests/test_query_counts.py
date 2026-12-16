"""Phase 15: 1,000-row list query-count tests for requirements app endpoints."""

from decimal import Decimal

import pytest

from apps.projects.tests.helpers import client_for, make_project, make_user
from apps.requirements.models import Category, Requirement, Room
from apps.requirements.tests.helpers import first_category
from tests.query_helpers import QUERY_ROW_COUNT, assert_paginated_list_bounded, seed_rows


@pytest.mark.django_db
def test_list_categories_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-categories-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    seed_rows(
        Category,
        QUERY_ROW_COUNT,
        lambda i: {"project": project, "name": f"QC Category {i:04d}"},
    )
    expected = Category.objects.filter(project_id=project.id).count()
    assert expected >= QUERY_ROW_COUNT
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/categories/",
        expected_count=expected,
        max_queries=15,
        label="categories list",
    )


@pytest.mark.django_db
def test_list_rooms_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-rooms-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    seed_rows(
        Room,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "name": f"QC Room {i:04d}",
            "room_type": "other",
        },
    )
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/rooms/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="rooms list",
    )


@pytest.mark.django_db
def test_list_requirements_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-requirements-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    category = first_category(project)
    room = Room.objects.create(project=project, name="QC Kitchen", room_type="kitchen")
    seed_rows(
        Requirement,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "category": category,
            "room": room,
            "name": f"QC Requirement {i:04d}",
            "quantity": Decimal("1.000"),
            "status": "to_research",
        },
    )
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/requirements/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="requirements list",
    )
