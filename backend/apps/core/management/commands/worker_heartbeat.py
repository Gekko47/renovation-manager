"""Check durable worker heartbeat freshness (Phase 5B, ADR 0046)."""

from __future__ import annotations

from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.utils import timezone

from apps.core.models import WorkerHeartbeat


class Command(BaseCommand):
    help = "Verify that a task worker queue heartbeat is fresh."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--queue", default="default")
        parser.add_argument("--max-age", type=int, default=None)

    def handle(self, *args: Any, **options: Any) -> None:
        queue = str(options["queue"])
        max_age = options["max_age"]
        if max_age is None:
            max_age = int(getattr(settings, "WORKER_HEARTBEAT_MAX_AGE_SECONDS", 900))
        row = WorkerHeartbeat.objects.filter(queue=queue).first()
        if row is None:
            raise CommandError(f"heartbeat missing for queue {queue}")
        age = (timezone.now() - row.last_seen_at).total_seconds()
        if age > max_age:
            raise CommandError(f"heartbeat stale for queue {queue}: {age:.1f}s > {max_age}s")
        self.stdout.write(f"heartbeat ok for queue {queue}: {age:.1f}s old")
