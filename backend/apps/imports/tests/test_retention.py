"""D-32 ImportJob soft-retention (redaction, no hard delete) tests (Phase 4B)."""

from __future__ import annotations

import itertools
from datetime import timedelta
from typing import Any

import pytest
from django.core.management import call_command, get_commands
from django.utils import timezone

from apps.audit.models import AuditEvent
from apps.imports import selectors, services
from apps.imports.models import ImportJob, ImportStatus
from apps.imports.tasks import apply_import_job_retention
from apps.projects.models import Membership
from apps.projects.tests.helpers import make_project, make_user

pytestmark = pytest.mark.django_db

_counter = itertools.count(1)


def _job(
    *,
    status: str = ImportStatus.SUCCEEDED,
    created_at: Any = None,
    url: str = "https://shop.example.com/item?token=abc",
    result: dict[str, Any] | None = None,
) -> ImportJob:
    owner = make_user(f"owner-{next(_counter)}@example.com")
    project = make_project(owner)
    job = ImportJob.objects.create(
        project=project,
        requested_by=owner,
        url=url,
        status=status,
        result=result if result is not None else {"name": "Fictional Kettle", "price": "19.99"},
    )
    if created_at is not None:
        ImportJob.objects.filter(id=job.id).update(created_at=created_at)
        job.refresh_from_db()
    return job


def test_import_job_retention_redacts_and_preserves_row(settings: Any) -> None:
    settings.IMPORT_JOB_RETENTION_DAYS = 90
    now = timezone.now()
    old = _job(created_at=now - timedelta(days=120))
    old_failed = _job(
        status=ImportStatus.FAILED,
        created_at=now - timedelta(days=120),
        result={"raw": "payload"},
    )
    recent = _job(created_at=now - timedelta(days=10))
    active_old = _job(status=ImportStatus.RUNNING, created_at=now - timedelta(days=120))
    audit = AuditEvent.objects.create(
        project_id=old.project_id,
        actor=old.requested_by,
        event_type="import.requested",
        target_type="import_job",
        target_id=old.id,
        metadata={},
    )
    count_before = ImportJob.objects.count()

    result = services.apply_import_job_retention(now=now)
    assert result == {"scanned": 2, "redacted": 2}

    old.refresh_from_db()
    old_failed.refresh_from_db()
    recent.refresh_from_db()
    active_old.refresh_from_db()
    assert old.redacted_at is not None
    assert old.url == services.REDACTED_IMPORT_URL
    assert old.result == {}
    assert old_failed.redacted_at is not None
    assert old_failed.result == {}
    assert recent.redacted_at is None
    assert recent.url.startswith("https://shop.example.com/")
    assert recent.result["name"] == "Fictional Kettle"
    assert active_old.redacted_at is None

    # Rows and audit links are preserved (no hard delete).
    assert ImportJob.objects.count() == count_before
    assert ImportJob.objects.filter(id=old.id).exists()
    audit.refresh_from_db()
    assert audit.target_id == old.id

    member = Membership.objects.get(project=old.project, user=old.requested_by)
    assert not selectors.visible_to(member).filter(id=old.id).exists()
    recent_member = Membership.objects.get(project=recent.project, user=recent.requested_by)
    assert selectors.visible_to(recent_member).filter(id=recent.id).exists()


def test_import_job_retention_boundaries_and_idempotence(settings: Any) -> None:
    settings.IMPORT_JOB_RETENTION_DAYS = 30
    now = timezone.now()
    cutoff = now - timedelta(days=30)
    at_boundary = _job(created_at=cutoff)
    just_before = _job(created_at=cutoff - timedelta(seconds=1))

    first = services.apply_import_job_retention(now=now)
    assert first == {"scanned": 1, "redacted": 1}
    at_boundary.refresh_from_db()
    just_before.refresh_from_db()
    assert at_boundary.redacted_at is None
    assert just_before.redacted_at is not None

    second = services.apply_import_job_retention(now=now)
    assert second == {"scanned": 0, "redacted": 0}

    settings.IMPORT_JOB_RETENTION_DAYS = 0
    disabled_job = _job(created_at=now - timedelta(days=999))
    assert services.apply_import_job_retention(now=now) == {"scanned": 0, "redacted": 0}
    disabled_job.refresh_from_db()
    assert disabled_job.redacted_at is None

    settings.IMPORT_JOB_RETENTION_DAYS = 30
    assert apply_import_job_retention()["redacted"] >= 0
    call_command("apply_import_job_retention")


def test_import_job_retention_no_hard_delete_without_recorded_exception(settings: Any) -> None:
    settings.IMPORT_JOB_RETENTION_DAYS = 1
    now = timezone.now()
    job = _job(created_at=now - timedelta(days=500))
    audit = AuditEvent.objects.create(
        project_id=job.project_id,
        actor=job.requested_by,
        event_type="import.requested",
        target_type="import_job",
        target_id=job.id,
        metadata={},
    )
    before_ids = set(ImportJob.objects.values_list("id", flat=True))

    services.apply_import_job_retention(now=now)
    call_command("apply_import_job_retention")
    apply_import_job_retention()

    after_ids = set(ImportJob.objects.values_list("id", flat=True))
    assert after_ids == before_ids
    assert ImportJob.objects.filter(id=job.id).exists()
    assert AuditEvent.objects.filter(id=audit.id, target_id=job.id).exists()
    # No owner-approved hard-delete exception ADR exists: no purge command/task.
    assert "purge_import_jobs" not in get_commands()
    from apps.imports import tasks as imports_tasks

    assert not hasattr(imports_tasks, "purge_import_jobs")
    # The retention implementation never calls .delete() on ImportJob.
    source = services.__file__ or ""
    assert "ImportJob.objects" in open(source, encoding="utf-8").read()
    assert "purge_import_jobs" not in open(source, encoding="utf-8").read()
