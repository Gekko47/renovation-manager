"""Phase 11 security: S05 download matrix, reports, throttle, S19 (ADR 0024)."""

import csv
import io
import itertools
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from typing import Any

import pytest
from django.core.cache import cache
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.tests.helpers import csrf_token
from apps.audit.models import AuditEvent
from apps.decisions.models import Decision
from apps.exports.models import ScheduleRevision
from apps.exports.services import generate_revision_files
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.projects.models import Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user
from apps.requirements.models import Category, Requirement, Room
from apps.suppliers.models import Supplier

_counter = itertools.count(1)
PRICE_SENTINEL = "9876.5400"


@pytest.fixture(autouse=True)
def _clear() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


def _setup() -> tuple[Any, Any, Any]:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    return owner, project, client_for(owner)


def _approved(project: Any, owner: Any, name: str = "Units") -> Requirement:
    cat = Category.objects.create(project=project, name="Cat")
    room = Room.objects.create(project=project, name="Kitchen", room_type="kitchen")
    req = Requirement.objects.create(
        project=project, category=cat, room=room, name=name, quantity="2", status="approved"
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
    return req


def _issue_ready(client: Any, project: Any, body: dict[str, Any], key: str) -> ScheduleRevision:
    resp = client.post(
        f"/api/v1/projects/{project.id}/schedule-revisions/",
        body,
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY=key,
        format="json",
    )
    assert resp.status_code == 201, resp.content
    revision = ScheduleRevision.objects.get(id=resp.json()["id"])
    generate_revision_files(str(revision.id))
    revision.refresh_from_db()
    assert revision.status == "ready"
    return revision


def _member_client(project: Any, email: str, role: str, **flags: Any) -> Any:
    user = make_user(email)
    add_member(project, user, role, **flags)
    return client_for(user)


@pytest.mark.django_db
def test_s05_external_download_matrix() -> None:
    owner, project, client = _setup()
    _approved(project, owner)
    shared_plain = _issue_ready(
        client,
        project,
        {"title": "Shared plain", "shared_with_external": True, "notes": "secret note"},
        "s1",
    )
    shared_priced = _issue_ready(
        client,
        project,
        {"title": "Shared priced", "shared_with_external": True, "include_prices": True},
        "s2",
    )
    unshared = _issue_ready(client, project, {"title": "Internal"}, "s3")
    base = f"/api/v1/projects/{project.id}/schedule-revisions/"
    builder = _member_client(project, "builder@example.com", Role.BUILDER)
    # Shared without prices: visible + downloadable; notes stripped.
    detail = builder.get(f"{base}{shared_plain.id}/")
    assert detail.status_code == 200
    assert "notes" not in detail.json()
    assert builder.get(f"{base}{shared_plain.id}/csv/").status_code == 200
    assert builder.get(f"{base}{shared_plain.id}/pdf/").status_code == 404
    # Shared with prices but no prices.view: hidden everywhere (404).
    assert builder.get(f"{base}{shared_priced.id}/").status_code == 404
    assert builder.get(f"{base}{shared_priced.id}/csv/").status_code == 404
    # Unshared: hidden.
    assert builder.get(f"{base}{unshared.id}/").status_code == 404
    listed = builder.get(base).json()["results"]
    assert [r["id"] for r in listed] == [str(shared_plain.id)]
    # With can_view_prices the priced shared revision appears.
    priced_builder = _member_client(
        project, "builder2@example.com", Role.BUILDER, can_view_prices=True
    )
    assert priced_builder.get(f"{base}{shared_priced.id}/").status_code == 200
    assert priced_builder.get(f"{base}{shared_priced.id}/csv/").status_code == 200
    # Viewer behaves like builder for schedules.
    viewer = _member_client(project, "viewer@example.com", Role.VIEWER)
    assert viewer.get(f"{base}{shared_plain.id}/").status_code == 200
    assert viewer.get(f"{base}{unshared.id}/").status_code == 404
    # Internal editor sees everything including notes.
    editor = _member_client(project, "editor@example.com", Role.EDITOR)
    assert editor.get(f"{base}{unshared.id}/").status_code == 200
    assert editor.get(f"{base}{shared_plain.id}/").json()["notes"] == "secret note"


@pytest.mark.django_db
def test_s02_cross_project_revision_hidden() -> None:
    owner, project, client = _setup()
    _approved(project, owner)
    revision = _issue_ready(client, project, {"title": "Mine"}, "x1")
    other_owner = make_user("other@example.com")
    other_project = make_project(other_owner, name="Other")
    outsider = client_for(other_owner)
    url = f"/api/v1/projects/{other_project.id}/schedule-revisions/{revision.id}/"
    assert outsider.get(url).status_code == 404
    assert outsider.get(f"{url}csv/").status_code == 404
    assert outsider.get(f"{url}pdf/").status_code == 404
    assert (
        outsider.get(f"/api/v1/projects/{other_project.id}/schedule-revisions/").json()["count"]
        == 0
    )


@pytest.mark.django_db
def test_s05_legacy_pdf_download_visibility_and_headers() -> None:
    owner, project, client = _setup()
    req = _approved(project, owner)
    from apps.media.models import MediaAsset
    from apps.media.storage import ensure_parent_dir, get_media_storage

    legacy = MediaAsset.objects.create(
        project=project,
        kind="schedule_export",
        label="Legacy PDF",
        content_type="application/pdf",
        size_bytes=12,
        sha256="e" * 64,
        status="ready",
        storage_key="legacy/shared.pdf",
        uploaded_by=owner,
    )
    storage = get_media_storage()
    ensure_parent_dir(storage, "legacy/shared.pdf")
    storage.save("legacy/shared.pdf", io.BytesIO(b"%PDF-1.4 x"))
    plain = ScheduleRevision.objects.create(
        project=project,
        number=1,
        title="Shared legacy",
        notes="secret note",
        shared_with_external=True,
        include_prices=False,
        status="ready",
        snapshot={"schema_version": 1, "rows": []},
        snapshot_sha256="f" * 64,
        pdf_asset=legacy,
        csv_asset=None,
        issued_by=owner,
        issued_at=timezone.now(),
    )
    base = f"/api/v1/projects/{project.id}/schedule-revisions/"
    builder = _member_client(project, "legacybuilder@example.com", Role.BUILDER)
    resp = builder.get(f"{base}{plain.id}/pdf/")
    assert resp.status_code == 200
    assert resp["Content-Type"] == "application/pdf"
    assert "attachment" in resp["Content-Disposition"]
    assert resp["X-Content-Type-Options"] == "nosniff"
    assert "sandbox" in resp["Content-Security-Policy"]
    assert resp["Cross-Origin-Resource-Policy"] == "same-origin"
    assert resp["Cache-Control"] == "private, no-cache"
    body = b"".join(resp.streaming_content)
    assert b"secret note" not in body
    assert PRICE_SENTINEL not in body.decode("latin-1")
    # Unshared legacy revision and cross-project URL -> 404.
    unshared = ScheduleRevision.objects.create(
        project=project,
        number=2,
        title="Internal legacy",
        shared_with_external=False,
        status="ready",
        snapshot={"schema_version": 1, "rows": []},
        snapshot_sha256="1" * 64,
        pdf_asset=legacy,
        issued_by=owner,
        issued_at=plain.issued_at,
    )
    assert builder.get(f"{base}{unshared.id}/pdf/").status_code == 404
    other_owner = make_user("legacyother@example.com")
    other_project = make_project(other_owner, name="LegacyOther")
    assert (
        client_for(other_owner)
        .get(f"/api/v1/projects/{other_project.id}/schedule-revisions/{plain.id}/pdf/")
        .status_code
        == 404
    )
    assert req is not None


@pytest.mark.django_db
def test_s14_legacy_pdf_download_requires_membership_and_valid_asset() -> None:
    owner, project, client = _setup()
    _approved(project, owner)
    from apps.media.models import MediaAsset

    legacy = MediaAsset.objects.create(
        project=project,
        kind="schedule_export",
        label="Legacy PDF",
        content_type="application/pdf",
        size_bytes=12,
        sha256="e" * 64,
        status="ready",
        storage_key="legacy/missing.pdf",
        uploaded_by=owner,
    )
    plain = ScheduleRevision.objects.create(
        project=project,
        number=1,
        title="Shared legacy",
        shared_with_external=True,
        status="ready",
        snapshot={"schema_version": 1, "rows": []},
        snapshot_sha256="f" * 64,
        pdf_asset=legacy,
        issued_by=owner,
        issued_at=timezone.now(),
    )
    url = f"/api/v1/projects/{project.id}/schedule-revisions/{plain.id}/pdf/"
    anonymous = APIClient()
    assert anonymous.get(url).status_code == 401
    outsider = make_user("legacyoutsider@example.com", can_create=False)
    assert client_for(outsider).get(url).status_code == 404
    # Owner is authorised, but bytes are missing -> 404 (no fabricated file).
    assert client.get(url).status_code == 404


@pytest.mark.django_db
def test_reports_internal_only_and_audited() -> None:
    owner, project, client = _setup()
    req = _approved(project, owner)
    base = f"/api/v1/projects/{project.id}/reports/"
    for name in ("budget-summary.csv", "requirements.csv"):
        resp = client.get(f"{base}{name}")
        assert resp.status_code == 200, resp.content
        assert resp["Content-Type"] == "text/csv"
        assert "attachment" in resp["Content-Disposition"]
    comp = client.get(f"{base}comparison.csv?requirement={req.id}")
    assert comp.status_code == 200
    rows = list(csv.reader(io.StringIO(b"".join(comp.streaming_content).decode("utf-8-sig"))))
    assert rows[0][0] == "requirement"
    assert any(r[1] == "Opt" for r in rows[1:])
    # Missing / cross-project requirement.
    assert client.get(f"{base}comparison.csv").status_code == 400
    other_owner = make_user("o2@example.com")
    other_project = make_project(other_owner, name="Other2")
    assert client.get(f"{base}comparison.csv?requirement={req.id}").status_code == 200
    assert (
        client_for(other_owner)
        .get(f"/api/v1/projects/{other_project.id}/reports/comparison.csv?requirement={req.id}")
        .status_code
        == 404
    )
    # Builder has no reports.export -> 403.
    builder = _member_client(project, "b@example.com", Role.BUILDER)
    assert builder.get(f"{base}requirements.csv").status_code == 403
    events = AuditEvent.objects.filter(event_type="export.generated", target_type="report")
    assert events.count() >= 3
    assert all(e.metadata.get("report") for e in events)


@pytest.mark.django_db
def test_exports_throttle_429() -> None:
    owner, project, client = _setup()
    _approved(project, owner)
    revision = _issue_ready(client, project, {"title": "Throttle"}, "t1")
    cache.clear()  # issue POST also consumed one exports-throttle token
    url = f"/api/v1/projects/{project.id}/schedule-revisions/{revision.id}/csv/"
    statuses = [client.get(url).status_code for _ in range(31)]
    assert statuses[:30] == [200] * 30
    assert statuses[30] == 429


@pytest.mark.django_db
def test_s19_formula_cells_neutralised_numeric_untouched() -> None:
    owner, project, client = _setup()
    cat = Category.objects.create(project=project, name="=cmd")
    req = Requirement.objects.create(
        project=project,
        category=cat,
        name="=2+5+cmd",
        quantity="2",
        status="approved",
        description="@evil",
        installation_notes="-note",
        technical_notes="\ttab",
    )
    option = ProductOption.objects.create(
        project=project, requirement=req, name="Opt", status="approved", manufacturer="+Acme"
    )
    supplier = Supplier.objects.create(project=project, name="Sup")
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
    revision = _issue_ready(client, project, {"title": "F", "include_prices": True}, "f1")
    resp = client.get(f"/api/v1/projects/{project.id}/schedule-revisions/{revision.id}/csv/")
    rows = list(csv.reader(io.StringIO(b"".join(resp.streaming_content).decode("utf-8-sig"))))
    header, row = rows[0], rows[1]
    assert row[header.index("requirement")] == "'=2+5+cmd"
    assert row[header.index("manufacturer")] == "'+Acme"
    assert row[header.index("category")] == "'=cmd"
    # Numeric cells stay numeric (no quote prefix).
    assert row[header.index("revision")] == "1"
    assert row[header.index("quantity")] == "2.000"
    assert row[header.index("line_total")] == "20.00"


def test_s19_csv_writer_only_in_core_csv_writer_helper() -> None:
    backend_root = Path(__file__).resolve().parents[3]
    allowed_helper = backend_root / "apps" / "core" / "csv_writer.py"
    offenders: list[str] = []
    for path in backend_root.glob("apps/**/*.py"):
        if path == allowed_helper or "tests" in path.parts:
            continue
        if "csv.writer" in path.read_text(encoding="utf-8"):
            offenders.append(str(path))
    assert offenders == []
