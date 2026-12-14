"""Media services: all writes/business rules (plan 3.3/7, ADR 0017)."""

import hashlib
import io
import re
import uuid
import warnings
from datetime import timedelta
from pathlib import PurePosixPath
from typing import Any, BinaryIO, cast

from django.apps import apps
from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from PIL import Image, ImageOps, UnidentifiedImageError
from rest_framework.exceptions import APIException, ValidationError

from apps.accounts.models import User
from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.media import detection
from apps.media import targets as targets_module
from apps.media.models import AssetLink, MediaAsset
from apps.media.scan import ScanOutcome, get_scanner
from apps.media.storage import delete_quietly, ensure_parent_dir, get_media_storage
from apps.projects.models import Project
from apps.projects.services import Conflict

_CHUNK = 64 * 1024
DISPLAY_MAX = 1600
THUMB_MAX = 400


class PayloadTooLarge(APIException):
    status_code = 413
    default_code = "payload_too_large"

    def __init__(self, message: str = "Upload exceeds the size limit.") -> None:
        super().__init__(detail={"code": "payload_too_large", "message": message, "details": {}})


class UnsupportedMediaType(APIException):
    status_code = 415
    default_code = "unsupported_media_type"

    def __init__(self, message: str = "Unsupported file type.") -> None:
        super().__init__(
            detail={"code": "unsupported_media_type", "message": message, "details": {}}
        )


def _ensure_project_not_archived(project: Project) -> None:
    if project.is_archived:
        raise Conflict("Project is archived and read-only.")


def _sanitize_filename(name: str) -> str:
    base = PurePosixPath(str(name).replace("\\", "/")).name
    return base[:255]


def _final_prefix(asset_id: uuid.UUID) -> str:
    hex_id = asset_id.hex
    return f"assets/{hex_id[:2]}/{asset_id}"


def _read_prefix(stream: BinaryIO, size: int = 16) -> bytes:
    try:
        stream.seek(0)
    except (OSError, AttributeError):
        pass
    prefix = stream.read(size)
    try:
        stream.seek(0)
    except (OSError, AttributeError):
        pass
    return prefix


def _stream_to_quarantine(stream: BinaryIO, key: str, max_bytes: int) -> int:
    """Stream to quarantine counting bytes; abort (413) past max_bytes."""
    storage = get_media_storage()
    ensure_parent_dir(storage, key)
    total = 0
    with storage.open(key, "wb") as out:
        while True:
            chunk = stream.read(_CHUNK)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                out.close()
                delete_quietly(storage, key)
                raise PayloadTooLarge()
            out.write(chunk)
    return total


def _verify_link_target(project: Project, target_type: str, target_id: Any) -> Any:
    target = targets_module.resolve_target(project.id, target_type, target_id)
    if target is None:
        raise ValidationError({"link_id": ["Linked target not found in this project."]})
    return target


def _create_link(
    project: Project,
    asset: MediaAsset,
    target_type: str,
    target_id: Any,
    sort_order: int = 0,
    is_cover: bool = False,
) -> AssetLink:
    _verify_link_target(project, target_type, target_id)
    if is_cover:
        AssetLink.objects.filter(
            project=project, target_type=target_type, target_id=target_id, is_cover=True
        ).update(is_cover=False)
    return AssetLink.objects.create(
        project=project,
        asset=asset,
        target_type=target_type,
        target_id=target_id,
        sort_order=int(sort_order or 0),
        is_cover=bool(is_cover),
    )


@transaction.atomic
def upload_asset(
    actor: User,
    project: Project,
    file_obj: Any,
    data: dict[str, Any],
    request_id: str = "",
) -> MediaAsset:
    """Stream → signature/pixel checks → quota (project lock) → row → enqueue."""
    _ensure_project_not_archived(project)
    kind = str(data.get("kind") or "other")
    if kind == "schedule_export":
        raise ValidationError({"kind": ["Schedule exports are created by the system."]})
    visibility = str(data.get("visibility") or "internal")
    if visibility not in ("internal", "shared"):
        raise ValidationError({"visibility": ["Invalid visibility."]})
    link_type = str(data.get("link_type") or "")
    link_id = data.get("link_id")
    if bool(link_type) != bool(link_id):
        raise ValidationError({"link_id": ["link_type and link_id must be given together."]})
    if link_type:
        _verify_link_target(project, link_type, link_id)

    max_bytes = int(getattr(settings, "UPLOAD_MAX_BYTES", 26214400))
    quarantine_key = f"quarantine/{uuid.uuid4()}"
    storage = get_media_storage()
    try:
        size = _stream_to_quarantine(file_obj, quarantine_key, max_bytes)
        with storage.open(quarantine_key, "rb") as stored:
            prefix = stored.read(16)
        detected = detection.detect_signature(prefix)
        if detected is None:
            raise UnsupportedMediaType()
        if not detection.kind_allows_format(kind, detected):
            raise ValidationError({"kind": ["File type does not match the asset kind."]})
        width: int | None = None
        height: int | None = None
        if detected.is_image:
            try:
                with storage.open(quarantine_key, "rb") as stored:
                    width, height = detection.image_dimensions(cast(BinaryIO, stored))
            except detection.PixelLimitExceeded as exc:
                raise ValidationError({"file": [str(exc)]}) from exc
            except (UnidentifiedImageError, OSError, SyntaxError, ValueError):
                # Header unreadable: the worker will reject as invalid_image
                # only if it gets there; a header we cannot even parse here is
                # a malformed upload (S11) — reject now with 400.
                raise ValidationError({"file": ["Image file is malformed."]}) from None

        # Quota under the project row lock (ADR-3).
        locked = Project.objects.select_for_update().get(id=project.id)
        used = (
            MediaAsset.objects.filter(
                project=locked, status__in=("pending_scan", "ready"), deleted_at__isnull=True
            )
            .aggregate(total=Sum("size_bytes"))
            .get("total")
            or 0
        )
        quota = int(getattr(settings, "PROJECT_UPLOAD_QUOTA_BYTES", 5368709120))
        if int(used) + size > quota:
            raise PayloadTooLarge("Project upload quota exceeded.")

        asset = MediaAsset.objects.create(
            project=locked,
            kind=kind,
            label=str(data.get("label") or "")[:200],
            caption=str(data.get("caption") or ""),
            original_filename=_sanitize_filename(str(getattr(file_obj, "name", "") or "")),
            content_type=detected.content_type,
            size_bytes=size,
            width=width,
            height=height,
            status="pending_scan",
            storage_key=quarantine_key,
            visibility=visibility,
            uploaded_by=actor,
        )
        if link_type:
            _create_link(locked, asset, link_type, link_id)
        audit_services.record(
            project.id,
            actor,
            audit_events.ASSET_UPLOADED,
            "media_asset",
            asset.id,
            {"kind": kind, "visibility": visibility, "status": "pending_scan"},
            request_id,
        )
    except Exception:
        delete_quietly(storage, quarantine_key)
        raise

    # Enqueue after commit so the worker never sees a missing row. In eager
    # mode (tests) run inline on the same connection, where the row is visible.
    if getattr(settings, "CELERY_TASK_ALWAYS_EAGER", False):
        _enqueue_process(asset.id)
        asset.refresh_from_db()
    else:
        transaction.on_commit(lambda: _enqueue_process(asset.id))
    return asset


def _move_key(storage: Any, source: str, destination: str) -> None:
    ensure_parent_dir(storage, destination)
    with storage.open(source, "rb") as src, storage.open(destination, "wb") as dst:
        while True:
            chunk = src.read(_CHUNK)
            if not chunk:
                break
            dst.write(chunk)
    delete_quietly(storage, source)


def _enqueue_process(asset_id: uuid.UUID) -> None:
    from apps.media.tasks import process_asset

    process_asset.delay(str(asset_id))


@transaction.atomic
def update_asset_metadata(
    actor: User, project: Project, asset: MediaAsset, data: dict[str, Any], request_id: str = ""
) -> MediaAsset:
    _ensure_project_not_archived(project)
    if asset.project_id != project.id:
        raise ValidationError({"project": ["Asset belongs to another project."]})
    if asset.status == "deleted":
        raise Conflict("Asset is deleted.")
    if "label" in data and data["label"] is not None:
        asset.label = str(data["label"])[:200]
    if "caption" in data and data["caption"] is not None:
        asset.caption = str(data["caption"])
    asset.save(update_fields=["label", "caption", "updated_at"])
    return asset


@transaction.atomic
def share_asset(
    actor: User, project: Project, asset: MediaAsset, request_id: str = ""
) -> MediaAsset:
    _ensure_project_not_archived(project)
    if asset.project_id != project.id:
        raise ValidationError({"project": ["Asset belongs to another project."]})
    if asset.status == "deleted":
        raise Conflict("Asset is deleted.")
    if asset.visibility != "shared":
        asset.visibility = "shared"
        asset.save(update_fields=["visibility", "updated_at"])
        audit_services.record(
            project.id, actor, audit_events.ASSET_SHARED, "media_asset", asset.id, {}, request_id
        )
    return asset


@transaction.atomic
def unshare_asset(
    actor: User, project: Project, asset: MediaAsset, request_id: str = ""
) -> MediaAsset:
    _ensure_project_not_archived(project)
    if asset.project_id != project.id:
        raise ValidationError({"project": ["Asset belongs to another project."]})
    if asset.status == "deleted":
        raise Conflict("Asset is deleted.")
    if asset.visibility != "internal":
        asset.visibility = "internal"
        asset.save(update_fields=["visibility", "updated_at"])
        audit_services.record(
            project.id, actor, audit_events.ASSET_UNSHARED, "media_asset", asset.id, {}, request_id
        )
    return asset


@transaction.atomic
def create_asset_link(
    actor: User,
    project: Project,
    asset: MediaAsset,
    data: dict[str, Any],
    request_id: str = "",
) -> AssetLink:
    _ensure_project_not_archived(project)
    if asset.project_id != project.id:
        raise ValidationError({"project": ["Asset belongs to another project."]})
    if asset.status == "deleted":
        raise Conflict("Asset is deleted.")
    target_type = str(data["target_type"])
    target_id = data["target_id"]
    if AssetLink.objects.filter(asset=asset, target_type=target_type, target_id=target_id).exists():
        raise Conflict("Asset is already linked to that target.")
    try:
        return _create_link(
            project,
            asset,
            target_type,
            target_id,
            int(data.get("sort_order", 0) or 0),
            bool(data.get("is_cover", False)),
        )
    except Exception:
        raise


@transaction.atomic
def delete_asset_link(
    actor: User, project: Project, asset: MediaAsset, link: AssetLink, request_id: str = ""
) -> None:
    _ensure_project_not_archived(project)
    if link.asset_id != asset.id or link.project_id != project.id:
        raise ValidationError({"project": ["Link belongs to another project."]})
    link.delete()


@transaction.atomic
def soft_delete_asset(
    actor: User, project: Project, asset: MediaAsset, request_id: str = ""
) -> MediaAsset:
    _ensure_project_not_archived(project)
    if asset.project_id != project.id:
        raise ValidationError({"project": ["Asset belongs to another project."]})
    if asset.status == "deleted":
        raise Conflict("Asset is already deleted.")
    now = timezone.now()
    delay = int(getattr(settings, "ASSET_PURGE_DELAY_DAYS", 30))
    asset.status = "deleted"
    asset.deleted_at = now
    asset.purge_after = now + timedelta(days=delay)
    asset.save(update_fields=["status", "deleted_at", "purge_after", "updated_at"])
    audit_services.record(
        project.id, actor, audit_events.ASSET_DELETED, "media_asset", asset.id, {}, request_id
    )
    return asset


# --- Worker pipeline (called by tasks.process_asset) ---


def _mark_rejected(asset: MediaAsset, reason: str) -> None:
    storage = get_media_storage()
    for key in (asset.storage_key, asset.display_key, asset.thumb_key):
        delete_quietly(storage, key)
    with transaction.atomic():
        asset.status = "rejected"
        asset.reject_reason = reason
        asset.storage_key = ""
        asset.display_key = ""
        asset.thumb_key = ""
        asset.save(
            update_fields=[
                "status",
                "reject_reason",
                "storage_key",
                "display_key",
                "thumb_key",
                "updated_at",
            ]
        )


def _has_alpha(img: Image.Image) -> bool:
    if img.mode in ("RGBA", "LA"):
        return True
    return img.mode == "P" and "transparency" in img.info


def _flatten_for_jpeg(img: Image.Image) -> Image.Image:
    if img.mode == "RGB":
        return img
    if img.mode == "CMYK":
        return img.convert("RGB")
    if img.mode in ("RGBA", "LA") or _has_alpha(img):
        rgba = img.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(background, rgba).convert("RGB")
    return img.convert("RGB")


def _save_image(img: Image.Image, fmt: str) -> bytes:
    buf = io.BytesIO()
    if fmt == "JPEG":
        img.save(buf, format="JPEG", quality=85)
    elif fmt == "PNG":
        img.save(buf, format="PNG", optimize=True)
    else:
        img.save(buf, format=fmt)
    return buf.getvalue()


def _resize(img: Image.Image, max_side: int) -> Image.Image:
    resized = img.copy()
    resized.thumbnail((max_side, max_side))
    return resized


def process_asset(asset_id: uuid.UUID | str) -> None:
    """Scan + re-encode one pending asset. Raises ScannerUnavailable for retry."""
    try:
        asset = MediaAsset.objects.get(id=asset_id)
    except (MediaAsset.DoesNotExist, ValueError, TypeError):
        return
    if asset.status != "pending_scan":
        return
    quarantine_key = asset.storage_key
    if not quarantine_key:
        _mark_rejected(asset, "invalid_image")
        return
    storage = get_media_storage()
    if not storage.exists(quarantine_key):
        _mark_rejected(asset, "invalid_image")
        return

    scanner = get_scanner()
    with storage.open(quarantine_key, "rb") as stream:
        outcome = scanner.scan_stream(cast(BinaryIO, stream))  # may raise ScannerUnavailable
    if outcome is ScanOutcome.INFECTED:
        _mark_rejected(asset, "malware")
        return

    with storage.open(quarantine_key, "rb") as stream:
        raw = stream.read()
    detected = detection.detect_signature(raw[:16])
    if detected is None:
        _mark_rejected(asset, "invalid_image")
        return

    prefix = _final_prefix(asset.id)
    tmp_prefix = f"{prefix}.tmp-{uuid.uuid4().hex}"
    tmp_keys: list[str] = []
    try:
        if detected.is_pdf:
            original_bytes = raw
            ext = "pdf"
            content_type = "application/pdf"
            width = height = None
            display_bytes = thumb_bytes = None
        else:
            max_pixels = int(getattr(settings, "UPLOAD_MAX_PIXELS", 50_000_000))
            Image.MAX_IMAGE_PIXELS = max_pixels
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(io.BytesIO(raw)) as probe:
                    probe.verify()
                with Image.open(io.BytesIO(raw)) as img:
                    img.seek(0)  # animated WebP/GIF: first frame only (ADR-4)
                    oriented = ImageOps.exif_transpose(img)
                    oriented.load()
                    width, height = oriented.size
                    if width * height > max_pixels:
                        raise detection.PixelLimitExceeded("Image exceeds pixel limit.")
                    if _has_alpha(oriented):
                        original_img = oriented.convert("RGBA")
                        original_bytes = _save_image(original_img, "PNG")
                        ext = "png"
                        content_type = "image/png"
                        base_for_variants = _flatten_for_jpeg(oriented.copy())
                    else:
                        base_for_variants = _flatten_for_jpeg(oriented.copy())
                        original_bytes = _save_image(base_for_variants, "JPEG")
                        ext = "jpg"
                        content_type = "image/jpeg"
                    display_bytes = _save_image(_resize(base_for_variants, DISPLAY_MAX), "JPEG")
                    thumb_bytes = _save_image(_resize(base_for_variants, THUMB_MAX), "JPEG")

        original_key = f"{prefix}/original.{ext}"
        display_key = f"{prefix}/display.jpg" if display_bytes is not None else ""
        thumb_key = f"{prefix}/thumb.jpg" if thumb_bytes is not None else ""
        tmp_original = f"{tmp_prefix}/original.{ext}"
        tmp_display = f"{tmp_prefix}/display.jpg"
        tmp_thumb = f"{tmp_prefix}/thumb.jpg"
        for key, payload in (
            (tmp_original, original_bytes),
            (tmp_display, display_bytes),
            (tmp_thumb, thumb_bytes),
        ):
            if payload is not None:
                ensure_parent_dir(storage, key)
                with storage.open(key, "wb") as out:
                    out.write(payload)
                tmp_keys.append(key)
        # Move temp variants to final keys, then clean quarantine.
        _move_key(storage, tmp_original, original_key)
        if display_bytes is not None:
            _move_key(storage, tmp_display, display_key)
        if thumb_bytes is not None:
            _move_key(storage, tmp_thumb, thumb_key)
        delete_quietly(storage, quarantine_key)
        sha256 = hashlib.sha256(original_bytes).hexdigest()
        with transaction.atomic():
            asset.status = "ready"
            asset.reject_reason = ""
            asset.storage_key = original_key
            asset.display_key = display_key
            asset.thumb_key = thumb_key
            asset.content_type = content_type
            asset.size_bytes = len(original_bytes)
            asset.sha256 = sha256
            asset.width = width
            asset.height = height
            asset.save(
                update_fields=[
                    "status",
                    "reject_reason",
                    "storage_key",
                    "display_key",
                    "thumb_key",
                    "content_type",
                    "size_bytes",
                    "sha256",
                    "width",
                    "height",
                    "updated_at",
                ]
            )
    except (
        UnidentifiedImageError,
        OSError,
        SyntaxError,
        ValueError,
        detection.PixelLimitExceeded,
        Image.DecompressionBombError,
        Image.DecompressionBombWarning,
    ):
        for key in tmp_keys:
            delete_quietly(storage, key)
        _mark_rejected(asset, "invalid_image")


def _is_revision_referenced(asset: MediaAsset) -> bool:
    """True if a ScheduleRevision references this asset (ADR-5)."""
    if not apps.is_installed("apps.exports"):
        return False
    try:
        revision_model = apps.get_model("exports", "ScheduleRevision")  # type: ignore[misc]
    except LookupError:
        return False
    if revision_model.objects.filter(pdf_asset_id=asset.id).exists():
        return True
    if revision_model.objects.filter(csv_asset_id=asset.id).exists():
        return True
    needle = str(asset.id)
    for snapshot in revision_model.objects.values_list("snapshot", flat=True):
        if needle in str(snapshot):
            return True
    return False


@transaction.atomic
def purge_deleted_assets() -> int:
    """Delete bytes (never rows) for deleted assets past purge_after."""
    storage = get_media_storage()
    now = timezone.now()
    purged = 0
    candidates = MediaAsset.objects.filter(
        status="deleted", purge_after__isnull=False, purge_after__lte=now
    )
    for asset in candidates:
        if _is_revision_referenced(asset):
            continue
        for key in (asset.storage_key, asset.display_key, asset.thumb_key):
            delete_quietly(storage, key)
        asset.storage_key = ""
        asset.display_key = ""
        asset.thumb_key = ""
        asset.save(update_fields=["storage_key", "display_key", "thumb_key", "updated_at"])
        audit_services.record(
            asset.project_id, None, audit_events.ASSET_PURGED, "media_asset", asset.id, {}, ""
        )
        purged += 1
    return purged


@transaction.atomic
def reject_stale_pending_assets() -> int:
    storage = get_media_storage()
    cutoff = timezone.now() - timedelta(hours=24)
    stale = MediaAsset.objects.filter(status="pending_scan", created_at__lt=cutoff)
    count = 0
    for asset in stale:
        delete_quietly(storage, asset.storage_key)
        asset.status = "rejected"
        asset.reject_reason = "stale_pending"
        asset.storage_key = ""
        asset.save(update_fields=["status", "reject_reason", "storage_key", "updated_at"])
        count += 1
    return count


def slugify_label(label: str, asset_id: uuid.UUID) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (label or "").lower()).strip("-")[:60].strip("-")
    return slug or f"asset-{asset_id.hex[:8]}"
