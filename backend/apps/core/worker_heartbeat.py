"""Durable per-queue worker heartbeat derived from worker loop liveness.

Phase 5 review (ADR 0047): the heartbeat is no longer refreshed by a decoupled
daemon thread regardless of worker state. A ``LoopLiveness`` timestamp is
updated by the Procrastinate worker loop and while a job executes; the
heartbeat writer refreshes ``WorkerHeartbeat`` rows only while that timestamp
is fresh, so a deadlocked or wedged loop stops refreshing and the container
healthcheck (``healthcheck.py``) and ``manage.py worker_heartbeat`` fail.
"""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Iterable
from pathlib import Path

from django.conf import settings
from django.db import close_old_connections, connections
from django.utils import timezone

from apps.core.models import WorkerHeartbeat
from healthcheck import heartbeat_file

logger = logging.getLogger(__name__)


class LoopLiveness:
    """Monotonic timestamp of the last worker loop/middleware progress tick."""

    def __init__(self, stale_after: float) -> None:
        self._lock = threading.Lock()
        self._stale_after = max(0.05, float(stale_after))
        self._last_tick: float | None = None

    def tick(self) -> None:
        with self._lock:
            self._last_tick = time.monotonic()

    def age(self, now: float | None = None) -> float | None:
        with self._lock:
            last = self._last_tick
        if last is None:
            return None
        current = time.monotonic() if now is None else now
        return max(0.0, current - last)

    def is_fresh(self, now: float | None = None) -> bool:
        age = self.age(now=now)
        return age is not None and age <= self._stale_after


def record_heartbeat(queue: str, worker_name: str = "") -> None:
    WorkerHeartbeat.objects.update_or_create(
        queue=queue,
        defaults={"last_seen_at": timezone.now(), "worker_name": worker_name[:128]},
    )


def heartbeat_loop(
    queues: Iterable[str],
    worker_name: str,
    stop_event: threading.Event,
    liveness: LoopLiveness | None = None,
) -> None:
    """Update heartbeat rows while ``liveness`` is fresh; stop when stale."""
    queue_list = list(queues)
    interval = max(0.1, float(getattr(settings, "WORKER_HEARTBEAT_INTERVAL_SECONDS", 30)))
    if liveness is None:
        # Direct callers (and legacy tests) without a worker tracker behave as
        # a fresh loop for a bounded window instead of refreshing forever.
        liveness = LoopLiveness(stale_after=max(interval * 3.0, 1.0))
        liveness.tick()
    stale_logged = False
    try:
        while not stop_event.is_set():
            if liveness.is_fresh():
                stale_logged = False
                for queue in queue_list:
                    try:
                        close_old_connections()
                        record_heartbeat(queue, worker_name)
                        # For the container healthcheck, which does not use the database.
                        Path(heartbeat_file(queue)).touch()
                    except Exception:
                        # Never log connection URLs or crash the worker loop.
                        logger.warning("worker heartbeat update failed")
                if stop_event.wait(interval):
                    break
            else:
                if not stale_logged:
                    logger.warning("worker loop liveness stale; heartbeat is not refreshed")
                    stale_logged = True
                # Poll cheaply for liveness recovery without touching the DB.
                if stop_event.wait(min(interval, 0.25)):
                    break
    finally:
        # Close the thread-local DB connection when the worker stops; a
        # lingering socket would otherwise keep the database busy at teardown.
        connections.close_all()
