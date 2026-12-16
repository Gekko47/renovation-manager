"""Phase 15: 1,000-row list query-count tests for media asset endpoints."""

from typing import Any

import pytest

from apps.media.models import AssetLink, MediaAsset
from apps.projects.models import Role
from apps.projects.tests.helpers import (
    add_member,
    client_for,
    make_project,
    make_user,
)
from apps.requirements.tests.helpers import make_requirement
from tests.query_helpers import QUERY_ROW_COUNT, assert_paginated_list_bounded, seed_rows


def _asset_defaults(owner: Any, project: Any) -> dict[str, Any]:
    return {
        "project": project,
        "kind": "photo",
        "content_type": "image/png",
        "size_bytes": 10,
        "sha256": "a" * 64,
        "status": "ready",
        "visibility": "internal",
        "storage_key": "assets/qc/original.png",
        "uploaded_by": owner,
    }


@pytest.mark.django_db
def test_list_assets_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-assets-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    requirement = make_requirement(project)
    assets = seed_rows(
        MediaAsset,
        QUERY_ROW_COUNT,
        lambda i: {
            **_asset_defaults(owner, project),
            "label": f"QC Asset {i:04d}",
        },
    )
    seed_rows(
        AssetLink,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "asset": assets[i],
            "target_type": "requirement",
            "target_id": requirement.id,
        },
    )
    body = assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/assets/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="assets list",
    )
    assert len(body["results"][0]["links"]) == 1


@pytest.mark.django_db
def test_list_assets_unassigned_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-unassigned-assets-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    requirement = make_requirement(project)
    assets = seed_rows(
        MediaAsset,
        QUERY_ROW_COUNT,
        lambda i: {
            **_asset_defaults(owner, project),
            "label": f"QC Unassigned Asset {i:04d}",
        },
    )
    seed_rows(
        AssetLink,
        QUERY_ROW_COUNT // 2,
        lambda i: {
            "project": project,
            "asset": assets[i],
            "target_type": "requirement",
            "target_id": requirement.id,
        },
    )
    body = assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/assets/?unassigned=true",
        expected_count=QUERY_ROW_COUNT // 2,
        max_queries=15,
        label="unassigned assets list",
    )
    assert all(row["links"] == [] for row in body["results"])


@pytest.mark.django_db
def test_list_assets_external_1000_rows_query_count_bounded() -> None:
    owner = make_user("qc-external-assets-owner@example.com")
    project = make_project(owner)
    requirement = make_requirement(project, status="approved")
    external = make_user("qc-external-viewer@example.com", can_create=False)
    add_member(project, external, Role.VIEWER)
    client = client_for(external)
    assets = seed_rows(
        MediaAsset,
        QUERY_ROW_COUNT,
        lambda i: {
            **_asset_defaults(owner, project),
            "visibility": "shared",
            "label": f"QC Shared Asset {i:04d}",
        },
    )
    seed_rows(
        AssetLink,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "asset": assets[i],
            "target_type": "requirement",
            "target_id": requirement.id,
        },
    )
    body = assert_paginated_list_bounded(
        client,
        f"/api/v1/projects/{project.id}/assets/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=22,
        label="external assets list",
    )
    assert len(body["results"][0]["links"]) == 1
