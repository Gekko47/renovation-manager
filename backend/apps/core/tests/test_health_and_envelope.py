import pytest
from rest_framework.test import APIClient


@pytest.mark.django_db
def test_health_live() -> None:
    resp = APIClient().get("/api/v1/health/live")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


@pytest.mark.django_db
def test_healthz_liveness_alias_matches_canonical_live() -> None:
    live = APIClient().get("/api/v1/health/live")
    alias = APIClient().get("/healthz")
    assert alias.status_code == 200
    assert alias.json() == live.json() == {"status": "ok"}
    assert alias.headers["Content-Type"].startswith("application/json")


@pytest.mark.django_db
def test_health_ready_has_no_health_ready_alias() -> None:
    resp = APIClient().get("/health/ready")
    assert resp.status_code == 404


@pytest.mark.django_db
def test_health_ready_ok() -> None:
    resp = APIClient().get("/api/v1/health/ready")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


@pytest.mark.django_db
def test_health_ready_503_when_migrations_pending(monkeypatch: pytest.MonkeyPatch) -> None:
    from apps.core import views as core_views

    monkeypatch.setattr(core_views, "_migrations_ok", lambda: False)
    resp = APIClient().get("/api/v1/health/ready")
    assert resp.status_code == 503
    assert resp.json() == {"status": "unavailable"}


@pytest.mark.django_db
def test_health_ready_503_when_db_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    from apps.core import views as core_views

    monkeypatch.setattr(core_views, "_db_ok", lambda: False)
    resp = APIClient().get("/api/v1/health/ready")
    assert resp.status_code == 503
    assert resp.json() == {"status": "unavailable"}


@pytest.mark.django_db
def test_error_envelope_unauthenticated() -> None:
    # No non-health endpoints in Phase 0; use a 404 through DRF routing via bad path under api
    resp = APIClient().get("/api/v1/does-not-exist/")
    assert resp.status_code == 404
    body = resp.json()
    assert "error" in body
    assert body["error"]["code"] == "not_found"
    assert "request_id" in body["error"]


@pytest.mark.django_db
def test_request_id_reused_and_generated() -> None:
    client = APIClient()
    resp = client.get("/api/v1/health/live", HTTP_X_REQUEST_ID="test-req-123")
    assert resp["X-Request-ID"] == "test-req-123"
    resp2 = client.get("/api/v1/health/live", HTTP_X_REQUEST_ID="bad id with spaces!")
    assert resp2["X-Request-ID"] != "bad id with spaces!"
    assert len(resp2["X-Request-ID"]) == 36  # uuid4
