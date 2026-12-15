from datetime import timedelta

from celery import shared_task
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
