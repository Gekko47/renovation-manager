"""Phase 15: 1,000-row query-count tests for the dashboard aggregate endpoint."""

from datetime import date
from decimal import Decimal

import pytest

from apps.audit.models import AuditEvent
from apps.projects.tests.helpers import client_for, make_project, make_user
from apps.purchasing.models import Delivery, PurchaseOrder
from apps.requirements.models import Requirement
from apps.requirements.tests.helpers import first_category
from apps.suppliers.models import Supplier
from tests.query_helpers import QUERY_ROW_COUNT, assert_get_bounded, seed_rows


@pytest.mark.django_db
def test_dashboard_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-dashboard-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    category = first_category(project)
    seed_rows(
        Requirement,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "category": category,
            "name": f"QC Dashboard Requirement {i:04d}",
            "quantity": Decimal("1.000"),
            "status": "to_research",
        },
    )
    supplier = Supplier.objects.create(project=project, name="QC Dashboard Supplier")
    order = PurchaseOrder.objects.create(
        project=project,
        supplier=supplier,
        reference="QC-DASHBOARD-PO",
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
    seed_rows(
        AuditEvent,
        QUERY_ROW_COUNT,
        lambda i: {
            "project_id": project.id,
            "actor": owner,
            "event_type": "qc.dashboard.event",
            "request_id": f"dashboard-{i:04d}",
        },
    )
    resp = assert_get_bounded(
        client,
        f"/api/v1/projects/{project.id}/dashboard/",
        max_queries=20,
        label="dashboard",
    )
    data = resp.json()
    assert data["by_status"]["to_research"] == QUERY_ROW_COUNT
    assert len(data["upcoming_deliveries"]) == QUERY_ROW_COUNT
    assert len(data["recent_audit_events"]) == 5
