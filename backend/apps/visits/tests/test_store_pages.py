"""Store list and store page read models."""

import uuid
from datetime import date
from typing import Any

import pytest
from django.utils import timezone

from apps.products.tests.helpers import make_offer, make_option, make_price, make_supplier
from apps.projects.tests.helpers import client_for, make_project, make_user
from apps.requirements.tests.helpers import make_requirement, make_room
from apps.visits.models import SupplierVisit


def _setup() -> tuple[Any, Any, Any]:
    owner = make_user("stores-owner@example.com")
    project = make_project(owner)
    return owner, project, client_for(owner)


def _visit(project: Any, owner: Any, supplier: Any, day: int, *options: Any) -> SupplierVisit:
    visit = SupplierVisit.objects.create(
        project=project, supplier=supplier, visited_on=date(2026, 1, day), visited_by=owner
    )
    visit.options.set(options)
    return visit


@pytest.mark.django_db
def test_store_products_come_from_offers_and_visits_room_by_room() -> None:
    owner, project, client = _setup()
    store = make_supplier(project, name="Tile Depot")
    other = make_supplier(project, name="Elsewhere")
    room = make_room(project, "Bathroom")
    tiles = make_requirement(project, name="Wall tiles", room=room)
    tap = make_requirement(project, name="Tap")
    offered = make_option(project, tiles, name="Blue tile")
    make_price(project, make_offer(project, offered, store), owner, amount="24.90")
    make_price(project, make_offer(project, offered, other), owner, amount="1.00")
    seen = make_option(project, tap, name="Chrome tap")
    loose = make_option(project, None, name="Zinc lamp", is_draft=True)
    make_offer(project, make_option(project, tiles, name="Not here"), other)
    gone = make_option(project, tiles, name="Gone")
    make_offer(project, gone, store)
    gone.archived_at = timezone.now()
    gone.save()
    _visit(project, owner, store, 5, seen, loose)
    _visit(project, owner, store, 9, seen)
    hidden = _visit(
        project, owner, store, 20, seen, make_option(project, tap, name="Cancelled trip")
    )
    hidden.archived_at = timezone.now()
    hidden.save()

    resp = client.get(f"/api/v1/projects/{project.id}/suppliers/{store.id}/products/")
    assert resp.status_code == 200, resp.content
    rows = resp.json()["results"]
    assert [
        (r["name"], r["room_name"], r["requirement_name"], r["last_seen_on"]) for r in rows
    ] == [
        ("Blue tile", "Bathroom", "Wall tiles", None),
        ("Chrome tap", None, "Tap", "2026-01-09"),
        ("Zinc lamp", None, None, "2026-01-05"),
    ]
    assert rows[0]["converted_unit_price"] is not None
    assert rows[0]["converted_unit_price"].startswith("24.9")
    assert rows[1]["converted_unit_price"] is None

    listed = client.get(f"/api/v1/projects/{project.id}/supplier-overviews/").json()["results"]
    assert [
        (r["name"], r["visit_count"], r["last_visited_on"], r["product_count"]) for r in listed
    ] == [("Elsewhere", 0, None, 2), ("Tile Depot", 2, "2026-01-09", 3)]


@pytest.mark.django_db
def test_store_pages_stay_inside_the_project_and_filter() -> None:
    owner, project, client = _setup()
    store = make_supplier(project, name="Tile Depot")
    foreign = make_supplier(make_project(owner, name="Other"), name="Foreign")
    base = f"/api/v1/projects/{project.id}"
    for bad in (foreign.id, uuid.uuid4()):
        assert client.get(f"{base}/suppliers/{bad}/products/").status_code == 404

    def names(**params: str) -> list[str]:
        resp = client.get(f"{base}/supplier-overviews/", params)
        assert resp.status_code == 200, resp.content
        return [row["name"] for row in resp.json()["results"]]

    assert names() == ["Tile Depot"]
    assert names(search="depot") == ["Tile Depot"]
    assert names(search="nothing") == []
    store.archived_at = timezone.now()
    store.save()
    assert names() == []
    assert names(archived="true") == ["Tile Depot"]
