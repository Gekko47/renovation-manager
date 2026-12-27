"""One place per photo, photos without a place, and default names (ADR 0071)."""

from typing import Any

import pytest

from apps.accounts.tests.helpers import csrf_token
from apps.media.models import AssetLink, MediaAsset
from apps.media.tests.helpers import make_jpeg_bytes, upload
from apps.products.models import ProductOption
from apps.products.tests.helpers import make_offer, make_option, make_supplier
from apps.projects.models import Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user
from apps.requirements.models import Category, CategoryKind, Requirement
from apps.requirements.tests.helpers import make_requirement, make_room
from tests.query_helpers import QUERY_ROW_COUNT, assert_paginated_list_bounded, seed_rows

pytestmark = pytest.mark.django_db


@pytest.fixture
def home() -> dict[str, Any]:
    owner = make_user("photo-owner@example.com")
    project = make_project(owner)
    kitchen = make_room(project, "Kitchen", sort_order=1)
    bathroom = make_room(project, "Bathroom", sort_order=2)
    tiles = Category.objects.get(project=project, kind=CategoryKind.TILES)
    return {
        "owner": owner,
        "project": project,
        "client": client_for(owner),
        "kitchen": kitchen,
        "bathroom": bathroom,
        "floor": make_requirement(project, name="Floor", room=kitchen),
        "tiles": make_requirement(project, name="Tiles", room=bathroom, category=tiles),
        "url": f"/api/v1/projects/{project.id}",
    }


def _photo(home: dict[str, Any], label: str = "", **kwargs: Any) -> MediaAsset:
    fields = {"kind": "photo", "status": "ready", "content_type": "image/jpeg"} | kwargs
    return MediaAsset.objects.create(
        project=home["project"], uploaded_by=home["owner"], label=label, **fields
    )


def _post(home: dict[str, Any], path: str, data: dict[str, Any]) -> Any:
    client = home["client"]
    return client.post(home["url"] + path, data, HTTP_X_CSRFTOKEN=csrf_token(client), format="json")


def _link(home: dict[str, Any], asset: MediaAsset, kind: str, target: Any, **extra: Any) -> Any:
    return _post(
        home,
        f"/assets/{asset.id}/links/",
        {"target_type": kind, "target_id": str(target.id), **extra},
    )


def _rows(home: dict[str, Any], query: str = "") -> list[dict[str, Any]]:
    resp = home["client"].get(f"{home['url']}/photos/{query}")
    assert resp.status_code == 200, resp.content
    return list(resp.json()["results"])


def _targets(asset: MediaAsset) -> set[tuple[str, Any]]:
    return set(AssetLink.objects.filter(asset=asset).values_list("target_type", "target_id"))


# --- One place ---


def test_a_new_place_replaces_the_old_one_in_another_room(home: dict[str, Any]) -> None:
    asset = _photo(home)
    assert _link(home, asset, "room", home["kitchen"]).status_code == 201
    white = make_option(home["project"], home["tiles"], name="White")
    assert _link(home, asset, "product_option", white).status_code == 201
    assert _targets(asset) == {("product_option", white.id)}
    grey = make_option(home["project"], home["tiles"], name="Grey")
    offer = make_offer(home["project"], grey)
    for kind, target in (
        ("product_option", grey),
        ("offer", offer),
        ("requirement", home["floor"]),
        ("room", home["kitchen"]),
    ):
        assert _link(home, asset, kind, target).status_code == 201
        assert _targets(asset) == {(kind, target.id)}


def test_a_store_is_not_a_place(home: dict[str, Any]) -> None:
    asset = _photo(home)
    store = make_supplier(home["project"])
    assert _link(home, asset, "requirement", home["floor"]).status_code == 201
    assert _link(home, asset, "supplier", store).status_code == 201
    assert len(_targets(asset)) == 2


def test_a_refused_place_leaves_the_old_one(home: dict[str, Any]) -> None:
    asset = _photo(home)
    _link(home, asset, "requirement", home["floor"])
    other = make_requirement(make_project(home["owner"], name="Other"))
    assert _link(home, asset, "requirement", other).status_code == 400
    assert _link(home, asset, "requirement", home["tiles"], needs_place=True).status_code == 400
    assert _targets(asset) == {("requirement", home["floor"].id)}


# --- Without a place ---


def test_choosing_the_place_later_keeps_the_room(home: dict[str, Any]) -> None:
    resp = upload(
        home["client"],
        home["project"].id,
        make_jpeg_bytes(),
        filename="tap.jpg",
        kind="photo",
        link_type="room",
        link_id=str(home["kitchen"].id),
        needs_place=True,
    )
    assert resp.status_code == 202, resp.content
    asset = MediaAsset.objects.get(id=resp.json()["id"])
    _photo(home, "No link")
    MediaAsset.objects.filter(status="pending_scan").update(status="ready")

    rows = {row["label"]: row for row in _rows(home, "?state=unplaced")}
    assert len(rows) == 2
    assert rows[asset.label]["taken_for"] == str(home["kitchen"].id)
    assert rows[asset.label]["places"] == []
    assert [row["asset"] for row in _rows(home, f"?room={home['kitchen'].id}")] == [str(asset.id)]
    summary = home["client"].get(f"{home['url']}/photos/summary/").json()
    assert summary["unplaced"] == 2 and summary["several_rooms"] == 0
    assert {"room": str(home["kitchen"].id), "placed": 0, "unplaced": 1} in summary["rooms"]

    # "It shows the room itself" is a place too.
    assert _link(home, asset, "room", home["kitchen"]).status_code == 201
    assert [row["label"] for row in _rows(home, "?state=unplaced")] == ["No link"]
    assert _link(home, asset, "room", home["kitchen"]).status_code == 409


def test_what_counts_as_a_place(home: dict[str, Any]) -> None:
    project = home["project"]
    draft = make_option(project, None, name="Loose tap", is_draft=True)
    for label, target_type, target in (
        ("draft", "product_option", draft),
        ("store", "supplier", make_supplier(project)),
        ("item", "requirement", home["floor"]),
        ("gone", "requirement", make_requirement(project, archived_at="2026-01-01T00:00:00Z")),
    ):
        AssetLink.objects.create(
            project=project,
            asset=_photo(home, label),
            target_type=target_type,
            target_id=target.id,
        )
    _photo(home, "receipt", kind="receipt")
    _photo(home, "deleted", status="deleted")
    states = {row["label"]: row["state"] for row in _rows(home)}
    # A photo of something archived is hidden with it, not "lost".
    assert states == {"draft": "unplaced", "store": "placed", "item": "placed"}
    row = _rows(home, "?state=unplaced")[0]
    assert (row["draft"], row["draft_name"]) == (str(draft.id), "Loose tap")


def test_photos_already_in_two_rooms_are_listed_and_left_alone(home: dict[str, Any]) -> None:
    asset = _photo(home)
    white = make_option(home["project"], home["tiles"], name="White")
    for target_type, target in (("room", home["kitchen"]), ("product_option", white)):
        AssetLink.objects.create(
            project=home["project"], asset=asset, target_type=target_type, target_id=target.id
        )
    rows = _rows(home, "?state=several_rooms")
    assert {place["room_name"] for place in rows[0]["places"]} == {"Kitchen", "Bathroom"}
    assert home["client"].get(f"{home['url']}/photos/summary/").json()["several_rooms"] == 1
    assert len(_targets(asset)) == 2


def test_photos_follow_the_order_of_the_rooms(home: dict[str, Any]) -> None:
    for label, target in (("b", home["tiles"]), ("a", home["floor"])):
        AssetLink.objects.create(
            project=home["project"],
            asset=_photo(home, label),
            target_type="requirement",
            target_id=target.id,
        )
    _photo(home, "none")
    rows = _rows(home)
    assert [row["label"] for row in rows] == ["a", "b", "none"]
    place = rows[1]["places"][0]
    assert (place["room_name"], place["item_name"], place["category_kind"]) == (
        "Bathroom",
        "Tiles",
        "tiles",
    )
    for query in ("?state=nowhere", "?room=not-a-uuid"):
        resp = home["client"].get(f"{home['url']}/photos/{query}")
        assert resp.status_code in (400, 404)


def test_s05_photos_tell_a_builder_only_about_shared_things(home: dict[str, Any]) -> None:
    builder = make_user("photo-builder@example.com")
    add_member(home["project"], builder, Role.BUILDER)
    approved = make_requirement(
        home["project"], name="Worktop", room=home["kitchen"], status="approved"
    )
    secret = make_option(home["project"], home["tiles"], name="Secret tile")
    for label, visibility, target_type, target in (
        ("shown", "shared", "requirement", approved),
        ("private", "internal", "requirement", approved),
        ("undecided", "shared", "product_option", secret),
    ):
        AssetLink.objects.create(
            project=home["project"],
            asset=_photo(home, label, visibility=visibility),
            target_type=target_type,
            target_id=target.id,
        )
    client = client_for(builder)
    body = client.get(f"{home['url']}/photos/")
    assert [row["label"] for row in body.json()["results"]] == ["shown"]
    assert "Secret tile" not in body.content.decode()
    assert client.get(f"{home['url']}/photos/summary/").json()["unplaced"] == 0


def test_photos_1000_rows_query_count_bounded(home: dict[str, Any]) -> None:
    project = home["project"]
    items = seed_rows(
        Requirement,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "room": home["kitchen"],
            "category": home["tiles"].category,
            "name": f"Item {i}",
            "quantity": 1,
        },
    )
    options = seed_rows(
        ProductOption,
        QUERY_ROW_COUNT,
        lambda i: {"project": project, "requirement": items[i], "name": f"Option {i}"},
    )
    assets = seed_rows(
        MediaAsset,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "uploaded_by": home["owner"],
            "kind": "photo",
            "status": "ready",
        },
    )
    seed_rows(
        AssetLink,
        QUERY_ROW_COUNT,
        lambda i: {
            "project": project,
            "asset": assets[i],
            "target_type": "product_option",
            "target_id": options[i].id,
        },
    )
    assert_paginated_list_bounded(
        home["client"],
        f"{home['url']}/photos/",
        expected_count=QUERY_ROW_COUNT,
        max_queries=15,
        label="photos",
    )


# --- Names nobody has to type ---


def test_names_are_filled_in_when_left_out(home: dict[str, Any]) -> None:
    tiles = str(home["tiles"].category_id)
    data = {"category": tiles, "room": str(home["kitchen"].id), "quantity": "1"}
    first = _post(home, "/requirements/", data)
    assert first.status_code == 201, first.content
    second = _post(home, "/requirements/", data).json()
    # The bathroom already has "Tiles"; the kitchen starts at its own first.
    assert (first.json()["name"], second["name"]) == ("Tiles", "Tiles 2")

    item = first.json()["id"]
    names = [_post(home, "/options/", {"requirement": item}).json()["name"] for _ in range(2)]
    assert names == ["Tiles 1", "Tiles 2"]
    named = _post(home, "/options/", {"requirement": item, "name": "White"}).json()
    assert named["name"] == "White"
    assert _post(home, "/options/", {"is_draft": True}).status_code == 400


def test_a_name_cannot_be_emptied(home: dict[str, Any]) -> None:
    client = home["client"]
    option = make_option(home["project"], home["floor"])
    for path in (f"/requirements/{home['floor'].id}/", f"/options/{option.id}/"):
        resp = client.patch(
            home["url"] + path,
            {"name": " "},
            HTTP_X_CSRFTOKEN=csrf_token(client),
            format="json",
        )
        assert resp.status_code == 400, path
