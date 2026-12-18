import os
import tempfile

from django.core.exceptions import ImproperlyConfigured

from config.settings import base as _base_settings
from config.settings.base import *  # noqa: F403

TEST_DATABASE_URL = "postgres://postgres:postgres@127.0.0.1:55432/renovation_test"
_test_database_url = os.environ.get("DATABASE_URL", "").strip()
if not _test_database_url:
    raise ImproperlyConfigured(
        "config.settings.test requires PostgreSQL; the SQLite local test fallback is "
        "closed for consolidation (ADR 0041 decision 4). Run `make test-db-up` and "
        f"export DATABASE_URL={TEST_DATABASE_URL} (or point DATABASE_URL at your "
        "PostgreSQL test database)."
    )
if _base_settings.DATABASES["default"]["ENGINE"] != "django.db.backends.postgresql":
    raise ImproperlyConfigured(
        "config.settings.test requires PostgreSQL; DATABASE_URL must use the "
        "postgres:// or postgresql:// scheme (SQLite is not supported; ADR 0041 "
        f"decision 4). Run `make test-db-up` and export DATABASE_URL={TEST_DATABASE_URL}."
    )

# Isolated private media root for tests (Phase 4); individual tests may
# override MEDIA_ROOT with tmp_path via override_settings. An explicit
# MEDIA_ROOT env var (Docker/e2e shared volume) always wins, so backend and
# worker containers share one root.
MEDIA_ROOT = os.environ.get("MEDIA_ROOT") or tempfile.mkdtemp(prefix="renovation-test-media-")

DEBUG = False
# Explicit dev/test stub default (ADR 0042): base production default is `none`,
# so existing stub tests stay explicit. SCAN_BACKEND env still wins for the
# optional real ClamAV integration job.
SCAN_BACKEND = os.environ.get("SCAN_BACKEND", "").strip() or "eicar_stub"
# PostgreSQL-only consolidated target (ADR 0041 decision 4); local tests use
# `make test-db-up`. Redis health not required in tests unless REDIS_URL set.
REDIS_HEALTH_REQUIRED = bool(os.environ.get("REDIS_URL"))
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
# Test-only fast hasher (production base settings keep Argon2/PBKDF2);
# the permission matrix creates many users per case.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Phase 15 e2e/unit runs exercise every journey plus the every-route axe
# sweep as one seeded owner and multiple fresh browser contexts from one IP.
# The 600/min production authenticated throttle and the 60/min anonymous
# throttle both reject cumulative requests mid-suite; ADR 0037/0039 observed
# 975 authenticated and 55 anonymous requests in a single 60s window locally
# (89 anonymous total, 127.6s; CI's ~20% faster run crossed 60/min at the
# 15th test's login). Raise only the generic "user" and "anon" scopes in test
# settings; production stays 600/min and 60/min, and scoped
# uploads/exports/imports plus account throttles are unchanged.
REST_FRAMEWORK = {
    **_base_settings.REST_FRAMEWORK,
    "DEFAULT_THROTTLE_RATES": {
        **_base_settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"],
        "user": "6000/min",
        "anon": "6000/min",
    },
}
