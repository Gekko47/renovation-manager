from config.settings.base import *  # noqa: F403

DEBUG = False
# Local fallback (ADR 0005): SQLite when DATABASE_URL unset; CI/Docker set postgres URL.
# Redis health not required in tests unless REDIS_URL explicitly provided.
REDIS_HEALTH_REQUIRED = bool(__import__("os").environ.get("REDIS_URL"))
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
PASSWORD_HASHERS = ["django.contrib.auth.hashers.PBKDF2PasswordHasher"]
