"""The app stays cheap while it idles and reads photos (ADR 0072)."""

import http.server
import logging
import os
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from django.http import HttpResponse
from django.test import Client, RequestFactory
from rest_framework.test import APIClient

import healthcheck
from apps.accounts.middleware import ACTIVITY_WRITE_SECONDS
from apps.accounts.tests.helpers import force_login_with_markers
from apps.core.exceptions import exception_handler
from apps.core.middleware import HeadMiddleware
from apps.projects.tests.helpers import make_user

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "backend/healthcheck.py"


@pytest.fixture
def web() -> Iterator[Any]:
    class Handler(http.server.BaseHTTPRequestHandler):
        status = 200

        def do_GET(self) -> None:
            self.send_response(Handler.status)
            self.end_headers()

        def log_message(self, *args: Any) -> None:
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Handler, f"http://127.0.0.1:{server.server_port}/ready"
    server.shutdown()
    server.server_close()


def test_healthcheck_needs_a_ready_website_and_a_live_worker(
    web: Any, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    handler, url = web
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    assert healthcheck.main(["default", "900", url]) == 1  # no heartbeat yet
    beat = Path(healthcheck.heartbeat_file("default"))
    beat.touch()
    assert healthcheck.main(["default", "900", url]) == 0
    assert healthcheck.main(["imports", "900"]) == 1  # another queue
    handler.status = 503
    assert healthcheck.main(["default", "900", url]) == 1
    assert healthcheck.main(["default", "900", "http://127.0.0.1:9/ready"]) == 1
    handler.status = 200
    old = time.time() - 901
    os.utime(beat, (old, old))
    assert healthcheck.main(["default", "900", url]) == 1


def test_healthcheck_does_not_start_django(tmp_path: Path) -> None:
    code = (
        "import runpy, sys; runpy.run_path(sys.argv[1]);"
        "print(sorted({name.split('.')[0] for name in sys.modules}))"
    )
    loaded = subprocess.run(
        [sys.executable, "-c", code, str(SCRIPT)],
        capture_output=True,
        text=True,
        check=True,
        cwd=tmp_path,
    ).stdout
    assert not [name for name in ("django", "psycopg", "apps", "config") if f"'{name}'" in loaded]


def test_image_keeps_compiled_python() -> None:
    dockerfile = (ROOT / "Dockerfile").read_text()
    compiled = dockerfile.index("RUN python -m compileall")
    assert dockerfile.rindex("\nCOPY ") < compiled < dockerfile.rindex("\nUSER app")


@pytest.mark.django_db
def test_activity_is_saved_at_most_once_a_minute() -> None:
    client = force_login_with_markers(APIClient(), make_user("activity@example.com"))
    start = client.session["last_activity"]
    session = client.session
    session["last_activity"] = start - ACTIVITY_WRITE_SECONDS + 20
    session.save()
    assert client.get("/api/v1/auth/me/").status_code == 200
    assert client.session["last_activity"] == start - ACTIVITY_WRITE_SECONDS + 20
    session["last_activity"] = start - ACTIVITY_WRITE_SECONDS
    session.save()
    assert client.get("/api/v1/auth/me/").status_code == 200
    assert client.session["last_activity"] >= start


def test_head_has_the_length_but_no_body() -> None:
    answer = HeadMiddleware(lambda request: HttpResponse(b"hello"))
    head = answer(RequestFactory().head("/"))
    assert (head.content, head["Content-Length"]) == (b"", "5")
    assert answer(RequestFactory().get("/")).content == b"hello"


@pytest.mark.django_db
def test_api_answers_browsers_with_json() -> None:
    answer = Client().get("/api/v1/auth/me/", HTTP_ACCEPT="text/html,*/*;q=0.8")
    assert answer.status_code == 401
    assert answer["Content-Type"] == "application/json"


def test_unexpected_errors_are_logged_without_their_message(
    caplog: pytest.LogCaptureFixture,
) -> None:
    try:
        raise RuntimeError("private text")
    except RuntimeError as exc:
        with caplog.at_level(logging.ERROR):
            assert exception_handler(exc, {}).status_code == 500
    assert "unexpected RuntimeError at test_low_power.py:" in caplog.text
    assert "private text" not in caplog.text
