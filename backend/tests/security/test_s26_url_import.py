"""S26 (Phase 14): imported data is only a suggestion, never an overwrite.

Covers job creation/audit ids-only, feature-off fail-closed, worker fetch/
extraction/failure taxonomy, membership + feature rechecks, prompt-proofing
(no ProductOption/Offer/OfferPrice mutation), serializer redaction of nested
price suggestions, and the external/non-member/revoked/expired matrix.
"""

from __future__ import annotations

import itertools
import json
from datetime import date
from types import SimpleNamespace
from typing import Any

import pytest
from django.conf import settings as django_settings
from django.core.cache import cache
from rest_framework.exceptions import NotFound

from apps.accounts.models import User
from apps.accounts.tests.helpers import post
from apps.audit.models import AuditEvent
from apps.decisions.models import Decision
from apps.imports import safe_http, services
from apps.imports.models import ImportJob, ImportStatus
from apps.imports.safe_http import FetchError, FetchResult
from apps.imports.serializers import ImportJobSerializer
from apps.imports.tasks import process_import_job as process_import_job_task
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.projects.models import Membership, Project, ProjectStatus, Role
from apps.projects.tests.helpers import (
    add_member,
    anon_client,
    client_for,
    make_project,
    make_user,
    set_expired,
    set_revoked,
)
from apps.requirements.models import Category, Requirement, Room
from apps.suppliers.models import Supplier

_counter = itertools.count(1)
HTML = (
    b"<html><head><title>Kettle</title>"
    b'<meta property="og:title" content="OG Kettle">'
    b'<meta property="og:description" content="Great kettle">'
    b'<meta property="og:image" content="https://cdn.example.com/k.png">'
    b'<script type="application/ld+json">'
    b'{"@type":"Product","name":"Acme Kettle","brand":"Acme","sku":"AK-1",'
    b'"gtin":"4006381333931","offers":{"price":"19.99","priceCurrency":"GBP"}}'
    b"</script></head></html>"
)


@pytest.fixture(autouse=True)
def _clear_cache() -> Any:
    cache.clear()
    yield
    cache.clear()


pytestmark = pytest.mark.django_db


def _setup(settings: Any) -> tuple[Any, Any, Any]:
    settings.FEATURE_URL_IMPORT = True
    owner = make_user(f"owner-{next(_counter)}@example.com")
    project = make_project(owner)
    return owner, project, client_for(owner)


def _imports_path(project: Any) -> str:
    return f"/api/v1/projects/{project.id}/imports/"


def _fake_fetch(calls: list[dict[str, Any]], *, body: bytes = HTML) -> Any:
    def _fetch(url: str, *, max_bytes: int, timeout_seconds: float) -> FetchResult:
        calls.append({"url": url, "max_bytes": max_bytes, "timeout_seconds": timeout_seconds})
        return FetchResult(url=url, status_code=200, content_type="text/html", body=body)

    return _fetch


def _must_not_call(*args: Any, **kwargs: Any) -> Any:
    raise AssertionError("safe_http.fetch must not be called")


def _make_job(project: Any, user: Any, url: str = "https://shop.example.com/item") -> ImportJob:
    return ImportJob.objects.create(
        project=project,
        requested_by=user,
        url=url,
        status=ImportStatus.PENDING,
    )


# --------------------------------------------------------------------------- creation/audit


def test_s26_create_returns_202_pending_and_audits_ids_only(settings: Any) -> None:
    owner, project, client = _setup(settings)
    resp = post(
        client,
        _imports_path(project),
        {"url": "https://shop.example.com/item?secret=abc#frag"},
    )
    assert resp.status_code == 202, resp.content
    data = resp.json()
    job = ImportJob.objects.get(id=data["id"])
    assert job.project_id == project.id
    assert job.requested_by_id == owner.id
    assert job.url == "https://shop.example.com/item?secret=abc"
    assert job.status == ImportStatus.PENDING
    assert data["url"] == job.url
    assert data["status"] == "pending"
    assert data["result"] == {}
    assert data["error_code"] == ""
    assert data["completed_at"] is None
    assert data["project"] == str(project.id)
    assert data["requested_by"] == str(owner.id)
    audit = AuditEvent.objects.get(project_id=project.id, event_type="import.requested")
    assert audit.target_type == "import_job"
    assert audit.target_id == job.id
    assert audit.metadata == {}
    blob = json.dumps(audit.metadata)
    assert "shop.example.com" not in blob
    assert "secret" not in blob


def test_s26_create_enqueues_task_on_commit_by_id(
    settings: Any, django_capture_on_commit_callbacks: Any
) -> None:
    from unittest import mock

    owner, project, client = _setup(settings)
    with mock.patch("apps.imports.tasks.process_import_job.delay") as delay:
        with django_capture_on_commit_callbacks(execute=True):
            resp = post(client, _imports_path(project), {"url": "https://shop.example.com/item"})
            assert resp.status_code == 202
            assert delay.call_count == 0  # never before commit
        assert delay.call_count == 1
        job = ImportJob.objects.get()
        assert delay.call_args.args == (str(job.id),)


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "http://localhost/",
        "http://db/",
        "https://169.254.169.254/latest/meta-data/",
        "http://10.0.0.1/",
        "ftp://example.com/product",
        "http://user:pass@example.com/",
        "http://example.com:8080/",
        "http://example.com/a b",
        "",
        "https://shop.example.com/" + ("a" * 2050),
    ],
)
def test_s26_create_rejects_invalid_or_hostile_urls(settings: Any, url: str) -> None:
    owner, project, client = _setup(settings)
    resp = post(client, _imports_path(project), {"url": url})
    assert resp.status_code == 400, resp.content
    assert ImportJob.objects.count() == 0
    assert not AuditEvent.objects.filter(event_type="import.requested").exists()


def test_s26_create_requires_url_and_validates_feature_at_service(settings: Any) -> None:
    owner, project, client = _setup(settings)
    missing = post(client, _imports_path(project), {})
    assert missing.status_code == 400
    assert ImportJob.objects.count() == 0
    settings.FEATURE_URL_IMPORT = False
    with pytest.raises(NotFound):
        services.create_import_job(owner, project, {"url": "https://shop.example.com/"})
    assert ImportJob.objects.count() == 0


# --------------------------------------------------------------------------- feature-off policy


def test_s26_feature_off_fails_closed_for_every_actor(settings: Any) -> None:
    settings.FEATURE_URL_IMPORT = False
    owner = make_user("owner-off@example.com")
    project = make_project(owner)
    job = _make_job(project, owner)
    editor = make_user("editor-off@example.com")
    add_member(project, editor, Role.EDITOR)
    builder = make_user("builder-off@example.com")
    add_member(project, builder, Role.BUILDER)
    viewer = make_user("viewer-off@example.com")
    add_member(project, viewer, Role.VIEWER)
    nonmember = make_user("nonmember-off@example.com")
    revoked_user = make_user("revoked-off@example.com")
    revoked_m = add_member(project, revoked_user, Role.EDITOR)
    set_revoked(revoked_m, owner)
    expired_user = make_user("expired-off@example.com")
    expired_m = add_member(project, expired_user, Role.EDITOR)
    set_expired(expired_m)

    clients = {
        "owner": (client_for(owner), 404),
        "editor": (client_for(editor), 404),
        "builder": (client_for(builder), 403),
        "viewer": (client_for(viewer), 403),
        "anonymous": (anon_client(), 401),
        "nonmember": (client_for(nonmember), 404),
        "revoked": (client_for(revoked_user), 404),
        "expired": (client_for(expired_user), 404),
    }
    for actor, (client, expected) in clients.items():
        detail = client.get(f"{_imports_path(project)}{job.id}/")
        assert detail.status_code == expected, (actor, detail.status_code, detail.content)
        if actor == "anonymous":
            created = client.post(
                _imports_path(project),
                {"url": "https://shop.example.com/"},
                HTTP_X_CSRFTOKEN="x",
                format="json",
            )
        else:
            created = post(client, _imports_path(project), {"url": "https://shop.example.com/"})
        assert created.status_code == expected, (actor, created.status_code, created.content)
        assert b"19.99" not in detail.content
    assert ImportJob.objects.count() == 1  # no job created while disabled

    calls: list[dict[str, Any]] = []
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(safe_http, "fetch", _must_not_call)
        services.process_import_job(str(job.id))
    job.refresh_from_db()
    assert job.status == ImportStatus.FAILED
    assert job.error_code == "feature_disabled"
    assert job.result == {}
    assert calls == []


@pytest.mark.django_db
def test_s26_feature_off_repeated_posts_always_404_not_throttled(settings: Any) -> None:
    settings.FEATURE_URL_IMPORT = False
    owner = make_user("owner-off-repeat@example.com")
    project = make_project(owner)
    client = client_for(owner)
    path = _imports_path(project)
    for index in range(25):
        resp = post(client, path, {"url": f"https://shop.example.com/item{index}"})
        assert resp.status_code == 404, (index, resp.status_code, resp.content)
        assert resp.json()["error"]["code"] == "not_found"
    assert ImportJob.objects.count() == 0


@pytest.mark.django_db
def test_s26_feature_off_archived_project_post_is_404_before_conflict(settings: Any) -> None:
    settings.FEATURE_URL_IMPORT = False
    owner = make_user("owner-off-archived@example.com")
    project = make_project(owner)
    Project.objects.filter(id=project.id).update(status=ProjectStatus.ARCHIVED)
    client = client_for(owner)
    path = _imports_path(project)

    off = post(client, path, {"url": "https://shop.example.com/item"})
    assert off.status_code == 404, off.content
    assert off.json()["error"]["code"] == "not_found"
    assert ImportJob.objects.count() == 0

    # With the feature enabled the documented archived-project contract (409)
    # still applies for an otherwise-authorised write.
    settings.FEATURE_URL_IMPORT = True
    on = post(client, path, {"url": "https://shop.example.com/item"})
    assert on.status_code == 409, on.content
    assert ImportJob.objects.count() == 0


@pytest.mark.django_db
def test_s26_imports_post_throttled_20_per_hour_get_detail_not_throttled(
    settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, project, client = _setup(settings)
    monkeypatch.setattr(process_import_job_task, "delay", lambda *a, **k: None)
    cache.clear()
    path = _imports_path(project)
    created_ids: list[str] = []
    for index in range(20):
        resp = post(client, path, {"url": f"https://shop.example.com/item{index}"})
        assert resp.status_code == 202, (index, resp.status_code, resp.content)
        created_ids.append(resp.json()["id"])
    throttled = post(client, path, {"url": "https://shop.example.com/item-limit"})
    assert throttled.status_code == 429, throttled.content
    assert throttled.json()["error"]["code"] == "throttled"
    # GET detail has no throttle scope: it stays readable after POST throttle.
    detail = f"{path}{created_ids[0]}/"
    for _ in range(25):
        got = client.get(detail)
        assert got.status_code == 200, got.content
    assert ImportJob.objects.count() == 20


# --------------------------------------------------------------------------- worker pipeline


def test_s26_worker_success_stores_suggestions_only(
    settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, project, _client = _setup(settings)
    job = _make_job(project, owner)
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(safe_http, "fetch", _fake_fetch(calls))
    services.process_import_job(str(job.id))
    job.refresh_from_db()
    assert job.status == ImportStatus.SUCCEEDED
    assert job.error_code == ""
    assert job.completed_at is not None
    assert job.result["schema_version"] == 1
    assert job.result["title"] == "Kettle"
    assert job.result["og"]["title"] == "OG Kettle"
    assert job.result["product"]["name"] == "Acme Kettle"
    assert job.result["product"]["price"] == "19.99"
    assert isinstance(job.result["product"]["price"], str)
    assert calls == [
        {
            "url": job.url,
            "max_bytes": django_settings.URL_IMPORT_MAX_BYTES,
            "timeout_seconds": django_settings.URL_IMPORT_TIMEOUT_SECONDS,
        }
    ]


@pytest.mark.parametrize(
    "code",
    [
        "invalid_url",
        "blocked_address",
        "dns_failure",
        "connect_failure",
        "tls_failure",
        "timeout",
        "too_large",
        "unsupported_content_type",
        "unsupported_encoding",
        "http_status",
        "too_many_redirects",
        "redirect_downgrade",
        "invalid_response",
    ],
)
def test_s26_worker_maps_fetch_errors_to_error_code(
    settings: Any, monkeypatch: pytest.MonkeyPatch, code: str
) -> None:
    owner, project, _client = _setup(settings)
    job = _make_job(project, owner)

    def _raise(*args: Any, **kwargs: Any) -> Any:
        raise FetchError(code)

    monkeypatch.setattr(safe_http, "fetch", _raise)
    services.process_import_job(str(job.id))
    job.refresh_from_db()
    assert job.status == ImportStatus.FAILED
    assert job.error_code == code
    assert job.result == {}
    assert job.completed_at is not None


def test_s26_worker_generic_failure_is_sanitised(
    settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, project, _client = _setup(settings)
    job = _make_job(project, owner)

    def _boom(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("secret internal details")

    monkeypatch.setattr(safe_http, "fetch", _boom)
    services.process_import_job(str(job.id))
    job.refresh_from_db()
    assert job.status == ImportStatus.FAILED
    assert job.error_code == "invalid_response"
    assert job.result == {}
    assert "secret" not in json.dumps({"error_code": job.error_code, "result": job.result})


def test_s26_worker_is_idempotent_for_terminal_jobs(
    settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, project, _client = _setup(settings)
    job = _make_job(project, owner)
    ImportJob.objects.filter(id=job.id).update(
        status=ImportStatus.SUCCEEDED,
        result={"schema_version": 1, "title": "Saved"},
        completed_at=job.created_at,
    )
    monkeypatch.setattr(safe_http, "fetch", _must_not_call)
    services.process_import_job(str(job.id))
    job.refresh_from_db()
    assert job.status == ImportStatus.SUCCEEDED
    assert job.result["title"] == "Saved"


def test_s26_worker_handles_missing_or_bad_ids(settings: Any) -> None:
    settings.FEATURE_URL_IMPORT = True
    services.process_import_job("not-a-uuid")
    services.process_import_job("00000000-0000-0000-0000-000000000000")


@pytest.mark.parametrize("scenario", ["revoked", "expired", "role_changed", "archived", "inactive"])
def test_s26_worker_rechecks_membership_flag_and_project(
    settings: Any, monkeypatch: pytest.MonkeyPatch, scenario: str
) -> None:
    settings.FEATURE_URL_IMPORT = True
    owner = make_user(f"owner-{scenario}@example.com")
    project = make_project(owner)
    editor = make_user(f"editor-{scenario}@example.com")
    membership = add_member(project, editor, Role.EDITOR)
    job = services.create_import_job(editor, project, {"url": "https://shop.example.com/p"})
    if scenario == "revoked":
        set_revoked(membership, owner)
    elif scenario == "expired":
        set_expired(membership)
    elif scenario == "role_changed":
        Membership.objects.filter(id=membership.id).update(role=Role.BUILDER)
    elif scenario == "archived":
        Project.objects.filter(id=project.id).update(status=ProjectStatus.ARCHIVED)
    else:
        User.objects.filter(id=editor.id).update(is_active=False)

    monkeypatch.setattr(safe_http, "fetch", _must_not_call)
    services.process_import_job(str(job.id))
    job.refresh_from_db()
    assert job.status == ImportStatus.FAILED
    assert job.error_code == "forbidden"
    assert job.result == {}


def test_s26_worker_final_recheck_discards_result_if_revoked_mid_flight(
    settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, project, _client = _setup(settings)
    editor = make_user("editor-midflight@example.com")
    membership = add_member(project, editor, Role.EDITOR)
    job = services.create_import_job(editor, project, {"url": "https://shop.example.com/p"})

    def _revoke_during_fetch(url: str, **kwargs: Any) -> FetchResult:
        set_revoked(membership, owner)
        return FetchResult(url=url, status_code=200, content_type="text/html", body=HTML)

    monkeypatch.setattr(safe_http, "fetch", _revoke_during_fetch)
    services.process_import_job(str(job.id))
    job.refresh_from_db()
    assert job.status == ImportStatus.FAILED
    assert job.error_code == "forbidden"
    assert job.result == {}


def test_s26_worker_final_recheck_discards_result_if_disabled_mid_flight(
    settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, project, _client = _setup(settings)
    job = services.create_import_job(owner, project, {"url": "https://shop.example.com/p"})

    def _disable_during_fetch(url: str, **kwargs: Any) -> FetchResult:
        settings.FEATURE_URL_IMPORT = False
        return FetchResult(url=url, status_code=200, content_type="text/html", body=HTML)

    monkeypatch.setattr(safe_http, "fetch", _disable_during_fetch)
    services.process_import_job(str(job.id))
    job.refresh_from_db()
    assert job.status == ImportStatus.FAILED
    assert job.error_code == "feature_disabled"
    assert job.result == {}


# --------------------------------------------------------------------------- S26: suggestions only


def _product_fixture(project: Any, owner: Any) -> dict[str, Any]:
    category = Category.objects.create(project=project, name=f"ImportCat{next(_counter)}")
    room = Room.objects.create(project=project, name="Kitchen", room_type="kitchen")
    requirement = Requirement.objects.create(
        project=project,
        category=category,
        room=room,
        name="Kettle",
        quantity="1",
        status="approved",
    )
    option = ProductOption.objects.create(
        project=project,
        requirement=requirement,
        name="Saved Kettle",
        manufacturer="SavedCo",
        model_number="MOD-1",
        sku="OLD-SKU",
        colour="Steel",
        status="approved",
    )
    supplier = Supplier.objects.create(project=project, name="Saved Supplier")
    offer = Offer.objects.create(project=project, option=option, supplier=supplier)
    price = OfferPrice.objects.create(
        project=project,
        offer=offer,
        amount="99.0000",
        currency="GBP",
        tax_basis="inclusive",
        captured_on=date(2026, 1, 1),
        created_by=owner,
    )
    decision = Decision.objects.create(
        project=project,
        requirement=requirement,
        option=option,
        quantity="1",
        state="approved",
        is_exclusive=True,
        proposed_by=owner,
        decided_by=owner,
    )
    return {
        "category": category,
        "room": room,
        "requirement": requirement,
        "option": option,
        "offer": offer,
        "price": price,
        "decision": decision,
    }


def test_s26_import_never_creates_or_overwrites_product_records(
    settings: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    owner, project, client = _setup(settings)
    fixture = _product_fixture(project, owner)
    option_before = ProductOption.objects.values().get(id=fixture["option"].id)
    counts_before = {
        "options": ProductOption.objects.count(),
        "offers": Offer.objects.count(),
        "prices": OfferPrice.objects.count(),
        "decisions": Decision.objects.count(),
    }
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(safe_http, "fetch", _fake_fetch(calls))

    resp = post(client, _imports_path(project), {"url": "https://shop.example.com/item"})
    assert resp.status_code == 202
    job = ImportJob.objects.get(id=resp.json()["id"])
    services.process_import_job(str(job.id))
    job.refresh_from_db()
    assert job.status == ImportStatus.SUCCEEDED
    assert job.result["product"]["name"] == "Acme Kettle"
    assert job.result["product"]["price"] == "19.99"
    # Suggestion only: saved option/offers/prices/decisions are untouched and
    # no price or offer record is created by extraction/import.
    assert ProductOption.objects.values().get(id=fixture["option"].id) == option_before
    assert ProductOption.objects.count() == counts_before["options"]
    assert Offer.objects.count() == counts_before["offers"]
    assert OfferPrice.objects.count() == counts_before["prices"]
    assert Decision.objects.count() == counts_before["decisions"]
    # The job's result stays on the ImportJob; the product option URL is not
    # auto-written either.
    option = ProductOption.objects.get(id=fixture["option"].id)
    assert option.product_url != "https://shop.example.com/item"


def test_s26_result_redacted_for_external_members_and_missing_context(settings: Any) -> None:
    owner, project, _client = _setup(settings)
    fixture = _product_fixture(project, owner)
    job = ImportJob.objects.create(
        project=project,
        requested_by=owner,
        url="https://shop.example.com/item",
        status=ImportStatus.SUCCEEDED,
        result={
            "schema_version": 1,
            "title": "Kettle",
            "og": {"title": "OG", "description": "D", "image_url": ""},
            "product": {
                "name": "Secret",
                "brand": "B",
                "sku": "S",
                "gtin": "G",
                "price": "4242.99",
                "price_currency": "GBP",
            },
        },
    )
    internal_member = SimpleNamespace(is_external=False, project_id=project.id)
    external_member = SimpleNamespace(is_external=True, project_id=project.id)
    data_internal = ImportJobSerializer(job, context={"member": internal_member}).data
    data_external = ImportJobSerializer(job, context={"member": external_member}).data
    data_missing = ImportJobSerializer(job, context={}).data
    assert data_internal["result"]["product"]["price"] == "4242.99"
    assert "result" not in data_external
    assert "result" not in data_missing
    assert "4242.99" not in json.dumps(dict(data_external))
    # The fixture option is still untouched.
    assert ProductOption.objects.filter(id=fixture["option"].id).count() == 1


@pytest.mark.parametrize(
    ("actor", "expected"),
    [
        ("owner", 200),
        ("editor", 200),
        ("builder", 403),
        ("viewer", 403),
        ("anonymous", 401),
        ("nonmember", 404),
        ("revoked", 404),
        ("expired", 404),
    ],
)
def test_s26_actor_matrix_never_exposes_price_suggestions(
    settings: Any, actor: str, expected: int
) -> None:
    settings.FEATURE_URL_IMPORT = True
    owner = make_user(f"owner-s26-{actor}@example.com")
    project = make_project(owner)
    job = ImportJob.objects.create(
        project=project,
        requested_by=owner,
        url="https://shop.example.com/item",
        status=ImportStatus.SUCCEEDED,
        result={
            "schema_version": 1,
            "title": "Kettle",
            "og": {"title": "OG", "description": "D", "image_url": ""},
            "product": {
                "name": "Secret",
                "brand": "B",
                "sku": "S",
                "gtin": "G",
                "price": "777.77",
                "price_currency": "GBP",
            },
        },
    )
    if actor == "owner":
        client = client_for(owner)
    elif actor == "anonymous":
        client = anon_client()
    else:
        if actor == "nonmember":
            user = make_user(f"nonmember-s26-{actor}@example.com")
            client = client_for(user)
        elif actor == "revoked":
            user = make_user(f"revoked-s26-{actor}@example.com")
            membership = add_member(project, user, Role.EDITOR)
            set_revoked(membership, owner)
            client = client_for(user)
        elif actor == "expired":
            user = make_user(f"expired-s26-{actor}@example.com")
            membership = add_member(project, user, Role.EDITOR)
            set_expired(membership)
            client = client_for(user)
        else:
            role = (
                Role.EDITOR
                if actor == "editor"
                else Role.BUILDER
                if actor == "builder"
                else Role.VIEWER
            )
            user = make_user(f"{actor}-s26-{actor}@example.com")
            add_member(project, user, role)
            client = client_for(user)
    resp = client.get(f"{_imports_path(project)}{job.id}/")
    assert resp.status_code == expected, (actor, resp.status_code, resp.content)
    if expected == 200:
        body = resp.json()
        assert body["result"]["product"]["price"] == "777.77"
    else:
        assert b"777.77" not in resp.content
        assert b'"price"' not in resp.content
        assert b'"result"' not in resp.content


def test_s26_detail_cross_project_job_is_404_and_own_project_works(settings: Any) -> None:
    settings.FEATURE_URL_IMPORT = True
    owner = make_user("owner-s26-cross-project@example.com")
    project_a = make_project(owner, name="House A")
    project_b = make_project(owner, name="House B")
    job_a = _make_job(project_a, owner, "https://shop.example.com/a")
    job_b = _make_job(project_b, owner, "https://shop.example.com/b")
    client = client_for(owner)

    # The same user is an owner of both projects; project scoping must still
    # hide a job of B under A's URL (and vice versa) with the generic 404.
    cross_b_via_a = client.get(f"{_imports_path(project_a)}{job_b.id}/")
    assert cross_b_via_a.status_code == 404, cross_b_via_a.content
    assert cross_b_via_a.json()["error"]["code"] == "not_found"
    assert b"shop.example.com/b" not in cross_b_via_a.content
    assert str(job_b.id).encode() not in cross_b_via_a.content

    cross_a_via_b = client.get(f"{_imports_path(project_b)}{job_a.id}/")
    assert cross_a_via_b.status_code == 404, cross_a_via_b.content

    # The authorised actor can still fetch each job through its own project.
    own_b = client.get(f"{_imports_path(project_b)}{job_b.id}/")
    assert own_b.status_code == 200, own_b.content
    assert own_b.json()["id"] == str(job_b.id)
    assert own_b.json()["url"] == "https://shop.example.com/b"

    own_a = client.get(f"{_imports_path(project_a)}{job_a.id}/")
    assert own_a.status_code == 200, own_a.content
    assert own_a.json()["id"] == str(job_a.id)

    # A member of A who is not a member of B is denied the B job under both
    # project URLs.
    other = make_user("other-s26-cross-project@example.com")
    add_member(project_a, other, Role.EDITOR)
    other_client = client_for(other)
    via_a = other_client.get(f"{_imports_path(project_a)}{job_b.id}/")
    assert via_a.status_code == 404, via_a.content
    via_b = other_client.get(f"{_imports_path(project_b)}{job_b.id}/")
    assert via_b.status_code == 404, via_b.content


def test_s26_task_routes_to_imports_queue_with_tight_limits(settings: Any) -> None:
    # Phase 4B/Phase 5 (ADR 0046): the D-32 ImportJob soft-retention task runs
    # on the default worker even when the optional imports profile is off;
    # process_import_job stays on the isolated imports queue with 2 retries.
    from procrastinate import RetryStrategy
    from procrastinate.contrib.django import app as procrastinate_app

    from apps.imports import tasks as import_tasks

    raw_import = procrastinate_app.tasks["apps.imports.tasks.process_import_job"]
    raw_retention = procrastinate_app.tasks["apps.imports.tasks.apply_import_job_retention"]
    assert raw_import.queue == "imports"
    assert raw_retention.queue == "default"
    assert process_import_job_task.name == "apps.imports.tasks.process_import_job"
    assert process_import_job_task.queue == "imports"
    assert process_import_job_task.pass_context is True
    retry = raw_import.retry_strategy
    assert isinstance(retry, RetryStrategy)
    assert retry.max_attempts == 2
    assert import_tasks.process_import_job is process_import_job_task
