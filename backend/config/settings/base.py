"""Base settings (plan 12.3)."""

import re
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

from config.env import (
    env_bool,
    env_int,
    env_list,
    env_str,
    read_secret_file,
    resolve_secret,
)

BASE_DIR = Path(__file__).resolve().parents[2]

APP_VERSION = env_str("APP_VERSION", "v1.0.0-rc5")
APP_ENV = env_str("APP_ENV", "development")
# Production services declare their role so S23 can require the media marker
# only for services that mount the media volume. Default backend (fail closed).
# Phase 3A (ADR 0044): `importer` replaces `worker-imports`; `app` is a
# recognised media-using role (never exempt).
APP_SERVICE_ROLE = env_str("APP_SERVICE_ROLE", "backend")
DEBUG = env_bool("DEBUG", False)
# ADR 0044 + Phase 7 (ADR 0050, S40): secret key resolves from
# DJANGO_SECRET_KEY, else a validated DJANGO_SECRET_KEY_FILE
# (missing/empty/unreadable/insecure fails closed), else the entrypoint
# preflight generates /data/secrets/secret_key (0600). The importer role has
# its own separate key (IMPORTER_SECRET_KEY env or validated
# IMPORTER_SECRET_KEY_FILE) and never falls back to the main app key; E002
# rejects weak/missing/placeholder keys in production. Development/test keep a
# fixed development placeholder only for non-production startup.
# S40: resolve only the key source for the active role, so a bad importer
# `_FILE` can never break the app role (and a bad main `_FILE` can never break
# the importer role).
_is_importer_role = APP_SERVICE_ROLE.strip() == "importer"
if _is_importer_role:
    IMPORTER_SECRET_KEY = resolve_secret("IMPORTER_SECRET_KEY", "IMPORTER_SECRET_KEY_FILE") or ""
    SECRET_KEY = (
        IMPORTER_SECRET_KEY or "dev-only-change-me-placeholder-not-for-production-0000000000"
    )
else:
    IMPORTER_SECRET_KEY = ""
    _resolved_secret_key = resolve_secret("DJANGO_SECRET_KEY", "DJANGO_SECRET_KEY_FILE")
    # The entrypoint exports the generated key file only to its own children, so
    # healthchecks and `docker compose exec` must find it here (ADR 0044).
    _generated_key = Path(env_str("DATA_DIR", "/data")) / "secrets" / "secret_key"
    if not _resolved_secret_key and _generated_key.is_file():
        _resolved_secret_key = read_secret_file("DJANGO_SECRET_KEY_FILE", str(_generated_key))
    SECRET_KEY = (
        _resolved_secret_key or "dev-only-change-me-placeholder-not-for-production-0000000000"
    )
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS") or ["localhost", "127.0.0.1", "backend"]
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
# Phase 4B: the in-container backup_bundle/verify commands now exist, so the
# pre-migration backup default flips to true (automatic and verified).
BOOTSTRAP_PREMIGRATE_BACKUP = env_bool("BOOTSTRAP_PREMIGRATE_BACKUP", True)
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
    "procrastinate.contrib.django",
    "apps.core",
    "apps.accounts",
    "apps.audit",
    "apps.projects",
    "apps.media",
    "apps.suppliers",
    "apps.imports",
    "apps.ocr",
    "apps.sorting",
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
    "apps.core.middleware.HeadMiddleware",
    # S20 (ADR 0049): wrap every response before short-circuiting middleware
    # (maintenance 503, traversal/body 404/413, WhiteNoise static, 404/405) so
    # nosniff/Referrer-Policy apply everywhere and API no-store is consistent.
    "apps.core.middleware.SecurityHeadersMiddleware",
    "apps.core.middleware.MaintenanceModeMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "apps.core.middleware.PathSafetyMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "apps.core.middleware.RequestBodyLimitMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "apps.accounts.middleware.SessionTimeoutMiddleware",
    "apps.accounts.middleware.PasswordChangeRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "apps.core.middleware.RequestIdMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi"
ASGI_APPLICATION = "config.asgi"

# Phase 5 (ADR 0046): worker processes get a bounded DB statement timeout
# without affecting the web process (separate env/connection per role).
DB_STATEMENT_TIMEOUT_MS = env_int("DB_STATEMENT_TIMEOUT_MS", 0)
DATABASE_URL = env_str("DATABASE_URL", "")
if DATABASE_URL:
    try:
        _db_config = dj_database_url.parse(DATABASE_URL, conn_max_age=600)
    except Exception as exc:
        raise ImproperlyConfigured(
            "DATABASE_URL is invalid; expected a supported database URL."
        ) from exc
    if DB_STATEMENT_TIMEOUT_MS > 0 and _db_config.get("ENGINE") == "django.db.backends.postgresql":
        _options = dict(_db_config.get("OPTIONS") or {})
        _options["options"] = f"-c statement_timeout={DB_STATEMENT_TIMEOUT_MS}"
        _db_config["OPTIONS"] = _options
    DATABASES = {"default": _db_config}
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }

# Phase 5A/5B (ADR 0046): the cache alias uses its own connection to the same
# database so cache/throttle writes survive a rolled-back business transaction
# (mirrors external Redis semantics). Test databases mirror the default DB.
DATABASES["cache"] = {**DATABASES["default"], "TEST": {"MIRROR": "default"}}
DATABASE_ROUTERS = ["apps.core.cache_router.CacheRouter"]

# Phase 5A/5B (ADR 0046/0047): PostgreSQL-backed cache; the fixed table name is
# created by a migration (apps/core) so fresh/test databases need no manual
# step. Redis is removed on Phase 5 GO. Explicit max-entry/cull options keep
# the table bounded (Django's DatabaseCache culling semantics).
CACHE_TABLE_NAME = "renovation_cache"
CACHE_MAX_ENTRIES = env_int("CACHE_MAX_ENTRIES", 10000)
CACHE_CULL_FREQUENCY = env_int("CACHE_CULL_FREQUENCY", 3)
CACHES = {
    "default": {
        "BACKEND": "apps.core.cache.AtomicDatabaseCache",
        "LOCATION": CACHE_TABLE_NAME,
        "OPTIONS": {
            "MAX_ENTRIES": CACHE_MAX_ENTRIES,
            "CULL_FREQUENCY": CACHE_CULL_FREQUENCY,
        },
    }
}
# Task execution in tests: run task functions inline (no worker needed).
TASK_ALWAYS_EAGER = env_bool("TASK_ALWAYS_EAGER", False)
# Procrastinate Django settings (ADR 0046). The importer role clears the
# periodic registry in apps.core.tasking.configure_procrastinate_app.
PROCRASTINATE_ON_APP_READY = "apps.core.tasking.configure_procrastinate_app"
PROCRASTINATE_WORKER_DEFAULTS = {
    "shutdown_graceful_timeout": 60,
    "fetch_job_polling_interval": 2.0,
    "update_heartbeat_interval": 10.0,
    "stalled_worker_timeout": 30.0,
    # Delete successful jobs on completion so completed queue rows/events do
    # not grow without bound (ADR 0046); failed jobs remain for inspection.
    "delete_jobs": "successful",
}
PROCRASTINATE_PERIODIC_DEFAULTS = {"max_delay": 600}
WORKER_HEARTBEAT_INTERVAL_SECONDS = env_int("WORKER_HEARTBEAT_INTERVAL_SECONDS", 30)
WORKER_HEARTBEAT_MAX_AGE_SECONDS = env_int("WORKER_HEARTBEAT_MAX_AGE_SECONDS", 900)
# A hung/wedged worker loop stops refreshing the durable heartbeat once no
# liveness tick has been observed for this many seconds.
WORKER_LOOP_STALE_SECONDS = env_int("WORKER_LOOP_STALE_SECONDS", 120)
# Failed/aborted/cancelled queue jobs older than this are purged periodically;
# successful jobs are deleted on completion.
TASK_FAILED_JOB_RETENTION_HOURS = env_int("TASK_FAILED_JOB_RETENTION_HOURS", 168)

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
# Admins see a warning in the app below this, well before the hard minimum.
MEDIA_LOW_SPACE_MB = env_int("MEDIA_LOW_SPACE_MB", 5120)
# Phase 6A/6B (ADR 0048): Django serves the exported Next.js frontend on the
# single origin. The build pipeline separates static assets (WhiteNoise),
# placeholder HTML templates (per-response nonce substitution), RSC payloads
# (client-side navigation) and the route manifest.
FRONTEND_DIST_DIR = env_str("FRONTEND_DIST_DIR", str(BASE_DIR.parent / "frontend" / ".dist"))
FRONTEND_STATIC_ROOT = str(Path(FRONTEND_DIST_DIR) / "static")
FRONTEND_TEMPLATES_ROOT = str(Path(FRONTEND_DIST_DIR) / "templates")
FRONTEND_RSC_ROOT = str(Path(FRONTEND_DIST_DIR) / "rsc")
FRONTEND_ROUTES_FILE = str(Path(FRONTEND_DIST_DIR) / "routes.json")


def frontend_immutable_file_test(path: str, url: str) -> bool:
    """WhiteNoise immutable-file test for hashed Next static assets."""
    return url.startswith("/_next/static/")


WHITENOISE_ROOT = FRONTEND_STATIC_ROOT
WHITENOISE_AUTOREFRESH = False
WHITENOISE_INDEX_FILE = False
WHITENOISE_MAX_AGE = 60
WHITENOISE_MIMETYPES = {".webmanifest": "application/manifest+json"}
WHITENOISE_IMMUTABLE_FILE_TEST = frontend_immutable_file_test
STORAGES = {
    "default": {
        "BACKEND": "apps.media.storage.PrivateFileSystemStorage",
        "OPTIONS": {"location": MEDIA_ROOT},
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedStaticFilesStorage",
    },
}

UPLOAD_MAX_BYTES = env_int("UPLOAD_MAX_BYTES", 26214400)
# Phase 6B (ADR 0048): request body cap (413 before body parse). Upload
# requests keep their existing UPLOAD_MAX_BYTES streaming limit plus multipart
# overhead; every route is capped at this value.
MAX_REQUEST_BODY_BYTES = env_int("MAX_REQUEST_BODY_BYTES", UPLOAD_MAX_BYTES + 1024 * 1024)
DATA_UPLOAD_MAX_MEMORY_SIZE = MAX_REQUEST_BODY_BYTES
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
# Accounts that are only a builder or viewer sign in again after 14 days (ADR 0067).
SESSION_EXTERNAL_ABSOLUTE_SECONDS = env_int("SESSION_EXTERNAL_ABSOLUTE_SECONDS", 1209600)
# Accounts that can create projects must use two-factor authentication (ADR 0059 C1).
REQUIRE_ADMIN_MFA = env_bool("REQUIRE_ADMIN_MFA", False)
SECURITY_EVENT_RETENTION_DAYS = env_int("SECURITY_EVENT_RETENTION_DAYS", 180)
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = False
CSRF_COOKIE_SAMESITE = "Lax"

# Email wiring (ADR 0007 #10): SMTP when EMAIL_HOST set, console in
# development, locmem in test, disabled no-op otherwise (operator fallback).
_email_host = env_str("EMAIL_HOST", "")
# Django 6.1 MAILERS. The environment variable names are unchanged.
_email_options = {
    "host": _email_host,
    "port": env_int("EMAIL_PORT", 587),
    "username": env_str("EMAIL_HOST_USER", ""),
    "password": env_str("EMAIL_HOST_PASSWORD", ""),
    "use_tls": env_bool("EMAIL_USE_TLS", True),
    "timeout": env_int("EMAIL_TIMEOUT", 20),
}
DEFAULT_FROM_EMAIL = env_str("DEFAULT_FROM_EMAIL", "") or "webmaster@localhost"
_mail_backends = "django.core.mail.backends."
if _email_host:
    MAILERS = {
        "default": {"BACKEND": _mail_backends + "smtp.EmailBackend", "OPTIONS": _email_options}
    }
    EMAIL_CONFIGURED = True
elif APP_ENV == "test":
    MAILERS = {"default": {"BACKEND": _mail_backends + "locmem.EmailBackend"}}
    EMAIL_CONFIGURED = True
elif APP_ENV == "development":
    MAILERS = {"default": {"BACKEND": _mail_backends + "console.EmailBackend"}}
    EMAIL_CONFIGURED = True
else:
    MAILERS = {"default": {"BACKEND": _mail_backends + "locmem.EmailBackend"}}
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
    {"NAME": "apps.accounts.validators.MaximumLengthValidator", "OPTIONS": {"max_length": 30}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "apps.accounts.validators.BreachedPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

REST_FRAMEWORK = {
    # JSON only. The default also has pages for browsers, whose templates are not
    # installed: opening an API address in a tab could then fail with a 500.
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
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
        "uploads": "300/hour",
        "exports": "30/hour",
        "imports": "20/hour",
        "ocr": "60/hour",
        "sorting": "300/hour",
    },
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
}

SPECTACULAR_SETTINGS = {
    # Import jobs and photo-reading jobs share these states; keep the first name.
    "ENUM_NAME_OVERRIDES": {"ImportJobStatusEnum": "apps.imports.models.ImportStatus.choices"},
    "TITLE": "Renovation Manager API",
    "DESCRIPTION": (
        "Renovation Manager API v1 (release candidate 1.0.0-rc5): health, "
        "accounts/authentication, projects/members/invitations/audit, "
        "rooms/categories/requirements/dashboard, media/documents, "
        "suppliers/branches/visits, product options/offers/prices, decisions/"
        "comments, purchasing/deliveries, budgets, schedule revisions/exports "
        "and optional SSRF-safe URL import."
    ),
    "VERSION": "1.0.0-rc5",
    "SERVE_INCLUDE_SCHEMA": False,
}

# Phase 5 (ADR 0046): Celery/beat and Redis are removed. Periodic schedules
# are registered with Procrastinate (@app.periodic) in each app's tasks.py.
_CRON_FIELD_RE = re.compile(r"^(?:\*|\d{1,2}(?:-\d{1,2})?)(?:/\d{1,2})?$")


def _validate_backup_cron(expression: str) -> str:
    if not expression:
        return ""
    parts = expression.split()
    if len(parts) != 5:
        raise ImproperlyConfigured(
            "BACKUP_SCHEDULE must be a 5-field cron expression or empty to disable."
        )
    if not all(_CRON_FIELD_RE.fullmatch(part) for part in parts):
        raise ImproperlyConfigured(
            "BACKUP_SCHEDULE contains an invalid cron field; use 5 simple fields "
            "(for example '0 3 * * *') or empty to disable."
        )
    from croniter import croniter

    if not croniter.is_valid(expression):
        raise ImproperlyConfigured(
            "BACKUP_SCHEDULE is not a valid cron expression; use 5 fields "
            "(for example '0 3 * * *') or empty to disable."
        )
    return expression


BACKUP_SCHEDULE = _validate_backup_cron(env_str("BACKUP_SCHEDULE", "0 3 * * *").strip())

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
# Read text from photos with the bundled reader (ADR 0068, 0069). Off by default.
FEATURE_OCR_IMPORT = env_bool("FEATURE_OCR_IMPORT", False)
# A slow processor needs about 40 seconds for one photo (ADR 0072).
OCR_TIMEOUT_SECONDS = max(10, env_int("OCR_TIMEOUT_SECONDS", 180))
ENABLE_HSTS = env_bool("ENABLE_HSTS", False)
# Phase 6B (ADR 0048): gthread workers/timeouts are defined in gunicorn.conf.py;
# these defaults mirror that file and remain environment-overridable.
GUNICORN_WORKERS = env_int("GUNICORN_WORKERS", 2)
GUNICORN_THREADS = env_int("GUNICORN_THREADS", 4)
# Phase 4A/4B backup and retention settings (ADR 0041 decision 2, ADR 0045).
# Empty BACKUP_DIR resolves dynamically to <DATA_DIR>/backups; empty secret
# path resolves to <DATA_DIR>/secrets/secret_key (see apps.core.backup).
BACKUP_DIR = env_str("BACKUP_DIR", "")
BACKUP_RETENTION_ENABLED = env_bool("BACKUP_RETENTION_ENABLED", True)
BACKUP_KEEP_DAILY = env_int("BACKUP_KEEP_DAILY", 7)
BACKUP_KEEP_WEEKLY = env_int("BACKUP_KEEP_WEEKLY", 4)
BACKUP_KEEP_MONTHLY = env_int("BACKUP_KEEP_MONTHLY", 3)
BACKUP_MIN_FREE_GB = env_int("BACKUP_MIN_FREE_GB", 5)
BACKUP_INCLUDE_MEDIA = env_bool("BACKUP_INCLUDE_MEDIA", True)
BACKUP_INCLUDE_SECRET_KEY = env_bool("BACKUP_INCLUDE_SECRET_KEY", True)
BACKUP_EXTRA_PATH = env_str("BACKUP_EXTRA_PATH", "")
BACKUP_SECRET_KEY_FILE = env_str("BACKUP_SECRET_KEY_FILE", "")
BACKUP_STATUS_FILE = env_str("BACKUP_STATUS_FILE", "")
BACKUP_RUN_MAX_AGE_SECONDS = env_int("BACKUP_RUN_MAX_AGE_SECONDS", 3600)
BACKUP_VERIFY_SAMPLE_MEDIA = env_int("BACKUP_VERIFY_SAMPLE_MEDIA", 5)
BACKUP_PG_DUMP_BIN = env_str("BACKUP_PG_DUMP_BIN", "pg_dump")
BACKUP_PG_RESTORE_BIN = env_str("BACKUP_PG_RESTORE_BIN", "pg_restore")
IMPORT_JOB_RETENTION_DAYS = env_int("IMPORT_JOB_RETENTION_DAYS", 90)
MAINTENANCE_FLAG_PATH = env_str("MAINTENANCE_FLAG_PATH", "")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
