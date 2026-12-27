"""Room screen read model and the where-to-buy part of the comparison."""

import uuid
from decimal import Decimal
from typing import Any

import pytest

from apps.media.models import AssetLink, MediaAsset
from apps.products.tests.helpers import (
    approved_option_with_offer,
    make_branch,
    make_offer,
    make_option,
    make_price,
    make_supplier,
)
from apps.projects.models import Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user
from apps.requirements.tests.helpers import make_requirement, make_room


def _setup() -> tuple[Any, Any, Any]:
    owner = make_user("room-owner@example.com")
    project = make_project(owner)
    return owner, project, client_for(owner)


def _get(client: Any, project: Any, **params: Any) -> Any:
    return client.get(f"/api/v1/projects/{project.id}/room-items/", params)


def _photo(project: Any, owner: Any, target_type: str, target_id: Any, **kwargs: Any) -> MediaAsset:
    link = {k: kwargs.pop(k) for k in ("is_cover", "sort_order") if k in kwargs}
    kwargs = {"status": "ready", "content_type": "image/png", "kind": "photo"} | kwargs
    asset = MediaAsset.objects.create(project=project, uploaded_by=owner, **kwargs)
    AssetLink.objects.create(
        project=project, asset=asset, target_type=target_type, target_id=target_id, **link
    )
    return asset


@pytest.mark.django_db
def test_room_items_show_chosen_product_and_put_the_next_action_first() -> None:
    owner, project, client = _setup()
    room = make_room(project)
    worktop = make_requirement(project, name="Worktop", room=room, status="approved")
    tiles = make_requirement(project, name="Wall tiles", room=room, status="shortlisted")
    make_requirement(project, name="Taps", room=room, status="installed")
    make_requirement(project, name="Dropped", room=room, status="cancelled")
    make_requirement(project, name="Elsewhere", room=make_room(project, "Hall"))
    make_requirement(project, name="Loose")
    option, offer, _price = approved_option_with_offer(project, owner, worktop)
    make_option(project, tiles, name="White")
    make_option(project, tiles, name="Green", status="shortlisted")
    make_option(project, tiles, name="Red", status="rejected")

    resp = _get(client, project, room=room.id)
    assert resp.status_code == 200, resp.content
    rows = resp.json()["results"]
    assert [(r["name"], r["group"]) for r in rows] == [
        ("Wall tiles", "needs_decision"),
        ("Worktop", "to_buy"),
        ("Taps", "done"),
    ]
    assert rows[0]["alternatives"] == 2 and rows[0]["chosen"] == []
    assert rows[1]["chosen"] == [
        {
            "id": str(option.id),
            "name": "ApprovedOpt",
            "supplier_id": str(offer.supplier_id),
            "supplier_name": offer.supplier.name,
            "converted_unit_price": "10.0000",
            "unpriced": False,
        }
    ]
    loose = _get(client, project, unassigned="true").json()["results"]
    assert [(r["name"], r["group"]) for r in loose] == [("Loose", "other")]


@pytest.mark.django_db
def test_room_items_of_all_rooms_or_of_one_visible_room() -> None:
    owner, project, client = _setup()
    room = make_room(project)
    foreign = make_room(make_project(owner, name="Other"), "Foreign")
    make_requirement(project, name="Here", room=room)
    make_requirement(project, name="Loose")
    rows = _get(client, project).json()["results"]
    assert [(r["name"], r["room_name"]) for r in rows] == [("Here", room.name), ("Loose", None)]
    make_requirement(project, name="Dropped", room=room, status="cancelled")
    assert _get(client, project).json()["count"] == 2
    every = _get(client, project, cancelled="true").json()["results"]
    assert {(r["name"], r["status"]) for r in every} >= {("Dropped", "cancelled")}
    assert _get(client, project, room=room.id, unassigned="true").status_code == 400
    for bad in (foreign.id, uuid.uuid4(), "not-a-uuid"):
        assert _get(client, project, room=bad).status_code == 404, bad


@pytest.mark.django_db
def test_room_items_cover_prefers_the_chosen_product_then_the_marked_cover() -> None:
    owner, project, client = _setup()
    room = make_room(project)
    item = make_requirement(project, room=room, status="approved")

    def cover() -> Any:
        return _get(client, project, room=room.id).json()["results"][0]["cover_asset_id"]

    assert cover() is None
    _photo(project, owner, "requirement", item.id, status="pending_scan")
    _photo(project, owner, "requirement", item.id, content_type="application/pdf")
    assert cover() is None
    first = _photo(project, owner, "requirement", item.id)
    assert cover() == str(first.id)
    marked = _photo(project, owner, "requirement", item.id, is_cover=True, sort_order=5)
    assert cover() == str(marked.id)
    _photo(project, owner, "product_option", make_option(project, item, name="Other").id)
    assert cover() == str(marked.id)
    option, _offer, _price = approved_option_with_offer(project, owner, item)
    product = _photo(project, owner, "product_option", option.id)
    assert cover() == str(product.id)


@pytest.mark.django_db
def test_room_items_foreign_currency_is_unpriced() -> None:
    owner, project, client = _setup()
    room = make_room(project)
    item = make_requirement(project, room=room, status="approved")
    approved_option_with_offer(project, owner, item, currency="USD")
    chosen = _get(client, project, room=room.id).json()["results"][0]["chosen"][0]
    assert chosen["converted_unit_price"] is None and chosen["unpriced"] is True


@pytest.mark.django_db
@pytest.mark.parametrize("sees_prices", [False, True])
def test_s05_room_items_and_where_to_buy_for_external_members(sees_prices: bool) -> None:
    owner, project, _client = _setup()
    builder = make_user("room-builder@example.com")
    add_member(project, builder, Role.BUILDER, can_view_prices=sees_prices)
    client = client_for(builder)
    room = make_room(project)
    item = make_requirement(project, name="Worktop", room=room, status="approved")
    make_requirement(project, name="Secret", room=room, status="shortlisted")
    option, offer, _price = approved_option_with_offer(project, owner, item)
    rival = make_offer(project, option, make_supplier(project, name="Rival store"))
    make_price(project, rival, owner, amount=Decimal("9.0000"))
    make_offer(project, make_option(project, item, name="Unchosen"))
    _photo(project, owner, "requirement", item.id, visibility="internal")

    rows = _get(client, project, room=room.id).json()["results"]
    assert [r["name"] for r in rows] == ["Worktop"]
    assert rows[0]["alternatives"] == 1
    assert rows[0]["cover_asset_id"] is None
    chosen = rows[0]["chosen"][0]
    assert chosen["converted_unit_price"] == ("10.0000" if sees_prices else None)
    assert chosen["unpriced"] is False

    shared = _photo(project, owner, "requirement", item.id, visibility="shared")
    assert _get(client, project, room=room.id).json()["results"][0]["cover_asset_id"] == str(
        shared.id
    )

    url = f"/api/v1/projects/{project.id}/requirements/{item.id}/comparison/"
    stores = client.get(url).json()["where_to_buy"]
    assert [o["offer_id"] for s in stores for o in s["offers"]] == [str(offer.id)]
    entry = stores[0]["offers"][0]
    assert entry["converted_unit_price"] == ("10.0000" if sees_prices else None)
    assert (entry["captured_on"] is not None) is sees_prices
    assert entry["unpriced"] is False


@pytest.mark.django_db
def test_comparison_groups_offers_by_store() -> None:
    owner, project, client = _setup()
    item = make_requirement(project)
    oak, slate = make_option(project, item, name="Oak"), make_option(project, item, name="Slate")
    acorn, birch = make_supplier(project, name="Acorn"), make_supplier(project, name="Birch")
    town = make_branch(project, birch, name="Town")
    first = make_offer(project, oak, birch, branch=town, lead_time_days=5)
    make_price(project, first, owner)
    make_offer(project, slate, birch, branch=town)
    make_offer(project, oak, acorn)
    make_offer(project, oak, acorn, archived_at="2026-01-01T00:00:00Z")
    make_offer(project, make_option(project, item, name="No", status="rejected"), acorn)

    url = f"/api/v1/projects/{project.id}/requirements/{item.id}/comparison/"
    stores = client.get(url).json()["where_to_buy"]
    assert [
        (s["supplier"]["name"], (s["branch"] or {}).get("name"), len(s["offers"])) for s in stores
    ] == [("Acorn", None, 1), ("Birch", "Town", 2)]
    entry = stores[1]["offers"][0]
    assert (entry["option_name"], entry["converted_unit_price"], entry["lead_time_days"]) == (
        "Oak",
        "10.0000",
        5,
    )
    assert stores[1]["offers"][1]["unpriced"] is True


@pytest.mark.django_db
def test_room_items_show_an_alternative_until_one_is_chosen() -> None:
    owner, project, client = _setup()
    item = make_requirement(project, room=make_room(project))
    rejected = make_option(project, item, name="No", status="rejected")
    _photo(project, owner, "product_option", rejected.id)
    assert _get(client, project).json()["results"][0]["cover_asset_id"] is None
    photo = _photo(project, owner, "product_option", make_option(project, item).id)
    assert _get(client, project).json()["results"][0]["cover_asset_id"] == str(photo.id)


@pytest.mark.django_db
def test_comparison_shows_a_photo_of_each_alternative() -> None:
    owner, project, client = _setup()
    item = make_requirement(project)
    pictured = make_option(project, item, name="Oak")
    make_option(project, item, name="Cork")
    photo = _photo(project, owner, "product_option", pictured.id)
    url = f"/api/v1/projects/{project.id}/requirements/{item.id}/comparison/"
    rows = {row["name"]: row["cover_asset_id"] for row in client.get(url).json()["options"]}
    assert rows == {"Oak": str(photo.id), "Cork": None}


@pytest.mark.django_db
def test_an_alternative_never_shows_an_internal_photo_to_a_builder() -> None:
    owner, project, _client = _setup()
    item = make_requirement(project, status="approved")
    option, _offer, _price = approved_option_with_offer(project, owner, item)
    _photo(project, owner, "product_option", option.id, visibility="internal")
    builder = make_user("cover-builder@example.com")
    add_member(project, builder, Role.BUILDER)
    url = f"/api/v1/projects/{project.id}/requirements/{item.id}/comparison/"
    rows = client_for(builder).get(url).json()["options"]
    assert [row["cover_asset_id"] for row in rows] == [None]
