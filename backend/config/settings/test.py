import os
import tempfile

from config.settings import base as _base_settings
from config.settings.base import *  # noqa: F403

# Isolated private media root for tests (Phase 4); individual tests may
# override MEDIA_ROOT with tmp_path via override_settings. An explicit
# MEDIA_ROOT env var (Docker/e2e shared volume) always wins, so backend and
# worker containers share one root.
MEDIA_ROOT = os.environ.get("MEDIA_ROOT") or tempfile.mkdtemp(prefix="renovation-test-media-")

DEBUG = False
# Local fallback (ADR 0005): SQLite when DATABASE_URL unset; CI/Docker set postgres URL.
# Redis health not required in tests unless REDIS_URL explicitly provided.
REDIS_HEALTH_REQUIRED = bool(__import__("os").environ.get("REDIS_URL"))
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
