"""Imports Celery tasks (queue `imports`; ids only, reload + recheck, re-runnable)."""

from celery import shared_task

from apps.imports import services


@shared_task(soft_time_limit=30, time_limit=40)
def process_import_job(job_id: str) -> None:
    services.process_import_job(job_id)
