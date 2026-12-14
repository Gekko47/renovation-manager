"""Phase 5 suppliers: CRUD, archive semantics, S02/S03/S05/S15, guards."""

from collections.abc import Iterator
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.exceptions import ValidationError

from apps.accounts.tests.helpers import post
from apps.audit.models import AuditEvent
from apps.projects.models import Project, Role
from apps.projects.services import Conflict
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user, patch
from apps.suppliers import services, workflow
from apps.suppliers.models import Supplier, SupplierBranch
from apps.suppliers.tests.helpers import make_branch, make_supplier


@pytest.fixture(autouse=True)
def _clear() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()
    workflow._archive_guards.clear()


def _setup() -> tuple[Any, Any, Any]:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    return owner, project, client_for(owner)


def _suppliers_url(project: Any) -> str:
    return f"/api/v1/projects/{project.id}/suppliers/"


def _branches_url(project: Any, supplier_id: Any) -> str:
    return f"/api/v1/projects/{project.id}/suppliers/{supplier_id}/branches/"


# --- Service + API CRUD / audit ---
@pytest.mark.django_db
def test_supplier_and_branch_crud_service_and_audit_ids_only() -> None:
    owner, project, client = _setup()
    resp = post(
        client,
        _suppliers_url(project),
        {
            "name": "Acme",
            "supplier_type": "retailer",
            "website": "https://acme.example.com",
            "phone": "01234",
            "email": "sales@acme.example.com",
            "internal_notes": "secret note text",
        },
    )
    assert resp.status_code == 201, resp.content
    supplier_id = resp.json()["id"]
    resp = post(
        client,
        _branches_url(project, supplier_id),
        {"name": "Central", "address": "1 High St", "internal_notes": "branch secret"},
    )
    assert resp.status_code == 201, resp.content
    branch_id = resp.json()["id"]
    assert resp.json()["supplier"] == supplier_id

    resp = patch(
        client, f"{_suppliers_url(project)}{supplier_id}/", {"phone": "999"}, format="json"
    )
    assert resp.status_code == 200, resp.content
    assert resp.json()["phone"] == "999"

    events = {
        e.event_type: e
        for e in AuditEvent.objects.filter(project_id=project.id).order_by("created_at")
    }
    assert "supplier.created" in events
    assert "supplier_branch.created" in events
    assert "supplier.updated" in events
    for event in events.values():
        assert event.metadata == {}
        blob = str(event.metadata)
        assert "secret" not in blob
        assert "acme.example.com" not in blob
    assert str(events["supplier.created"].target_id) == supplier_id
    assert str(events["supplier_branch.created"].target_id) == branch_id


@pytest.mark.django_db
def test_supplier_validation_name_lengths_email_type() -> None:
    _owner, project, client = _setup()
    url = _suppliers_url(project)
    assert post(client, url, {"supplier_type": "retailer"}).status_code == 400
    assert post(client, url, {"name": "x" * 201}).status_code == 400
    assert post(client, url, {"name": "Ok", "phone": "1" * 41}).status_code == 400
    assert post(client, url, {"name": "Ok", "email": "not-an-email"}).status_code == 400
    assert post(client, url, {"name": "Ok", "supplier_type": "bogus"}).status_code == 400
    assert (
        post(
            client, url, {"name": "Ok", "website": "https://x.example.com/" + "a" * 600}
        ).status_code
        == 400
    )
    # Blank optional fields are fine; duplicate names allowed (no unique).
    assert post(client, url, {"name": "Dup"}).status_code == 201
    assert post(client, url, {"name": "Dup"}).status_code == 201
    assert Supplier.objects.filter(project=project, name="Dup").count() == 2


@pytest.mark.django_db
def test_s15_xss_injection_payloads_stored_inert_and_non_http_website_rejected() -> None:
    _owner, project, client = _setup()
    url = _suppliers_url(project)
    payload = "<script>alert(1)</script>"
    resp = post(
        client,
        url,
        {
            "name": payload,
            "supplier_type": "other",
            "website": "https://example.com/?q=<script>alert(1)</script>",
            "phone": "<img src=x onerror=alert(1)>",
            "email": "a@example.com",
            "internal_notes": payload + "'; DROP TABLE suppliers_supplier; --",
        },
    )
    assert resp.status_code == 201, resp.content
    supplier_id = resp.json()["id"]
    # Stored verbatim as inert text; JSON content type, never HTML.
    got = client.get(f"{url}{supplier_id}/")
    assert got.status_code == 200
    assert got["Content-Type"].startswith("application/json")
    assert got.json()["name"] == payload
    assert got.json()["internal_notes"].startswith(payload)

    branch_resp = post(
        client,
        _branches_url(project, supplier_id),
        {
            "name": payload,
            "address": "<svg onload=alert(1)>",
            "phone": payload,
            "email": "b@example.com",
            "internal_notes": payload,
        },
    )
    assert branch_resp.status_code == 201, branch_resp.content
    assert branch_resp.json()["address"] == "<svg onload=alert(1)>"

    for bad_website in (
        "javascript:alert(1)",
        "data:text/html,<script>alert(1)</script>",
        "ftp://example.com/file",
        "//example.com/no-scheme",
        "not a url",
    ):
        resp = post(client, url, {"name": "BadSite", "website": bad_website})
        assert resp.status_code == 400, (bad_website, resp.content)
    # Invalid email payload rejected, not stored.
    assert post(client, url, {"name": "BadMail", "email": payload}).status_code == 400
    assert not Supplier.objects.filter(project=project, name="BadSite").exists()


# --- S02 cross-project isolation ---
@pytest.mark.django_db
def test_s02_cross_project_read_write_archive_denied() -> None:
    owner, project, client = _setup()
    other_owner = make_user("other@example.com")
    other_project = make_project(other_owner, name="Other")
    foreign = make_supplier(other_project, name="ForeignSupplier")
    foreign_branch = make_branch(other_project, foreign, name="ForeignBranch")

    # Read / patch / archive / restore of a foreign supplier under this project -> 404.
    assert client.get(f"{_suppliers_url(project)}{foreign.id}/").status_code == 404
    assert (
        patch(
            client, f"{_suppliers_url(project)}{foreign.id}/", {"name": "Hijack"}, format="json"
        ).status_code
        == 404
    )
    assert post(client, f"{_suppliers_url(project)}{foreign.id}/archive/", {}).status_code == 404
    assert post(client, f"{_suppliers_url(project)}{foreign.id}/restore/", {}).status_code == 404
    # Branch routes under a foreign supplier -> 404.
    assert client.get(_branches_url(project, foreign.id)).status_code == 404
    assert (
        post(client, _branches_url(project, foreign.id), {"name": "HijackBranch"}).status_code
        == 404
    )
    assert (
        client.get(f"{_branches_url(project, foreign.id)}{foreign_branch.id}/").status_code == 404
    )
    # List never leaks foreign rows.
    listed = client.get(_suppliers_url(project)).json()["results"]
    assert all(row["name"] != "ForeignSupplier" for row in listed)
    foreign.refresh_from_db()
    assert foreign.name == "ForeignSupplier"
    assert foreign.archived_at is None


# --- S03 cross-project FK ---
@pytest.mark.django_db
def test_s03_branch_cross_project_supplier_fk_rejected() -> None:
    owner, project, _client = _setup()
    other_owner = make_user("other2@example.com")
    other_project = make_project(other_owner, name="Other2")
    foreign = make_supplier(other_project, name="Foreign")
    with pytest.raises(ValidationError):
        services.create_branch(owner, project, foreign, {"name": "BadBranch"})
    assert not SupplierBranch.objects.filter(project=project, name="BadBranch").exists()

    # Archived supplier parent also rejected by the service.
    own = make_supplier(project, name="Own")
    Supplier.objects.filter(id=own.id).update(archived_at=own.created_at)
    own.refresh_from_db()
    with pytest.raises(ValidationError):
        services.create_branch(owner, project, own, {"name": "BadBranch2"})

    # Branch belonging to a different supplier in the same project: update rejected.
    supplier_a = make_supplier(project, name="A")
    supplier_b = make_supplier(project, name="B")
    branch = make_branch(project, supplier_a, name="BranchA")
    with pytest.raises(ValidationError):
        services.update_branch(owner, project, supplier_b, branch, {"name": "Nope"})


# --- S05 external redaction / 403 ---
@pytest.mark.django_db
def test_s05_external_members_receive_403_and_no_supplier_data() -> None:
    owner, project, _client = _setup()
    supplier = make_supplier(
        project,
        name="SecretSupplierName",
        phone="07700900123",
        email="secret@supplier.example.com",
        internal_notes="internal-only-note",
    )
    branch = make_branch(project, supplier, name="SecretBranch", internal_notes="branch-note")
    for role in (Role.BUILDER, Role.VIEWER):
        user = make_user(f"{role}@example.com", can_create=False)
        add_member(project, user, role)
        ext = client_for(user)
        for url in (
            _suppliers_url(project),
            f"{_suppliers_url(project)}{supplier.id}/",
            _branches_url(project, supplier.id),
            f"{_branches_url(project, supplier.id)}{branch.id}/",
        ):
            resp = ext.get(url)
            assert resp.status_code == 403, (role, url, resp.content)
            body = resp.content.decode()
            assert "SecretSupplierName" not in body
            assert "internal-only-note" not in body
            assert "07700900123" not in body
        # Writes are also 403 (capability-first), never 404.
        assert post(ext, _suppliers_url(project), {"name": "X"}).status_code == 403
        assert post(ext, f"{_suppliers_url(project)}{supplier.id}/archive/", {}).status_code == 403


# --- Archive / restore semantics ---
@pytest.mark.django_db
def test_archive_supplier_no_cascade_and_restore_reexposes_branches() -> None:
    _owner, project, client = _setup()
    supplier = make_supplier(project, name="CascadeCheck")
    branch = make_branch(project, supplier, name="StillActiveBranch")
    resp = post(client, f"{_suppliers_url(project)}{supplier.id}/archive/", {})
    assert resp.status_code == 200, resp.content
    branch.refresh_from_db()
    assert branch.archived_at is None  # no cascade
    # Branches of an archived supplier are hidden.
    assert client.get(_branches_url(project, supplier.id)).json()["count"] == 0
    assert client.get(f"{_branches_url(project, supplier.id)}{branch.id}/").status_code == 404
    # Restore re-exposes the still-active branch.
    resp = post(client, f"{_suppliers_url(project)}{supplier.id}/restore/", {})
    assert resp.status_code == 200, resp.content
    assert client.get(_branches_url(project, supplier.id)).json()["count"] == 1


@pytest.mark.django_db
def test_branch_archive_independent_and_restore() -> None:
    _owner, project, client = _setup()
    supplier = make_supplier(project, name="BranchArchive")
    branch = make_branch(project, supplier, name="ArchivableBranch")
    base = f"{_branches_url(project, supplier.id)}{branch.id}"
    assert post(client, f"{base}/archive/", {}).status_code == 200
    supplier.refresh_from_db()
    assert supplier.archived_at is None
    assert client.get(_branches_url(project, supplier.id)).json()["count"] == 0
    # Archived branch detail still reachable internally (restore path).
    assert client.get(f"{base}/").status_code == 200
    assert post(client, f"{base}/restore/", {}).status_code == 200
    assert client.get(_branches_url(project, supplier.id)).json()["count"] == 1
    # Double archive via API -> 409 Conflict (L1: archive/restore querysets
    # include both states so the service Conflict fires over HTTP).
    assert post(client, f"{base}/archive/", {}).status_code == 200
    assert post(client, f"{base}/archive/", {}).status_code == 409
    # Restore-of-active -> 409 as well.
    assert post(client, f"{base}/restore/", {}).status_code == 200
    assert post(client, f"{base}/restore/", {}).status_code == 409


@pytest.mark.django_db
def test_supplier_double_archive_and_restore_of_active_409_via_api() -> None:
    """L1: double-archive / restore-of-active are 409 over HTTP, not 404."""
    _owner, project, client = _setup()
    supplier = make_supplier(project, name="DoubleArchiveSupplier")
    base = f"{_suppliers_url(project)}{supplier.id}"
    # Restore while active -> 409.
    assert post(client, f"{base}/restore/", {}).status_code == 409
    assert post(client, f"{base}/archive/", {}).status_code == 200
    # Double archive -> 409.
    assert post(client, f"{base}/archive/", {}).status_code == 409
    assert post(client, f"{base}/restore/", {}).status_code == 200
    assert post(client, f"{base}/restore/", {}).status_code == 409


@pytest.mark.django_db
def test_service_validation_rejects_instead_of_truncating() -> None:
    """L3: services validate (phone >40 rejected, not truncated; bad
    website/email/name/type rejected) with the serializer's limits."""
    owner, project, _client = _setup()
    for bad in (
        {"name": "Ok", "phone": "1" * 41},
        {"name": "Ok", "website": "javascript:alert(1)"},
        {"name": "Ok", "website": "https://x.example.com/" + "a" * 600},
        {"name": "Ok", "email": "not-an-email"},
        {"name": "   "},
        {"name": "x" * 201},
        {"name": "Ok", "supplier_type": "bogus"},
        {"phone": "01234"},  # name missing on create
    ):
        with pytest.raises(ValidationError):
            services.create_supplier(owner, project, bad)
    assert not Supplier.objects.filter(project=project, name="Ok").exists()

    supplier = make_supplier(project, name="ValidSupplier")
    with pytest.raises(ValidationError):
        services.update_supplier(owner, project, supplier, {"phone": "1" * 41})
    with pytest.raises(ValidationError):
        services.update_supplier(owner, project, supplier, {"website": "ftp://example.com"})
    with pytest.raises(ValidationError):
        services.update_supplier(owner, project, supplier, {"email": "bad"})
    with pytest.raises(ValidationError):
        services.update_supplier(owner, project, supplier, {"name": ""})
    supplier.refresh_from_db()
    assert supplier.phone == ""

    # Branch services mirror the same rules.
    with pytest.raises(ValidationError):
        services.create_branch(owner, project, supplier, {"name": "B", "phone": "1" * 41})
    with pytest.raises(ValidationError):
        services.create_branch(owner, project, supplier, {"name": "B", "email": "bad"})
    with pytest.raises(ValidationError):
        services.create_branch(owner, project, supplier, {"name": ""})
    assert not SupplierBranch.objects.filter(project=project, name="B").exists()
    branch = make_branch(project, supplier, name="ValidBranch")
    with pytest.raises(ValidationError):
        services.update_branch(owner, project, supplier, branch, {"phone": "1" * 41})


@pytest.mark.django_db
def test_archive_guard_stub_veto_blocks_with_409() -> None:
    owner, project, client = _setup()
    supplier = make_supplier(project, name="Guarded")
    assert workflow.archive_guard_veto(supplier) is None  # Phase 5 stub

    def fake_veto(_supplier: Any) -> str:
        return "Supplier has open orders."

    workflow.register_archive_guard(fake_veto)
    try:
        resp = post(client, f"{_suppliers_url(project)}{supplier.id}/archive/", {})
        assert resp.status_code == 409, resp.content
        with pytest.raises(Conflict):
            services.archive_supplier(owner, project, supplier)
    finally:
        workflow.unregister_archive_guard(fake_veto)
    supplier.refresh_from_db()
    assert supplier.archived_at is None
    assert post(client, f"{_suppliers_url(project)}{supplier.id}/archive/", {}).status_code == 200


@pytest.mark.django_db
def test_archived_project_writes_rejected_409() -> None:
    owner, project, client = _setup()
    supplier = make_supplier(project, name="BeforeArchive")
    Project.objects.filter(id=project.id).update(status="archived")
    project.refresh_from_db()
    assert post(client, _suppliers_url(project), {"name": "Nope"}).status_code == 409
    assert (
        patch(
            client, f"{_suppliers_url(project)}{supplier.id}/", {"name": "Nope"}, format="json"
        ).status_code
        == 409
    )
    with pytest.raises(Conflict):
        services.create_supplier(owner, project, {"name": "Nope"})


# --- Search / filter / ordering / query count ---
@pytest.mark.django_db
def test_supplier_list_search_name_only_filter_ordering_and_query_count() -> None:
    _owner, project, client = _setup()
    make_supplier(project, name="Zeta Retail", supplier_type="retailer")
    make_supplier(
        project, name="Alpha Trade", supplier_type="trade_supplier", internal_notes="needleterm"
    )
    make_supplier(project, name="Mid Showroom", supplier_type="showroom")

    resp = client.get(_suppliers_url(project))
    assert [r["name"] for r in resp.json()["results"]] == [
        "Alpha Trade",
        "Mid Showroom",
        "Zeta Retail",
    ]
    # Search matches name only — internal_notes term must not match.
    resp = client.get(_suppliers_url(project) + "?search=needleterm")
    assert resp.json()["count"] == 0
    resp = client.get(_suppliers_url(project) + "?search=Alpha")
    assert resp.json()["count"] == 1
    resp = client.get(_suppliers_url(project) + "?supplier_type=retailer")
    assert [r["name"] for r in resp.json()["results"]] == ["Zeta Retail"]

    # L5: enlarge the fixture so the query-count bound is meaningful (a
    # constant-query list endpoint must not scale with row count).
    for i in range(22):
        make_supplier(project, name=f"Bulk Supplier {i:02d}", supplier_type="other")

    with CaptureQueriesContext(connection) as ctx:
        resp = client.get(_suppliers_url(project))
    assert resp.status_code == 200
    assert resp.json()["count"] == 25
    # Observed 9 queries over the 25-row fixture (2026-12-14 fix pass);
    # bound 10 leaves one query of headroom while still catching N+1 growth.
    assert len(ctx.captured_queries) <= 10, len(ctx.captured_queries)


@pytest.mark.django_db
def test_supplier_media_target_registered_internal_only() -> None:
    from apps.media.targets import is_target_visible_to, registered_targets

    assert "supplier" in registered_targets()
    _owner, project, _client = _setup()
    supplier = make_supplier(project, name="MediaSupplier")
    owner_member = project.memberships.get(user=_owner)
    builder = make_user("builder-media@example.com", can_create=False)
    builder_member = add_member(project, builder, Role.BUILDER)
    assert is_target_visible_to(owner_member, "supplier", supplier) is True
    assert is_target_visible_to(builder_member, "supplier", supplier) is False
    Supplier.objects.filter(id=supplier.id).update(archived_at=supplier.created_at)
    supplier.refresh_from_db()
    assert is_target_visible_to(owner_member, "supplier", supplier) is False
