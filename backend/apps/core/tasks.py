"""Core tasks (Phase 5, ADR 0046): periodics, maintenance and stalled recovery."""

from datetime import timedelta
from typing import Any

from django.conf import settings
from django.core.management import call_command
from django.utils import timezone
from procrastinate import RetryStrategy

from apps.core.tasking import task

_BACKUP_CRON = str(getattr(settings, "BACKUP_SCHEDULE", "") or "").strip()
_MAINT_RETRY = RetryStrategy(max_attempts=3, exponential_wait=2)


@task(
    name="apps.core.tasks.health_task",
    queue="default",
    periodic_cron="*/5 * * * *",
    periodic_id="core-health",
)
def health_task(timestamp: int | None = None) -> str:
    return "ok"


@task(
    name="apps.core.tasks.purge_idempotency_keys",
    queue="default",
    retry=_MAINT_RETRY,
    periodic_cron="20 3 * * *",
    periodic_id="purge-idempotency-keys",
)
def purge_idempotency_keys(timestamp: int | None = None) -> dict[str, int]:
    """Delete expired idempotency keys (ids-only, re-runnable).

    Phones keep unsent captures for 7 days, so keys must outlive that: a retry
    after a lost response would otherwise repeat the write (ADR 0066).
    """
    from apps.core.models import IdempotencyKey

    cutoff = timezone.now() - timedelta(days=8)
    deleted, _ = IdempotencyKey.objects.filter(created_at__lt=cutoff).delete()
    return {"deleted": deleted}


@task(
    name="apps.core.tasks.scheduled_backup",
    queue="default",
    retry=RetryStrategy(max_attempts=2, exponential_wait=2),
    periodic_cron=_BACKUP_CRON or None,
    periodic_id="scheduled-backup" if _BACKUP_CRON else None,
)
def scheduled_backup(timestamp: int | None = None) -> dict[str, Any]:
    """Scheduled backup -> same-run verify -> gated prune (Phase 4B)."""
    from apps.core import backup_retention

    return backup_retention.run_scheduled_backup()


@task(
    name="apps.core.tasks.verify_latest_backup",
    queue="default",
    retry=_MAINT_RETRY,
    periodic_cron="0 5 * * 0",
    periodic_id="backup-verify-weekly",
)
def verify_latest_backup(timestamp: int | None = None) -> dict[str, Any]:
    from apps.core import backup_retention

    return backup_retention.verify_latest_backup()


@task(
    name="apps.core.tasks.clear_sessions",
    queue="default",
    retry=_MAINT_RETRY,
    periodic_cron="50 3 * * *",
    periodic_id="clearsessions-daily",
)
def clear_sessions(timestamp: int | None = None) -> str:
    """Daily removal of expired non-business Django session rows."""
    call_command("clearsessions", verbosity=0)
    return "ok"


@task(
    name="apps.core.tasks.retry_stalled_jobs",
    queue="default",
    queueing_lock="retry-stalled-jobs",
    periodic_cron="*/10 * * * *",
    periodic_id="retry-stalled-jobs",
)
async def retry_stalled_jobs(timestamp: int | None = None) -> int:
    """Recover jobs left in ``doing`` by a stalled/dead worker (ADR 0046)."""
    from procrastinate.contrib.django import app as procrastinate_app

    manager = procrastinate_app.job_manager
    stalled = await manager.get_stalled_jobs(seconds_since_heartbeat=30)
    retried = 0
    for job in stalled:
        await manager.retry_job(job)
        retried += 1
    return retried


@task(
    name="apps.core.tasks.purge_old_jobs",
    queue="default",
    retry=_MAINT_RETRY,
    periodic_cron="35 4 * * *",
    periodic_id="purge-old-jobs",
)
async def purge_old_jobs(timestamp: int | None = None) -> dict[str, int]:
    """Bound failed/aborted/cancelled queue rows by retention hours (ADR 0047).

    Successful jobs are deleted on completion (delete_jobs=successful); this
    periodic task removes only terminal failed/aborted/cancelled jobs older
    than the configured retention window so they remain inspectable for a
    bounded period without growing without limit.
    """
    from procrastinate.contrib.django import app as procrastinate_app

    hours = max(1, int(getattr(settings, "TASK_FAILED_JOB_RETENTION_HOURS", 168)))
    await procrastinate_app.job_manager.delete_old_jobs(
        nb_hours=hours,
        include_failed=True,
        include_cancelled=True,
        include_aborted=True,
    )
    return {"max_hours": hours}
