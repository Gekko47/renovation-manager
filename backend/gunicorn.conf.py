"""Gunicorn configuration (Phase 6B, ADR 0048, S38).

The Django app is the single published origin. Slow-client and request-limit
protections (gthread workers/threads, timeouts, keepalive, request line/field
limits and a /dev/shm worker tmpdir) are applied here. ``GUNICORN_WORKERS`` and
``GUNICORN_THREADS`` are explicit, validated environment overrides; defaults are
2 workers x 4 threads.
"""

from __future__ import annotations

import os


def _positive_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive integer") from exc
    if value < 1 or value > 64:
        raise ValueError(f"{name} must be between 1 and 64")
    return value


bind = os.environ.get("GUNICORN_BIND", "0.0.0.0:8000")
worker_class = "gthread"
workers = _positive_int("GUNICORN_WORKERS", 2)
threads = _positive_int("GUNICORN_THREADS", 4)
timeout = 120
graceful_timeout = 30
keepalive = 5
limit_request_line = 8190
limit_request_fields = 100
limit_request_field_size = 8190
worker_tmp_dir = "/dev/shm"
# S21: access logging is intentionally disabled. Request lines include URL
# paths/query strings (reset-password and invitation tokens) that would
# bypass Django's redaction filter; app logs still flow through
# apps.core.logging (RedactionFilter/JsonFormatter) to stdout.
errorlog = "-"
capture_output = True
