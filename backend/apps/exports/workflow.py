"""ScheduleRevision status workflow (plan 4.3 style, ADR 0024).

Only the worker moves generating -> ready|failed; there is no manual
transition endpoint. The table exists so tests can pin the allowed pairs.
"""

from django.db import models


class RevisionStatus(models.TextChoices):
    GENERATING = "generating", "Generating"
    READY = "ready", "Ready"
    FAILED = "failed", "Failed"


# from_status -> allowed to_statuses (worker-only).
TRANSITIONS: dict[str, tuple[str, ...]] = {
    RevisionStatus.GENERATING: (RevisionStatus.READY, RevisionStatus.FAILED),
    RevisionStatus.READY: (),
    RevisionStatus.FAILED: (),
}


class ExportStatus(models.TextChoices):
    """A full project export: generating -> ready|failed, ready -> expired."""

    GENERATING = "generating", "Generating"
    READY = "ready", "Ready"
    FAILED = "failed", "Failed"
    EXPIRED = "expired", "Expired"
