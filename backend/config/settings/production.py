from config.settings.base import *  # noqa: F403

# Selecting production settings always enforces production semantics, even if
# APP_ENV is unset or inherited as another value (S23 fail closed, ADR 0029).
APP_ENV = "production"
DEBUG = False
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
# Base settings evaluated email wiring with the pre-override APP_ENV. Without
# SMTP configured production must never keep the development console backend.
if not EMAIL_HOST:  # noqa: F405
    EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
    EMAIL_CONFIGURED = False
if ENABLE_HSTS:  # noqa: F405
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
