"""Imports Celery tasks (queue `imports`; ids only, reload + recheck, re-runnable)."""

from typing import Any

from celery import shared_task

from apps.imports import services


@shared_task(soft_time_limit=30, time_limit=40)
def process_import_job(job_id: str) -> None:
    services.process_import_job(job_id)


@shared_task(
    name="apps.imports.tasks.apply_import_job_retention",
    soft_time_limit=120,
    time_limit=180,
)
def apply_import_job_retention() -> dict[str, Any]:
    """D-32 soft-retention redaction task (never hard-deletes rows)."""
    return services.apply_import_job_retention()
