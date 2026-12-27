"""Adding photos, seeing where they would go, and confirming."""

import json
from collections.abc import Iterator
from datetime import timedelta
from typing import Any

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from procrastinate.contrib.django.models import ProcrastinateJob

from apps.accounts.tests.helpers import csrf_token
from apps.media.models import AssetLink, MediaAsset
from apps.media.tests.helpers import make_jpeg_bytes, upload
from apps.ocr import sandbox
from apps.products.models import Offer, OfferPrice, ProductOption
from apps.products.tests.helpers import make_option
from apps.projects.tests.helpers import client_for, make_project, make_user
from apps.requirements.models import Category, Requirement, Room
from apps.sorting import services
from apps.sorting.models import SortPhoto
from apps.suppliers.models import Supplier

pytestmark = pytest.mark.django_db


def post(client: Any, path: str, data: dict[str, Any]) -> Any:
    return client.post(path, data, HTTP_X_CSRFTOKEN=csrf_token(client), format="json")


def _text(*lines: tuple[str, float, float, float]) -> str:
    return json.dumps(
        [
            {"text": text, "score": 0.97, "x": x, "y": y, "w": 200, "h": height}
            for text, x, y, height in lines
        ]
    )


LABEL = _text(
    ("Tile Depot", 0, -80, 30),
    ("Harbour Oak", 0, 0, 40),
    ("€23.99", 0, 60, 60),
    ("HBX6147", 0, 130, 20),
)
ROW = _text(
    ("Harbour Oak", -500, 0, 30),
    ("€23.99", -500, 50, 50),
    ("Dune Oak", 500, 0, 30),
    ("€19.99", 500, 50, 50),
)


@pytest.fixture(autouse=True)
def _enabled(settings: Any) -> Iterator[None]:
    settings.FEATURE_OCR_IMPORT = True
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def scene(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    owner = make_user("sort-owner@example.com")
    project = make_project(owner)
    room = Room.objects.create(project=project, name="Hall")
    category = Category.objects.create(project=project, name="Interior")
    floor = Requirement.objects.create(
        project=project, room=room, category=category, name="Hall floor", quantity=1
    )
    store = Supplier.objects.create(project=project, name="Tile Depot")
    answers: list[str] = []
    points: list[int] = [0]
    monkeypatch.setattr(sandbox, "read_text", lambda image: answers.pop(0) if answers else "[]")
    monkeypatch.setattr(
        sandbox, "compare", lambda new, earlier: [(points[0], 2.7) for _ in earlier]
    )
    return {
        "owner": owner,
        "project": project,
        "client": client_for(owner),
        "floor": floor,
        "store": store,
        "answers": answers,
        "points": points,
        "url": f"/api/v1/projects/{project.id}/sort-photos/",
    }


def _add(scene: dict[str, Any], text: str = "[]", seconds: int = 0, **extra: Any) -> str:
    scene["answers"].append(text)
    count = MediaAsset.objects.count()
    photo = upload(
        scene["client"],
        scene["project"].id,
        make_jpeg_bytes(64 + count, 48),
        kind="photo",
        filename="a.jpg",
    )
    taken = timezone.now() - timedelta(hours=1) + timedelta(seconds=seconds)
    answer = post(
        scene["client"],
        scene["url"],
        {"asset": photo.json()["id"], "taken_at": taken.isoformat(), **extra},
    )
    assert answer.status_code == 201, answer.json()
    return str(answer.json()["id"])


def _groups(scene: dict[str, Any]) -> list[dict[str, Any]]:
    answer = scene["client"].get(scene["url"])
    assert answer.status_code == 200
    return list(answer.json()["groups"])


def _place(scene: dict[str, Any], *placements: dict[str, Any]) -> Any:
    return post(scene["client"], f"{scene['url']}place/", {"placements": list(placements)})


def _refs(group: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"photo": row["photo"], "index": row["index"]} for row in group["photos"]]


def test_a_clear_label_is_ready_to_confirm_and_nothing_is_saved_yet(
    scene: dict[str, Any],
) -> None:
    _add(scene, LABEL)
    (group,) = _groups(scene)
    assert group["question"] == ""
    assert group["values"]["name"] == "Harbour Oak"
    assert (group["values"]["amount"], group["values"]["currency"]) == ("23.99", "EUR")
    # The store is recognised by its name on the label.
    assert group["supplier"] == str(scene["store"].id)
    assert group["places"][0] == {
        "requirement": str(scene["floor"].id),
        "item_name": "Hall floor",
        "room_name": "Hall",
        "option": None,
        "option_name": "",
        "reason": "Looks like flooring",
    }
    assert not ProductOption.objects.exists()


def test_confirming_creates_the_alternative_with_its_photos_and_price(
    scene: dict[str, Any],
) -> None:
    wide = _add(scene)
    scene["points"][0] = 60
    _add(scene, LABEL, seconds=90)
    (group,) = _groups(scene)
    assert [row["photo"] for row in group["photos"]][0] == wide and len(group["photos"]) == 2
    answer = _place(
        scene,
        {
            "photos": _refs(group),
            "requirement": str(scene["floor"].id),
            "supplier": group["supplier"],
            **group["values"],
        },
    )
    assert answer.status_code == 200, answer.json()
    option = ProductOption.objects.get()
    assert (option.name, option.requirement_id, option.is_draft, option.sku) == (
        "Harbour Oak",
        scene["floor"].id,
        False,
        "HBX6147",
    )
    links = AssetLink.objects.filter(target_id=option.id).order_by("sort_order")
    assert [link.is_cover for link in links] == [True, False]
    price = OfferPrice.objects.get()
    assert (str(price.amount), price.currency) == ("23.9900", "EUR")
    assert price.captured_on <= timezone.localdate()
    assert _groups(scene) == []
    # What was read is gone; the photos themselves stay.
    assert set(SortPhoto.objects.values_list("status", flat=True)) == {"done"}
    assert all(photo.products == [] for photo in SortPhoto.objects.all())
    assert MediaAsset.objects.filter(status="ready").count() == 2


def test_a_known_product_gets_the_photo_instead_of_a_second_alternative(
    scene: dict[str, Any],
) -> None:
    option = ProductOption.objects.create(
        project=scene["project"], requirement=scene["floor"], name="Oak floor", sku="HBX-6147"
    )
    _add(scene, LABEL)
    (group,) = _groups(scene)
    assert (group["places"][0]["option"], group["question"]) == (str(option.id), "")
    body = {
        "photos": _refs(group),
        "option": str(option.id),
        "amount": "23.99",
        "supplier": str(scene["store"].id),
    }
    # The second time someone else was faster.
    assert [_place(scene, body).status_code for _ in range(2)] == [200, 409]
    assert ProductOption.objects.count() == Offer.objects.count() == 1


def test_several_products_on_one_photo_are_placed_one_by_one(scene: dict[str, Any]) -> None:
    photo = _add(scene, ROW)
    first, second = _groups(scene)
    assert [group["question"] for group in (first, second)] == ["several_products"] * 2
    assert first["photos"][0]["products_on_photo"] == 2
    body = {"photos": _refs(first), "requirement": str(scene["floor"].id), "name": "Harbour Oak"}
    assert _place(scene, body).status_code == 200
    assert [group["values"]["name"] for group in _groups(scene)] == ["Dune Oak"]
    assert _place(scene, body).status_code == 409
    assert post(scene["client"], f"{scene['url']}dismiss/", {"photos": [photo]}).status_code == 204
    assert _groups(scene) == []


def test_without_an_item_it_becomes_a_product_without_an_item(scene: dict[str, Any]) -> None:
    _add(scene)
    (group,) = _groups(scene)
    assert (group["question"], group["places"], group["values"]) == ("place", [], {})
    assert _place(scene, {"photos": _refs(group), "name": "Mystery"}).status_code == 200
    assert ProductOption.objects.get().is_draft


def test_all_placements_are_saved_or_none(scene: dict[str, Any]) -> None:
    _add(scene, LABEL)
    (group,) = _groups(scene)
    good = {"photos": _refs(group), "requirement": str(scene["floor"].id), "name": "Oak"}
    assert _place(scene, good, {**good, "name": ""}).status_code in (400, 409)
    # A price needs the store that asked it.
    assert "supplier" in str(_place(scene, {**good, "amount": "5.00"}).json())
    assert not ProductOption.objects.exists() and len(_groups(scene)) == 1


def test_only_photos_items_and_stores_of_this_project(scene: dict[str, Any]) -> None:
    other = make_project(scene["owner"], "Other")
    foreign = Requirement.objects.create(
        project=other,
        category=Category.objects.create(project=other, name="X"),
        name="Other floor",
        quantity=1,
    )
    asset = upload(
        scene["client"], other.id, make_jpeg_bytes(), kind="photo", filename="c.jpg"
    ).json()["id"]
    assert post(scene["client"], scene["url"], {"asset": asset}).status_code == 400
    _add(scene, LABEL)
    refs = _refs(_groups(scene)[0])
    assert _place(scene, {"photos": refs, "requirement": str(foreign.id)}).status_code == 400
    url = f"/api/v1/projects/{other.id}/sort-photos/place/"
    body = {"placements": [{"photos": refs, "name": "Stolen"}]}
    assert post(scene["client"], url, body).status_code == 409


def test_a_photo_is_added_once_and_the_list_has_a_limit(
    scene: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    _add(scene)
    asset = str(SortPhoto.objects.get().asset_id)
    assert post(scene["client"], scene["url"], {"asset": asset}).status_code == 409
    monkeypatch.setattr(services, "MAX_PHOTOS", 1)
    another = upload(
        scene["client"],
        scene["project"].id,
        make_jpeg_bytes(99, 48),
        kind="photo",
        filename="b.jpg",
    )
    answer = post(scene["client"], scene["url"], {"asset": another.json()["id"]})
    assert answer.status_code in (400, 409)
    assert SortPhoto.objects.count() == 1


def test_an_unreadable_photo_is_still_sorted_by_eye(
    scene: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(image: bytes) -> str:
        raise sandbox.OcrError("timeout")

    monkeypatch.setattr(sandbox, "read_text", fail)
    _add(scene)
    assert SortPhoto.objects.get().status == "failed"
    assert _groups(scene)[0]["question"] == "place"


def test_a_photo_that_never_became_ready_does_not_wait_forever(scene: dict[str, Any]) -> None:
    _add(scene)
    photo = SortPhoto.objects.get()
    SortPhoto.objects.update(status="waiting")
    MediaAsset.objects.update(status="pending_scan")
    services.read_next()
    photo.refresh_from_db()
    assert photo.status == "waiting"
    SortPhoto.objects.update(created_at=timezone.now() - timedelta(hours=1))
    services.read_next()
    photo.refresh_from_db()
    assert photo.status == "failed"


def test_arranging_takes_the_same_queries_for_more_photos(
    scene: dict[str, Any], django_assert_max_num_queries: Any
) -> None:
    for number in range(4):
        _add(scene, LABEL.replace("HBX6147", f"HBX614{number}"), seconds=number)
    with django_assert_max_num_queries(20):
        assert len(_groups(scene)) == 4


def test_archived_records_take_no_photos(scene: dict[str, Any]) -> None:
    _add(scene, LABEL)
    refs = _refs(_groups(scene)[0])
    old = make_option(scene["project"], scene["floor"], archived_at=timezone.now())
    assert _place(scene, {"photos": refs, "option": str(old.id)}).status_code in (400, 409)
    scene["floor"].archived_at = timezone.now()
    scene["floor"].save()
    new = {"photos": refs, "requirement": str(scene["floor"].id), "name": "Harbour Oak"}
    assert _place(scene, new).status_code in (400, 409)
    scene["project"].status = "archived"
    scene["project"].save()
    assert _place(scene, {"photos": refs, "name": "Harbour Oak"}).status_code in (400, 409)
    assert not AssetLink.objects.exists()
    assert ProductOption.objects.count() == 1


# --- Room first (ADR 0071) ---


def test_the_chosen_room_limits_the_places_and_keeps_the_photo_findable(
    scene: dict[str, Any],
) -> None:
    kitchen = Room.objects.create(project=scene["project"], name="Kitchen")
    other = Requirement.objects.create(
        project=scene["project"],
        room=kitchen,
        category=scene["floor"].category,
        name="Kitchen floor",
        quantity=1,
    )
    _add(scene, LABEL, room=str(kitchen.id))
    group = _groups(scene)[0]
    assert group["room"] == str(kitchen.id) and group["category_kind"] == "flooring"
    assert [place["requirement"] for place in group["places"]] == [str(other.id)]
    link = AssetLink.objects.get()
    assert (link.target_type, link.target_id, link.needs_place) == ("room", kitchen.id, True)

    assert _place(scene, {"photos": _refs(group), "requirement": str(other.id)}).status_code == 200
    assert set(AssetLink.objects.values_list("target_type", flat=True)) == {"product_option"}


def test_new_products_of_one_type_become_one_new_item(scene: dict[str, Any]) -> None:
    kitchen = Room.objects.create(project=scene["project"], name="Kitchen")
    _add(scene, ROW, room=str(kitchen.id))
    tiles = Category.objects.get(project=scene["project"], kind="tiles")
    new = {"room": str(kitchen.id), "category": str(tiles.id)}
    groups = _groups(scene)
    assert len(groups) == 2
    resp = _place(scene, *({"photos": _refs(group), **new} for group in groups))
    assert resp.status_code == 200, resp.content
    item = Requirement.objects.get(room=kitchen)
    assert item.name == "Tiles"
    assert sorted(item.product_options.values_list("name", flat=True)) == ["Tiles 1", "Tiles 2"]
    # One photo of two products serves both alternatives.
    assert AssetLink.objects.filter(target_type="product_option").count() == 2


def test_one_photo_cannot_serve_two_rooms(scene: dict[str, Any]) -> None:
    kitchen = Room.objects.create(project=scene["project"], name="Kitchen")
    tiles = Category.objects.get(project=scene["project"], kind="tiles")
    _add(scene, ROW)
    first, second = _groups(scene)
    resp = _place(
        scene,
        {"photos": _refs(first), "requirement": str(scene["floor"].id)},
        {"photos": _refs(second), "room": str(kitchen.id), "category": str(tiles.id)},
    )
    assert resp.status_code == 400
    assert not AssetLink.objects.exists() and not ProductOption.objects.exists()


def test_a_photo_placed_by_hand_leaves_the_list(scene: dict[str, Any]) -> None:
    _add(scene, LABEL)
    AssetLink.objects.create(
        project=scene["project"],
        asset=MediaAsset.objects.get(),
        target_type="requirement",
        target_id=scene["floor"].id,
    )
    assert _groups(scene) == []


@pytest.mark.django_db
def test_pictures_with_two_clear_labels_are_not_compared(
    scene: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    compared: list[int] = []

    def compare(new: bytes, earlier: list[bytes]) -> list[tuple[int, float]]:
        compared.append(len(earlier))
        return [(0, 1.0) for _ in earlier]

    monkeypatch.setattr(sandbox, "compare", compare)
    _add(scene, LABEL)
    _add(scene, LABEL, seconds=20)
    assert compared == []
    _add(scene, seconds=40)
    assert compared == [2]


@pytest.mark.django_db(transaction=True)
def test_a_waiting_reader_is_not_queued_again() -> None:
    # A second one would be refused by the database, with an error in its log.
    services._queue_reader(seconds=600)
    with CaptureQueriesContext(connection) as queries:
        services._queue_reader(seconds=600)
    assert len(queries) == 1
    waiting = ProcrastinateJob.objects.filter(queueing_lock=services.READER_LOCK)
    assert waiting.count() == 1
    with connection.cursor() as cursor:
        cursor.execute("DELETE FROM procrastinate_jobs WHERE queueing_lock = 'sorting-read'")
