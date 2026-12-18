"""Phase 4 media security tests: S05, S10, S11-S15, S21, S23 (plan 11.2)."""

import logging
import os
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from django.core.cache import cache
from django.test import override_settings

from apps.media.models import MediaAsset
from apps.media.scan import EICAR, ClamAVScanner, ScannerUnavailable
from apps.media.tests.helpers import (
    asset_url,
    make_eicar_png_bytes,
    make_jpeg_bytes,
    make_png_bytes,
    upload,
)
from apps.projects.models import Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user, set_revoked
from config.checks import production_checks


@pytest.fixture(autouse=True)
def _clear_cache() -> Any:
    cache.clear()
    yield
    cache.clear()


def _setup(email: str) -> tuple[Any, Any, Any]:
    owner = make_user(email)
    project = make_project(owner)
    return owner, project, client_for(owner)


@pytest.mark.django_db
def test_s11_oversize_malformed_and_wrong_type_rejected(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path), UPLOAD_MAX_BYTES=100):
        _o, project, client = _setup("s11a@example.com")
        assert (
            upload(
                client, project.id, make_png_bytes(40, 40), kind="photo", label="Big"
            ).status_code
            == 413
        )
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _o, project, client = _setup("s11b@example.com")
        assert (
            upload(
                client,
                project.id,
                b"<svg onload=alert(1)>",
                kind="photo",
                label="Svg",
                filename="x.svg",
            ).status_code
            == 415
        )
        assert (
            upload(
                client,
                project.id,
                b"\xff\xd8\xffgarbage",
                kind="photo",
                label="Bad",
                filename="x.jpg",
            ).status_code
            == 400
        )
        assert MediaAsset.objects.count() == 0


@pytest.mark.django_db
def test_s12_eicar_rejected_and_bytes_removed(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _o, project, client = _setup("s12a@example.com")
        resp = upload(client, project.id, make_eicar_png_bytes(), kind="photo", label="Eicar")
        asset = MediaAsset.objects.get(id=resp.json()["id"])
        assert asset.status == "rejected" and asset.reject_reason == "malware"
        assert not list(tmp_path.rglob("*")) or all(p.is_dir() for p in tmp_path.rglob("*"))


@pytest.mark.django_db
def test_s12_scanner_outage_fails_closed(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _o, project, client = _setup("s12b@example.com")
        with mock.patch("apps.media.services.get_scanner", side_effect=ScannerUnavailable("down")):
            resp = upload(client, project.id, make_png_bytes(), kind="photo", label="Outage")
        asset = MediaAsset.objects.get(id=resp.json()["id"])
        assert asset.status == "rejected" and asset.reject_reason == "scan_unavailable"
        assert client.get(asset_url(project.id, asset.id) + "content/").status_code == 404


@pytest.mark.django_db
def test_s13_exif_gps_stripped_and_bomb_rejected(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _o, project, client = _setup("s13a@example.com")
        resp = upload(
            client,
            project.id,
            make_jpeg_bytes(exif=True),
            kind="photo",
            label="Exif",
            filename="x.jpg",
        )
        assert resp.json()["status"] == "ready"
        asset = MediaAsset.objects.get(id=resp.json()["id"])
        from apps.media.storage import get_media_storage

        with get_media_storage().open(asset.storage_key, "rb") as handle:
            assert b"TestCamera" not in handle.read()
    with override_settings(MEDIA_ROOT=str(tmp_path), UPLOAD_MAX_PIXELS=100):
        _o, project, client = _setup("s13b@example.com")
        assert (
            upload(
                client, project.id, make_png_bytes(50, 50), kind="photo", label="Bomb"
            ).status_code
            == 400
        )


@pytest.mark.django_db
def test_s14_id_guessing_never_returns_bytes(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _o, project, client = _setup("s14@example.com")
        resp = upload(client, project.id, make_png_bytes(), kind="photo", label="Safe")
        asset_id = resp.json()["id"]
        for path in (
            f"/api/v1/projects/{project.id}/assets/00000000-0000-0000-0000-000000000000/content/",
            f"/api/v1/projects/{project.id}/assets/{asset_id}/content/?variant=../../etc/passwd",
            f"/api/v1/projects/{project.id}/assets/{asset_id}/content/?variant=original&download=1",
        ):
            r = client.get(path)
            if "download=1" in path:
                assert r.status_code == 200  # authorised owner download is fine
                assert "safe" in r["Content-Disposition"].lower()
            else:
                assert r.status_code in (400, 404)
                assert b"root:" not in r.content


@pytest.mark.django_db
def test_s05_external_shared_ready_only(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        owner, project, client = _setup("s05m@example.com")
        viewer = make_user("s05viewer@example.com", can_create=False)
        add_member(project, viewer, Role.VIEWER)
        viewer_client = client_for(viewer)
        internal = upload(client, project.id, make_png_bytes(), kind="photo", label="Internal")
        assert viewer_client.get(asset_url(project.id, internal.json()["id"])).status_code == 404
        shared = upload(
            client, project.id, make_png_bytes(), kind="photo", label="Shared", visibility="shared"
        )
        sid = shared.json()["id"]
        assert viewer_client.get(asset_url(project.id, sid)).status_code == 200
        assert viewer_client.get(asset_url(project.id, sid) + "content/").status_code == 200
        # Pending (unprocessed) shared asset is not served to external.
        pending = MediaAsset.objects.create(
            project=project,
            kind="photo",
            label="Pending",
            content_type="image/png",
            status="pending_scan",
            visibility="shared",
            uploaded_by=owner,
            storage_key="quarantine/x",
        )
        assert viewer_client.get(asset_url(project.id, pending.id) + "content/").status_code == 404


@pytest.mark.django_db
def test_s10_revoke_denies_next_content_request(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        owner, project, client = _setup("s10m@example.com")
        builder = make_user("s10builder@example.com", can_create=False)
        membership = add_member(project, builder, Role.BUILDER)
        builder_client = client_for(builder)
        shared = upload(
            client, project.id, make_png_bytes(), kind="photo", label="Shared", visibility="shared"
        )
        url = asset_url(project.id, shared.json()["id"]) + "content/"
        assert builder_client.get(url).status_code == 200
        set_revoked(membership, owner)
        assert builder_client.get(url).status_code == 404


@pytest.mark.django_db
def test_s15_user_text_is_inert(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _o, project, client = _setup("s15m@example.com")
        payload = "<script>alert(1)</script>"
        resp = upload(
            client, project.id, make_png_bytes(), kind="photo", label=payload, caption=payload
        )
        assert resp.status_code == 202
        assert resp.json()["label"] == payload  # stored/returned as inert text
        assert resp["Content-Type"].startswith("application/json")
        content = client.get(asset_url(project.id, resp.json()["id"]) + "content/")
        assert content["Content-Security-Policy"] == "sandbox; default-src 'none'"
        assert content["Cross-Origin-Resource-Policy"] == "same-origin"
        assert "inline" in content["Content-Disposition"]


@pytest.mark.django_db
def test_s21_original_filename_not_in_response_or_logs(tmp_path: Any, caplog: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _o, project, client = _setup("s21m@example.com")
        with caplog.at_level(logging.INFO):
            resp = upload(
                client,
                project.id,
                make_png_bytes(),
                kind="photo",
                label="Normal",
                filename="top-secret-name.png",
            )
        assert resp.status_code == 202
        assert b"top-secret-name" not in resp.content
        assert "top-secret-name" not in caplog.text
        assert "storage_key" not in resp.json()


def _prod_overrides(tmp_path: Any, **extra: Any) -> Any:
    base: dict[str, Any] = {
        "APP_ENV": "production",
        "DEBUG": False,
        "SECRET_KEY": "x" * 60,
        "ALLOWED_HOSTS": ["example.com"],
        "PUBLIC_APP_URL": "https://example.com",
        "DATABASE_URL": "postgres://u:p@db:5432/app",
        "REDIS_URL": "redis://redis:6379/0",
        "CSRF_TRUSTED_ORIGINS": ["https://example.com"],
        "SESSION_COOKIE_SECURE": True,
        "CSRF_COOKIE_SECURE": True,
        "MEDIA_ROOT": str(tmp_path),
        "SCAN_BACKEND": "none",
    }
    base.update(extra)
    return override_settings(**base)


def test_s23_production_checks_refuse_stub_and_missing_marker(tmp_path: Any) -> None:
    with _prod_overrides(tmp_path, SCAN_BACKEND="eicar_stub"):
        ids = {e.id for e in production_checks()}
        assert "core.E010" in ids and "core.E011" in ids
    (tmp_path / ".renovation-media-ok").write_text("ok\n")
    with _prod_overrides(tmp_path):
        ids = {e.id for e in production_checks()}
        assert "core.E010" not in ids and "core.E011" not in ids
    with _prod_overrides(tmp_path, SCAN_BACKEND="clamav", CLAMAV_HOST="scanner.example.invalid"):
        ids = {e.id for e in production_checks()}
        assert "core.E010" not in ids and "core.E011" not in ids
    with _prod_overrides(tmp_path, SCAN_BACKEND="clamav"):
        ids = {e.id for e in production_checks()}
        assert "core.E011" in ids


@pytest.mark.django_db
def test_s23_health_ready_marker_production_only(tmp_path: Any) -> None:
    _o, _project, client = _setup("s23h@example.com")
    with override_settings(APP_ENV="production", MEDIA_ROOT=str(tmp_path)):
        assert client.get("/api/v1/health/ready/").status_code == 503
        Path(tmp_path, ".renovation-media-ok").write_text("ok\n")
        assert client.get("/api/v1/health/ready/").status_code == 200
    with override_settings(APP_ENV="development", MEDIA_ROOT=str(tmp_path / "empty")):
        assert client.get("/api/v1/health/ready/").status_code == 200


def _real_clamav_required() -> bool:
    """True when the environment mandates a live ClamAV scan (CI integration)."""
    if "REQUIRE_CLAMAV" in os.environ:
        return os.environ["REQUIRE_CLAMAV"].strip().lower() not in {"", "0", "false", "no"}
    ci = os.environ.get("CI", "").strip().lower() not in {"", "0", "false", "no"}
    return ci and os.environ.get("SCAN_BACKEND", "") == "clamav"


def _handle_clamav_unavailable(exc: ScannerUnavailable) -> None:
    if _real_clamav_required():
        pytest.fail(f"real ClamAV is required but unavailable: {exc}")
    pytest.skip("real ClamAV unavailable in this environment")


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        ({}, False),
        ({"CI": "true"}, False),
        ({"CI": "true", "SCAN_BACKEND": "clamav"}, True),
        ({"REQUIRE_CLAMAV": "1"}, True),
        ({"REQUIRE_CLAMAV": "0", "CI": "true", "SCAN_BACKEND": "clamav"}, False),
        ({"SCAN_BACKEND": "eicar_stub"}, False),
    ],
)
def test_s12_real_clamav_requirement_detection(
    monkeypatch: pytest.MonkeyPatch, env: dict[str, str], expected: bool
) -> None:
    for key in ("CI", "SCAN_BACKEND", "REQUIRE_CLAMAV"):
        monkeypatch.delenv(key, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    assert _real_clamav_required() is expected


def test_s12_clamav_unavailable_fails_when_required(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("CI", raising=False)
    monkeypatch.delenv("SCAN_BACKEND", raising=False)
    monkeypatch.setenv("REQUIRE_CLAMAV", "1")
    with pytest.raises(pytest.fail.Exception, match="real ClamAV is required"):
        _handle_clamav_unavailable(ScannerUnavailable("down"))
    monkeypatch.setenv("REQUIRE_CLAMAV", "0")
    with pytest.raises(pytest.skip.Exception):
        _handle_clamav_unavailable(ScannerUnavailable("down"))


@pytest.mark.integration
@pytest.mark.django_db
def test_s12_clamav_integration_eicar() -> None:
    scanner = ClamAVScanner(timeout=5)
    try:
        outcome = scanner.scan_bytes(EICAR)
    except ScannerUnavailable as exc:
        _handle_clamav_unavailable(exc)
    from apps.media.scan import ScanOutcome

    assert outcome is ScanOutcome.INFECTED
