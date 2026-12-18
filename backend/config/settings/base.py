"""Base settings (plan 12.3)."""

from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

from config.env import env_bool, env_int, env_list, env_str, resolve_secret

BASE_DIR = Path(__file__).resolve().parents[2]

APP_VERSION = env_str("APP_VERSION", "v1.0.0-rc2")
APP_ENV = env_str("APP_ENV", "development")
# Production services declare their role so S23 can require the media marker
# only for services that mount the media volume. Default backend (fail closed).
# Phase 3A (ADR 0044): `importer` replaces `worker-imports`; `app` is a
# recognised media-using role (never exempt).
APP_SERVICE_ROLE = env_str("APP_SERVICE_ROLE", "backend")
DEBUG = env_bool("DEBUG", False)
# ADR 0044: secret key resolves from DJANGO_SECRET_KEY, else a validated
# DJANGO_SECRET_KEY_FILE (missing/empty/unreadable/insecure fails closed), else
# the entrypoint preflight generates /data/secrets/secret_key (0600). The
# development placeholder stays only for non-production startup; E002 rejects
# weak/missing/placeholder keys in production.
_resolved_secret_key = resolve_secret("DJANGO_SECRET_KEY", "DJANGO_SECRET_KEY_FILE")
IMPORTER_SECRET_KEY = resolve_secret("IMPORTER_SECRET_KEY", "IMPORTER_SECRET_KEY_FILE") or ""
if _resolved_secret_key is None and APP_SERVICE_ROLE == "importer" and IMPORTER_SECRET_KEY:
    _resolved_secret_key = IMPORTER_SECRET_KEY
SECRET_KEY = _resolved_secret_key or "dev-only-change-me-placeholder-not-for-production-0000000000"
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,backend")
PUBLIC_APP_URL = env_str("PUBLIC_APP_URL", "http://localhost:3000")
# ADR 0044 (3B.7): ALLOW_INSECURE_HTTP is explicit and noisy; TRUSTED_ORIGINS
# requires a scheme and maps to CSRF_TRUSTED_ORIGINS.
ALLOW_INSECURE_HTTP = env_bool("ALLOW_INSECURE_HTTP", False)
TRUSTED_ORIGINS = env_list("TRUSTED_ORIGINS")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS") or list(TRUSTED_ORIGINS) or [PUBLIC_APP_URL]
# ADR 0041 decisions 3/5, ADR 0043: one approved web/app port (default loopback)
# and an explicit trusted-proxy CIDR model. Empty CIDRs = trust no peer.
APP_BIND = env_str("APP_BIND", "127.0.0.1")
APP_PORT = env_int("APP_PORT", 8080)
ALLOW_DIRECT_EXPOSURE = env_bool("ALLOW_DIRECT_EXPOSURE", False)
TRUSTED_PROXY_CIDRS = env_list("TRUSTED_PROXY_CIDRS")

# ADR 0044 (3B): bootstrap data/secrets layout and one-time admin credentials.
DATA_DIR = env_str("DATA_DIR", "/data")
BOOTSTRAP_ADMIN_EMAIL = env_str("BOOTSTRAP_ADMIN_EMAIL", "")
BOOTSTRAP_ADMIN_DISPLAY_NAME = env_str("BOOTSTRAP_ADMIN_DISPLAY_NAME", "")
BOOTSTRAP_ADMIN_PASSWORD_FILE = env_str("BOOTSTRAP_ADMIN_PASSWORD_FILE", "")
BOOTSTRAP_ADMIN_CREDENTIALS_FILE = env_str(
    "BOOTSTRAP_ADMIN_CREDENTIALS_FILE",
    str(Path(DATA_DIR) / "secrets" / "bootstrap" / "admin-credentials.txt"),
)
# Phase 3B default false (bundle command lands in Phase 4B); explicit true
# fails closed until the pre-migration backup hook exists.
BOOTSTRAP_PREMIGRATE_BACKUP = env_bool("BOOTSTRAP_PREMIGRATE_BACKUP", False)
BOOTSTRAP_DB_WAIT_SECONDS = env_int("BOOTSTRAP_DB_WAIT_SECONDS", 60)
BOOTSTRAP_DB_WAIT_INTERVAL = env_int("BOOTSTRAP_DB_WAIT_INTERVAL", 2)

INSTALLED_APPS = [
    "django.contrib.contenttypes",
    "django.contrib.auth",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "django_filters",
    "django_otp",
    "django_otp.plugins.otp_totp",
    "django_otp.plugins.otp_static",
    "apps.core",
    "apps.accounts",
    "apps.audit",
    "apps.projects",
    "apps.media",
    "apps.suppliers",
    "apps.imports",
    "apps.requirements",
    "apps.products",
    "apps.visits",
    "apps.comments",
    "apps.decisions",
    "apps.purchasing",
    "apps.budgets",
    "apps.exports",
    "apps.dashboard",
]

AUTH_USER_MODEL = "accounts.User"
SESSION_ENGINE = "django.contrib.sessions.backends.db"
# django-otp internal throttling for static (recovery) devices disabled: the
# accounts service enforces its own MFA-verify throttle (5/5min, ADR 0007 #7),
# and recovery codes are high-entropy. TOTP device throttling stays enabled.
OTP_STATIC_THROTTLE_FACTOR = 0

MIDDLEWARE = [
    "apps.core.trusted_proxy.TrustedProxyMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.middleware.SessionTimeoutMiddleware",
    "apps.accounts.middleware.PasswordChangeRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.core.middleware.RequestIdMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi"
ASGI_APPLICATION = "config.asgi"

DATABASE_URL = env_str("DATABASE_URL", "")
if DATABASE_URL:
    try:
        DATABASES = {"default": dj_database_url.parse(DATABASE_URL, conn_max_age=600)}
    except Exception as exc:
        raise ImproperlyConfigured(
            "DATABASE_URL is invalid; expected a supported database URL."
        ) from exc
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

REDIS_URL = env_str("REDIS_URL", "")
REDIS_HEALTH_REQUIRED = bool(REDIS_URL)

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    }
}
if REDIS_URL:
    CACHES["default"] = {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
    }

LANGUAGE_CODE = "en-gb"
TIME_ZONE = env_str("DEFAULT_TIME_ZONE", "Europe/London")
USE_I18N = True
USE_TZ = True
DEFAULT_CURRENCY = env_str("DEFAULT_CURRENCY", "GBP")
DEFAULT_LOCALE = env_str("DEFAULT_LOCALE", "en-GB")

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_ROOT = env_str("MEDIA_ROOT", str(BASE_DIR / "media"))
MEDIA_URL = "/media/"
MEDIA_MIN_FREE_MB = env_int("MEDIA_MIN_FREE_MB", 1024)
STORAGES = {
    "default": {
        "BACKEND": "apps.media.storage.PrivateFileSystemStorage",
        "OPTIONS": {"location": MEDIA_ROOT},
    },
    "staticfiles": {
        "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage",
    },
}

UPLOAD_MAX_BYTES = env_int("UPLOAD_MAX_BYTES", 26214400)
UPLOAD_MAX_PIXELS = env_int("UPLOAD_MAX_PIXELS", 50000000)
ALLOWED_UPLOAD_TYPES = env_str("ALLOWED_UPLOAD_TYPES", "image/jpeg,image/png,image/webp")
UPLOAD_DECODE_MEMORY_MB = env_int("UPLOAD_DECODE_MEMORY_MB", 768)
UPLOAD_DECODE_CPU_SECONDS = env_int("UPLOAD_DECODE_CPU_SECONDS", 20)
UPLOAD_DECODE_WALL_TIMEOUT_SECONDS = env_int("UPLOAD_DECODE_WALL_TIMEOUT_SECONDS", 30)
UPLOAD_DECODE_CONCURRENCY = env_int("UPLOAD_DECODE_CONCURRENCY", 2)
PROJECT_UPLOAD_QUOTA_BYTES = env_int("PROJECT_UPLOAD_QUOTA_BYTES", 5368709120)
ASSET_PURGE_DELAY_DAYS = env_int("ASSET_PURGE_DELAY_DAYS", 30)
# ADR 0041 decision 1 / ADR 0042: explicit production default is no scanner;
# development/test/e2e override to eicar_stub explicitly. clamav is optional
# and requires an explicit CLAMAV_HOST (no bundled clamav service).
SCAN_BACKEND = env_str("SCAN_BACKEND", "none")
CLAMAV_HOST = env_str("CLAMAV_HOST", "")
CLAMAV_PORT = env_int("CLAMAV_PORT", 3310)

SESSION_IDLE_SECONDS = env_int("SESSION_IDLE_SECONDS", 43200)
SESSION_ABSOLUTE_SECONDS = env_int("SESSION_ABSOLUTE_SECONDS", 2592000)
SECURITY_EVENT_RETENTION_DAYS = env_int("SECURITY_EVENT_RETENTION_DAYS", 180)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"

# Email wiring (ADR 0007 #10): SMTP when EMAIL_HOST set, console in
# development, locmem in test, disabled no-op otherwise (operator fallback).
EMAIL_HOST = env_str("EMAIL_HOST", "")
EMAIL_PORT = env_int("EMAIL_PORT", 587)
EMAIL_HOST_USER = env_str("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env_str("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = env_str("DEFAULT_FROM_EMAIL", "") or "webmaster@localhost"
if EMAIL_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
    EMAIL_CONFIGURED = True
elif APP_ENV == "test":
    EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    EMAIL_CONFIGURED = True
elif APP_ENV == "development":
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
    EMAIL_CONFIGURED = True
else:
    EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    EMAIL_CONFIGURED = False

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 12},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.core.authentication.SessionAuthentication401"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.LimitOffsetPagination",
    "PAGE_SIZE": 50,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "EXCEPTION_HANDLER": "apps.core.exceptions.exception_handler",
    "DEFAULT_THROTTLE_CLASSES": [
        "apps.core.throttling.TrustedAnonRateThrottle",
        "apps.core.throttling.TrustedUserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": "60/min",
        "user": "600/min",
        "uploads": "60/hour",
        "exports": "30/hour",
        "imports": "20/hour",
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Renovation Manager API",
    "DESCRIPTION": (
        "Renovation Manager API v1 (release candidate 1.0.0-rc2): health, "
        "accounts/authentication, projects/members/invitations/audit, "
        "rooms/categories/requirements/dashboard, media/documents, "
        "suppliers/branches/visits, product options/offers/prices, decisions/"
        "comments, purchasing/deliveries, budgets, schedule revisions/exports "
        "and optional SSRF-safe URL import."
    ),
    "VERSION": "1.0.0-rc2",
    "SERVE_INCLUDE_SCHEMA": False,
}

CELERY_BROKER_URL = REDIS_URL or "redis://localhost:6379/0"
CELERY_RESULT_BACKEND = REDIS_URL or "redis://localhost:6379/1"
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
# Phase 14 (ADR 0027): URL import jobs run on their own queue/worker only.
CELERY_TASK_ROUTES = {
    "apps.imports.tasks.*": {"queue": "imports"},
}
CELERY_TASK_SOFT_TIME_LIMIT = 300
CELERY_TASK_TIME_LIMIT = 360
CELERY_BEAT_SCHEDULE = {
    "core-health": {
        "task": "apps.core.tasks.health_task",
        "schedule": 300.0,
    },
    "purge-idempotency-keys": {
        "task": "apps.core.tasks.purge_idempotency_keys",
        "schedule": 86400.0,
    },
    "purge-security-events": {
        "task": "apps.accounts.tasks.purge_security_events",
        "schedule": 86400.0,
    },
    "purge-deleted-assets": {
        "task": "apps.media.tasks.purge_deleted_assets",
        "schedule": 86400.0,
    },
    "reject-stale-pending-assets": {
        "task": "apps.media.tasks.reject_stale_pending_assets",
        "schedule": 3600.0,
    },
    "note-expired-memberships": {
        "task": "apps.projects.tasks.note_expired_memberships",
        "schedule": 86400.0,
    },
}

LOG_LEVEL = env_str("LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "redact": {"()": "apps.core.logging.RedactionFilter"},
        "request_id": {"()": "apps.core.logging.RequestIdFilter"},
    },
    "formatters": {
        "json": {"()": "apps.core.logging.JsonFormatter"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
            "filters": ["redact", "request_id"],
        }
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
}

FEATURE_URL_IMPORT = env_bool("FEATURE_URL_IMPORT", False)
URL_IMPORT_MAX_BYTES = env_int("URL_IMPORT_MAX_BYTES", 2097152)
URL_IMPORT_TIMEOUT_SECONDS = env_int("URL_IMPORT_TIMEOUT_SECONDS", 10)
ENABLE_HSTS = env_bool("ENABLE_HSTS", False)
GUNICORN_WORKERS = env_int("GUNICORN_WORKERS", 3)
BACKUP_DIR = env_str("BACKUP_DIR", "./backups")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
