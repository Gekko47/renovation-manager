"""Single-origin serving of the exported Next.js frontend (Phase 6A/6B, ADR 0048).

The build pipeline (`frontend/scripts/prepare-dist.mjs`) writes four artifacts
under ``FRONTEND_DIST_DIR``:

- ``static/``   static assets served by WhiteNoise (including ``_next/static``);
- ``templates/`` placeholder HTML with ``__CSP_NONCE__`` markers;
- ``rsc/``       React Server Component payloads for client-side navigation;
- ``routes.json`` the route manifest (known route shapes only).

This module returns placeholder HTML only for known route shapes, never
handles ``/api/``, ``/healthz``, ``/media/`` or ``/_next/`` paths, substitutes
a fresh CSP nonce per response, and serves RSC payloads by mapping a real
dynamic path onto the placeholder template directory.
"""

from __future__ import annotations

import json
import logging
import re
import secrets
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.http import Http404, HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from apps.core.middleware import resolve_request_id

logger = logging.getLogger(__name__)

CSP_NONCE_PLACEHOLDER = "__CSP_NONCE__"
CSP_NONCE_BYTES = 16
CSP_TEMPLATE = (
    "default-src 'self'; "
    "script-src 'self' 'nonce-{nonce}' 'strict-dynamic'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'; "
    "form-action 'self'"
)
RESERVED_PREFIXES = ("/api", "/healthz", "/media", "/_next")
ROUTE_PARAM_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
# Next static export names per-page RSC payloads with literal `$d$id`/`$d$reqId`
# segments and route-group hashes (for example
# `__next.!KGFwcCk.projects.$d$id.rooms.__PAGE__.txt`). The `!` is part of the
# generated segment hash and is not a path separator.
SAFE_RELATIVE_RE = re.compile(r"^[A-Za-z0-9._$!/-]+$")


@dataclass(frozen=True)
class Route:
    pattern: str
    template: str
    params: tuple[str, ...]
    regex: re.Pattern[str]


def _compile_pattern(pattern: str) -> re.Pattern[str]:
    parts: list[str] = []
    position = 0
    for match in ROUTE_PARAM_RE.finditer(pattern):
        parts.append(re.escape(pattern[position : match.start()]))
        parts.append(f"(?P<{match.group(1)}>[^/]+)")
        position = match.end()
    parts.append(re.escape(pattern[position:]))
    escaped = "".join(parts)
    if escaped == "/":
        return re.compile(r"^/$")
    if escaped.endswith("/"):
        return re.compile(f"^{escaped[:-1]}/?$")
    return re.compile(f"^{escaped}/?$")


def _safe_relative(value: str) -> bool:
    if not value or "\\" in value or value.startswith("/"):
        return False
    if not SAFE_RELATIVE_RE.match(value):
        return False
    return ".." not in value.split("/")


@lru_cache(maxsize=8)
def _load_routes_cached(path_value: str, mtime_ns: int, size: int) -> tuple[Route, ...]:
    del mtime_ns, size
    try:
        data = json.loads(Path(path_value).read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        logger.warning("frontend routes manifest is unreadable; SPA routes disabled")
        return ()
    routes_value = data.get("routes") if isinstance(data, dict) else None
    if not isinstance(routes_value, list):
        logger.warning("frontend routes manifest is invalid; SPA routes disabled")
        return ()
    routes: list[Route] = []
    for item in routes_value:
        if not isinstance(item, dict):
            return ()
        pattern = item.get("pattern")
        template = item.get("template")
        params = item.get("params", [])
        if (
            not isinstance(pattern, str)
            or not pattern.startswith("/")
            or not isinstance(template, str)
            or not template.endswith(".html")
            or not _safe_relative(template)
            or not isinstance(params, list)
            or not all(isinstance(param, str) for param in params)
        ):
            logger.warning("frontend routes manifest has an invalid entry; SPA routes disabled")
            return ()
        try:
            regex = _compile_pattern(pattern)
        except re.error:
            logger.warning("frontend routes manifest has an invalid pattern; SPA routes disabled")
            return ()
        routes.append(
            Route(
                pattern=pattern,
                template=template,
                params=tuple(params),
                regex=regex,
            )
        )
    return tuple(routes)


def load_routes() -> tuple[Route, ...]:
    raw = str(getattr(settings, "FRONTEND_ROUTES_FILE", "") or "")
    if not raw:
        return ()
    path = Path(raw)
    try:
        stat = path.stat()
    except OSError:
        return ()
    if not path.is_file():
        return ()
    return _load_routes_cached(str(path), stat.st_mtime_ns, stat.st_size)


def match_route(path: str) -> Route | None:
    for route in load_routes():
        if route.regex.match(path):
            return route
    return None


def _template_dir(route: Route) -> str:
    if route.template == "index.html":
        return ""
    if route.template.endswith("/index.html"):
        return route.template[: -len("index.html")]
    return route.template.rsplit("/", 1)[0] + "/"


def _safe_file(root_value: str, relative: str) -> Path | None:
    if not root_value or not _safe_relative(relative):
        return None
    try:
        root = Path(root_value).resolve()
        candidate = root / relative
        resolved = candidate.resolve()
    except OSError:
        return None
    if not resolved.is_relative_to(root):
        return None
    if candidate.is_symlink() or not candidate.is_file():
        return None
    return candidate


def _is_reserved(path: str) -> bool:
    for prefix in RESERVED_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            return True
    return False


def _is_unsafe_path(path: str) -> bool:
    return "\\" in path or "//" in path or ".." in path.split("/")


def _rsc_response(relative: str) -> HttpResponse:
    root = str(getattr(settings, "FRONTEND_RSC_ROOT", "") or "")
    candidate = _safe_file(root, relative)
    if candidate is None:
        raise Http404
    response = HttpResponse(candidate.read_bytes(), content_type="text/plain; charset=utf-8")
    response["Cache-Control"] = "no-store"
    response["X-Content-Type-Options"] = "nosniff"
    response["Referrer-Policy"] = "same-origin"
    return response


def _rsc_payload_for(path: str) -> HttpResponse:
    if not path.endswith(".txt"):
        raise Http404
    directory, filename = path.rsplit("/", 1)
    dir_path = directory + "/"
    route = match_route(dir_path)
    if route is None or not _safe_relative(filename):
        raise Http404
    return _rsc_response(_template_dir(route) + filename)


def _method_not_allowed(request: HttpRequest) -> HttpResponse:
    request_id = str(
        getattr(request, "request_id", "")
        or resolve_request_id(request.headers.get("X-Request-ID"))
    )
    response = JsonResponse(
        {
            "error": {
                "code": "method_not_allowed",
                "message": "Method not allowed.",
                "details": {},
                "request_id": request_id,
            }
        },
        status=405,
    )
    response["Allow"] = "GET, HEAD"
    response["X-Request-ID"] = request_id
    response["Cache-Control"] = "no-store"
    return response


@csrf_exempt
def spa_view(request: HttpRequest) -> HttpResponse:
    # The shell serves GET/HEAD only; csrf_exempt lets unsafe methods reach the
    # standard 405 envelope instead of a CSRF 403 (no state-changing behaviour
    # exists), preserving the Allow header per ADR 0049.
    if request.method not in ("GET", "HEAD"):
        return _method_not_allowed(request)
    path = request.path
    if _is_reserved(path) or _is_unsafe_path(path):
        raise Http404
    if path.endswith(".txt"):
        return _rsc_payload_for(path)
    route = match_route(path)
    if route is None:
        raise Http404
    if request.headers.get("RSC") == "1" or "_rsc" in request.GET:
        return _rsc_response(_template_dir(route) + "index.txt")
    templates_root = str(getattr(settings, "FRONTEND_TEMPLATES_ROOT", "") or "")
    template_path = _safe_file(templates_root, route.template)
    if template_path is None:
        raise Http404
    nonce = secrets.token_urlsafe(CSP_NONCE_BYTES)
    html = template_path.read_text(encoding="utf-8").replace(CSP_NONCE_PLACEHOLDER, nonce)
    response = HttpResponse(html, content_type="text/html; charset=utf-8")
    response["Content-Security-Policy"] = CSP_TEMPLATE.format(nonce=nonce)
    response["Permissions-Policy"] = "camera=(self)"
    response["X-Content-Type-Options"] = "nosniff"
    response["Referrer-Policy"] = "same-origin"
    response["Cache-Control"] = "no-store"
    return response
