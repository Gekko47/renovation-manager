"""Full project export (decision D6, ADR 0067)."""

import csv
import io
import zipfile
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from django.apps import apps
from django.core.cache import cache
from django.db import models
from django.utils import timezone

from apps.accounts.tests.helpers import post
from apps.audit.models import AuditEvent
from apps.exports import project_export, project_tables
from apps.exports.models import ProjectExport
from apps.media.models import MediaAsset
from apps.media.storage import get_media_storage
from apps.media.tests.helpers import make_png_bytes, upload
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.projects.models import ProjectOwnedModel
from apps.projects.tests.helpers import client_for, make_project, make_user
from apps.requirements.tests.helpers import make_requirement, make_room
from apps.suppliers.tests.helpers import make_supplier
from apps.visits.models import SupplierVisit


@pytest.fixture(autouse=True)
def _media(settings: Any, tmp_path: Path) -> Any:
    settings.MEDIA_ROOT = str(tmp_path)
    settings.MEDIA_MIN_FREE_MB = 0
    cache.clear()
    yield
    cache.clear()


def _rows(archive: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(archive.read(name).decode("utf-8-sig"))))


def _download(client: Any, project: Any, export_id: str) -> zipfile.ZipFile:
    resp = client.get(f"/api/v1/projects/{project.id}/exports/{export_id}/download/")
    assert resp.status_code == 200
    assert resp.headers["Content-Type"] == "application/zip"
    assert "house-" in resp.headers["Content-Disposition"]
    return zipfile.ZipFile(io.BytesIO(b"".join(resp.streaming_content)))


@pytest.mark.django_db
def test_export_holds_the_project_and_nothing_else() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    item = make_requirement(
        project, name="Worktop", room=make_room(project), internal_notes="=HYPERLINK(1)"
    )
    option = ProductOption.objects.create(project=project, requirement=item, name="Oak 40mm")
    store = make_supplier(project, name="Tile Depot")
    offer = Offer.objects.create(project=project, option=option, supplier=store)
    OfferPrice.objects.create(
        project=project,
        offer=offer,
        amount="42.1000",
        currency="EUR",
        captured_on="2026-12-01",
        created_by=owner,
    )
    visit = SupplierVisit.objects.create(
        project=project, supplier=store, visited_on="2026-12-01", visited_by=owner
    )
    visit.requirements.add(item)
    photo = upload(client, project.id, make_png_bytes(), kind="photo", label="../Oak board")
    assert photo.status_code == 202, photo.content
    other = make_project(owner, "Secret villa")
    make_requirement(other, name="Hidden item")

    started = post(client, f"/api/v1/projects/{project.id}/exports/", {})
    assert started.status_code == 202, started.content
    assert started.json()["status"] == "ready"  # tasks run inline in tests
    archive = _download(client, project, started.json()["id"])
    assert archive.testzip() is None

    expected = {table.file for table in project_tables.TABLES}
    names = set(archive.namelist())
    assert expected | {"README.txt", "files.csv"} <= names
    items = _rows(archive, "items.csv")
    assert [row["name"] for row in items] == ["Worktop"]
    assert items[0]["room_name"] == "Kitchen"
    assert items[0]["internal_notes"].startswith("'=")
    assert _rows(archive, "prices.csv")[0]["amount"] == "42.1000"
    assert _rows(archive, "visit_items.csv")[0]["requirement_name"] == "Worktop"
    [file_row] = _rows(archive, "files.csv")
    assert file_row["file"].startswith("images/oak-board-")
    asset = MediaAsset.objects.get(id=photo.json()["id"])
    with get_media_storage().open(asset.storage_key, "rb") as stored:
        assert archive.read(file_row["file"]) == stored.read()
    assert b"Hidden item" not in b"".join(archive.read(name) for name in names)
    assert not any(name.startswith(("/", "..")) or "/../" in name for name in names)
    events = list(AuditEvent.objects.values_list("event_type", flat=True))
    assert "project.export_requested" in events
    assert "export.generated" in events


@pytest.mark.django_db
def test_works_for_an_archived_project() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    post(client, f"/api/v1/projects/{project.id}/archive/", {})
    started = post(client, f"/api/v1/projects/{project.id}/exports/", {})
    assert started.status_code == 202
    assert _rows(_download(client, project, started.json()["id"]), "project.csv")


@pytest.mark.django_db
def test_one_at_a_time_and_a_stuck_one_is_given_up(monkeypatch: pytest.MonkeyPatch) -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    running = ProjectExport.objects.create(project=project, requested_by=owner)
    url = f"/api/v1/projects/{project.id}/exports/"
    assert post(client, url, {}).status_code == 409
    assert client.get(f"{url}{running.id}/download/").status_code == 409
    ProjectExport.objects.filter(id=running.id).update(
        created_at=timezone.now() - timedelta(hours=7)
    )
    assert post(client, url, {}).status_code == 202
    running.refresh_from_db()
    assert running.status == "failed"


@pytest.mark.django_db
def test_old_files_are_removed_and_the_row_stays() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    storage = get_media_storage()
    first = project_export.request_export(owner, project)
    second = project_export.request_export(owner, project)
    first.refresh_from_db()
    assert first.status == "expired"
    assert storage.listdir("exports")[1] == [f"{second.id}.zip"]
    assert project_export.purge() == 0
    ProjectExport.objects.filter(id=second.id).update(expires_at=timezone.now())
    assert project_export.purge() == 1
    assert storage.listdir("exports")[1] == []
    url = f"/api/v1/projects/{project.id}/exports/"
    assert client_for(owner).get(f"{url}{second.id}/download/").status_code == 404


@pytest.mark.django_db
@pytest.mark.parametrize("cause", ["space", "crash"])
def test_a_failed_export_leaves_no_file(
    cause: str, settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    if cause == "space":
        settings.MEDIA_MIN_FREE_MB = 10**9
    else:

        def crash(*args: Any) -> None:
            raise ValueError("SENTINEL detail")

        monkeypatch.setattr(project_export, "_write", crash)
    export = project_export.request_export(owner, project)
    assert export.status == "failed"
    assert export.error_code == ("not_enough_space" if cause == "space" else "generation_failed")
    exports = Path(settings.MEDIA_ROOT) / "exports"
    assert not exports.exists() or list(exports.iterdir()) == []


@pytest.mark.django_db
def test_another_projects_export_is_not_found() -> None:
    owner = make_user("owner@example.com")
    export = project_export.request_export(owner, make_project(owner))
    other = make_project(owner, "Other")
    resp = client_for(owner).get(f"/api/v1/projects/{other.id}/exports/{export.id}/download/")
    assert resp.status_code == 404


def test_every_project_table_is_exported_or_left_out_on_purpose() -> None:
    owned = {
        model._meta.label
        for model in apps.get_models()
        if issubclass(model, ProjectOwnedModel)
        or any(
            isinstance(field, models.ForeignKey)
            and field.name == "project"
            and field.related_model is not None
            for field in model._meta.get_fields()
        )
    }
    exported = {table.model for table in project_tables.TABLES}
    assert owned - exported == set(project_tables.NOT_EXPORTED)


def test_every_column_exists_and_no_secret_is_exported() -> None:
    for table in project_tables.TABLES:
        model = project_tables.table_model(table.model)
        for column in table.columns:
            assert not any(word in column for word in ("token", "nonce", "password", "hash_"))
            current: Any = model
            for part in column.split("."):
                field = current._meta.get_field(part)
                current = field.related_model or current
