"""Exports Celery tasks (plan 8): ids only, reload + re-check, re-runnable."""

from celery import shared_task

from apps.exports import services


@shared_task(soft_time_limit=300, time_limit=360)
def generate_revision_files(revision_id: str) -> None:
    services.generate_revision_files(revision_id)
