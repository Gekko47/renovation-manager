"""S34 single-port loopback default, explicit insecure HTTP, TRUSTED_ORIGINS."""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import Any

import pytest
from django.test import override_settings

from config.checks import MEDIA_MARKER, production_checks

ROOT = Path(__file__).resolve().parents[3]
# Deterministic test-only value derived at runtime so no literal secret-like
# string sits in source (gitleaks generic-api-key rule) while still passing the
# production secret-strength checks (length >= 50, non-placeholder).
VALID_SECRET = hashlib.sha256(b"renovation-manager-s34-test-only").hexdigest()


def _prod_settings(tmp_path: Path, **overrides: Any) -> dict[str, Any]:
    (tmp_path / MEDIA_MARKER).write_text("ok\n")
    values: dict[str, Any] = {
        "APP_ENV": "production",
        "APP_BIND": "127.0.0.1",
        "APP_PORT": 8080,
        "ALLOW_DIRECT_EXPOSURE": False,
        "ALLOW_INSECURE_HTTP": False,
        "TRUSTED_ORIGINS": [],
        "TRUSTED_PROXY_CIDRS": [],
        "DEBUG": False,
        "SECRET_KEY": VALID_SECRET,
        "ALLOWED_HOSTS": ["app.invalid"],
        "PUBLIC_APP_URL": "https://app.invalid",
        "DATABASE_URL": "postgres://app:pw@db:5432/app",
        "REDIS_URL": "redis://redis:6379/0",
        "CSRF_TRUSTED_ORIGINS": ["https://app.invalid"],
        "SESSION_COOKIE_SECURE": True,
        "CSRF_COOKIE_SECURE": True,
        "MEDIA_ROOT": str(tmp_path),
        "SCAN_BACKEND": "none",
    }
    values.update(overrides)
    return values


def _ids(tmp_path: Path, **overrides: Any) -> set[str]:
    with override_settings(**_prod_settings(tmp_path, **overrides)):
        return {error.id for error in production_checks() if error.id}


def test_s34_single_port_loopback_default_and_no_wildcards(tmp_path: Path) -> None:
    compose = (ROOT / "compose.yaml").read_text()
    assert "${APP_BIND:-127.0.0.1}:${APP_PORT:-8080}:3000" in compose
    assert compose.count("ports:") == 1
    env = (ROOT / ".env.example").read_text()
    assert "APP_BIND=127.0.0.1" in env
    assert "APP_PORT=8080" in env
    assert "ALLOW_DIRECT_EXPOSURE=false" in env
    assert "ALLOW_INSECURE_HTTP=false" in env
    assert "TRUSTED_ORIGINS=" in env
    assert "*" not in env.split("DJANGO_ALLOWED_HOSTS=", 1)[1].splitlines()[0]
    # Non-loopback bind without explicit direct exposure fails E013.
    assert "core.E013" in _ids(tmp_path, APP_BIND="0.0.0.0", ALLOW_DIRECT_EXPOSURE=False)
    assert "core.E013" not in _ids(tmp_path, APP_BIND="0.0.0.0", ALLOW_DIRECT_EXPOSURE=True)


def test_s34_allowed_hosts_never_wildcard_in_production(tmp_path: Path) -> None:
    assert "core.E003" in _ids(tmp_path, ALLOWED_HOSTS=["*"])
    assert "core.E003" in _ids(tmp_path, ALLOWED_HOSTS=["app.invalid", "*"])
    assert "core.E003" not in _ids(tmp_path, ALLOWED_HOSTS=["app.invalid", "localhost"])


def test_s34_trusted_origins_requires_scheme_and_https_unless_insecure(
    tmp_path: Path,
) -> None:
    assert "core.E007" in _ids(tmp_path, TRUSTED_ORIGINS=["localhost:8080"])
    assert "core.E007" in _ids(tmp_path, TRUSTED_ORIGINS=["app.invalid"])
    assert "core.E007" in _ids(tmp_path, TRUSTED_ORIGINS=["http://app.invalid"])
    assert "core.E007" in _ids(tmp_path, TRUSTED_ORIGINS=["https://*.app.invalid"])
    assert "core.E007" not in _ids(tmp_path, TRUSTED_ORIGINS=["https://app.invalid"])


def test_s34_allow_insecure_http_is_explicit_and_noisy(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    assert "core.E004" in _ids(tmp_path, PUBLIC_APP_URL="http://localhost:18080")
    assert {"core.E008", "core.E009"} <= _ids(
        tmp_path, SESSION_COOKIE_SECURE=False, CSRF_COOKIE_SECURE=False
    )
    with caplog.at_level(logging.WARNING):
        ids = _ids(
            tmp_path,
            ALLOW_INSECURE_HTTP=True,
            PUBLIC_APP_URL="http://localhost:18080",
            TRUSTED_ORIGINS=["http://localhost:18080"],
            CSRF_TRUSTED_ORIGINS=["http://localhost:18080"],
            SESSION_COOKIE_SECURE=False,
            CSRF_COOKIE_SECURE=False,
        )
    assert ids == set()
    assert "ALLOW_INSECURE_HTTP=true" in caplog.text


def test_s34_production_settings_cookies_follow_insecure_flag() -> None:
    production = (ROOT / "backend" / "config" / "settings" / "production.py").read_text()
    assert "SESSION_COOKIE_SECURE = not ALLOW_INSECURE_HTTP" in production
    assert "CSRF_COOKIE_SECURE = not ALLOW_INSECURE_HTTP" in production
    assert "if ENABLE_HSTS and not ALLOW_INSECURE_HTTP" in production
    checks = (ROOT / "backend" / "config" / "checks.py").read_text()
    assert "ALLOW_INSECURE_HTTP" in checks
    assert "core.E004" in checks
    assert "core.E007" in checks
    assert "core.E013" in checks
