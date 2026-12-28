"""Sorting tasks: thin, reload and check again, safe to repeat."""

from procrastinate import RetryStrategy

from apps.core.tasking import task
from apps.sorting import services


@task(
    name="apps.sorting.tasks.read_next",
    queue="default",
    lock="ocr",
    queueing_lock=services.READER_LOCK,
)
def read_next() -> None:
    """Shares its lock with other photo reading: one photo at a time. At most one
    waits in the queue, so a single reading is never behind a whole trip."""
    services.read_next()


@task(
    name="apps.sorting.tasks.redact_old",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
    periodic_cron="50 3 * * *",
    periodic_id="redact-sort-photos",
)
def redact_old(timestamp: int | None = None) -> int:
    return services.redact_old()
