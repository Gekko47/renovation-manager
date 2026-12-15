"""Exports services: all writes/business rules (ADR 0024)."""

import hashlib
import re
import uuid
from typing import Any

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.exports import selectors
from apps.exports.csv_writer import schedule_csv_bytes
from apps.exports.models import ScheduleRevision
from apps.exports.pdf import schedule_pdf_bytes
from apps.exports.workflow import RevisionStatus
from apps.media.models import MediaAsset
from apps.media.storage import delete_quietly, ensure_parent_dir, get_media_storage
from apps.projects.models import Project
from apps.projects.services import _ensure_not_archived
from apps.requirements.models import Category, Room


def _normalise_scope_filter(project: Any, raw: Any) -> dict[str, Any]:
    """Sorted-unique ids; absent keys stay absent (absent != empty, ADR 0024)."""
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        raise ValidationError({"scope_filter": ["Scope filter must be an object."]})
    unknown = set(raw) - {"room_ids", "category_ids"}
    if unknown:
        raise ValidationError({"scope_filter": ["Unknown scope filter keys."]})
    normalised: dict[str, Any] = {}
    for key, model in (("room_ids", Room), ("category_ids", Category)):
        if key not in raw:
            continue
        values = raw[key]
        if not isinstance(values, list):
            raise ValidationError({key: ["Must be a list of ids."]})
        ids = sorted({str(v) for v in values})
        for raw_id in ids:
            try:
                uuid.UUID(raw_id)
            except (ValueError, TypeError, AttributeError):
                raise ValidationError({key: ["Ids must be valid UUIDs."]}) from None
        if ids:
            found = set(
                model.objects.filter(project_id=project.id, archived_at__isnull=True)
                .filter(id__in=ids)
                .values_list("id", flat=True)
            )
            found_strs = {str(v) for v in found}
            if found_strs != set(ids):
                raise ValidationError(
                    {key: ["Room/category ids must belong to this project and not be archived."]}
                )
        normalised[key] = ids
    return normalised


def slugify_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (name or "").lower()).strip("-")[:60].strip("-")
    return slug or "project"


def download_filename(project: Any, revision: ScheduleRevision, fmt: str) -> str:
    return f"{slugify_name(str(project.name))}-schedule-rev{revision.number}.{fmt}"


@transaction.atomic
def issue(
    actor: Any,
    project: Any,
    data: dict[str, Any],
    request_id: str = "",
) -> ScheduleRevision:
    _ensure_not_archived(project)
    scope_filter = _normalise_scope_filter(project, data.get("scope_filter"))
    include_prices = bool(data.get("include_prices", False))
    shared = bool(data.get("shared_with_external", False))
    title = str(data.get("title") or "").strip()
    if not title:
        raise ValidationError({"title": ["Title is required."]})
    locked = Project.objects.select_for_update().get(id=project.id)
    last = (
        ScheduleRevision.objects.filter(project_id=locked.id)
        .order_by("-number")
        .values_list("number", flat=True)
        .first()
    )
    number = int(last or 0) + 1
    issued_at = timezone.now()
    rows = selectors.build_snapshot_rows(
        locked,
        room_ids=scope_filter.get("room_ids") or None,
        category_ids=scope_filter.get("category_ids") or None,
        include_prices=include_prices,
    )
    project_block = {
        "id": str(locked.id),
        "name": locked.name,
        "currency": str(locked.currency),
        "price_basis": str(locked.price_basis),
    }
    snapshot = {
        "schema_version": 1,
        "project": project_block,
        "revision": {
            "number": number,
            "title": title,
            "issued_at": issued_at.isoformat(),
            "issued_by_name": str(getattr(actor, "display_name", "") or ""),
        },
        "include_prices": include_prices,
        "rows": rows,
    }
    revision = ScheduleRevision.objects.create(
        project=locked,
        number=number,
        title=title,
        notes=str(data.get("notes") or ""),
        scope_filter=scope_filter,
        include_prices=include_prices,
        shared_with_external=shared,
        status=RevisionStatus.GENERATING,
        snapshot=snapshot,
        snapshot_sha256=selectors.snapshot_sha256(project_block, rows),
        issued_by=actor,
        issued_at=issued_at,
    )
    audit_services.record(
        project_id=locked.id,
        actor=actor,
        event_type=audit_events.REVISION_ISSUED,
        target_type="schedule_revision",
        target_id=revision.id,
        metadata={
            "revision_number": number,
            "include_prices": include_prices,
            "shared_with_external": shared,
            "row_count": len(rows),
        },
        request_id=request_id,
    )

    def _enqueue() -> None:
        from apps.exports.tasks import generate_revision_files

        generate_revision_files.delay(str(revision.id))

    transaction.on_commit(_enqueue)
    return revision


def _thumb_resolver(project_id: Any, photo_ids: list[str] | None = None) -> Any:
    storage = get_media_storage()
    cache: dict[str, bytes | None] = {}
    assets: list[MediaAsset] = []
    if photo_ids:
        try:
            assets = list(
                MediaAsset.objects.filter(
                    project_id=project_id, id__in=photo_ids, thumb_key__gt=""
                ).only("id", "thumb_key")
            )
        except (ValueError, TypeError):
            assets = []
    if photo_ids:
        for asset in assets:
            try:
                with storage.open(asset.thumb_key, "rb") as handle:
                    cache[str(asset.id)] = handle.read()
            except OSError:
                cache[str(asset.id)] = None

    def resolve(asset_id: str) -> bytes | None:
        if asset_id in cache:
            return cache[asset_id]
        try:
            asset = MediaAsset.objects.filter(id=asset_id, project_id=project_id).first()
        except (ValueError, TypeError):
            return None
        if asset is None or not asset.thumb_key:
            return None
        try:
            with storage.open(asset.thumb_key, "rb") as handle:
                data: bytes = handle.read()
                return data
        except OSError:
            return None

    return resolve


def _store_asset(
    project: Any, revision: ScheduleRevision, fmt: str, data: bytes, content_type: str
) -> MediaAsset:
    storage = get_media_storage()
    asset_uuid = uuid.uuid4()
    ext = "pdf" if fmt == "pdf" else "csv"
    key = f"assets/{str(asset_uuid)[:2]}/{asset_uuid}/original.{ext}"
    ensure_parent_dir(storage, key)
    from django.core.files.base import ContentFile

    storage.save(key, ContentFile(data))
    try:
        return MediaAsset.objects.create(
            project=project,
            kind="schedule_export",
            label=f"Schedule revision {revision.number} ({fmt.upper()})",
            content_type=content_type,
            size_bytes=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            status="ready",
            storage_key=key,
            uploaded_by=revision.issued_by,
            visibility="internal",
        )
    except Exception:
        delete_quietly(storage, key)
        raise


def _discard_assets(assets: list[MediaAsset]) -> None:
    """Clean up assets created by a failed generation (row + stored bytes)."""
    storage = get_media_storage()
    for asset in assets:
        try:
            delete_quietly(storage, asset.storage_key)
        except Exception:
            pass
        try:
            # Hard cleanup of an unreferenced, never-exposed orphan created by
            # this failed run; normal business records are never hard-deleted.
            MediaAsset.objects.filter(id=asset.id).delete()
        except Exception:
            pass


def _mark_failed(revision_id: Any) -> None:
    """Persist the sanitised failed status in its own transaction."""
    with transaction.atomic():
        ScheduleRevision.objects.filter(id=revision_id, status=RevisionStatus.GENERATING).update(
            status=RevisionStatus.FAILED,
            generation_error="generation_failed",
            updated_at=timezone.now(),
        )


def generate_revision_files(revision_id: str) -> None:
    """Worker entry (ids only, re-runnable). Renders from snapshot only.

    Rendering and storage happen outside any DB transaction; only the final
    state update is transactional, and a failure is recorded in a separate
    transaction after cleaning up any assets already stored (ADR 0024).
    """
    try:
        revision = ScheduleRevision.objects.select_related("project").get(id=revision_id)
    except (ScheduleRevision.DoesNotExist, ValueError, TypeError):
        return
    if revision.status != RevisionStatus.GENERATING:
        return
    snapshot = revision.snapshot or {}
    rows = snapshot.get("rows")
    photo_ids: list[str] = []
    if isinstance(rows, list):
        photo_ids = sorted(
            {
                str(row.get("reference_photo_id"))
                for row in rows
                if isinstance(row, dict) and row.get("reference_photo_id")
            }
        )
    stored: list[MediaAsset] = []
    try:
        csv_data = schedule_csv_bytes(snapshot)
        pdf_data = schedule_pdf_bytes(snapshot, _thumb_resolver(revision.project_id, photo_ids))
        csv_asset = _store_asset(revision.project, revision, "csv", csv_data, "text/csv")
        stored.append(csv_asset)
        pdf_asset = _store_asset(revision.project, revision, "pdf", pdf_data, "application/pdf")
        stored.append(pdf_asset)
        with transaction.atomic():
            updated = ScheduleRevision.objects.filter(
                id=revision.id, status=RevisionStatus.GENERATING
            ).update(
                csv_asset=csv_asset,
                pdf_asset=pdf_asset,
                status=RevisionStatus.READY,
                generation_error="",
                updated_at=timezone.now(),
            )
        if not updated:
            # Revision moved on concurrently; do not leave orphan assets.
            _discard_assets(stored)
    except Exception:
        # Sanitised failure: code only, never exception text/snapshot data.
        _discard_assets(stored)
        _mark_failed(revision_id)


@transaction.atomic
def record_export(
    actor: Any,
    project: Any,
    *,
    fmt: str,
    revision: ScheduleRevision | None = None,
    report: str = "",
    request_id: str = "",
) -> None:
    metadata: dict[str, Any] = {"format": fmt}
    if revision is not None:
        metadata["revision_number"] = revision.number
        metadata["include_prices"] = bool(revision.include_prices)
    if report:
        metadata["report"] = report
    audit_services.record(
        project_id=project.id,
        actor=actor,
        event_type=audit_events.EXPORT_GENERATED,
        target_type="schedule_revision" if revision is not None else "report",
        target_id=revision.id if revision is not None else None,
        metadata=metadata,
        request_id=request_id,
    )
