"""Imports services: single-writer operations, audit, worker pipeline (ADR 0027)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta
from typing import Any

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.imports import extraction, safe_http
from apps.imports.models import TERMINAL_STATUSES, ImportJob, ImportStatus
from apps.imports.safe_http import FetchError
from apps.projects import capabilities as caps_module
from apps.projects import selectors as project_selectors
from apps.projects.services import _ensure_not_archived

URL_ERROR = "Enter a valid public http(s) URL."
REDACTED_IMPORT_URL = "redacted://import-job"


def _feature_enabled() -> bool:
    return bool(getattr(settings, "FEATURE_URL_IMPORT", False))


def _membership_allows(job: ImportJob) -> bool:
    """Recheck active membership + catalog.write + unarchived project (worker)."""
    if job.project.is_archived:
        return False
    user = job.requested_by
    if not getattr(user, "is_active", False) or getattr(user, "anonymised_at", None) is not None:
        return False
    member = project_selectors.active_membership(user, job.project.id)
    if member is None:
        return False
    return bool(caps_module.has_capability(member, "catalog.write"))


def _mark_failed(job: ImportJob, code: str) -> None:
    job.status = ImportStatus.FAILED
    job.error_code = code
    job.result = {}
    job.completed_at = timezone.now()
    job.save(update_fields=["status", "error_code", "result", "completed_at", "updated_at"])


@transaction.atomic
def create_import_job(
    actor: Any,
    project: Any,
    data: dict[str, Any],
    request_id: str = "",
) -> ImportJob:
    if not _feature_enabled():
        raise NotFound("URL import is not enabled.")
    _ensure_not_archived(project)
    raw_url = data.get("url")
    if not isinstance(raw_url, str):
        raise ValidationError({"url": [URL_ERROR]})
    try:
        normalized = safe_http.validate_url(raw_url)
    except FetchError:
        raise ValidationError({"url": [URL_ERROR]}) from None
    job = ImportJob.objects.create(
        project=project,
        requested_by=actor,
        url=normalized,
        status=ImportStatus.PENDING,
    )
    # Audit ids/enums only: the URL (and its query) is never logged (4.5).
    audit_services.record(
        project_id=project.id,
        actor=actor,
        event_type=audit_events.IMPORT_REQUESTED,
        target_type="import_job",
        target_id=job.id,
        metadata={},
        request_id=request_id,
    )

    def _enqueue() -> None:
        from apps.imports.tasks import process_import_job

        process_import_job.delay(str(job.id))

    transaction.on_commit(_enqueue)
    return job


def process_import_job(job_id: str, *, allow_retry: bool = False) -> str:
    """Worker entry (ids only, re-runnable): fetch, extract, store suggestions.

    Returns the sanitised error code ("" on success). Transient network
    failures leave the job pending when ``allow_retry`` is true so the task
    layer can schedule the bounded Procrastinate retry (ADR 0046).
    """
    try:
        job_uuid = uuid.UUID(str(job_id))
    except (ValueError, TypeError, AttributeError):
        return ""
    with transaction.atomic():
        job = (
            ImportJob.objects.select_for_update()
            .select_related("project", "requested_by")
            .filter(id=job_uuid)
            .first()
        )
        if job is None or job.status in TERMINAL_STATUSES:
            return ""
        if not _feature_enabled():
            _mark_failed(job, "feature_disabled")
            return "feature_disabled"
        if not _membership_allows(job):
            _mark_failed(job, "forbidden")
            return "forbidden"
        job.status = ImportStatus.RUNNING
        job.error_code = ""
        job.result = {}
        job.completed_at = None
        job.save(update_fields=["status", "error_code", "result", "completed_at", "updated_at"])
        url = job.url

    result: dict[str, Any] = {}
    error_code = ""
    try:
        response = safe_http.fetch(
            url,
            max_bytes=int(settings.URL_IMPORT_MAX_BYTES),
            timeout_seconds=float(settings.URL_IMPORT_TIMEOUT_SECONDS),
        )
        result = extraction.extract_suggestions(response.body, base_url=response.url)
    except FetchError as exc:
        error_code = exc.code
    except Exception:
        # Sanitised: worker failures never persist exception text.
        error_code = "invalid_response"

    with transaction.atomic():
        job = (
            ImportJob.objects.select_for_update()
            .select_related("project", "requested_by")
            .filter(id=job_uuid)
            .first()
        )
        if job is None or job.status != ImportStatus.RUNNING:
            return error_code
        if not _feature_enabled():
            _mark_failed(job, "feature_disabled")
            return "feature_disabled"
        if not _membership_allows(job):
            _mark_failed(job, "forbidden")
            return "forbidden"
        if error_code:
            sanitised = error_code if error_code in safe_http.ERROR_CODES else "invalid_response"
            if allow_retry and sanitised in safe_http.TRANSIENT_ERROR_CODES:
                job.status = ImportStatus.PENDING
                job.error_code = ""
                job.result = {}
                job.completed_at = None
            else:
                job.status = ImportStatus.FAILED
                job.error_code = sanitised
                job.result = {}
            error_code = sanitised
        else:
            job.status = ImportStatus.SUCCEEDED
            job.error_code = ""
            job.result = result
            error_code = ""
        job.completed_at = timezone.now() if job.status != ImportStatus.PENDING else None
        job.save(update_fields=["status", "error_code", "result", "completed_at", "updated_at"])
    return error_code


@transaction.atomic
def apply_import_job_retention(now: datetime | None = None) -> dict[str, int]:
    """D-32 soft-retention: redact old terminal ImportJob payloads in place.

    No hard delete is ever performed (no owner exception ADR is recorded): rows
    and their audit links are preserved, ``url``/``result`` are redacted, and
    ``redacted_at`` marks the row so default selectors exclude it. Idempotent
    and safe to re-run; active (pending/running) jobs are never touched.
    """
    try:
        retention_days = int(getattr(settings, "IMPORT_JOB_RETENTION_DAYS", 90))
    except (TypeError, ValueError):
        retention_days = 90
    if retention_days <= 0:
        return {"scanned": 0, "redacted": 0}
    current = now or timezone.now()
    cutoff = current - timedelta(days=retention_days)
    jobs = list(
        ImportJob.objects.select_for_update(skip_locked=True)
        .filter(
            redacted_at__isnull=True,
            status__in=TERMINAL_STATUSES,
            created_at__lt=cutoff,
        )
        .order_by("id")
    )
    redacted = 0
    for job in jobs:
        job.redacted_at = current
        job.url = REDACTED_IMPORT_URL
        job.result = {}
        job.save(update_fields=["redacted_at", "url", "result", "updated_at"])
        redacted += 1
    return {"scanned": len(jobs), "redacted": redacted}
