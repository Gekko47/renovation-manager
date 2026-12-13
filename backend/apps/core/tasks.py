from celery import shared_task


@shared_task(name="apps.core.tasks.health_task")
def health_task() -> str:
    return "ok"
