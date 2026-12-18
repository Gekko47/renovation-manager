"""Run the Procrastinate worker with liveness-derived durable heartbeat."""

from __future__ import annotations

import asyncio
import contextlib
import socket
import threading
from collections.abc import Awaitable, Callable
from typing import Any

from django.conf import settings
from django.core.management.base import BaseCommand, CommandParser
from procrastinate import worker as procrastinate_worker
from procrastinate.middleware import WorkerMiddleware

from apps.core.worker_heartbeat import LoopLiveness, heartbeat_loop


class LivenessWorker(procrastinate_worker.Worker):
    """Procrastinate Worker that ticks liveness from its real loop/middleware."""

    def __init__(self, *args: Any, liveness: LoopLiveness, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._liveness = liveness

    async def _fetch_and_process_jobs(self) -> None:
        self._liveness.tick()
        try:
            await super()._fetch_and_process_jobs()  # type: ignore[no-untyped-call]
        finally:
            self._liveness.tick()


def _liveness_middleware(liveness: LoopLiveness, tick_interval: float) -> WorkerMiddleware:
    """Tick liveness on the event loop while a job is actually running."""

    async def middleware(
        call_next: Callable[[], Awaitable[Any]],
        context: Any,
        worker: Any,
    ) -> Any:
        liveness.tick()
        stop = asyncio.Event()
        interval = max(0.05, float(tick_interval))

        async def ticker() -> None:
            while not stop.is_set():
                liveness.tick()
                try:
                    await asyncio.wait_for(stop.wait(), timeout=interval)
                except TimeoutError:
                    pass

        task = asyncio.create_task(ticker(), name="worker-liveness-tick")
        try:
            return await call_next()
        finally:
            stop.set()
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    return middleware


def _run_liveness_worker(
    app: Any,
    *,
    queues: list[str],
    concurrency: int,
    name: str,
    liveness: LoopLiveness,
) -> None:
    async def runner() -> None:
        app.perform_import_paths()
        defaults = dict(getattr(app, "worker_defaults", {}) or {})
        existing_middleware = list(defaults.pop("worker_middleware", []) or [])
        options = {
            **defaults,
            "queues": queues,
            "concurrency": concurrency,
            "name": name,
            "worker_middleware": [
                _liveness_middleware(liveness, 1.0),
                *existing_middleware,
            ],
        }
        worker = LivenessWorker(app=app, liveness=liveness, **options)
        async with app.open_async():
            await worker.run()  # type: ignore[no-untyped-call]

    asyncio.run(runner())


class Command(BaseCommand):
    help = "Run a Procrastinate worker and update the durable queue heartbeat."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--queue",
            dest="queues",
            action="append",
            default=None,
            help="Queue to consume (repeatable; default: default).",
        )
        parser.add_argument("--concurrency", type=int, default=2)
        parser.add_argument("--name", default="")

    def handle(self, *args: Any, **options: Any) -> None:
        queues = list(options["queues"] or ["default"])
        concurrency = int(options["concurrency"])
        name = str(options["name"] or f"worker-{socket.gethostname()}")
        stale_after = float(
            getattr(
                settings,
                "WORKER_LOOP_STALE_SECONDS",
                max(60, 2 * int(getattr(settings, "WORKER_HEARTBEAT_INTERVAL_SECONDS", 30))),
            )
        )
        liveness = LoopLiveness(stale_after=stale_after)
        stop_event = threading.Event()
        heartbeat_thread = threading.Thread(
            target=heartbeat_loop,
            args=(queues, name, stop_event, liveness),
            daemon=True,
            name="worker-heartbeat",
        )
        heartbeat_thread.start()

        from procrastinate.contrib.django import app as procrastinate_app
        from procrastinate.contrib.django import django_connector

        try:
            if isinstance(procrastinate_app.connector, django_connector.DjangoConnector):
                with procrastinate_app.replace_connector(
                    procrastinate_app.connector.get_worker_connector()
                ) as worker_app:
                    _run_liveness_worker(
                        worker_app,
                        queues=queues,
                        concurrency=concurrency,
                        name=name,
                        liveness=liveness,
                    )
            else:
                _run_liveness_worker(
                    procrastinate_app,
                    queues=queues,
                    concurrency=concurrency,
                    name=name,
                    liveness=liveness,
                )
        finally:
            stop_event.set()
            heartbeat_thread.join(timeout=5)
