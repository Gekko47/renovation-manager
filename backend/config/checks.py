"""Production startup checks (plan §12.3, S23; ADR 0029, ADR 0044).

Registered under the ``production`` system-check tag and executed before any
production service process (app or importer) starts through
``backend/entrypoint.sh`` (``manage.py check --tag production --fail-level ERROR``).
"""

import logging
import os
from pathlib import Path
from urllib.parse import urlparse

from django.conf import settings
from django.core.checks import Error, Warning, register
from django.core.exceptions import ImproperlyConfigured

from apps.core.trusted_proxy import is_loopback_bind, parse_trusted_proxy_cidrs

logger = logging.getLogger(__name__)

PLACEHOLDERS = {
    "dev-only-change-me-placeholder-not-for-production-0000000000",
    "replace-with-at-least-50-random-characters-value-here-0000",
    "change-me",
    "",
}
_PLACEHOLDER_MARKERS = (
    "placeholder",
    "change-me",
    "changeme",
    "replace-with",
    "replace-me",
    "not-for-production",
)
MEDIA_MARKER = ".renovation-media-ok"
DATABASE_SCHEMES = {"postgres", "postgresql", "pgsql"}
# Roles that never mount the media volume (ADR 0033, ADR 0044, ADR 0046).
# Only `importer` is exempt. Anything else, including an unset or unknown
# role, must provide a writable media marker.
MEDIA_EXEMPT_ROLES = {"importer"}


def _is_placeholder_secret(secret: str) -> bool:
    normalized = secret.strip().lower()
    known = {value.lower() for value in PLACEHOLDERS}
    if secret in PLACEHOLDERS or normalized in known:
        return True
    return any(marker in normalized for marker in _PLACEHOLDER_MARKERS)


def _valid_url(value: str, schemes: set[str]) -> bool:
    parsed = urlparse(value)
    return parsed.scheme.lower() in schemes and bool(parsed.hostname)


@register("production")
def production_checks(app_configs: object = None, **kwargs: object) -> list[Error]:
    if getattr(settings, "APP_ENV", "") != "production":
        return []
    errors: list[Error] = []
    role = str(getattr(settings, "APP_SERVICE_ROLE", "") or "").strip()
    if settings.DEBUG:
        errors.append(Error("DEBUG must be off in production.", id="core.E001"))
    # Phase 7 (ADR 0050, S40): the importer uses a separate key; never accept
    # the main DJANGO_SECRET_KEY as a substitute for a missing importer key.
    if role == "importer":
        secret_source = "IMPORTER_SECRET_KEY (env or IMPORTER_SECRET_KEY_FILE)"
        secret = str(getattr(settings, "IMPORTER_SECRET_KEY", "") or "")
    else:
        secret_source = "DJANGO_SECRET_KEY (env or DJANGO_SECRET_KEY_FILE)"
        try:
            secret = str(getattr(settings, "SECRET_KEY", "") or "")
        except ImproperlyConfigured:
            secret = ""
    if len(secret.strip()) < 50 or _is_placeholder_secret(secret):
        errors.append(
            Error(
                f"{secret_source} missing/short/placeholder in production.",
                id="core.E002",
            )
        )
    hosts = list(getattr(settings, "ALLOWED_HOSTS", []) or [])
    if not hosts or any(not str(host).strip() or "*" in str(host) for host in hosts):
        errors.append(
            Error("DJANGO_ALLOWED_HOSTS empty or wildcard in production.", id="core.E003")
        )
    allow_insecure = getattr(settings, "ALLOW_INSECURE_HTTP", False) is True
    public_url = str(getattr(settings, "PUBLIC_APP_URL", "") or "")
    if allow_insecure:
        logger.warning(
            "ALLOW_INSECURE_HTTP=true: insecure HTTP mode is explicitly enabled in "
            "production; HTTPS/HSTS/secure cookies are not enforced. Use only for a "
            "trusted local/LAN/SSH-tunnel deployment."
        )
        if not (public_url.startswith("http://") or public_url.startswith("https://")):
            errors.append(
                Error(
                    "PUBLIC_APP_URL must be an http(s) URL in production.",
                    id="core.E004",
                )
            )
    elif not public_url.startswith("https://"):
        errors.append(Error("PUBLIC_APP_URL must be https:// in production.", id="core.E004"))
    database_url = str(getattr(settings, "DATABASE_URL", "") or "")
    if not database_url or not _valid_url(database_url, DATABASE_SCHEMES):
        errors.append(Error("DATABASE_URL missing or invalid in production.", id="core.E005"))
    # Phase 5 (ADR 0046): Redis was removed; core.E006 is retired and never
    # returned. Phase 1 additions (ADR 0007 #14) keep E007-E009.
    # ADR 0044 (3B.7): TRUSTED_ORIGINS entries require a scheme; origins must be
    # non-empty, wildcard-free and https:// unless ALLOW_INSECURE_HTTP=true.
    origins = list(getattr(settings, "CSRF_TRUSTED_ORIGINS", []) or [])
    trusted_origins = list(getattr(settings, "TRUSTED_ORIGINS", []) or [])

    def _origin_invalid(origin: object) -> bool:
        text = str(origin)
        if "*" in text:
            return True
        has_scheme = text.startswith("http://") or text.startswith("https://")
        if not has_scheme:
            return True
        return not allow_insecure and not text.startswith("https://")

    if (
        not origins
        or any(_origin_invalid(origin) for origin in origins)
        or any(_origin_invalid(origin) for origin in trusted_origins)
    ):
        requirement = "http(s)://" if allow_insecure else "https://"
        errors.append(
            Error(
                f"CSRF_TRUSTED_ORIGINS/TRUSTED_ORIGINS must be non-empty {requirement} "
                "origins without wildcards in production.",
                id="core.E007",
            )
        )
    if not getattr(settings, "SESSION_COOKIE_SECURE", False) and not allow_insecure:
        errors.append(Error("SESSION_COOKIE_SECURE must be True in production.", id="core.E008"))
    if not getattr(settings, "CSRF_COOKIE_SECURE", False) and not allow_insecure:
        errors.append(Error("CSRF_COOKIE_SECURE must be True in production.", id="core.E009"))
    # Phase 5 review: tasks must never run inline in the web process in
    # production; worker processes consume the queue.
    if getattr(settings, "TASK_ALWAYS_EAGER", False) is True:
        errors.append(
            Error(
                "TASK_ALWAYS_EAGER must be false in production; tasks must run "
                "in the worker process, not inline in the web process.",
                id="core.E014",
            )
        )
    # Phase 4 media items (S23, ADR 0017 C4) + startup writability (ADR 0029).
    # Only media-using roles mount the media volume; importer is explicitly
    # exempt (and still runs every other production check).
    if role not in MEDIA_EXEMPT_ROLES:
        media_root_value = str(getattr(settings, "MEDIA_ROOT", "") or "")
        if not media_root_value:
            errors.append(
                Error("Media marker missing in production (run init_media_marker).", id="core.E010")
            )
        else:
            media_root = Path(media_root_value)
            marker = media_root / MEDIA_MARKER
            if not marker.is_file():
                errors.append(
                    Error(
                        "Media marker missing in production (run init_media_marker).",
                        id="core.E010",
                    )
                )
            elif not os.access(marker, os.W_OK) or not os.access(media_root, os.W_OK):
                errors.append(
                    Error(
                        "Media marker or MEDIA_ROOT is not writable in production.",
                        id="core.E012",
                    )
                )
    # ADR 0041 decision 1 / ADR 0042: production accepts explicit `none` or
    # `clamav`; `eicar_stub`, empty and unknown values are rejected. `clamav`
    # requires an explicit non-default CLAMAV_HOST; `none` logs one startup line.
    scan_backend = str(getattr(settings, "SCAN_BACKEND", "") or "").strip()
    if scan_backend == "none":
        logger.info(
            "SCAN_BACKEND=none: malware scanning disabled in production; "
            "mandatory image validation and sandboxed re-encode remain enforced."
        )
    elif scan_backend == "clamav":
        clamav_host = str(getattr(settings, "CLAMAV_HOST", "") or "").strip()
        if not clamav_host or clamav_host.lower() == "clamav":
            errors.append(
                Error(
                    "SCAN_BACKEND=clamav requires an explicit non-default CLAMAV_HOST "
                    "in production.",
                    id="core.E011",
                )
            )
    else:
        errors.append(
            Error(
                "SCAN_BACKEND must be none or clamav in production "
                "(eicar_stub, empty and unknown values are rejected).",
                id="core.E011",
            )
        )
    # ADR 0041 decisions 3/5, ADR 0043: non-loopback bind requires the explicit
    # direct-exposure opt-in; that flag also forces trust-nothing mode.
    app_bind = str(getattr(settings, "APP_BIND", "127.0.0.1") or "")
    allow_direct = getattr(settings, "ALLOW_DIRECT_EXPOSURE", False) is True
    if not is_loopback_bind(app_bind) and not allow_direct:
        errors.append(
            Error(
                "APP_BIND must be a loopback address unless ALLOW_DIRECT_EXPOSURE=true "
                "is set explicitly in production.",
                id="core.E013",
            )
        )
    return errors


@register("production")
def trusted_proxy_checks(app_configs: object = None, **kwargs: object) -> list[Warning]:
    """Warn about malformed or wildcard TRUSTED_PROXY_CIDRS (never trusted)."""
    raw = getattr(settings, "TRUSTED_PROXY_CIDRS", [])
    _networks, problems = parse_trusted_proxy_cidrs(raw)
    if not problems:
        return []
    return [
        Warning(
            "TRUSTED_PROXY_CIDRS contains malformed or wildcard entries that are "
            f"ignored (those peers are never trusted): {', '.join(problems)}",
            id="core.W001",
        )
    ]
