"""Production startup checks (ADR 0003; media items added Phase 4, ADR 0017).

Gated to production. Note: gunicorn does not run Django system checks at
startup, so ``/health/ready`` is the runtime enforcement for the media
marker/scanner items (ADR-0017 C4).
"""

from pathlib import Path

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
    # Phase 1 additions (ADR 0007 #14); E001-E006 unchanged.
    origins = getattr(settings, "CSRF_TRUSTED_ORIGINS", []) or []
    if not origins or any(not str(o).startswith("https://") for o in origins):
        errors.append(
            Error("CSRF_TRUSTED_ORIGINS must be non-empty https:// in production.", id="core.E007")
        )
    if not getattr(settings, "SESSION_COOKIE_SECURE", False):
        errors.append(Error("SESSION_COOKIE_SECURE must be True in production.", id="core.E008"))
    if not getattr(settings, "CSRF_COOKIE_SECURE", False):
        errors.append(Error("CSRF_COOKIE_SECURE must be True in production.", id="core.E009"))
    # Phase 4 media items (S23, ADR 0017 C4).
    marker = Path(str(getattr(settings, "MEDIA_ROOT", ""))) / ".renovation-media-ok"
    if not marker.is_file():
        errors.append(
            Error("Media marker missing in production (run init_media_marker).", id="core.E010")
        )
    if str(getattr(settings, "SCAN_BACKEND", "")) != "clamav":
        errors.append(Error("SCAN_BACKEND must be clamav in production.", id="core.E011"))
    return errors
