"""Queued captures replay safely (ADR 0058/0066): one product, photo, offer and price."""

import threading
import uuid
from collections.abc import Iterator
from typing import Any

import pytest
from django.core.cache import cache
from django.db import close_old_connections
from django.test import override_settings
from rest_framework.test import APIClient

from apps.accounts.tests.helpers import csrf_token
from apps.audit.models import AuditEvent
from apps.core.models import IdempotencyKey
from apps.media.models import MediaAsset
from apps.media.tests.helpers import assets_url, make_png_bytes, uploaded
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.projects.models import Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user
from apps.requirements.tests.helpers import make_requirement
from apps.suppliers.tests.helpers import make_supplier


@pytest.fixture(autouse=True)
def _clear() -> Iterator[None]:
    cache.clear()
    yield
    cache.clear()


def _send(client: APIClient, url: str, body: dict[str, Any], key: str) -> Any:
    return client.post(
        url,
        body,
        format="json",
        HTTP_X_CSRFTOKEN=csrf_token(client),
        HTTP_IDEMPOTENCY_KEY=key,
    )


def _options(project: Any) -> str:
    return f"/api/v1/projects/{project.id}/options/"


@pytest.mark.django_db
def test_replayed_capture_creates_everything_once() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    requirement = make_requirement(project)
    supplier = make_supplier(project)
    keys = [str(uuid.uuid4()) for _ in range(4)]

    def run() -> list[tuple[int, Any]]:
        option = _send(client, _options(project), {"name": "Oak", "is_draft": True}, keys[0])
        base = f"{_options(project)}{option.json()['id']}/"
        offer = _send(client, f"{base}offers/", {"supplier": str(supplier.id)}, keys[1])
        price = _send(
            client,
            f"{base}offers/{offer.json()['id']}/prices/",
            {
                "amount": "12.50",
                "currency": project.currency,
                "tax_basis": project.price_basis,
                "captured_on": "2026-12-26",
            },
            keys[2],
        )
        done = _send(client, f"{base}complete/", {"requirement": str(requirement.id)}, keys[3])
        return [(r.status_code, r.json()) for r in (option, offer, price, done)]

    first = run()
    assert [status for status, _body in first] == [201, 201, 201, 200]
    events = AuditEvent.objects.filter(project_id=project.id).count()
    assert run() == first
    assert ProductOption.objects.count() == 1
    assert Offer.objects.count() == 1
    assert OfferPrice.objects.count() == 1
    assert AuditEvent.objects.filter(project_id=project.id).count() == events


@pytest.mark.django_db
def test_same_key_with_other_body_conflicts_and_no_key_is_an_ordinary_write() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    assert _send(client, _options(project), {"name": "A", "is_draft": True}, "k").status_code == 201
    other = _send(client, _options(project), {"name": "B", "is_draft": True}, "k")
    assert other.status_code == 409
    assert other.json()["error"]["code"] == "idempotency_conflict"
    for _ in range(2):
        _send(client, _options(project), {"name": "C", "is_draft": True}, "")
    assert ProductOption.objects.filter(name="C").count() == 2


@pytest.mark.django_db
def test_failed_write_is_not_remembered() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    assert _send(client, _options(project), {"name": "", "is_draft": True}, "k").status_code == 400
    assert not IdempotencyKey.objects.exists()
    assert _send(client, _options(project), {"name": "A", "is_draft": True}, "k").status_code == 201


@pytest.mark.django_db
def test_replay_is_isolated_by_user_and_project_and_rechecks_access() -> None:
    owner = make_user("owner@example.com")
    project, other_project = make_project(owner), make_project(owner)
    editor = make_user("editor@example.com")
    membership = add_member(project, editor, Role.EDITOR)
    body = {"name": "Mine", "is_draft": True}
    first = _send(client_for(owner), _options(project), body, "k").json()["id"]
    assert _send(client_for(owner), _options(other_project), body, "k").json()["id"] != first
    editor_client = client_for(editor)
    assert _send(editor_client, _options(project), body, "k").json()["id"] != first
    # Losing write access stops a replay, even of the member's own request.
    membership.role = Role.VIEWER
    membership.save(update_fields=["role"])
    assert _send(editor_client, _options(project), body, "k").status_code == 403


@pytest.mark.django_db
def test_replayed_photo_is_stored_once_and_compared_by_content(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        owner = make_user("owner@example.com")
        project = make_project(owner)
        client = client_for(owner)

        def send(data: bytes) -> Any:
            return client.post(
                assets_url(project.id),
                {"file": uploaded(data), "kind": "photo", "label": "Tap"},
                format="multipart",
                HTTP_X_CSRFTOKEN=csrf_token(client),
                HTTP_IDEMPOTENCY_KEY="photo",
            )

        first = send(make_png_bytes())
        assert first.status_code == 202, first.content
        files = sorted(p for p in tmp_path.rglob("*") if p.is_file())
        replay = send(make_png_bytes())
        assert replay.status_code == 202
        assert replay.json()["id"] == first.json()["id"]
        assert MediaAsset.objects.count() == 1
        assert sorted(p for p in tmp_path.rglob("*") if p.is_file()) == files
        assert send(make_png_bytes(width=9)).status_code == 409


@pytest.mark.django_db(transaction=True)
def test_overlapping_retries_wait_and_return_the_first_result() -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    clients = [client_for(owner) for _ in range(4)]
    barrier = threading.Barrier(len(clients))
    results: list[tuple[int, str]] = []

    def worker(client: APIClient) -> None:
        try:
            barrier.wait(timeout=10)
            resp = _send(client, _options(project), {"name": "Oak", "is_draft": True}, "same")
            results.append((resp.status_code, resp.json().get("id", "")))
        finally:
            close_old_connections()

    threads = [threading.Thread(target=worker, args=(client,)) for client in clients]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)
    assert len(results) == len(clients)
    assert {status for status, _id in results} == {201}
    assert len({option_id for _status, option_id in results}) == 1
    assert ProductOption.objects.count() == 1
