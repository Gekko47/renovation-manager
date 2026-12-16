"""Phase 15: 1,000-row list query-count tests for comments app endpoints."""

import pytest

from apps.comments.models import Comment
from apps.projects.tests.helpers import client_for, make_project, make_user
from apps.requirements.tests.helpers import make_requirement
from tests.query_helpers import QUERY_ROW_COUNT, assert_paginated_list_bounded, seed_rows


@pytest.mark.django_db
def test_list_comments_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-comments-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    requirement = make_requirement(project)
    seed_rows(
        Comment,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "requirement": requirement,
            "author": owner,
            "body": f"QC comment {i:04d}",
            "visibility": "internal",
        },
    )
    url = f"/api/v1/projects/{project.id}/comments/"
    assert_paginated_list_bounded(
        client,
        url,
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="comments list",
    )
    assert_paginated_list_bounded(
        client,
        url + f"?requirement={requirement.id}",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="comments list (requirement filter)",
    )
