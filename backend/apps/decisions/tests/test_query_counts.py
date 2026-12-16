"""Phase 15: 1,000-row list query-count tests for decisions/timeline endpoints."""

from decimal import Decimal

import pytest
from django.utils import timezone

from apps.decisions.models import Decision
from apps.products.tests.helpers import make_option
from apps.projects.tests.helpers import client_for, make_project, make_user
from apps.requirements.models import RequirementStatusEvent
from apps.requirements.tests.helpers import make_requirement
from tests.query_helpers import (
    QUERY_ROW_COUNT,
    assert_paginated_list_bounded,
    assert_unpaginated_list_bounded,
    seed_rows,
)


@pytest.mark.django_db
def test_list_decisions_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-decisions-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    requirement = make_requirement(project)
    option = make_option(project, requirement=requirement, name="QC Decision Option")
    now = timezone.now()
    seed_rows(
        Decision,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "requirement": requirement,
            "option": option,
            "quantity": Decimal("1.000"),
            "state": "declined",
            "is_exclusive": False,
            "proposed_by": owner,
            "decided_by": owner,
            "proposed_at": now,
        },
    )
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/requirements/{requirement.id}/decisions/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="decisions list",
    )


@pytest.mark.django_db
def test_requirement_timeline_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-timeline-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    requirement = make_requirement(project)
    seed_rows(
        RequirementStatusEvent,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "requirement": requirement,
            "from_status": "to_research",
            "to_status": "researching",
            "actor": owner,
            "reason": f"QC event {i:04d}",
        },
    )
    items = assert_unpaginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/requirements/{requirement.id}/history/",
        expected_length=QUERY_ROW_COUNT,
        max_queries=15,
        label="requirement timeline",
    )
    assert items[0]["kind"] == "requirement_status"
