"""Exports tasks (Phase 5, ADR 0046): ids only, reload + re-check, re-runnable."""

from procrastinate import RetryStrategy

from apps.core.tasking import task
from apps.exports import project_export, services


@task(
    name="apps.exports.tasks.generate_revision_files",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
)
def generate_revision_files(revision_id: str) -> None:
    services.generate_revision_files(revision_id)


@task(
    name="apps.exports.tasks.generate_project_export",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
)
def generate_project_export(export_id: str) -> None:
    project_export.generate(export_id)


@task(
    name="apps.exports.tasks.purge_project_exports",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
    periodic_cron="20 * * * *",
    periodic_id="purge-project-exports",
)
def purge_project_exports(timestamp: int | None = None) -> int:
    return project_export.purge()
