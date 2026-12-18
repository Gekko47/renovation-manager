"""Phase 11 media interplay: purge-skip, content exclusion, ref photo (ADR 0024)."""

import itertools
from collections.abc import Iterator
from datetime import date, timedelta
from typing import Any

import pytest
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.utils import timezone

from apps.accounts.tests.helpers import csrf_token
from apps.decisions.models import Decision
from apps.exports.models import ScheduleRevision
from apps.exports.services import generate_revision_files
from apps.media.models import AssetLink, MediaAsset
from apps.media.services import purge_deleted_assets
from apps.media.storage import ensure_parent_dir, get_media_storage
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.projects.tests.helpers import client_for, make_project, make_user
from apps.requirements.models import Category, Requirement, Room
from apps.suppliers.models import Supplier

_counter = itertools.count(1)


@pytest.fixture(autouse=True)
def _clear() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


def _setup_with_req() -> tuple[Any, Any, Any, Requirement]:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    cat = Category.objects.create(project=project, name="Cat")
    room = Room.objects.create(project=project, name="Kitchen", room_type="kitchen")
    req = Requirement.objects.create(
        project=project, category=cat, room=room, name="Units", quantity="2", status="approved"
    )
    option = ProductOption.objects.create(
        project=project, requirement=req, name="Opt", status="approved"
    )
    supplier = Supplier.objects.create(project=project, name=f"Sup {next(_counter)}")
    offer = Offer.objects.create(project=project, option=option, supplier=supplier)
    OfferPrice.objects.create(
        project=project,
        offer=offer,
        amount="10.0000",
        currency="GBP",
        tax_basis="inclusive",
        tax_rate="20.00",
        captured_on=date(2026, 1, 1),
        created_by=owner,
    )
    option.preferred_offer = offer
    option.save(update_fields=["preferred_offer", "updated_at"])
    Decision.objects.create(
        project=project,
        requirement=req,
        option=option,
        quantity="2",
        state="approved",
        is_exclusive=True,
        proposed_by=owner,
        decided_by=owner,
    )
    return owner, project, client_for(owner), req


def _make_asset(project: Any, owner: Any, *, thumb: bytes | None = b"thumb-bytes") -> MediaAsset:
    storage = get_media_storage()
    asset = MediaAsset.objects.create(
        project=project,
        kind="photo",
        label="Cover",
        status="ready",
        content_type="image/jpeg",
        uploaded_by=owner,
    )
    key = f"assets/{str(asset.id)[:2]}/{asset.id}/original.jpg"
    ensure_parent_dir(storage, key)
    storage.save(key, ContentFile(b"original-bytes"))
    asset.storage_key = key
    if thumb is not None:
        tkey = f"assets/{str(asset.id)[:2]}/{asset.id}/thumb.jpg"
        ensure_parent_dir(storage, tkey)
        storage.save(tkey, ContentFile(thumb))
        asset.thumb_key = tkey
    asset.save(update_fields=["storage_key", "thumb_key", "updated_at"])
    return asset


def _issue(client: Any, project: Any, key: str = "m1") -> ScheduleRevision:
    resp = client.post(
        f"/api/v1/projects/{project.id}/schedule-revisions/",
        {"title": "Media"},
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY=key,
        format="json",
    )
    assert resp.status_code == 201, resp.content
    revision = ScheduleRevision.objects.get(id=resp.json()["id"])
    generate_revision_files(str(revision.id))
    revision.refresh_from_db()
    return revision


@pytest.mark.django_db
def test_purge_skips_snapshot_referenced_asset() -> None:
    owner, project, client, req = _setup_with_req()
    asset = _make_asset(project, owner)
    AssetLink.objects.create(
        project=project, asset=asset, target_type="requirement", target_id=req.id, is_cover=True
    )
    revision = _issue(client, project)
    assert revision.status == "ready"
    assert revision.snapshot["rows"][0]["reference_photo_id"] == str(asset.id)
    # Soft-delete the cover asset past purge_after: purge must skip it.
    MediaAsset.objects.filter(id=asset.id).update(
        status="deleted", purge_after=timezone.now() - timedelta(days=1)
    )
    purged = purge_deleted_assets()
    asset.refresh_from_db()
    assert asset.storage_key != ""
    assert purged == 0


@pytest.mark.django_db
def test_missing_or_corrupt_thumb_never_fails_csv_revision() -> None:
    owner, project, client, req = _setup_with_req()
    asset = _make_asset(project, owner, thumb=b"not-a-real-jpeg")
    AssetLink.objects.create(
        project=project, asset=asset, target_type="requirement", target_id=req.id, is_cover=True
    )
    revision = _issue(client, project)
    assert revision.status == "ready"
    assert revision.csv_asset is not None
    assert revision.pdf_asset is None


@pytest.mark.django_db
def test_schedule_export_assets_invisible_on_media_routes() -> None:
    owner, project, client, req = _setup_with_req()
    revision = _issue(client, project)
    assert revision.csv_asset is not None
    asset_id = revision.csv_asset.id
    assert client.get(f"/api/v1/projects/{project.id}/assets/{asset_id}/").status_code == 404
    assert (
        client.get(f"/api/v1/projects/{project.id}/assets/{asset_id}/content/").status_code == 404
    )
    listed = client.get(f"/api/v1/projects/{project.id}/assets/").json()["results"]
    assert all(r["id"] != str(asset_id) for r in listed)


@pytest.mark.django_db
def test_on_commit_enqueue_generates_eagerly(django_capture_on_commit_callbacks: Any) -> None:
    owner, project, client, req = _setup_with_req()
    with django_capture_on_commit_callbacks(execute=True):
        resp = client.post(
            f"/api/v1/projects/{project.id}/schedule-revisions/",
            {"title": "Eager"},
            HTTP_X_CSRFTOKEN=csrf_token(client),
            HTTP_IDEMPOTENCY_KEY="eager1",
            format="json",
        )
    assert resp.status_code == 201, resp.content
    revision = ScheduleRevision.objects.get(id=resp.json()["id"])
    # on_commit fired; eager task ran generation synchronously (CSV only).
    assert revision.status == "ready"
    assert revision.pdf_asset is None
    assert revision.csv_asset is not None
    assert revision.csv_asset.content_type == "text/csv"
