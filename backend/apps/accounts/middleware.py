"""Session idle/absolute/epoch enforcement (ADR 0007) and forced password
change restriction (ADR 0041 decision 8, ADR 0044).

Placed after session + auth middleware. Stores login_at/last_activity/
session_epoch in the session; idle sliding via last_activity updated per
authenticated request, absolute via login_at never refreshed.
Expiry/epoch mismatch -> flush session + 401 envelope.
Authenticated-but-markerless session -> flush + 401 envelope (D2): the only
supported login path is the login service/MFA verify, which always sets the
markers; silently initialising them here would mask sessions created outside
that path (e.g. a session-fixation or direct `_auth_user_id` plant) and reset
idle/absolute clocks without re-authentication.

``PasswordChangeRequiredMiddleware`` runs after session/auth: while
``user.must_change_password`` is true, every API route except the
allow-listed auth endpoints returns the 403 ``password_change_required``
envelope; no project/media/audit data is served.
"""

import re
import time
from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse

from apps.core.middleware import is_public_health_path, resolve_request_id

# Exact (method, path) pairs allowed while a password change is required.
_ALLOWED_PASSWORD_CHANGE_REQUESTS: frozenset[tuple[str, str]] = frozenset(
    {
        ("GET", "/api/v1/auth/me/"),
        ("POST", "/api/v1/auth/password/change/"),
        ("POST", "/api/v1/auth/logout/"),
        ("POST", "/api/v1/auth/sessions/revoke-all/"),
        # Public auth/health endpoints stay reachable (an authenticated session
        # may still fetch a CSRF token or invite details while restricted).
        ("GET", "/api/v1/auth/csrf/"),
        ("POST", "/api/v1/auth/login/"),
        ("POST", "/api/v1/auth/mfa/verify/"),
        ("POST", "/api/v1/auth/password/reset/request/"),
        ("POST", "/api/v1/auth/password/reset/confirm/"),
        # Both slash and no-slash health routes exist (apps/core/urls.py).
        ("GET", "/api/v1/health/live/"),
        ("GET", "/api/v1/health/ready/"),
        ("GET", "/api/v1/health/live"),
        ("GET", "/api/v1/health/ready"),
    }
)
_INVITE_PREVIEW_PATH_RE = re.compile(r"^/api/v1/invitations/[^/]+/$")
_INVITE_ACCEPT_PATH_RE = re.compile(r"^/api/v1/invitations/[^/]+/accept/$")


def _password_change_allowed(method: str, path: str) -> bool:
    if (method, path) in _ALLOWED_PASSWORD_CHANGE_REQUESTS:
        return True
    if method == "GET" and _INVITE_PREVIEW_PATH_RE.match(path):
        return True
    if method == "POST" and _INVITE_ACCEPT_PATH_RE.match(path):
        return True
    return False


class SessionTimeoutMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        # Public health probes must stay answerable while the session table or
        # cache is unavailable; never evaluate the lazy user/session (ADR 0053).
        if is_public_health_path(request.path):
            return self.get_response(request)
        user = getattr(request, "user", None)
        if user is not None and getattr(user, "is_authenticated", False):
            now = int(time.time())
            session = request.session
            login_at = session.get("login_at")
            last_activity = session.get("last_activity")
            epoch = session.get("session_epoch")
            idle_limit = int(getattr(settings, "SESSION_IDLE_SECONDS", 43200))
            absolute_limit = int(getattr(settings, "SESSION_ABSOLUTE_SECONDS", 2592000))

            invalid = False
            if (
                not getattr(user, "is_active", True)
                or getattr(user, "anonymised_at", None) is not None
            ):
                invalid = True
            elif login_at is None or last_activity is None or epoch is None:
                # Authenticated session without login-service markers: never
                # silently initialised. Flush and require re-authentication.
                # Tests must use the real login endpoint (helpers.login) or
                # helpers.force_login_with_markers, which mimics the login
                # service session setup.
                invalid = True
            elif int(epoch) != int(getattr(user, "session_epoch", 0)):
                invalid = True
            elif now - int(login_at) > absolute_limit:
                invalid = True
            elif now - int(last_activity) > idle_limit:
                invalid = True
            else:
                session["last_activity"] = now
                session.modified = True

            if invalid:
                session.flush()
                # RequestIdMiddleware runs after this middleware, so a
                # short-circuited response must resolve the validated id here.
                request_id = resolve_request_id(request.headers.get("X-Request-ID"))
                response = JsonResponse(
                    {
                        "error": {
                            "code": "unauthenticated",
                            "message": "Session expired. Please sign in again.",
                            "details": {},
                            "request_id": request_id,
                        }
                    },
                    status=401,
                )
                response["X-Request-ID"] = request_id
                return response
        return self.get_response(request)


class PasswordChangeRequiredMiddleware:
    """Restrict a bootstrap admin until the forced first password change.

    Runs after session/auth. While ``must_change_password`` is true, every API
    route returns 403 ``password_change_required`` except the allow-listed
    auth/change/logout/public endpoints; no project/media/audit data is served.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if is_public_health_path(request.path):
            return self.get_response(request)
        user = getattr(request, "user", None)
        if (
            user is not None
            and getattr(user, "is_authenticated", False)
            and getattr(user, "must_change_password", False)
            and request.path.startswith("/api/")
            and not _password_change_allowed((request.method or "").upper(), request.path)
        ):
            # RequestIdMiddleware runs after this middleware, so a
            # short-circuited response must resolve the validated id here.
            request_id = resolve_request_id(request.headers.get("X-Request-ID"))
            response = JsonResponse(
                {
                    "error": {
                        "code": "password_change_required",
                        "message": "Password change required before continuing.",
                        "details": {},
                        "request_id": request_id,
                    }
                },
                status=403,
            )
            response["X-Request-ID"] = request_id
            return response
        return self.get_response(request)
