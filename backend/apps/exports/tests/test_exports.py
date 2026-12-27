"""Phase 11 exports: issue, snapshot, S17/S18, PDF/CSV (ADR 0024)."""

import csv
import io
import itertools
from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import pytest
from django.core.cache import cache
from django.db import DatabaseError, transaction

from apps.accounts.tests.helpers import csrf_token, post
from apps.audit.models import AuditEvent
from apps.decisions.models import Decision
from apps.exports.models import ScheduleRevision
from apps.exports.workflow import TRANSITIONS, RevisionStatus
from apps.media.models import MediaAsset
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


def _setup() -> tuple[Any, Any, Any]:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    return owner, project, client_for(owner)


def _category(project: Any, name: str = "Built-in units") -> Category:
    return Category.objects.create(project=project, name=name)


def _room(project: Any, name: str = "Kitchen") -> Room:
    return Room.objects.create(project=project, name=name, room_type="kitchen")


def _req(
    project: Any,
    category: Any,
    *,
    room: Any = None,
    qty: str = "2",
    status: str = "approved",
    name: str = "Units",
    archived: bool = False,
) -> Requirement:
    req = Requirement.objects.create(
        project=project, category=category, room=room, name=name, quantity=qty, status=status
    )
    if archived:
        from django.utils import timezone

        Requirement.objects.filter(id=req.id).update(archived_at=timezone.now())
        req.refresh_from_db()
    return req


def _approved(
    project: Any,
    owner: Any,
    req: Requirement,
    *,
    qty: str = "2",
    price: str | None = "10.0000",
    currency: str = "GBP",
    tax_basis: str = "inclusive",
    tax_rate: str | None = "20.00",
    option_name: str = "Option A",
) -> tuple[ProductOption, Offer, Decision]:
    option = ProductOption.objects.create(
        project=project,
        requirement=req,
        name=option_name,
        status="approved",
        manufacturer="Acme",
        model_number="M1",
        sku="SKU1",
    )
    supplier = Supplier.objects.create(project=project, name=f"Supplier {next(_counter)}")
    offer = Offer.objects.create(project=project, option=option, supplier=supplier)
    if price is not None:
        OfferPrice.objects.create(
            project=project,
            offer=offer,
            amount=price,
            currency=currency,
            tax_basis=tax_basis,
            tax_rate=tax_rate,
            captured_on=date(2026, 1, 1),
            created_by=owner,
        )
    option.preferred_offer = offer
    option.save(update_fields=["preferred_offer", "updated_at"])
    decision = Decision.objects.create(
        project=project,
        requirement=req,
        option=option,
        quantity=qty,
        state="approved",
        is_exclusive=True,
        proposed_by=owner,
        decided_by=owner,
    )
    return option, offer, decision


def _generate(revision_id: Any) -> None:
    from apps.exports.services import generate_revision_files

    generate_revision_files(str(revision_id))


def _revisions_url(project: Any) -> str:
    return f"/api/v1/projects/{project.id}/schedule-revisions/"


def _issue(client: Any, project: Any, body: dict[str, Any], key: str = "k1") -> Any:
    return client.post(
        _revisions_url(project),
        body,
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY=key,
        format="json",
    )


@pytest.mark.django_db
def test_issue_creates_ready_revision_with_assets() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), room=_room(project))
    _approved(project, owner, req, qty="2", price="10.0000")
    resp = _issue(client, project, {"title": "First", "include_prices": True})
    assert resp.status_code == 201, resp.content
    data = resp.json()
    assert data["number"] == 1
    assert data["status"] == "generating"
    _generate(data["id"])
    assert "snapshot" not in data
    revision = ScheduleRevision.objects.get(id=data["id"])
    assert revision.snapshot["schema_version"] == 1
    assert revision.snapshot["project"]["currency"] == "GBP"
    assert revision.snapshot["rows"][0]["line_total"] == "20.00"
    assert revision.pdf_asset is None  # Phase 1A: no PDF generation (ADR 0042)
    assert revision.csv_asset is not None and revision.csv_asset.kind == "schedule_export"
    assert revision.csv_asset.status == "ready"
    assert revision.csv_asset.sha256
    assert "pdf_asset" not in resp.json() and data.get("pdf_asset") is None
    event = AuditEvent.objects.filter(event_type="revision.issued").first()
    assert event is not None
    assert event.metadata["revision_number"] == 1
    assert event.metadata["row_count"] == 1


@pytest.mark.django_db
def test_snapshot_determinism_same_data_same_hash() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), room=_room(project))
    _approved(project, owner, req)
    first = _issue(client, project, {"title": "One"}, key="a").json()
    second = _issue(client, project, {"title": "Two"}, key="b").json()
    r1 = ScheduleRevision.objects.get(id=first["id"])
    r2 = ScheduleRevision.objects.get(id=second["id"])
    assert r1.number == 1 and r2.number == 2
    assert r1.snapshot_sha256 == r2.snapshot_sha256
    assert r1.snapshot["rows"] == r2.snapshot["rows"]


@pytest.mark.django_db
def test_later_edits_do_not_change_issued_revision() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), room=_room(project))
    _approved(project, owner, req, price="10.0000")
    data = _issue(client, project, {"title": "Frozen", "include_prices": True}).json()
    revision = ScheduleRevision.objects.get(id=data["id"])
    before = dict(revision.snapshot)
    req.name = "Renamed requirement"
    req.save(update_fields=["name", "updated_at"])
    ProductOption.objects.filter(requirement_id=req.id).update(name="Renamed option")
    revision.refresh_from_db()
    assert revision.snapshot == before
    assert revision.snapshot["rows"][0]["requirement"] == "Units"


@pytest.mark.django_db
def test_s17_idempotent_issue_replay_conflict_missing() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), room=_room(project))
    _approved(project, owner, req)
    body = {"title": "Idem"}
    first = _issue(client, project, body, key="same")
    assert first.status_code == 201
    replay = _issue(client, project, body, key="same")
    assert replay.status_code == 201
    assert replay.json()["id"] == first.json()["id"]
    assert ScheduleRevision.objects.filter(project_id=project.id).count() == 1
    conflict = _issue(client, project, {"title": "Different"}, key="same")
    assert conflict.status_code == 409
    assert "idempotency_conflict" in str(conflict.content)
    missing = post(client, _revisions_url(project), body)
    assert missing.status_code == 400


@pytest.mark.django_db
def test_s18_immutable_columns_rejected_mutable_allowed() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), room=_room(project))
    _approved(project, owner, req)
    data = _issue(client, project, {"title": "Locked"}).json()
    _generate(data["id"])
    revision = ScheduleRevision.objects.get(id=data["id"])
    other_owner = make_user("other-owner@example.com")
    other_project = make_project(other_owner, name="Other")
    # All 8 trigger columns: snapshot, snapshot_sha256, number, include_prices,
    # issued_at, shared_with_external, project, issued_by.
    for field, value in [
        ("snapshot", {"tampered": True}),
        ("snapshot_sha256", "0" * 64),
        ("number", 99),
        ("include_prices", True),
        ("shared_with_external", True),
        ("issued_at", revision.issued_at + timedelta(days=1)),
        ("project", other_project.id),
        ("issued_by", other_owner.id),
    ]:
        with pytest.raises(DatabaseError):
            with transaction.atomic():
                ScheduleRevision.objects.filter(id=revision.id).update(**{field: value})
    # Worker-mutable columns still work.
    asset = MediaAsset.objects.filter(project_id=project.id, kind="schedule_export").first()
    assert asset is not None
    ScheduleRevision.objects.filter(id=revision.id).update(status="ready", csv_asset=asset)
    revision.refresh_from_db()
    assert revision.status == "ready"


@pytest.mark.django_db
def test_workflow_table() -> None:
    assert TRANSITIONS[RevisionStatus.GENERATING] == (RevisionStatus.READY, RevisionStatus.FAILED)
    assert TRANSITIONS[RevisionStatus.READY] == ()
    assert TRANSITIONS[RevisionStatus.FAILED] == ()


@pytest.mark.django_db
def test_csv_columns_and_price_omission() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), room=_room(project))
    _approved(project, owner, req, qty="2", price="10.0000")
    priced = _issue(client, project, {"title": "P", "include_prices": True}, key="p").json()
    _generate(priced["id"])
    revision = ScheduleRevision.objects.get(id=priced["id"])
    from apps.media.storage import get_media_storage

    storage = get_media_storage()
    assert revision.csv_asset is not None
    with storage.open(revision.csv_asset.storage_key, "rb") as handle:
        raw = handle.read()
    assert raw.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    assert rows[0][0] == "revision" and "line_total" in rows[0]
    assert rows[1][rows[0].index("unit_price")] == "10.0000"
    assert rows[1][rows[0].index("line_total")] == "20.00"
    # Without prices: snapshot omits price fields entirely; CSV cells empty.
    plain = _issue(client, project, {"title": "NP"}, key="np").json()
    _generate(plain["id"])
    rev2 = ScheduleRevision.objects.get(id=plain["id"])
    assert "unit_price" not in rev2.snapshot["rows"][0]
    assert rev2.csv_asset is not None
    with storage.open(rev2.csv_asset.storage_key, "rb") as handle:
        rows2 = list(csv.reader(io.StringIO(handle.read().decode("utf-8-sig"))))
    assert rows2[1][rows2[0].index("unit_price")] == ""
    assert rows2[1][rows2[0].index("line_total")] == ""


@pytest.mark.django_db
def test_legacy_pdf_download_only_when_legacy_asset_exists() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), room=_room(project))
    _approved(project, owner, req)
    data = _issue(client, project, {"title": "Legacy", "include_prices": True}).json()
    _generate(data["id"])
    revision = ScheduleRevision.objects.get(id=data["id"])
    url = f"{_revisions_url(project)}{revision.id}/pdf/"
    # New revisions have no PDF: legacy route is 404, CSV is the only download.
    assert client.get(url).status_code == 404
    legacy_asset = MediaAsset.objects.create(
        project=project,
        kind="schedule_export",
        label="Legacy revision PDF",
        content_type="application/pdf",
        size_bytes=len(b"%PDF-1.4 legacy"),
        sha256="a" * 64,
        status="ready",
        storage_key="legacy/rev.pdf",
        uploaded_by=owner,
    )
    from apps.media.storage import ensure_parent_dir, get_media_storage

    storage = get_media_storage()
    ensure_parent_dir(storage, "legacy/rev.pdf")
    storage.save("legacy/rev.pdf", io.BytesIO(b"%PDF-1.4 legacy"))
    ScheduleRevision.objects.filter(id=revision.id).update(pdf_asset=legacy_asset)
    resp = client.get(url)
    assert resp.status_code == 200
    assert resp["Content-Type"] == "application/pdf"
    assert "attachment" in resp["Content-Disposition"]
    assert resp["X-Content-Type-Options"] == "nosniff"
    assert resp["Content-Security-Policy"] == "sandbox; default-src 'none'"
    assert resp["Cross-Origin-Resource-Policy"] == "same-origin"
    assert resp["Cache-Control"] == "private, no-cache"
    assert b"".join(resp.streaming_content) == b"%PDF-1.4 legacy"
    # Safe 304 headers when the ETag matches.
    cached = client.get(url, HTTP_IF_NONE_MATCH=f'"{legacy_asset.sha256}"')
    assert cached.status_code == 304
    assert cached["Cross-Origin-Resource-Policy"] == "same-origin"
    assert "attachment" in cached["Content-Disposition"]
    assert cached["X-Content-Type-Options"] == "nosniff"


@pytest.mark.django_db
def test_foreign_currency_shown_but_excluded_from_total() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), room=_room(project))
    _approved(project, owner, req, qty="3", price="9.0000", currency="EUR")
    data = _issue(client, project, {"title": "FX", "include_prices": True}).json()
    revision = ScheduleRevision.objects.get(id=data["id"])
    row = revision.snapshot["rows"][0]
    assert row["unit_price"] == "9.0000"
    assert row["currency"] == "EUR"
    assert row["line_total"] == ""


@pytest.mark.django_db
def test_scope_filter_validation_and_filtering() -> None:
    owner, project, client = _setup()
    cat = _category(project)
    kitchen = _room(project, "Kitchen")
    hall = _room(project, "Hall")
    req_k = _req(project, cat, room=kitchen, name="Units")
    req_h = _req(project, cat, room=hall, name="Door")
    _approved(project, owner, req_k)
    _approved(project, owner, req_h, option_name="Option B")
    # Unknown id -> 400.
    bad = _issue(
        client,
        project,
        {"title": "Bad", "scope_filter": {"room_ids": ["00000000-0000-0000-0000-000000000000"]}},
        key="bad",
    )
    assert bad.status_code == 400
    # Malformed UUID -> 400.
    malformed = _issue(
        client,
        project,
        {"title": "Bad UUID", "scope_filter": {"room_ids": ["not-a-uuid"]}},
        key="malformed",
    )
    assert malformed.status_code == 400
    # Cross-project id -> 400.
    other_owner = make_user("other@example.com")
    other_project = make_project(other_owner, name="Other")
    foreign_room = _room(other_project, "Foreign")
    cross = _issue(
        client,
        project,
        {"title": "Cross", "scope_filter": {"room_ids": [str(foreign_room.id)]}},
        key="cross",
    )
    assert cross.status_code == 400
    # Valid filter keeps only the kitchen row.
    ok = _issue(
        client,
        project,
        {"title": "K only", "scope_filter": {"room_ids": [str(kitchen.id)]}},
        key="ok",
    )
    assert ok.status_code == 201, ok.content
    revision = ScheduleRevision.objects.get(id=ok.json()["id"])
    assert [r["requirement"] for r in revision.snapshot["rows"]] == ["Units"]
    assert revision.scope_filter == {"room_ids": [str(kitchen.id)]}


@pytest.mark.django_db
def test_downloads_and_not_ready_conflict() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), room=_room(project))
    _approved(project, owner, req)
    data = _issue(client, project, {"title": "DL"}).json()
    _generate(data["id"])
    revision = ScheduleRevision.objects.get(id=data["id"])
    csv_resp = client.get(f"{_revisions_url(project)}{revision.id}/csv/")
    assert csv_resp.status_code == 200
    assert csv_resp["Content-Type"] == "text/csv"
    assert "attachment" in csv_resp["Content-Disposition"]
    assert csv_resp["Cross-Origin-Resource-Policy"] == "same-origin"
    assert csv_resp["X-Content-Type-Options"] == "nosniff"
    assert csv_resp["Cache-Control"] == "private, no-cache"
    # Force back to generating via raw update of mutable column -> 409.
    ScheduleRevision.objects.filter(id=revision.id).update(status="generating")
    conflict = client.get(f"{_revisions_url(project)}{revision.id}/csv/")
    assert conflict.status_code == 409
    # Audit: export.generated recorded for the successful download.
    assert AuditEvent.objects.filter(event_type="export.generated").count() >= 1


@pytest.mark.django_db
def test_failed_generation_sanitised() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), room=_room(project))
    _approved(project, owner, req)
    data = _issue(client, project, {"title": "Will fail"}).json()
    revision = ScheduleRevision.objects.get(id=data["id"])
    # Corrupt the snapshot rows shape via direct create of a generating revision.
    broken = ScheduleRevision.objects.create(
        project=project,
        number=99,
        title="Broken",
        status="generating",
        snapshot={"schema_version": 1, "project": {}, "revision": {}, "rows": "nope"},
        snapshot_sha256="x",
        issued_by=owner,
        issued_at=revision.issued_at,
    )
    from apps.exports.services import generate_revision_files

    generate_revision_files(str(broken.id))
    broken.refresh_from_db()
    assert broken.status == "failed"
    assert broken.generation_error == "generation_failed"
    assert "nope" not in broken.generation_error


@pytest.mark.django_db
def test_failed_generation_before_storage_leaves_no_orphan(monkeypatch: Any) -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), room=_room(project))
    _approved(project, owner, req)
    data = _issue(client, project, {"title": "Fail before CSV"}).json()
    revision = ScheduleRevision.objects.get(id=data["id"])
    from apps.exports import services as export_services

    def failing_store(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("synthetic failure after CSV render")

    monkeypatch.setattr(export_services, "_store_asset", failing_store)
    export_services.generate_revision_files(str(revision.id))
    revision.refresh_from_db()
    assert revision.status == "failed"
    assert revision.generation_error == "generation_failed"
    assert "synthetic" not in revision.generation_error
    assert not MediaAsset.objects.filter(project_id=project.id, kind="schedule_export").exists()
    assert revision.csv_asset is None


def test_s19_numeric_and_decimal_cells_not_prefixed() -> None:
    from apps.exports.csv_writer import render_csv

    raw = render_csv(
        ["label", "amount"],
        [
            ["=cmd", Decimal("-12.50")],
            ["-text", Decimal("10.0000")],
            ["-string", "-3.00"],
        ],
    )
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    assert rows[1] == ["'=cmd", "-12.50"]
    assert rows[2] == ["'-text", "10.0000"]
    assert rows[3] == ["'-string", "'-3.00"]


@pytest.mark.django_db
def test_no_patch_or_delete_on_revisions() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), room=_room(project))
    _approved(project, owner, req)
    data = _issue(client, project, {"title": "NoPatch"}).json()
    url = f"{_revisions_url(project)}{data['id']}/"
    from apps.projects.tests.helpers import patch

    assert patch(client, url, {"title": "Hacked"}, format="json").status_code == 405
    assert client.delete(url, HTTP_X_CSRFTOKEN=csrf_token(client)).status_code == 405


@pytest.mark.django_db
def test_report_legacy_pdfs_command_is_read_only() -> None:
    from django.core.management import call_command

    owner, project, client = _setup()
    from apps.media.storage import ensure_parent_dir, get_media_storage

    legacy = MediaAsset.objects.create(
        project=project,
        kind="schedule_export",
        label="Legacy pdf",
        content_type="application/pdf",
        size_bytes=12,
        sha256="a" * 64,
        status="ready",
        storage_key="legacy/report.pdf",
        uploaded_by=owner,
    )
    storage = get_media_storage()
    ensure_parent_dir(storage, "legacy/report.pdf")
    storage.save("legacy/report.pdf", io.BytesIO(b"%PDF-1.4 legacy"))
    revision = ScheduleRevision.objects.create(
        project=project,
        number=1,
        title="Legacy",
        status="ready",
        snapshot={"schema_version": 1, "rows": []},
        snapshot_sha256="b" * 64,
        pdf_asset=legacy,
        issued_by=owner,
        issued_at=__import__("django.utils.timezone", fromlist=["now"]).now(),
    )
    out = io.StringIO()
    call_command("report_legacy_pdfs", stdout=out)
    text = out.getvalue()
    assert "revisions_with_pdf_asset: 1" in text
    assert f"revision id={revision.id}" in text and f"pdf_asset={legacy.id}" in text
    assert "assets_content_type_pdf: 1" in text
    assert f"asset id={legacy.id}" in text
    # Report-only: rows and stored bytes remain; file content is never printed.
    assert ScheduleRevision.objects.filter(id=revision.id, pdf_asset=legacy).exists()
    assert MediaAsset.objects.filter(id=legacy.id).exists()
    assert storage.exists("legacy/report.pdf")
    assert "%PDF-1.4 legacy" not in text


@pytest.mark.django_db
def test_decimal_quantity_from_decision() -> None:
    owner, project, client = _setup()
    req = _req(project, _category(project), room=_room(project), qty="5")
    _approved(project, owner, req, qty="2.500", price="10.0000")
    data = _issue(client, project, {"title": "Qty", "include_prices": True}).json()
    revision = ScheduleRevision.objects.get(id=data["id"])
    row = revision.snapshot["rows"][0]
    assert Decimal(row["quantity"]) == Decimal("2.500")
    assert row["line_total"] == "25.00"
