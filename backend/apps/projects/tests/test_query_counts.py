"""Phase 15: 1,000-row list query-count tests for projects app endpoints."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.audit.models import AuditEvent
from apps.projects.models import Invitation, Membership, Project, Role
from apps.projects.tests.helpers import client_for, make_project, make_user
from tests.query_helpers import QUERY_ROW_COUNT, assert_paginated_list_bounded, seed_rows


@pytest.mark.django_db
def test_list_projects_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-projects-owner@example.com")
    client = client_for(owner)
    projects = seed_rows(
        Project,
        QUERY_ROW_COUNT,
        lambda i: {"name": f"QC Project {i:04d}", "created_by": owner},
    )
    assert len(projects) == QUERY_ROW_COUNT
    seed_rows(
        Membership,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": projects[i],
            "user": owner,
            "role": Role.OWNER,
            "created_by": owner,
        },
    )
    assert_paginated_list_bounded(
        client,
        "/api/v1/projects/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="projects list",
    )


@pytest.mark.django_db
def test_list_members_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-members-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    users = seed_rows(
        User,
        QUERY_ROW_COUNT - 1,
        lambda i: {
            "email": f"qc-member-{i:04d}@example.com",
            "display_name": f"QC Member {i}",
            "password": "",
            "can_create_projects": False,
        },
    )
    seed_rows(
        Membership,
        QUERY_ROW_COUNT - 1,
        lambda i: {
            "project": project,
            "user": users[i],
            "role": Role.EDITOR,
            "created_by": owner,
        },
    )
    assert Membership.objects.filter(project_id=project.id).count() == QUERY_ROW_COUNT
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/members/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="members list",
    )


@pytest.mark.django_db
def test_list_invitations_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-invitations-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    expires = timezone.now() + timedelta(days=7)
    seed_rows(
        Invitation,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "email": f"qc-invitee-{i:04d}@example.com",
            "role": Role.BUILDER,
            "token_hash": f"{i:064d}",
            "expires_at": expires,
            "invited_by": owner,
        },
    )
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/invitations/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="invitations list",
    )


@pytest.mark.django_db
def test_list_audit_events_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-audit-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    seed_rows(
        AuditEvent,
        QUERY_ROW_COUNT,
        lambda i: {
            "project_id": project.id,
            "actor": owner,
            "event_type": "qc.event",
            "request_id": f"qc-{i:04d}",
        },
    )
    expected = AuditEvent.objects.filter(project_id=project.id).count()
    assert expected >= QUERY_ROW_COUNT
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/audit-events/",
        expected_count=expected,
        max_queries=15,
        label="audit events list",
    )
