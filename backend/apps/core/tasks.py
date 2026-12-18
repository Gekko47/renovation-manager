from datetime import timedelta
from typing import Any

from celery import shared_task
from django.core.management import call_command
from django.utils import timezone


@shared_task(name="apps.core.tasks.health_task")
def health_task() -> str:
    return "ok"


@shared_task(name="apps.core.tasks.purge_idempotency_keys")
def purge_idempotency_keys() -> dict[str, int]:
    """Delete idempotency keys older than 48h (ids-only, re-runnable)."""
    from apps.core.models import IdempotencyKey

    cutoff = timezone.now() - timedelta(hours=48)
    deleted, _ = IdempotencyKey.objects.filter(created_at__lt=cutoff).delete()
    return {"deleted": deleted}


@shared_task(name="apps.core.tasks.scheduled_backup", soft_time_limit=1800, time_limit=2100)
def scheduled_backup() -> dict[str, Any]:
    """Scheduled backup -> same-run verify -> gated prune (Phase 4B)."""
    from apps.core import backup_retention

    return backup_retention.run_scheduled_backup()


@shared_task(name="apps.core.tasks.verify_latest_backup", soft_time_limit=300, time_limit=360)
def verify_latest_backup() -> dict[str, Any]:
    from apps.core import backup_retention

    return backup_retention.verify_latest_backup()


@shared_task(name="apps.core.tasks.clear_sessions", soft_time_limit=120, time_limit=180)
def clear_sessions() -> str:
    """Daily removal of expired non-business Django session rows."""
    call_command("clearsessions", verbosity=0)
    return "ok"
