"""Full project export: one zip with CSV files and photos (ADR 0067)."""

import logging
import zipfile
from datetime import timedelta
from pathlib import Path
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.core.disk_space import MB, free_media_bytes
from apps.core.tasking import enqueue_after_commit
from apps.exports import project_tables
from apps.exports.csv_writer import render_csv
from apps.exports.models import ProjectExport, ScheduleRevision
from apps.exports.workflow import ExportStatus
from apps.media.models import MediaAsset
from apps.media.services import slugify_label
from apps.media.storage import delete_quietly, get_media_storage
from apps.projects.models import Project
from apps.projects.services import Conflict

logger = logging.getLogger(__name__)

KEEP_FILE = timedelta(days=7)
# A worker that was killed never reports back; free the slot after this.
GIVE_UP_AFTER = timedelta(hours=6)

FILES_HEADER = [
    "id",
    "file",
    "kind",
    "label",
    "caption",
    "original_filename",
    "content_type",
    "size_bytes",
    "width",
    "height",
    "visibility",
    "uploaded_by",
    "created_at",
]

README = """Renovation Manager project export

Every .csv file opens in a spreadsheet program (UTF-8, comma separated).
Rows refer to each other by id: "requirement_id" in alternatives.csv is the
"id" in items.csv.

  items.csv          what is planned, per room
  alternatives.csv   the products compared for each item
  offers.csv         which store sells which product
  prices.csv         every price that was noted, newest and older
  decisions.csv      what was chosen, by whom and when
  files.csv          the photos in the images folder
  file_links.csv     what each photo belongs to

Text that starts with = + - or @ has an apostrophe in front, so a spreadsheet
program does not run it as a formula.
"""


class NotEnoughSpace(Exception):
    pass


@transaction.atomic
def request_export(actor: Any, project: Any, request_id: str = "") -> ProjectExport:
    # The row lock makes "one at a time" a clean 409 instead of a constraint error.
    Project.objects.select_for_update().get(id=project.id)
    _give_up_on_stuck(project_id=project.id)
    if ProjectExport.objects.filter(project_id=project.id, status=ExportStatus.GENERATING).exists():
        raise Conflict("An export of this project is already being made.")
    export = ProjectExport.objects.create(project_id=project.id, requested_by=actor)
    audit_services.record(
        project_id=project.id,
        actor=actor,
        event_type=audit_events.PROJECT_EXPORT_REQUESTED,
        target_type="project_export",
        target_id=export.id,
        metadata={},
        request_id=request_id,
    )
    from apps.exports.tasks import generate_project_export

    enqueue_after_commit(generate_project_export, str(export.id))
    export.refresh_from_db()
    return export


def _key(export_id: Any) -> str:
    return f"exports/{export_id}.zip"


def _part_key(export_id: Any) -> str:
    return f"exports/{export_id}.part"


def generate(export_id: str) -> None:
    """Worker entry: id only, safe to run again."""
    export = ProjectExport.objects.filter(id=export_id, status=ExportStatus.GENERATING).first()
    if export is None:
        return
    storage = get_media_storage()
    part = Path(storage.path(_part_key(export.id)))
    try:
        _check_space(export.project_id)
        part.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as archive:
            _write(archive, export.project_id, storage)
        size = part.stat().st_size
        part.replace(storage.path(_key(export.id)))
    except Exception as exc:
        delete_quietly(storage, _part_key(export.id))
        code = "not_enough_space" if isinstance(exc, NotEnoughSpace) else "generation_failed"
        # The type only: messages can carry names or paths.
        logger.warning("project export failed: %s", type(exc).__name__)
        ProjectExport.objects.filter(id=export.id, status=ExportStatus.GENERATING).update(
            status=ExportStatus.FAILED, error_code=code, updated_at=timezone.now()
        )
        return
    now = timezone.now()
    done = ProjectExport.objects.filter(id=export.id, status=ExportStatus.GENERATING).update(
        status=ExportStatus.READY,
        storage_key=_key(export.id),
        size_bytes=size,
        ready_at=now,
        expires_at=now + KEEP_FILE,
        updated_at=now,
    )
    if not done:
        delete_quietly(storage, _key(export.id))
        return
    # The newest export replaces the older ones.
    _expire(ProjectExport.objects.filter(project_id=export.project_id).exclude(id=export.id))


def _check_space(project_id: Any) -> None:
    free = free_media_bytes()
    if free is None:
        return
    photos = _ready_assets(project_id).aggregate(total=Sum("size_bytes"))["total"] or 0
    if photos + int(settings.MEDIA_MIN_FREE_MB) * MB > free:
        raise NotEnoughSpace()


def _ready_assets(project_id: Any) -> Any:
    return MediaAsset.objects.filter(project_id=project_id, status="ready").exclude(
        kind="schedule_export"
    )


def _write(archive: zipfile.ZipFile, project_id: Any, storage: Any) -> None:
    archive.writestr("README.txt", README)
    for table in project_tables.TABLES:
        archive.writestr(
            table.file,
            render_csv(project_tables.header(table), project_tables.rows(table, project_id)),
        )
    files: list[list[Any]] = []
    for asset in _ready_assets(project_id).select_related("uploaded_by").order_by("created_at"):
        name = ""
        if storage.exists(asset.storage_key):
            extension = asset.storage_key.rsplit(".", 1)[-1]
            name = f"images/{slugify_label(asset.label, asset.id)}-{asset.id.hex[:12]}.{extension}"
            # Photos are compressed already.
            archive.write(storage.path(asset.storage_key), name, zipfile.ZIP_STORED)
        files.append(
            [
                str(asset.id),
                name,
                asset.kind,
                asset.label,
                asset.caption,
                asset.original_filename,
                asset.content_type,
                asset.size_bytes,
                asset.width if asset.width is not None else "",
                asset.height if asset.height is not None else "",
                asset.visibility,
                asset.uploaded_by.display_name,
                asset.created_at.isoformat(),
            ]
        )
    archive.writestr("files.csv", render_csv(FILES_HEADER, files))
    revisions = ScheduleRevision.objects.filter(
        project_id=project_id, csv_asset__isnull=False
    ).select_related("csv_asset")
    for revision in revisions:
        key = revision.csv_asset.storage_key if revision.csv_asset else ""
        if key and storage.exists(key):
            archive.write(storage.path(key), f"schedules/revision-{revision.number}.csv")


def _expire(exports: Any) -> int:
    storage = get_media_storage()
    count = 0
    for export in exports.filter(status=ExportStatus.READY):
        delete_quietly(storage, export.storage_key)
        ProjectExport.objects.filter(id=export.id).update(
            status=ExportStatus.EXPIRED, storage_key="", updated_at=timezone.now()
        )
        count += 1
    return count


def _give_up_on_stuck(**where: Any) -> None:
    storage = get_media_storage()
    stuck = ProjectExport.objects.filter(
        status=ExportStatus.GENERATING, created_at__lt=timezone.now() - GIVE_UP_AFTER, **where
    )
    for export in stuck:
        delete_quietly(storage, _part_key(export.id))
        ProjectExport.objects.filter(id=export.id, status=ExportStatus.GENERATING).update(
            status=ExportStatus.FAILED, error_code="generation_failed", updated_at=timezone.now()
        )


def purge() -> int:
    """Hourly: remove files past their date and free stuck slots."""
    _give_up_on_stuck()
    return _expire(ProjectExport.objects.filter(expires_at__lte=timezone.now()))
