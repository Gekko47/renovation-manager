import os
import tempfile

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
