"""Production startup checks, Phase 0 scope (ADR 0003).

Only secret/hosts/URL/debug/DB/Redis items, gated to production.
Media marker / scanner checks deferred to Phase 4.
"""

from django.conf import settings
from django.core.checks import Error, register

PLACEHOLDERS = {"dev-only-change-me-placeholder-not-for-production-0000000000", "change-me", ""}


@register(tags=["production"])
def production_checks(app_configs=None, **kwargs):  # type: ignore[no-untyped-def]
    if getattr(settings, "APP_ENV", "") != "production":
        return []
    errors = []
    if settings.DEBUG:
        errors.append(Error("DEBUG must be off in production.", id="core.E001"))
    secret = getattr(settings, "SECRET_KEY", "")
    if not secret or len(secret) < 50 or secret in PLACEHOLDERS:
        errors.append(
            Error("DJANGO_SECRET_KEY missing/short/placeholder in production.", id="core.E002")
        )
    hosts = getattr(settings, "ALLOWED_HOSTS", [])
    if not hosts or "*" in hosts:
        errors.append(
            Error("DJANGO_ALLOWED_HOSTS empty or wildcard in production.", id="core.E003")
        )
    if not str(getattr(settings, "PUBLIC_APP_URL", "")).startswith("https://"):
        errors.append(Error("PUBLIC_APP_URL must be https:// in production.", id="core.E004"))
    if not getattr(settings, "DATABASE_URL", ""):
        errors.append(Error("DATABASE_URL missing in production.", id="core.E005"))
    if not getattr(settings, "REDIS_URL", ""):
        errors.append(Error("REDIS_URL missing in production.", id="core.E006"))
    return errors
