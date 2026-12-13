"""Session idle/absolute/epoch enforcement (ADR 0007).

Placed after session + auth middleware. Stores login_at/last_activity/
session_epoch in the session; idle sliding via last_activity updated per
authenticated request, absolute via login_at never refreshed.
Expiry/epoch mismatch -> flush session + 401 envelope.
Authenticated-but-markerless session -> flush + 401 envelope (D2): the only
supported login path is the login service/MFA verify, which always sets the
markers; silently initialising them here would mask sessions created outside
that path (e.g. a session-fixation or direct `_auth_user_id` plant) and reset
idle/absolute clocks without re-authentication.
"""

import time
from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse


class SessionTimeoutMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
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
                request_id = str(
                    getattr(request, "request_id", "") or request.headers.get("X-Request-ID", "")
                )
                return JsonResponse(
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
        return self.get_response(request)
