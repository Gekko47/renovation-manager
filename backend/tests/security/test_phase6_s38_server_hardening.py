"""Phase 6B S38 slow-client and request-limit protection tests."""

from __future__ import annotations

import importlib.util
import logging
import os
from pathlib import Path
from types import ModuleType

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[3]
GUNICORN_CONFIG = ROOT / "backend" / "gunicorn.conf.py"


def _load_gunicorn(env: dict[str, str] | None = None) -> ModuleType:
    previous = {}
    if env:
        for key, value in env.items():
            previous[key] = os.environ.get(key)
            os.environ[key] = value
    try:
        spec = importlib.util.spec_from_file_location("gunicorn_conf_under_test", GUNICORN_CONFIG)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def test_s38_gunicorn_gthread_workers_threads_timeouts_shm_and_limits() -> None:
    config = _load_gunicorn()
    assert config.bind == "0.0.0.0:8000"
    assert config.worker_class == "gthread"
    assert config.workers == 2
    assert config.threads == 4
    assert config.timeout == 120
    assert config.graceful_timeout == 30
    assert config.keepalive == 5
    assert config.worker_tmp_dir == "/dev/shm"
    assert config.limit_request_line == 8190
    assert config.limit_request_fields == 100
    assert config.limit_request_field_size == 8190


def test_s38_gunicorn_worker_env_overrides_are_validated(monkeypatch: pytest.MonkeyPatch) -> None:
    config = _load_gunicorn({"GUNICORN_WORKERS": "3", "GUNICORN_THREADS": "6"})
    assert config.workers == 3
    assert config.threads == 6
    for name in ("GUNICORN_WORKERS", "GUNICORN_THREADS"):
        with pytest.raises(ValueError):
            _load_gunicorn({name: "0"})
        with pytest.raises(ValueError):
            _load_gunicorn({name: "not-a-number"})
        with pytest.raises(ValueError):
            _load_gunicorn({name: "65"})


def test_s38_body_cap_and_streaming_upload_settings() -> None:
    from django.conf import settings

    from config.settings import base

    assert settings.UPLOAD_MAX_BYTES == 26214400
    assert settings.MAX_REQUEST_BODY_BYTES == settings.UPLOAD_MAX_BYTES + 1024 * 1024
    assert settings.DATA_UPLOAD_MAX_MEMORY_SIZE == settings.MAX_REQUEST_BODY_BYTES
    assert base._email_options["timeout"] == 20
    assert settings.URL_IMPORT_TIMEOUT_SECONDS == 10
    assert "apps.core.middleware.RequestBodyLimitMiddleware" in settings.MIDDLEWARE
    assert "apps.core.middleware.PathSafetyMiddleware" in settings.MIDDLEWARE


def test_s38_compose_worker_statement_timeout_and_shm_tmpfs() -> None:
    compose = yaml.safe_load((ROOT / "compose.yaml").read_text(encoding="utf-8"))
    # Phase 7 (ADR 0050): the combined app runner and the importer both carry
    # the bounded DB statement timeout; there is no separate worker service.
    assert "worker" not in compose["services"]
    app_env = compose["services"]["app"]["environment"]
    assert app_env["DB_STATEMENT_TIMEOUT_MS"] == "${DB_STATEMENT_TIMEOUT_MS:-60000}"
    assert app_env["GUNICORN_WORKERS"] == "${GUNICORN_WORKERS:-2}"
    assert app_env["GUNICORN_THREADS"] == "${GUNICORN_THREADS:-4}"
    importer_env = compose["services"]["importer"]["environment"]
    assert importer_env["DB_STATEMENT_TIMEOUT_MS"] == "${DB_STATEMENT_TIMEOUT_MS:-60000}"
    for name, service in compose["services"].items():
        if name == "db":
            continue
        tmpfs = service.get("tmpfs")
        assert isinstance(tmpfs, list) and any(
            str(item).split(":", 1)[0] == "/dev/shm" for item in tmpfs
        ), name


def test_s38_gunicorn_config_is_copied_into_runtime_image() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY backend/gunicorn.conf.py" in dockerfile
    assert "COPY backend/runner.py ./runner.py" in dockerfile
    assert 'CMD ["python", "runner.py"]' in dockerfile
    runner = (ROOT / "backend" / "runner.py").read_text(encoding="utf-8")
    assert "--config" in runner
    assert "/app/gunicorn.conf.py" in dockerfile or "gunicorn.conf.py" in runner
    assert "config.wsgi:application" in runner


@pytest.mark.django_db
def test_s38_published_client_oversize_request_returns_413_payload_too_large() -> None:
    from django.test import Client, override_settings

    with override_settings(MAX_REQUEST_BODY_BYTES=64):
        response = Client().generic(
            "POST",
            "/api/v1/auth/login/",
            data=b"x",
            content_type="application/json",
            CONTENT_LENGTH="65",
        )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "payload_too_large"


def test_s38_runtime_image_has_no_node_binary_static_assertions() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    stages = [line for line in dockerfile.splitlines() if line.startswith("FROM ")]
    assert any("node:26.15.1-trixie-slim@sha256:" in stage for stage in stages)
    assert any("python:3.14.11-slim-trixie@sha256:" in stage for stage in stages)
    runtime_stage = next(stage for stage in stages if " AS runtime" in stage)
    assert runtime_stage in {"FROM base AS runtime", "FROM python-builder AS runtime"} or (
        "python:3.14.11-slim-trixie@sha256:" in runtime_stage
    )
    runtime_section = dockerfile.split(" AS runtime", 1)[1]
    assert "node_modules" not in runtime_section
    assert "COPY --from=frontend-build" in runtime_section
    assert not any(
        line.strip().startswith("COPY --from=frontend-build /usr")
        for line in runtime_section.splitlines()
    )
    assert "which node" in dockerfile or "command -v node" in dockerfile


def test_s38_gunicorn_runtime_and_wsgi_entrypoint_available() -> None:
    # Deterministic runtime/static check (no venv-path skip): gunicorn is a
    # declared runtime dependency and the Phase 7 app runner starts Gunicorn
    # with gunicorn.conf.py + config.wsgi:application.
    import gunicorn
    from gunicorn.app.wsgiapp import WSGIApplication

    from config import wsgi

    assert getattr(gunicorn, "__version__", "")
    assert WSGIApplication is not None
    assert callable(wsgi.application)
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "COPY backend/runner.py ./runner.py" in dockerfile
    assert 'CMD ["python", "runner.py"]' in dockerfile
    runner_source = (ROOT / "backend" / "runner.py").read_text(encoding="utf-8")
    assert "gunicorn" in runner_source
    assert "--config" in runner_source
    assert "config.wsgi:application" in runner_source
    assert "gunicorn.conf.py" in runner_source


@pytest.mark.django_db
def test_s21_gunicorn_access_log_off_and_tokens_redacted_in_app_logs(
    caplog: pytest.LogCaptureFixture,
) -> None:
    from django.test import Client

    from apps.core.logging import JsonFormatter, RedactionFilter

    config = _load_gunicorn()
    assert getattr(config, "accesslog", None) in (None, "")
    reset_token = "synthetic-reset-token-8f3a9c2b"
    invite_token = "synthetic-invite-token-4d7e1a6f"
    # Access-like app log record: the production filter/formatter must scrub
    # token extra fields, query-string tokens and `/invite/<token>/` path
    # tokens before anything reaches stdout.
    record = logging.LogRecord(
        "apps.core.access",
        logging.INFO,
        __file__,
        1,
        f"GET /reset-password/confirm/?token={reset_token} /invite/{invite_token}/",
        (),
        None,
    )
    record.token = reset_token
    record.invitation_token = invite_token
    assert RedactionFilter().filter(record) is True
    rendered = JsonFormatter().format(record)
    assert reset_token not in rendered
    assert invite_token not in rendered
    # A real reset-confirm request with a synthetic query token emits no
    # access log and no token-bearing app log line.
    with caplog.at_level(logging.DEBUG):
        client = Client()
        response = client.get(f"/reset-password/confirm/?token={reset_token}")
    assert response.status_code in (200, 404)
    assert reset_token not in caplog.text
    assert invite_token not in caplog.text
