"""Phase 0 PostgreSQL-only test harness guards (ADR 0041 decision 4)."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
ROOT_DIR = BACKEND_DIR.parent
TEST_DATABASE_URL = "postgres://postgres:postgres@127.0.0.1:55432/renovation_test"


def _import_test_settings(**overrides: str) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.pop("DATABASE_URL", None)
    env.update(overrides)
    env["PYTHONPATH"] = str(BACKEND_DIR) + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "import config.settings.test as t; print(t.DATABASES['default']['ENGINE'])",
        ],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )


def test_test_settings_fail_closed_without_postgres() -> None:
    result = _import_test_settings()
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert "ImproperlyConfigured" in output
    assert "make test-db-up" in output
    assert TEST_DATABASE_URL in output
    assert "SQLite local test fallback is closed" in output


def test_test_settings_reject_sqlite_url() -> None:
    result = _import_test_settings(DATABASE_URL="sqlite:///tmp/test-sqlite.db")
    output = result.stdout + result.stderr
    assert result.returncode != 0
    assert "ImproperlyConfigured" in output
    assert "requires PostgreSQL" in output
    assert "make test-db-up" in output
    assert TEST_DATABASE_URL in output


def test_test_settings_accept_postgres_url() -> None:
    result = _import_test_settings(DATABASE_URL=TEST_DATABASE_URL)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip().splitlines()[-1] == "django.db.backends.postgresql"


def test_makefile_defines_pinned_postgres_test_db_target() -> None:
    makefile = (ROOT_DIR / "Makefile").read_text(encoding="utf-8")
    assert "\ntest-db-up:" in makefile
    assert "postgres:17.12-alpine" in makefile
    assert "TEST_DB_PORT ?= 55432" in makefile
    assert "TEST_DB_NAME ?= renovation_test" in makefile
    assert "TEST_DB_USER ?= postgres" in makefile
    assert "TEST_DB_PASSWORD ?= postgres" in makefile
    assert (
        "TEST_DATABASE_URL ?= postgres://$(TEST_DB_USER):$(TEST_DB_PASSWORD)"
        "@127.0.0.1:$(TEST_DB_PORT)/$(TEST_DB_NAME)"
    ) in makefile
    assert "make test-db-up" in (BACKEND_DIR / "config" / "settings" / "test.py").read_text(
        encoding="utf-8"
    )
