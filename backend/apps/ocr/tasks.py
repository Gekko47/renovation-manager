"""OCR tasks: ids only, reload and check again, safe to repeat."""

from procrastinate import RetryStrategy

from apps.core.tasking import task
from apps.ocr import services


@task(name="apps.ocr.tasks.read_photo", queue="default", lock="ocr")
def read_photo(job_id: str) -> None:
    """The lock lets one photo be read at a time; other tasks keep running."""
    services.read_photo(job_id)


@task(
    name="apps.ocr.tasks.redact_old_results",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
    periodic_cron="55 3 * * *",
    periodic_id="redact-ocr-results",
)
def redact_old_results(timestamp: int | None = None) -> int:
    return services.redact_old()
