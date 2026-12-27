"""Phase 15: 1,000-row list query-count tests for visits app endpoints."""

from datetime import date, timedelta

import pytest

from apps.products.models import ProductOption
from apps.products.tests.helpers import make_option
from apps.projects.tests.helpers import client_for, make_project, make_user
from apps.requirements.tests.helpers import make_requirement
from apps.suppliers.models import Supplier
from apps.suppliers.tests.helpers import make_branch
from apps.visits.models import SupplierVisit, VisitAction
from tests.query_helpers import QUERY_ROW_COUNT, assert_paginated_list_bounded, seed_rows


@pytest.mark.django_db
def test_list_visits_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-visits-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    supplier = Supplier.objects.create(project=project, name="QC Visit Supplier")
    branch = make_branch(project, supplier, name="QC Visit Branch")
    requirement = make_requirement(project)
    option = make_option(project, requirement=requirement, name="QC Visit Option")
    base_day = date(2026, 1, 1)
    visits = seed_rows(
        SupplierVisit,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "supplier": supplier,
            "branch": branch,
            "visited_on": base_day + timedelta(days=i % 28),
            "visited_by": owner,
        },
    )
    # Exercise the prefetched requirements/options relations on some rows.
    for visit in visits[:10]:
        visit.requirements.add(requirement)
        visit.options.add(option)
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/visits/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="visits list",
    )


@pytest.mark.django_db
def test_list_visit_actions_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-visit-actions-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    supplier = Supplier.objects.create(project=project, name="QC Action Supplier")
    visit = SupplierVisit.objects.create(
        project=project,
        supplier=supplier,
        visited_on=date(2026, 1, 1),
        visited_by=owner,
    )
    seed_rows(
        VisitAction,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "visit": visit,
            "description": f"QC Action {i:04d}",
            "due_on": date(2026, 2, 1),
        },
    )
    assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/visits/{visit.id}/actions/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="visit actions list",
    )


@pytest.mark.django_db
def test_store_pages_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-stores-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    stores = seed_rows(
        Supplier, QUERY_ROW_COUNT, lambda i: {"project": project, "name": f"QC Store {i:04d}"}
    )
    requirement = make_requirement(project)
    options = seed_rows(
        ProductOption,
        QUERY_ROW_COUNT,
        lambda i: {"project": project, "requirement": requirement, "name": f"QC Option {i:04d}"},
    )
    visit = SupplierVisit.objects.create(
        project=project, supplier=stores[0], visited_on=date(2026, 1, 1), visited_by=owner
    )
    visit.options.set(options)
    for path in ("supplier-overviews/", f"suppliers/{stores[0].id}/products/"):
        assert_paginated_list_bounded(
            client,
            f"/api/v1/projects/{project.id}/{path}",
            expected_count=QUERY_ROW_COUNT,
            max_queries=15,
            label=path,
        )
