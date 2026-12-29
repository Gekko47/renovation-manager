from config.env import env_list, env_str, hosts_for_public_url
from config.settings.base import *  # noqa: F403

# Selecting production settings always enforces production semantics, even if
# APP_ENV is unset or inherited as another value (S23 fail closed, ADR 0029).
APP_ENV = "production"
DEBUG = False
# Unset hosts follow PUBLIC_APP_URL; without a usable host this stays empty and
# core.E003 stops startup.
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS") or hosts_for_public_url(PUBLIC_APP_URL)  # noqa: F405
# ADR 0044 (3B.7): insecure HTTP/cookie mode is only ever enabled by the
# explicit ALLOW_INSECURE_HTTP=true flag (noisy warning in core.E004).
SESSION_COOKIE_SECURE = not ALLOW_INSECURE_HTTP  # noqa: F405
CSRF_COOKIE_SECURE = not ALLOW_INSECURE_HTTP  # noqa: F405
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
# Base settings evaluated email wiring with the pre-override APP_ENV. Without
# SMTP configured production must never keep the development console backend.
if not env_str("EMAIL_HOST", ""):
    MAILERS = {"default": {"BACKEND": "django.core.mail.backends.locmem.EmailBackend"}}
    # Running without SMTP is supported: nothing is sent (EMAIL_CONFIGURED).
    SILENCED_SYSTEM_CHECKS = ["mail.E001"]
    EMAIL_CONFIGURED = False
if ENABLE_HSTS and not ALLOW_INSECURE_HTTP:  # noqa: F405
    SECURE_HSTS_SECONDS = 31536000
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    SECURE_HSTS_PRELOAD = True
