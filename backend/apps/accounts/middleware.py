"""Session idle/absolute/epoch enforcement (ADR 0007) and forced password
change restriction (ADR 0041 decision 8, ADR 0044).

Placed after session + auth middleware. Stores login_at/last_activity/
session_epoch in the session; idle sliding via last_activity updated at
most once a minute (ADR 0072), absolute via login_at never refreshed.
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

from apps.accounts.services import admin_mfa_missing
from apps.accounts.session_policy import is_external_only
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
# Additionally allowed while two-factor authentication must be set up (ADR 0067).
_MFA_SETUP_REQUESTS: frozenset[tuple[str, str]] = frozenset(
    {
        ("POST", "/api/v1/auth/mfa/totp/setup/"),
        ("POST", "/api/v1/auth/mfa/totp/confirm/"),
    }
)
_INVITE_PREVIEW_PATH_RE = re.compile(r"^/api/v1/invitations/[^/]+/$")
_INVITE_ACCEPT_PATH_RE = re.compile(r"^/api/v1/invitations/[^/]+/accept/$")


# A session may end up to this much early, never late.
ACTIVITY_WRITE_SECONDS = 60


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
            external_limit = int(getattr(settings, "SESSION_EXTERNAL_ABSOLUTE_SECONDS", 1209600))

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
            elif now - int(login_at) > external_limit and is_external_only(user):
                # The membership lookup only runs for sessions past the guest limit.
                invalid = True
            elif now - int(last_activity) > idle_limit:
                invalid = True
            elif now - int(last_activity) >= min(ACTIVITY_WRITE_SECONDS, idle_limit // 2):
                # Not on every request: a page of photos is dozens of requests.
                session["last_activity"] = now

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
    """Restrict an account until a required sign-in step is done.

    Runs after session/auth. While ``must_change_password`` is true, every API
    route returns 403 ``password_change_required`` except the allow-listed
    auth/change/logout/public endpoints; no project/media/audit data is served.
    With ``REQUIRE_ADMIN_MFA`` on, an admin account without two-factor authentication gets
    403 ``mfa_setup_required`` in the same way until it is set up (ADR 0067).
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if is_public_health_path(request.path):
            return self.get_response(request)
        user = getattr(request, "user", None)
        if (
            user is None
            or not getattr(user, "is_authenticated", False)
            or not request.path.startswith("/api/")
        ):
            return self.get_response(request)
        method = (request.method or "").upper()
        if _password_change_allowed(method, request.path):
            return self.get_response(request)
        if getattr(user, "must_change_password", False):
            return _restricted(
                request, "password_change_required", "Password change required before continuing."
            )
        if (method, request.path) not in _MFA_SETUP_REQUESTS and admin_mfa_missing(user):
            return _restricted(
                request, "mfa_setup_required", "Set up two-factor authentication before continuing."
            )
        return self.get_response(request)


def _restricted(request: HttpRequest, code: str, message: str) -> JsonResponse:
    # RequestIdMiddleware runs after this middleware, so a short-circuited
    # response must resolve the validated id here.
    request_id = resolve_request_id(request.headers.get("X-Request-ID"))
    response = JsonResponse(
        {"error": {"code": code, "message": message, "details": {}, "request_id": request_id}},
        status=403,
    )
    response["X-Request-ID"] = request_id
    return response
