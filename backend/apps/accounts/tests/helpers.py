import time
from typing import Any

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


def totp_code(device, steps: int = 0) -> str:  # type: ignore[no-untyped-def]
    now_step = int((time.time() - device.t0) // device.step)
    target = max(now_step, device.last_t + 1) + steps
    drift = target - now_step
    return str(
        oath_totp(device.bin_key, step=device.step, t0=device.t0, digits=device.digits, drift=drift)
    ).zfill(device.digits)
