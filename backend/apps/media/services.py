"""Media services: all writes/business rules (plan 3.3/7, ADR 0017, ADR 0042)."""

import hashlib
import re
import uuid
from collections.abc import Callable
from datetime import timedelta
from pathlib import PurePosixPath
from typing import Any, BinaryIO, cast

from django.apps import apps
from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from rest_framework.exceptions import APIException, ValidationError

from apps.accounts.models import User
from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.media import detection, sandbox
from apps.media import targets as targets_module
from apps.media.models import AssetLink, AssetTargetType, MediaAsset
from apps.media.scan import SCAN_BACKENDS, ScanOutcome, configured_backend, get_scanner
from apps.media.storage import delete_quietly, ensure_parent_dir, get_media_storage
from apps.projects.models import Project
from apps.projects.services import Conflict

_CHUNK = 64 * 1024
_GENERIC_DECLARED_TYPES = {"", "application/octet-stream"}
_DECLARED_ALIASES = {
    "image/jpg": "image/jpeg",
    "image/pjpeg": "image/jpeg",
    "image/x-png": "image/png",
}


def _allowed_upload_types() -> set[str]:
    raw = getattr(settings, "ALLOWED_UPLOAD_TYPES", detection.DEFAULT_ALLOWED_UPLOAD_TYPES)
    if isinstance(raw, str):
        items = raw.split(",")
    else:
        items = [str(item) for item in raw]
    configured = {item.strip().lower() for item in items if item.strip()}
    return configured & set(detection.SUPPORTED_IMAGE_TYPES)


def _declared_content_type(file_obj: Any) -> str:
    raw = str(getattr(file_obj, "content_type", "") or "").split(";", 1)[0].strip().lower()
    return _DECLARED_ALIASES.get(raw, raw)


def _effective_scan_backend() -> str:
    backend = configured_backend()
    return backend if backend in SCAN_BACKENDS else ""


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


def _leave_other_places(asset: MediaAsset, target_type: str, target: Any, share_room: bool) -> None:
    """A photo has one place, so a new one replaces the old one (ADR 0071).

    ``share_room`` is for a photo of several products: it may serve several
    alternatives, but only in one room.
    """
    if target_type not in targets_module.place_types():
        return
    others = AssetLink.objects.filter(asset=asset, target_type__in=targets_module.place_types())
    if share_room:
        room = targets_module.room_of(target_type, target)
        others = others.exclude(target_type=AssetTargetType.PRODUCT_OPTION)
        kept = targets_module.resolve_targets(
            asset.project_id,
            [
                (link.target_type, link.target_id)
                for link in asset.links.filter(target_type=AssetTargetType.PRODUCT_OPTION)
            ],
        )
        if any(targets_module.room_of(kind, other) != room for (kind, _), other in kept.items()):
            raise ValidationError(
                {"link_id": ["This photo already belongs to another room. Choose that room."]}
            )
    others.delete()


def _create_link(
    project: Project,
    asset: MediaAsset,
    target_type: str,
    target_id: Any,
    sort_order: int = 0,
    is_cover: bool = False,
    needs_place: bool = False,
    share_room: bool = False,
) -> AssetLink:
    target = _verify_link_target(project, target_type, target_id)
    if needs_place and target_type != AssetTargetType.ROOM:
        raise ValidationError({"needs_place": ["Only a room can be given without a type."]})
    _leave_other_places(asset, target_type, target, share_room)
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
        needs_place=needs_place,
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
    needs_place = bool(data.get("needs_place"))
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
            stored.seek(0)
            detected = detection.detect_signature(prefix)
            # Phase 1A/1B (ADR 0042): image-only magic-byte allowlist.
            if detected is None or not detected.is_image:
                raise UnsupportedMediaType()
            if detected.content_type not in _allowed_upload_types():
                raise UnsupportedMediaType()
            declared = _declared_content_type(file_obj)
            if declared not in _GENERIC_DECLARED_TYPES and declared != detected.content_type:
                raise ValidationError(
                    {"file": ["Declared content type does not match file contents."]}
                )
            if not detection.kind_allows_format(kind, detected):
                raise ValidationError({"kind": ["File type does not match the asset kind."]})
            try:
                width, height, frames = detection.inspect_image(cast(BinaryIO, stored))
            except detection.PixelLimitExceeded as exc:
                raise ValidationError({"file": [str(exc)]}) from exc
            except detection.ImageHeaderInvalid:
                # Malformed/truncated header rejects at upload (S11/S28).
                raise ValidationError({"file": ["Image file is malformed."]}) from None
            if frames > 1:
                raise ValidationError(
                    {"file": ["Animated or multi-frame images are not supported."]}
                )
            if detected.format == "JPEG":
                stored.seek(0)
                raw = stored.read()
                if detection.has_trailing_data(raw, detected.format):
                    raise ValidationError({"file": ["JPEG file has unsupported trailing data."]})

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

        scan_backend = _effective_scan_backend()
        asset = MediaAsset.objects.create(
            project=locked,
            kind=kind,
            label=str(data.get("label") or "")[:200],
            caption=str(data.get("caption") or ""),
            original_filename=_sanitize_filename(str(getattr(file_obj, "name", "") or "")),
            content_type=detected.content_type,
            scan_backend=scan_backend,
            size_bytes=size,
            width=width,
            height=height,
            status="pending_scan",
            storage_key=quarantine_key,
            visibility=visibility,
            uploaded_by=actor,
        )
        if link_type:
            _create_link(locked, asset, link_type, link_id, needs_place=needs_place)
        metadata: dict[str, Any] = {
            "kind": kind,
            "visibility": visibility,
            "status": "pending_scan",
        }
        if scan_backend:
            metadata["scan_backend"] = scan_backend
        audit_services.record(
            project.id,
            actor,
            audit_events.ASSET_UPLOADED,
            "media_asset",
            asset.id,
            metadata,
            request_id,
        )
    except Exception:
        delete_quietly(storage, quarantine_key)
        raise

    # Enqueue after commit so the worker never sees a missing row. In eager
    # mode (tests) run inline on the same connection, where the row is visible.
    if getattr(settings, "TASK_ALWAYS_EAGER", False):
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
    share_room: bool = False,
) -> AssetLink:
    _ensure_project_not_archived(project)
    if asset.project_id != project.id:
        raise ValidationError({"project": ["Asset belongs to another project."]})
    if asset.status == "deleted":
        raise Conflict("Asset is deleted.")
    target_type = str(data["target_type"])
    target_id = data["target_id"]
    needs_place = bool(data.get("needs_place", False))
    # Two moves of the same photo at once must not leave it in two places.
    MediaAsset.objects.select_for_update().get(id=asset.id)
    existing = AssetLink.objects.filter(
        asset=asset, target_type=target_type, target_id=target_id
    ).first()
    if existing:
        if existing.needs_place == needs_place:
            raise Conflict("Asset is already linked to that target.")
        existing.delete()  # The room itself is the place after all, or no longer.
    return _create_link(
        project,
        asset,
        target_type,
        target_id,
        int(data.get("sort_order", 0) or 0),
        bool(data.get("is_cover", False)),
        needs_place,
        share_room,
    )


@transaction.atomic
def delete_asset_link(
    actor: User, project: Project, asset: MediaAsset, link: AssetLink, request_id: str = ""
) -> None:
    _ensure_project_not_archived(project)
    if link.asset_id != asset.id or link.project_id != project.id:
        raise ValidationError({"project": ["Link belongs to another project."]})
    link.delete()


_asset_deleted_hooks: list[Callable[[MediaAsset], None]] = []


def on_asset_deleted(hook: Callable[[MediaAsset], None]) -> None:
    """Register clean-up in a higher layer; runs in the deleting transaction."""
    if hook not in _asset_deleted_hooks:
        _asset_deleted_hooks.append(hook)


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
    for hook in _asset_deleted_hooks:
        hook(asset)
    audit_services.record(
        project.id, actor, audit_events.ASSET_DELETED, "media_asset", asset.id, {}, request_id
    )
    return asset


# --- Worker pipeline (called by tasks.process_asset) ---


def _mark_rejected(asset: MediaAsset, reason: str, scan_backend: str | None = None) -> None:
    storage = get_media_storage()
    for key in (asset.storage_key, asset.display_key, asset.thumb_key):
        delete_quietly(storage, key)
    with transaction.atomic():
        asset.status = "rejected"
        asset.reject_reason = reason
        asset.storage_key = ""
        asset.display_key = ""
        asset.thumb_key = ""
        fields = [
            "status",
            "reject_reason",
            "storage_key",
            "display_key",
            "thumb_key",
            "updated_at",
        ]
        if scan_backend is not None:
            asset.scan_backend = scan_backend
            fields.append("scan_backend")
        asset.save(update_fields=fields)


def process_asset(asset_id: uuid.UUID | str) -> None:
    """Scan + sandboxed re-encode one pending asset.

    Raises ScannerUnavailable for retry. With SCAN_BACKEND=none the explicit
    NoneScanner returns CLEAN but mandatory detection and sandbox decode still
    run; no malformed/non-image bytes can become ready (ADR 0042).
    """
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
    scan_backend = str(getattr(scanner, "name", ""))
    if scan_backend not in SCAN_BACKENDS:
        scan_backend = ""
    with storage.open(quarantine_key, "rb") as stream:
        outcome = scanner.scan_stream(cast(BinaryIO, stream))  # may raise ScannerUnavailable
    if outcome is ScanOutcome.INFECTED:
        _mark_rejected(asset, "malware", scan_backend)
        return

    with storage.open(quarantine_key, "rb") as stream:
        raw = stream.read()
    detected = detection.detect_signature(raw[:16])
    if detected is None or not detected.is_image:
        _mark_rejected(asset, "invalid_image", scan_backend)
        return

    try:
        decoded = sandbox.decode_image(raw)
    except sandbox.SandboxError:
        _mark_rejected(asset, "invalid_image", scan_backend)
        return

    prefix = _final_prefix(asset.id)
    tmp_prefix = f"{prefix}.tmp-{uuid.uuid4().hex}"
    tmp_keys: list[str] = []
    try:
        original_key = f"{prefix}/original.{decoded.ext}"
        display_key = f"{prefix}/display.jpg"
        thumb_key = f"{prefix}/thumb.jpg"
        tmp_original = f"{tmp_prefix}/original.{decoded.ext}"
        tmp_display = f"{tmp_prefix}/display.jpg"
        tmp_thumb = f"{tmp_prefix}/thumb.jpg"
        for key, payload in (
            (tmp_original, decoded.original),
            (tmp_display, decoded.display),
            (tmp_thumb, decoded.thumb),
        ):
            ensure_parent_dir(storage, key)
            with storage.open(key, "wb") as out:
                out.write(payload)
            tmp_keys.append(key)
        # Move temp variants to final keys, then clean quarantine.
        _move_key(storage, tmp_original, original_key)
        _move_key(storage, tmp_display, display_key)
        _move_key(storage, tmp_thumb, thumb_key)
        delete_quietly(storage, quarantine_key)
        sha256 = hashlib.sha256(decoded.original).hexdigest()
        with transaction.atomic():
            asset.status = "ready"
            asset.reject_reason = ""
            asset.storage_key = original_key
            asset.display_key = display_key
            asset.thumb_key = thumb_key
            asset.content_type = decoded.content_type
            asset.scan_backend = scan_backend
            asset.size_bytes = len(decoded.original)
            asset.sha256 = sha256
            asset.width = decoded.width
            asset.height = decoded.height
            asset.save(
                update_fields=[
                    "status",
                    "reject_reason",
                    "storage_key",
                    "display_key",
                    "thumb_key",
                    "content_type",
                    "scan_backend",
                    "size_bytes",
                    "sha256",
                    "width",
                    "height",
                    "updated_at",
                ]
            )
    except OSError:
        for key in tmp_keys:
            delete_quietly(storage, key)
        _mark_rejected(asset, "invalid_image", scan_backend)


def _is_revision_referenced(asset: MediaAsset) -> bool:
    """True if a ScheduleRevision references this asset (ADR-5).

    Legacy `pdf_asset` references stay protected until the column is removed
    in a later release (ADR 0042).
    """
    if not apps.is_installed("apps.exports"):
        return False
    try:
        revision_model = apps.get_model("exports", "ScheduleRevision")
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


def finalize_pending_assets(older_than_seconds: int = 3600) -> dict[str, int]:
    """Re-enqueue old pending_scan assets before stale-rejection (idempotent).

    Never mutates rows or deletes files: the idempotent process_asset task
    reloads/locks each asset and applies the current scan backend/decode path.
    """
    try:
        threshold = max(0, int(older_than_seconds))
    except (TypeError, ValueError):
        threshold = 3600
    cutoff = timezone.now() - timedelta(seconds=threshold)
    ids = list(
        MediaAsset.objects.filter(status="pending_scan", created_at__lte=cutoff).values_list(
            "id", flat=True
        )
    )
    for asset_id in ids:
        _enqueue_process(asset_id)
    return {"enqueued": len(ids)}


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
