"""JSON logging with redaction (plan 14.1, S21 basic)."""

import json
import logging
import re
from typing import Any

SENSITIVE_KEYS = ("password", "token", "secret", "authorization", "cookie", "csrf", "session")
REDACTED = "***"
# Token-bearing URL path segments (for example `/invite/<token>/` and
# `/api/v1/invitations/<token>/`). Query-string tokens are covered by the
# key=value pattern; path tokens need this explicit form.
_TOKEN_PATH_RE = re.compile(r"(?i)(/(?:invite|invitations)/)([^/\s?#]+)")
# Task queue trace records can attach the raw task call as string extras
# (legacy keys: "args"/"kwargs" — the former collides with the standard
# LogRecord attribute). They have no sensitive key names, so scrub them
# wholesale.
TASK_CALL_KEYS = ("args", "kwargs", "task_args", "task_kwargs")
_STANDARD_KEYS = {
    "name",
    "msg",
    "args",
    "levelname",
    "levelno",
    "pathname",
    "filename",
    "module",
    "exc_info",
    "exc_text",
    "stack_info",
    "lineno",
    "funcName",
    "created",
    "msecs",
    "relativeCreated",
    "thread",
    "threadName",
    "processName",
    "process",
    "message",
    "taskName",
}


def _is_sensitive(key: str) -> bool:
    lowered = key.lower()
    return any(s in lowered for s in SENSITIVE_KEYS)


def redact_value(key: str, value: Any) -> Any:
    if _is_sensitive(key):
        return REDACTED
    if isinstance(value, dict):
        return {k: redact_value(str(k), v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_value(key, v) for v in value]
    return value


def redact_text(text: str) -> str:
    # Scrub `key=value` / `"key": "value"` patterns for sensitive keys in free text.
    pattern = re.compile(
        r"(?i)(password|token|secret|authorization|cookie|csrf|session)(\s*[:=]\s*)(\"[^\"]*\"|'[^']*'|[^\s,;]+)"
    )
    text = pattern.sub(r"\1\2***", text)
    return _TOKEN_PATH_RE.sub(r"\1***", text)


class RedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # Normal LogRecord.args is tuple/dict/None (consumed by getMessage()).
        # A *string* args value can only be a task-trace extra carrying the
        # raw task call — scrub it and neutralise it so getMessage() cannot
        # interpolate secrets into the message. Tuple/dict args keep the
        # existing per-key/text redaction below.
        if isinstance(record.args, str):
            record.args = ()
        for key in list(record.__dict__.keys()):
            if key in _STANDARD_KEYS:
                continue
            if _is_sensitive(key) or key in TASK_CALL_KEYS:
                record.__dict__[key] = REDACTED
        if isinstance(record.msg, str):
            record.msg = redact_text(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {k: redact_value(str(k), v) for k, v in record.args.items()}
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    redact_text(a) if isinstance(a, str) else a for a in record.args
                )
        return True


class RequestIdFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = ""
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        # Defensive: same string-args neutralisation as the filter, so the
        # guarantee holds even on handlers configured without the filter.
        if isinstance(record.args, str):
            record.args = ()
        payload: dict[str, Any] = {
            "level": record.levelname,
            "logger": record.name,
            "message": redact_text(record.getMessage()),
            "request_id": getattr(record, "request_id", ""),
        }
        for key, value in record.__dict__.items():
            if key in _STANDARD_KEYS:
                continue
            payload[key] = REDACTED if key in TASK_CALL_KEYS else redact_value(key, value)
        return json.dumps(payload, default=str)
