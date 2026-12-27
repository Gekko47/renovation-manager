"""Phase 15: 1,000-row list query-count tests for exports app endpoints."""

from decimal import Decimal

import pytest
from django.utils import timezone

from apps.exports.models import ProjectExport, ScheduleRevision
from apps.products.models import ProductOption
from apps.projects.tests.helpers import client_for, make_project, make_user
from apps.requirements.models import Requirement, Room
from apps.requirements.tests.helpers import first_category, make_requirement
from tests.query_helpers import (
    QUERY_ROW_COUNT,
    assert_get_bounded,
    assert_paginated_list_bounded,
    seed_rows,
)


@pytest.mark.django_db
def test_list_schedule_revisions_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-revisions-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    now = timezone.now()
    seed_rows(
        ScheduleRevision,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "number": i + 1,
            "title": f"QC Revision {i + 1:04d}",
            "status": "ready",
            "issued_by": owner,
            "issued_at": now,
        },
    )
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/schedule-revisions/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="schedule revisions list",
    )


@pytest.mark.django_db
def test_report_requirements_csv_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-report-requirements-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    category = first_category(project)
    room = Room.objects.create(project=project, name="QC Report Room", room_type="kitchen")
    seed_rows(
        Requirement,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "category": category,
            "room": room,
            "name": f"QC Report Requirement {i:04d}",
            "quantity": Decimal("1.000"),
            "status": "approved",
        },
    )
    resp = assert_get_bounded(
        client,
        f"/api/v1/projects/{project.id}/reports/requirements.csv",
        max_queries=20,
        label="requirements report CSV",
    )
    body = b"".join(resp.streaming_content)
    assert len(body.splitlines()) == QUERY_ROW_COUNT + 1


@pytest.mark.django_db
def test_report_budget_summary_csv_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-report-budget-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    category = first_category(project)
    seed_rows(
        Requirement,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "category": category,
            "name": f"QC Budget Report Requirement {i:04d}",
            "quantity": Decimal("1.000"),
            "status": "to_research",
            "estimated_unit_cost": Decimal("10.0000"),
        },
    )
    resp = assert_get_bounded(
        client,
        f"/api/v1/projects/{project.id}/reports/budget-summary.csv",
        max_queries=20,
        label="budget summary report CSV",
    )
    body = b"".join(resp.streaming_content)
    assert len(body.splitlines()) >= 2


@pytest.mark.django_db
def test_report_comparison_csv_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-report-comparison-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    requirement = make_requirement(project, name="QC Comparison Report Requirement")
    seed_rows(
        ProductOption,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "requirement": requirement,
            "name": f"QC Report Option {i:04d}",
            "status": "candidate",
            "is_draft": False,
        },
    )
    resp = assert_get_bounded(
        client,
        f"/api/v1/projects/{project.id}/reports/comparison.csv?requirement={requirement.id}",
        max_queries=20,
        label="comparison report CSV",
    )
    body = b"".join(resp.streaming_content)
    assert len(body.splitlines()) == QUERY_ROW_COUNT + 1


@pytest.mark.django_db
def test_list_project_exports_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-exports-owner@example.com")
    project = make_project(owner)
    seed_rows(
        ProjectExport,
        QUERY_ROW_COUNT,
        lambda i: {"project": project, "requested_by": owner, "status": "expired"},
    )
    assert_paginated_list_bounded(
        client_for(owner),
        f"/api/v1/projects/{project.id}/exports/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="project exports list",
    )
