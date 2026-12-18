"""Imports tasks (Phase 5, ADR 0046; queue `imports`; ids only, re-runnable)."""

from typing import Any

from procrastinate import RetryStrategy

from apps.core.tasking import task
from apps.imports import safe_http, services

_IMPORT_MAX_RETRIES = 2


class RetryableImportError(Exception):
    """Transient network failure marker used to trigger Procrastinate retry."""


@task(
    name="apps.imports.tasks.process_import_job",
    queue="imports",
    pass_context=True,
    retry=RetryStrategy(max_attempts=_IMPORT_MAX_RETRIES, wait=2, linear_wait=2),
)
def process_import_job(context: Any, job_id: str) -> None:
    attempts = int(getattr(getattr(context, "job", None), "attempts", 0) or 0)
    allow_retry = attempts < _IMPORT_MAX_RETRIES
    error_code = services.process_import_job(job_id, allow_retry=allow_retry)
    if allow_retry and error_code in safe_http.TRANSIENT_ERROR_CODES:
        raise RetryableImportError()


@task(
    name="apps.imports.tasks.apply_import_job_retention",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
    periodic_cron="45 4 * * *",
    periodic_id="import-job-retention-daily",
)
def apply_import_job_retention(timestamp: int | None = None) -> dict[str, Any]:
    """D-32 soft-retention redaction task (never hard-deletes rows)."""
    return services.apply_import_job_retention()
