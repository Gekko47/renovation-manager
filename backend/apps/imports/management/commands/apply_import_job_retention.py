"""D-32 soft-retention for ImportJob (redact expired terminal jobs; no hard delete)."""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand

from apps.imports import services


class Command(BaseCommand):
    help = (
        "Redact terminal ImportJob payloads older than IMPORT_JOB_RETENTION_DAYS in place "
        "(soft-retention; rows and audit links are preserved, no hard delete)."
    )

    def handle(self, *args: Any, **options: Any) -> None:
        result = services.apply_import_job_retention()
        self.stdout.write(
            self.style.SUCCESS("apply_import_job_retention: " + json.dumps(result, sort_keys=True))
        )
