"""Phase 15: 1,000-row list query-count tests for suppliers app endpoints."""

import pytest

from apps.projects.tests.helpers import client_for, make_project, make_user
from apps.suppliers.models import Supplier, SupplierBranch
from tests.query_helpers import QUERY_ROW_COUNT, assert_paginated_list_bounded, seed_rows


@pytest.mark.django_db
def test_list_suppliers_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-suppliers-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    seed_rows(
        Supplier,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "name": f"QC Supplier {i:04d}",
            "supplier_type": "retailer",
        },
    )
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/suppliers/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="suppliers list",
    )


@pytest.mark.django_db
def test_list_supplier_branches_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-branches-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    supplier = Supplier.objects.create(project=project, name="QC Branch Supplier")
    seed_rows(
        SupplierBranch,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "supplier": supplier,
            "name": f"QC Branch {i:04d}",
        },
    )
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/suppliers/{supplier.id}/branches/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="supplier branches list",
    )
