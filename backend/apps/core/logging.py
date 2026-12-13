"""JSON logging with redaction (plan 14.1, S21 basic)."""

import json
import logging
import re
from typing import Any

SENSITIVE_KEYS = ("password", "token", "secret", "authorization", "cookie", "csrf", "session")
REDACTED = "***"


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
    return pattern.sub(r"\1\2***", text)


class RedactionFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        # Redact extra fields attached to the record.
        for key in list(record.__dict__.keys()):
            if _is_sensitive(key):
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
        payload: dict[str, Any] = {
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", ""),
        }
        for key, value in record.__dict__.items():
            if key in {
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
            }:
                continue
            payload[key] = redact_value(key, value)
        return json.dumps(payload, default=str)
