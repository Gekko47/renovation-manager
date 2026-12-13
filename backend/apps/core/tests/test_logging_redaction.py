import logging

import pytest

from apps.core.logging import JsonFormatter, RedactionFilter, redact_text, redact_value


def test_s21_basic_log_redaction_extra_fields() -> None:
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "hello", (), None)
    record.__dict__["password"] = "hunter2"
    record.__dict__["authorization"] = "Bearer secret-token"
    record.__dict__["normal"] = "visible"
    assert RedactionFilter().filter(record) is True
    assert record.__dict__["password"] == "***"
    assert record.__dict__["authorization"] == "***"
    assert record.__dict__["normal"] == "visible"
    out = JsonFormatter().format(record)
    assert "hunter2" not in out
    assert "secret-token" not in out


def test_s21_basic_redact_text_and_nested() -> None:
    assert "hunter2" not in redact_text("password=hunter2 next")
    assert redact_value("nested", {"token": "abc", "ok": 1}) == {"token": "***", "ok": 1}
    assert redact_value("session_id", "xyz") == "***"


@pytest.mark.django_db
def test_s21_basic_no_secret_in_error_response() -> None:
    from rest_framework.test import APIClient

    resp = APIClient().get("/api/v1/nope/")
    assert "password" not in resp.content.decode().lower()
