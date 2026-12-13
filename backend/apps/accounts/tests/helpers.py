import time
from typing import Any

from django.test import Client as DjangoClient
from django_otp.oath import totp as oath_totp
from rest_framework.test import APIClient

PASSWORD = "correct-horse-battery-1"
NEW_PASSWORD = "new-correct-horse-battery-2"


def csrf_client() -> APIClient:
    client = APIClient(enforce_csrf_checks=True)
    resp = client.get("/api/v1/auth/csrf/")
    assert resp.status_code == 204
    return client


def csrf_token(client: APIClient) -> str:
    return client.cookies["csrftoken"].value


def post(client: APIClient, path: str, data: dict[str, str]) -> Any:
    return client.post(path, data, HTTP_X_CSRFTOKEN=csrf_token(client), format="json")


def login(client: APIClient, email: str, password: str = PASSWORD) -> Any:
    return post(client, "/api/v1/auth/login/", {"email": email, "password": password})


def force_login_with_markers(client: APIClient, user: Any) -> APIClient:
    """Test helper mimicking login-service session setup (D2).

    Production middleware reject-and-flushes authenticated sessions that
    lack ``login_at``/``last_activity``/``session_epoch`` markers instead of
    silently initialising them, so tests must not rely on a bare
    ``force_login``. This helper uses Django's test-client ``force_login``
    and then writes exactly the markers the login service sets in
    ``_set_session_fields`` (see ``services._complete_login``). Prefer the
    real login endpoint (``login`` above); use this only where password/MFA
    verification is not the behaviour under test.
    """
    DjangoClient.force_login(client, user)
    session = client.session
    now = int(time.time())
    session["login_at"] = now
    session["last_activity"] = now
    session["session_epoch"] = int(user.session_epoch)
    session.save()
    client.get("/api/v1/auth/csrf/")
    return client


def totp_code(device, steps: int = 0) -> str:  # type: ignore[no-untyped-def]
    now_step = int((time.time() - device.t0) // device.step)
    target = max(now_step, device.last_t + 1) + steps
    drift = target - now_step
    return str(
        oath_totp(device.bin_key, step=device.step, t0=device.t0, digits=device.digits, drift=drift)
    ).zfill(device.digits)
