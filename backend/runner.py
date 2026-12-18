#!/usr/bin/env python3
"""Fail-together runner for the single `app` container (Phase 7, ADR 0050, S39).

Runs the Django/Gunicorn web process and the Procrastinate `default` queue
worker as two children of one non-root process. There is no root supervisor:
the container runs as the image user (10001:10001), Compose supplies
`init: true` and `stop_grace_period: 60s`, and this runner owns child signal
forwarding and fail-together shutdown.

Behaviour:
- start web + worker children;
- forward SIGTERM/SIGINT to both, wait the internal grace period (55s, below
  Compose's 60s `stop_grace_period` so the runner can reap and exit before
  Docker's forced SIGKILL), then SIGKILL any survivor; exit 0 for a requested
  shutdown when both children stop within grace, or 1 if SIGKILL escalation
  was required;
- if either child exits unexpectedly, terminate the sibling, wait the grace
  period, SIGKILL any survivor and exit non-zero so Compose restarts the
  container.

The module uses only the standard library so it can be copied into the
runtime image and covered by mocked unit tests plus a real subprocess
integration test.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, Protocol

BACKEND_DIR = Path(__file__).resolve().parent
GUNICORN_CONFIG = BACKEND_DIR / "gunicorn.conf.py"
MANAGE_PY = BACKEND_DIR / "manage.py"
# 55s internal grace leaves headroom under Compose's 60s stop_grace_period.
DEFAULT_GRACE_SECONDS = 55.0
DEFAULT_POLL_INTERVAL = 0.1


class ManagedProcess(Protocol):
    """Minimal child-process surface used by the supervisor."""

    pid: int

    def poll(self) -> int | None: ...

    def send_signal(self, sig: int) -> None: ...

    def kill(self) -> None: ...

    def wait(self, timeout: float | None = None) -> int: ...


def web_command() -> list[str]:
    """Default web child command (gthread Gunicorn serving config.wsgi)."""
    return ["gunicorn", "--config", str(GUNICORN_CONFIG), "config.wsgi:application"]


def worker_command() -> list[str]:
    """Default Procrastinate worker child for the `default` queue."""
    return [
        sys.executable,
        str(MANAGE_PY),
        "worker",
        "--queue",
        "default",
        "--concurrency",
        "2",
        "--name",
        "worker",
    ]


def _log(message: str) -> None:
    print(f"runner: {message}", file=sys.stderr, flush=True)


def forward_signal(processes: Sequence[tuple[str, ManagedProcess]], sig: int) -> None:
    """Send `sig` to every live child; never log secret environment values."""
    for name, process in processes:
        if process.poll() is not None:
            continue
        try:
            process.send_signal(sig)
        except (ProcessLookupError, OSError):
            _log(f"{name} process already exited before signal {sig}")


def _wait_for_exit(
    processes: Sequence[tuple[str, ManagedProcess]],
    *,
    grace_seconds: float,
    poll_interval: float,
    sleep: Callable[[float], None],
    monotonic: Callable[[], float],
) -> list[tuple[str, ManagedProcess]]:
    deadline = monotonic() + max(0.0, grace_seconds)
    while True:
        alive = [(name, process) for name, process in processes if process.poll() is None]
        if not alive:
            return []
        remaining = deadline - monotonic()
        if remaining <= 0:
            return alive
        sleep(min(max(poll_interval, 0.001), remaining))


def _terminate(
    processes: Sequence[tuple[str, ManagedProcess]],
    sig: int,
    *,
    grace_seconds: float,
    poll_interval: float,
    sleep: Callable[[float], None],
    monotonic: Callable[[], float],
) -> bool:
    """Stop children; return True when any survivor required SIGKILL."""
    forward_signal(processes, sig)
    survivors = _wait_for_exit(
        processes,
        grace_seconds=grace_seconds,
        poll_interval=poll_interval,
        sleep=sleep,
        monotonic=monotonic,
    )
    if not survivors:
        return False
    for name, process in survivors:
        _log(f"{name} process did not exit within {grace_seconds:g}s; sending SIGKILL")
        try:
            process.kill()
        except (ProcessLookupError, OSError):
            pass
    for name, process in survivors:
        try:
            process.wait(timeout=5)
        except (subprocess.TimeoutExpired, OSError, ChildProcessError):
            _log(f"{name} process could not be reaped after SIGKILL")
    return True


def run_supervisor(
    web: Sequence[str] | None = None,
    worker: Sequence[str] | None = None,
    *,
    spawn: Callable[..., ManagedProcess] = subprocess.Popen,
    grace_seconds: float = DEFAULT_GRACE_SECONDS,
    poll_interval: float = DEFAULT_POLL_INTERVAL,
    install_signal_handlers: bool = True,
    sleep: Callable[[float], None] = time.sleep,
    monotonic: Callable[[], float] = time.monotonic,
) -> int:
    """Run web + worker children with fail-together signal handling."""
    web_argv = list(web or web_command())
    worker_argv = list(worker or worker_command())
    stop_event = threading.Event()
    received: dict[str, int] = {}

    def _handler(signum: int, _frame: Any) -> None:
        received.setdefault("signal", signum)
        stop_event.set()

    previous_handlers: dict[int, Any] = {}
    if install_signal_handlers:
        for signum in (signal.SIGTERM, signal.SIGINT):
            previous_handlers[signum] = signal.getsignal(signum)
            signal.signal(signum, _handler)

    processes: list[tuple[str, ManagedProcess]] = []
    try:
        for name, argv in (("web", web_argv), ("worker", worker_argv)):
            try:
                child = spawn(argv, env=os.environ.copy())
            except Exception as exc:  # pragma: no cover - spawn failure path
                _log(f"failed to start {name} process: {type(exc).__name__}")
                _terminate(
                    processes,
                    signal.SIGTERM,
                    grace_seconds=grace_seconds,
                    poll_interval=poll_interval,
                    sleep=sleep,
                    monotonic=monotonic,
                )
                return 1
            processes.append((name, child))

        _log(f"started web and worker children (pid {os.getpid()})")
        while True:
            if stop_event.is_set():
                signum = received.get("signal", signal.SIGTERM)
                _log(f"received signal {signum}; forwarding to web and worker")
                escalated = _terminate(
                    processes,
                    signum,
                    grace_seconds=grace_seconds,
                    poll_interval=poll_interval,
                    sleep=sleep,
                    monotonic=monotonic,
                )
                return 1 if escalated else 0
            for name, process in processes:
                returncode = process.poll()
                if returncode is not None:
                    _log(f"{name} process exited unexpectedly with code {returncode}")
                    _terminate(
                        processes,
                        signal.SIGTERM,
                        grace_seconds=grace_seconds,
                        poll_interval=poll_interval,
                        sleep=sleep,
                        monotonic=monotonic,
                    )
                    return returncode if returncode != 0 else 1
            stop_event.wait(poll_interval)
    finally:
        if install_signal_handlers:
            for signum, previous in previous_handlers.items():
                signal.signal(signum, previous)


def main() -> int:
    try:
        return run_supervisor()
    except KeyboardInterrupt:  # pragma: no cover - signal handler owns SIGINT
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
