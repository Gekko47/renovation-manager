"""Task queue adapter over Procrastinate (Phase 5, ADR 0046).

Task functions stay thin and idempotent; this layer-0 module wires them to the
Procrastinate Django app, registers optional periodic schedules, provides a
positional-compatible ``.delay()`` for call sites/tests, and executes inline
when ``TASK_ALWAYS_EAGER`` is enabled (tests).
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from types import SimpleNamespace
from typing import Any, TypeVar

from django.conf import settings
from django.db import transaction
from procrastinate import RetryStrategy
from procrastinate.contrib.django import app as procrastinate_app
from procrastinate.tasks import Task

F = TypeVar("F", bound=Callable[..., Any])


class EagerContext:
    """Minimal job context used only for inline eager retries in tests."""

    def __init__(self, attempt: int) -> None:
        self.job = SimpleNamespace(attempts=attempt)

    def should_abort(self) -> bool:
        return False


def is_eager() -> bool:
    return bool(getattr(settings, "TASK_ALWAYS_EAGER", False))


class RegisteredTask:
    """Thin wrapper around a Procrastinate Task with a typed ``delay``."""

    def __init__(
        self,
        raw: Task[Any, Any, Any],
        func: Callable[..., Any],
        *,
        pass_context: bool = False,
        max_attempts: int = 0,
    ) -> None:
        self._raw = raw
        self.func = func
        self.name: str = raw.name
        self.queue: str = raw.queue
        self.pass_context = pass_context
        self.max_attempts = max_attempts
        self._signature = inspect.signature(func)

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.func(*args, **kwargs)

    def configure(self, **options: Any) -> Any:
        return self._raw.configure(**options)

    def defer(self, **kwargs: Any) -> int:
        return self._raw.defer(**kwargs)

    def _bind(self, args: tuple[Any, ...], kwargs: dict[str, Any]) -> dict[str, Any]:
        parameters = list(self._signature.parameters.values())
        if self.pass_context and parameters:
            parameters = parameters[1:]
        signature = self._signature.replace(parameters=parameters)
        bound = signature.bind(*args, **kwargs)
        return dict(bound.arguments)

    def _run_eager(self, bound: dict[str, Any]) -> Any:
        if not self.pass_context:
            return self.func(**bound)
        for attempt in range(self.max_attempts + 1):
            try:
                return self.func(EagerContext(attempt), **bound)
            except Exception:
                if attempt >= self.max_attempts:
                    raise
        return None

    def delay(self, *args: Any, **kwargs: Any) -> Any:
        bound = self._bind(args, kwargs)
        if is_eager():
            return self._run_eager(bound)
        return self._raw.defer(**bound)


def _max_attempts(retry: bool | int | RetryStrategy) -> int:
    if isinstance(retry, RetryStrategy):
        return int(retry.max_attempts or 0)
    if isinstance(retry, int) and not isinstance(retry, bool):
        return retry
    return 0


def task(  # noqa: A001 - intentionally mirrors the small task API
    *,
    name: str,
    queue: str = "default",
    retry: bool | int | RetryStrategy = False,
    pass_context: bool = False,
    queueing_lock: str | None = None,
    lock: str | None = None,
    periodic_cron: str | None = None,
    periodic_id: str | None = None,
) -> Callable[[F], RegisteredTask]:
    """Register a task on the Procrastinate Django app."""

    def decorator(func: F) -> RegisteredTask:
        raw = procrastinate_app.task(  # type: ignore[call-overload]
            name=name,
            queue=queue,
            retry=retry,
            pass_context=pass_context,
            queueing_lock=queueing_lock,
            lock=lock,
        )(func)
        if periodic_cron and periodic_id:
            procrastinate_app.periodic(
                cron=periodic_cron,
                periodic_id=periodic_id,
            )(raw)
        return RegisteredTask(
            raw,
            func,
            pass_context=pass_context,
            max_attempts=_max_attempts(retry),
        )

    return decorator


def enqueue_after_commit(task_obj: RegisteredTask, *args: Any, **kwargs: Any) -> Any:
    """Enqueue after the current transaction commits (inline in eager tests)."""
    if is_eager():
        return task_obj.delay(*args, **kwargs)
    transaction.on_commit(lambda: task_obj.delay(*args, **kwargs))
    return None


def configure_procrastinate_app(app: Any) -> None:
    """Role-aware Procrastinate app hook (PROCRASTINATE_ON_APP_READY).

    The importer is allowed to consume only the ``imports`` queue, so it must
    not run the periodic deferrer (which would schedule ``default`` queue jobs).
    """
    role = str(getattr(settings, "APP_SERVICE_ROLE", "") or "").strip()
    if role in {"importer", "worker-imports"}:
        app.periodic_registry.periodic_tasks.clear()
