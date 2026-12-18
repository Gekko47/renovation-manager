"""Exports tasks (Phase 5, ADR 0046): ids only, reload + re-check, re-runnable."""

from procrastinate import RetryStrategy

from apps.core.tasking import task
from apps.exports import services


@task(
    name="apps.exports.tasks.generate_revision_files",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
)
def generate_revision_files(revision_id: str) -> None:
    services.generate_revision_files(revision_id)
