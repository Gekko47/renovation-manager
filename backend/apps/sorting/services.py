"""Adds photos to sort, reads them, and saves what a person confirmed (ADR 0070)."""

import logging
from datetime import timedelta
from typing import Any
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone
from procrastinate.contrib.django.models import ProcrastinateJob
from procrastinate.exceptions import AlreadyEnqueued
from rest_framework.exceptions import NotFound, ValidationError

from apps.core.tasking import is_eager
from apps.media import services as media_services
from apps.media.models import AssetKind, AssetLink, AssetStatus, AssetTargetType, MediaAsset
from apps.media.storage import get_media_storage
from apps.media.targets import place_types
from apps.ocr import labels, mapper, sandbox
from apps.ocr.services import feature_enabled
from apps.products import services as product_services
from apps.products.models import Offer, ProductOption
from apps.projects.models import Project
from apps.projects.selectors import may_still
from apps.projects.services import Conflict
from apps.requirements import services as requirement_services
from apps.requirements.models import Requirement
from apps.sorting.grouping import is_settled
from apps.sorting.models import SortPhoto, SortStatus
from apps.sorting.selectors import EMPTY, products_of, seen_on
from apps.suppliers.models import Supplier

logger = logging.getLogger(__name__)

# Arranging compares every photo with every other one.
MAX_PHOTOS = 100
# The new photo is compared with the photos taken just before it.
COMPARE_WITH = 3
KEEP_TEXT = timedelta(days=7)
READER_LOCK = "sorting-read"
# A photo is normally ready to read within seconds of its upload.
PATIENCE = timedelta(minutes=15)


@transaction.atomic
def add_photo(actor: Any, project: Project, data: dict[str, Any]) -> SortPhoto:
    # Serialises adding, so that the limit holds.
    Project.objects.select_for_update().get(id=project.id)
    asset = (
        MediaAsset.objects.filter(id=data["asset"], project_id=project.id, kind=AssetKind.PHOTO)
        .filter(status__in=(AssetStatus.READY, AssetStatus.PENDING_SCAN))
        .first()
    )
    if asset is None:
        raise ValidationError({"asset": ["Choose a photo of this project."]})
    if SortPhoto.objects.filter(asset=asset).exists():
        raise Conflict("This photo was already added.")
    waiting = SortPhoto.objects.filter(project=project).exclude(status=SortStatus.DONE)
    if waiting.count() >= MAX_PHOTOS:
        raise Conflict(f"Sort some photos first: at most {MAX_PHOTOS} can wait at a time.")
    item = data.get("requirement")
    room = item.room if item and item.room_id else data.get("room")
    if room and not asset.links.filter(target_type__in=place_types()).exists():
        # Until it is sorted, it shows on the Photos page as taken for this room.
        media_services.create_asset_link(
            actor,
            project,
            asset,
            {"target_type": AssetTargetType.ROOM, "target_id": room.id, "needs_place": True},
        )
    photo = SortPhoto.objects.create(
        project=project,
        asset=asset,
        added_by=actor,
        room=room,
        supplier=data.get("supplier"),
        requirement=item,
        # A device clock can be wrong, but nothing was photographed tomorrow.
        taken_at=min(data.get("taken_at") or timezone.now(), timezone.now()),
    )
    _wake_reader()
    photo.refresh_from_db()
    return photo


# --- Reading -----------------------------------------------------------------


def _queue_reader(seconds: int = 0) -> None:
    from apps.sorting.tasks import read_next as task

    # Asking first keeps an error out of the database log for every photo added.
    if ProcrastinateJob.objects.filter(queueing_lock=READER_LOCK, status="todo").exists():
        return
    try:
        task.configure(schedule_in={"seconds": seconds}).defer()
    except AlreadyEnqueued:
        pass  # One queued reader is enough: it carries on until nothing waits.


def _wake_reader() -> None:
    if is_eager():
        read_next()
    else:
        transaction.on_commit(_queue_reader)


def _display(asset: MediaAsset) -> bytes:
    # The re-encoded display copy, never the uploaded bytes (S46).
    with get_media_storage().open(asset.display_key, "rb") as stream:
        return bytes(stream.read())


def _read(photo: SortPhoto) -> tuple[list[dict[str, Any]], Supplier | None]:
    stores = list(Supplier.objects.filter(project_id=photo.project_id, archived_at__isnull=True))
    lines = mapper.read_lines(sandbox.read_text(_display(photo.asset)))
    products = labels.products_on(lines, [store.name for store in stores])
    named = [
        store for store in stores if any(labels.is_store(line.text, store.name) for line in lines)
    ]
    return products, named[0] if len(named) == 1 else None


def _matches(photo: SortPhoto, products: list[dict[str, Any]]) -> dict[str, Any]:
    """Which of the photos taken just before show the same thing."""
    if len(products) > 1:
        return {}
    mine = seen_on(photo, products or [EMPTY])[0]
    earlier = [
        other
        for other in SortPhoto.objects.select_related("asset")
        .filter(
            project_id=photo.project_id,
            status=SortStatus.READ,
            taken_at__lte=photo.taken_at,
            asset__status=AssetStatus.READY,
        )
        .exclude(id=photo.id)
        .order_by("-taken_at", "-created_at")[:COMPARE_WITH]
        if len(products_of(other)) == 1
        and not is_settled(mine, seen_on(other, products_of(other))[0])
    ]
    if not earlier:
        return {}
    found = sandbox.compare(_display(photo.asset), [_display(other.asset) for other in earlier])
    return {
        str(other.id): [points, round(zoom, 2)]
        for other, (points, zoom) in zip(earlier, found, strict=True)
        if points
    }


def _may_read(photo: SortPhoto) -> bool:
    return photo.asset.status == AssetStatus.READY and may_still(
        photo.added_by, photo.project, "catalog.write"
    )


def _read_one(photo: SortPhoto) -> None:
    products: list[dict[str, Any]] = []
    matches: dict[str, Any] = {}
    store = None
    status = SortStatus.FAILED
    if _may_read(photo):
        try:
            products, store = _read(photo)
            status = SortStatus.READ
            matches = _matches(photo, products)
        except sandbox.OcrError:
            pass  # Without text or matches a person still sorts it by eye.
        except Exception as exc:
            # The type only: messages can carry text from the photo.
            logger.warning("reading a photo to sort failed: %s", type(exc).__name__)
    with transaction.atomic():
        current = (
            SortPhoto.objects.select_for_update(of=("self", "asset"))
            .select_related("asset", "project", "added_by")
            .filter(id=photo.id, status=SortStatus.WAITING)
            .first()
        )
        if current is None:
            return
        # The photo can be deleted, or access withdrawn, while it was read.
        if feature_enabled() and _may_read(current):
            current.products, current.matches = products, matches
            if store and not current.supplier_id:
                current.supplier = store
        current.status = status
        current.save()


def read_next() -> None:
    """Reads one photo and queues the next, so a single reading never waits for a
    whole trip of photos."""
    if not feature_enabled():
        return
    waiting = SortPhoto.objects.filter(status=SortStatus.WAITING)
    # Never became ready: rejected, or its processing was lost.
    waiting.exclude(asset__status=AssetStatus.READY).exclude(
        asset__status=AssetStatus.PENDING_SCAN, created_at__gt=timezone.now() - PATIENCE
    ).update(status=SortStatus.FAILED, updated_at=timezone.now())
    photo = (
        waiting.filter(asset__status=AssetStatus.READY)
        .select_related("asset", "project", "added_by")
        .order_by("created_at")
        .first()
    )
    if photo is not None:
        _read_one(photo)
    if not is_eager() and waiting.exists():
        # Nothing ready yet: the upload is still being checked.
        _queue_reader(seconds=0 if photo else 5)


# --- Confirming --------------------------------------------------------------


def _finish(photo: SortPhoto) -> None:
    photo.status = SortStatus.DONE
    photo.products, photo.matches = [], {}
    photo.redacted_at = timezone.now()


def _locked(project: Project, ids: set[str]) -> dict[str, SortPhoto]:
    photos = {
        str(photo.id): photo
        for photo in SortPhoto.objects.select_for_update()
        .filter(project=project, id__in=ids)
        .exclude(status=SortStatus.DONE)
        .order_by("id")
    }
    if len(photos) != len(ids):
        raise Conflict("Some of these photos were already sorted. Look at the list again.")
    return photos


# Items added while saving one list, so that two floors become one item with two alternatives.
NewItems = dict[tuple[Any, Any], Requirement]


def _new_item(
    actor: Any, project: Project, data: dict[str, Any], new_items: NewItems, request_id: str
) -> Requirement | None:
    room, category = data.get("room"), data.get("category")
    if room is None or category is None:
        return None
    key = (room.id, category.id)
    if key not in new_items:
        new_items[key] = requirement_services.create_requirement(
            actor, project, {"room": room, "category": category, "quantity": 1}, request_id
        )
    return new_items[key]


def _target(
    actor: Any, project: Project, data: dict[str, Any], new_items: NewItems, request_id: str
) -> tuple[ProductOption, bool]:
    if option := data.get("option"):
        return option, False
    fields = {
        key: data[key]
        for key in (
            "name",
            "sku",
            "model_number",
            "barcode",
            "width",
            "height",
            "depth",
            "dimension_unit",
        )
        if data.get(key) not in (None, "")
    }
    item = data.get("requirement") or _new_item(actor, project, data, new_items, request_id)
    return (
        product_services.create_option(
            actor, project, {**fields, "requirement": item, "is_draft": item is None}, request_id
        ),
        True,
    )


def _add_price(
    actor: Any,
    project: Project,
    option: ProductOption,
    data: dict[str, Any],
    photo: SortPhoto,
    request_id: str,
) -> None:
    supplier = data.get("supplier")
    if supplier is None:
        raise ValidationError({"supplier": ["Choose the store to save its price."]})
    offer = Offer.objects.filter(
        option=option, supplier=supplier, archived_at__isnull=True
    ).first() or product_services.create_offer(
        actor, project, option, {"supplier": supplier}, request_id
    )
    taken_on = photo.taken_at.astimezone(ZoneInfo(project.timezone)).date()
    product_services.add_offer_price(
        actor,
        project,
        offer,
        {
            "amount": data["amount"],
            "currency": data.get("currency") or project.currency,
            "tax_basis": project.price_basis,
            "captured_on": taken_on,
        },
        request_id,
    )


def _place_one(
    actor: Any,
    project: Project,
    data: dict[str, Any],
    photos: dict[str, SortPhoto],
    new_items: NewItems,
    request_id: str,
) -> ProductOption:
    option, is_new = _target(actor, project, data, new_items, request_id)
    chosen = [(photos[str(row["photo"])], row["index"]) for row in data["photos"]]
    for number, (photo, index) in enumerate(chosen):
        if index >= len(products_of(photo)) or index in photo.placed:
            raise Conflict("Some of these photos were already sorted. Look at the list again.")
        linked = AssetLink.objects.filter(
            asset_id=photo.asset_id,
            target_type=AssetTargetType.PRODUCT_OPTION,
            target_id=option.id,
        )
        if not linked.exists():
            media_services.create_asset_link(
                actor,
                project,
                photo.asset,
                {
                    "target_type": AssetTargetType.PRODUCT_OPTION,
                    "target_id": option.id,
                    "sort_order": number,
                    "is_cover": is_new and number == 0,
                },
                request_id,
                # Several products on one photo: several alternatives, in one room.
                share_room=len(products_of(photo)) > 1,
            )
        photo.placed = [*photo.placed, index]
        if len(photo.placed) == len(products_of(photo)):
            _finish(photo)
        photo.save()
    if data.get("amount") is not None:
        _add_price(actor, project, option, data, chosen[0][0], request_id)
    return option


@transaction.atomic
def place(
    actor: Any, project: Project, placements: list[dict[str, Any]], request_id: str = ""
) -> list[ProductOption]:
    """Saves everything that was confirmed, or nothing."""
    ids = {str(row["photo"]) for data in placements for row in data["photos"]}
    photos = _locked(project, ids)
    new_items: NewItems = {}
    return [_place_one(actor, project, data, photos, new_items, request_id) for data in placements]


@transaction.atomic
def dismiss(project: Project, ids: list[Any]) -> None:
    """Takes photos off the list. They stay under Files."""
    for photo in _locked(project, {str(value) for value in ids}).values():
        _finish(photo)
        photo.save()


# --- Forgetting --------------------------------------------------------------


def forget_asset(asset: MediaAsset) -> None:
    """Runs in the transaction that deletes the photo (S49)."""
    for photo in SortPhoto.objects.select_for_update().filter(asset_id=asset.id):
        _finish(photo)
        photo.save()


def redact_old() -> int:
    """Clears old text; the photos stay on the list to be sorted by eye."""
    now = timezone.now()
    return int(
        SortPhoto.objects.filter(created_at__lt=now - KEEP_TEXT, redacted_at__isnull=True).update(
            products=[], matches={}, redacted_at=now, updated_at=now
        )
    )


def ensure_enabled() -> None:
    if not feature_enabled():
        raise NotFound("Reading text from photos is not enabled.")
