"""Reads text from a photo and stores suggestions (ADR 0056, ADR 0068)."""

import logging
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.core.tasking import enqueue_after_commit
from apps.media.models import AssetStatus, MediaAsset
from apps.media.storage import get_media_storage
from apps.ocr import mapper, sandbox
from apps.ocr.models import TERMINAL_STATUSES, OcrResult, OcrStatus
from apps.projects.selectors import may_still
from apps.projects.services import _ensure_not_archived
from apps.suppliers.models import Supplier

logger = logging.getLogger(__name__)

# The form uses a result within minutes; it is not a record worth keeping.
KEEP_RESULTS = timedelta(days=7)


def feature_enabled() -> bool:
    return bool(settings.FEATURE_OCR_IMPORT)


@transaction.atomic
def create_job(
    actor: Any, project: Any, asset_id: Any, target: str, request_id: str = ""
) -> OcrResult:
    if not feature_enabled():
        raise NotFound("Reading text from photos is not enabled.")
    _ensure_not_archived(project)
    asset = MediaAsset.objects.filter(
        id=asset_id, project_id=project.id, status=AssetStatus.READY
    ).first()
    if asset is None:
        raise ValidationError({"asset": ["Choose a photo of this project that is ready."]})
    job = OcrResult.objects.create(project=project, asset=asset, requested_by=actor, target=target)
    audit_services.record(
        project_id=project.id,
        actor=actor,
        event_type=audit_events.OCR_REQUESTED,
        target_type="media_asset",
        target_id=asset.id,
        metadata={},
        request_id=request_id,
    )
    from apps.ocr.tasks import read_photo

    enqueue_after_commit(read_photo, str(job.id))
    job.refresh_from_db()
    return job


def _refusal(job: OcrResult) -> str:
    """Why this job may not run or keep a result now; empty when it may."""
    if not feature_enabled():
        return "feature_disabled"
    if job.asset.status != AssetStatus.READY or job.redacted_at is not None:
        return "photo_removed"
    if not may_still(job.requested_by, job.project, "catalog.write"):
        return "forbidden"
    return ""


def _finish(job: OcrResult, suggestions: list[Any], error_code: str) -> None:
    job.status = OcrStatus.FAILED if error_code else OcrStatus.SUCCEEDED
    job.suggestions = [] if error_code else suggestions
    job.error_code = error_code
    job.completed_at = timezone.now()
    job.save(update_fields=["status", "suggestions", "error_code", "completed_at", "updated_at"])


def _locked(job_id: str) -> OcrResult | None:
    return (
        OcrResult.objects.select_for_update(of=("self", "asset"))
        .select_related("asset", "project", "requested_by")
        .filter(id=job_id)
        .exclude(status__in=TERMINAL_STATUSES)
        .first()
    )


def read_photo(job_id: str) -> None:
    """Worker entry: id only, safe to run again."""
    with transaction.atomic():
        job = _locked(job_id)
        if job is None:
            return
        if refusal := _refusal(job):
            _finish(job, [], refusal)
            return
        job.status = OcrStatus.RUNNING
        job.save(update_fields=["status", "updated_at"])

    suggestions: list[Any] = []
    error_code = ""
    try:
        # The re-encoded display copy, never the uploaded bytes (S46).
        with get_media_storage().open(job.asset.display_key, "rb") as stream:
            text = sandbox.read_text(stream.read())
        stores = Supplier.objects.filter(project_id=job.project_id).values_list("name", flat=True)
        suggestions = mapper.suggestions_for(job.target, mapper.read_lines(text), stores)
    except sandbox.OcrError as exc:
        error_code = exc.code
    except Exception as exc:
        # The type only: messages can carry text from the photo.
        logger.warning("reading a photo failed: %s", type(exc).__name__)
        error_code = "failed"

    with transaction.atomic():
        job = _locked(job_id)
        # The photo can be deleted, or access withdrawn, while it was read.
        if job is not None:
            _finish(job, suggestions, _refusal(job) or error_code)


def _redact(results: Any) -> int:
    now = timezone.now()
    return int(
        results.filter(redacted_at__isnull=True).update(
            suggestions=[], redacted_at=now, updated_at=now
        )
    )


def redact_for_asset(asset: MediaAsset) -> None:
    """Runs in the transaction that deletes the photo (S49)."""
    _redact(OcrResult.objects.filter(asset_id=asset.id))


def redact_old() -> int:
    return _redact(OcrResult.objects.filter(created_at__lt=timezone.now() - KEEP_RESULTS))
