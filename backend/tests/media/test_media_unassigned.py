"""Phase 13 unassigned-asset filter tests (ADR 0026 MAJOR-3)."""

from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.media.models import AssetLink, MediaAsset
from apps.projects.models import Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user
from apps.requirements.tests.helpers import make_requirement, make_room


@pytest.fixture(autouse=True)
def _clear() -> Any:
    cache.clear()
    yield
    cache.clear()


def _asset(project: Any, owner: Any, label: str, **kwargs: Any) -> MediaAsset:
    kwargs.setdefault("kind", "photo")
    kwargs.setdefault("content_type", "image/png")
    kwargs.setdefault("size_bytes", 10)
    kwargs.setdefault("sha256", "a" * 64)
    kwargs.setdefault("status", "ready")
    kwargs.setdefault("visibility", "internal")
    kwargs.setdefault("storage_key", "assets/test/original.png")
    return MediaAsset.objects.create(project=project, label=label, uploaded_by=owner, **kwargs)


def _list_labels(client: Any, project: Any, query: str = "") -> list[str]:
    resp = client.get(f"/api/v1/projects/{project.id}/assets/{query}")
    assert resp.status_code == 200, resp.content
    return [row["label"] for row in resp.json()["results"]]


@pytest.mark.django_db
def test_unassigned_internal_composes_with_exclusions() -> None:
    owner = make_user("unassigned-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    req = make_requirement(project)
    _asset(project, owner, "Unlinked internal")
    linked = _asset(project, owner, "Linked internal")
    AssetLink.objects.create(
        project=project, asset=linked, target_type="requirement", target_id=req.id
    )
    _asset(project, owner, "Unlinked shared", visibility="shared")
    _asset(project, owner, "Deleted unlinked", status="deleted")
    _asset(project, owner, "System export unlinked", kind="schedule_export")
    all_labels = _list_labels(client, project)
    assert "Unlinked internal" in all_labels
    assert "Linked internal" in all_labels
    assert "Deleted unlinked" not in all_labels
    assert "System export unlinked" not in all_labels
    unassigned = _list_labels(client, project, "?unassigned=true")
    assert set(unassigned) == {"Unlinked internal", "Unlinked shared"}
    assert "Linked internal" not in unassigned
    # unassigned=false is a no-op.
    assert set(_list_labels(client, project, "?unassigned=false")) == set(all_labels)


@pytest.mark.django_db
def test_s05_unassigned_external_visible_subset() -> None:
    owner = make_user("unassigned-ext-owner@example.com")
    project = make_project(owner)
    req = make_requirement(project, status="approved")
    shared_unlinked = _asset(project, owner, "Shared unlinked", visibility="shared")
    shared_linked = _asset(project, owner, "Shared linked", visibility="shared")
    AssetLink.objects.create(
        project=project, asset=shared_linked, target_type="requirement", target_id=req.id
    )
    internal_unlinked = _asset(project, owner, "Internal unlinked")
    external_user = make_user("unassigned-viewer@example.com", can_create=False)
    add_member(project, external_user, Role.VIEWER)
    ext = client_for(external_user)
    labels = _list_labels(ext, project)
    assert "Shared unlinked" in labels
    assert "Shared linked" in labels
    assert "Internal unlinked" not in labels
    unassigned = _list_labels(ext, project, "?unassigned=true")
    assert unassigned == ["Shared unlinked"]
    assert shared_unlinked.label == unassigned[0]
    assert internal_unlinked.label not in unassigned


@pytest.mark.django_db
def test_unassigned_list_query_count_bounded() -> None:
    owner = make_user("unassigned-count@example.com")
    project = make_project(owner)
    client = client_for(owner)
    req = make_requirement(project)
    room = make_room(project)
    for i in range(10):
        _asset(project, owner, f"Unlinked {i}")
    for i in range(5):
        linked = _asset(project, owner, f"Linked {i}")
        AssetLink.objects.create(
            project=project, asset=linked, target_type="requirement", target_id=req.id
        )
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(f"/api/v1/projects/{project.id}/assets/?unassigned=true&limit=200")
    assert resp.status_code == 200, resp.content
    assert resp.json()["count"] == 10
    assert len(ctx.captured_queries) <= 12, len(ctx.captured_queries)
    assert room is not None
