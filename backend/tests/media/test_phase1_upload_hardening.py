"""Phase 1B upload hardening, sandbox, scanner seam and serving headers (S28–S31)."""

from __future__ import annotations

import io
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest import mock

import pytest
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.test import override_settings
from PIL import Image

from apps.accounts.tests.helpers import csrf_token
from apps.audit.models import AuditEvent
from apps.exports.models import ScheduleRevision
from apps.exports.services import generate_revision_files
from apps.media import sandbox, scan
from apps.media.models import MediaAsset
from apps.media.sandbox_decode import apply_limits, decode_to_outputs
from apps.media.scan import (
    EICAR,
    EicarStubScanner,
    NoneScanner,
    ScannerUnavailable,
    ScanOutcome,
    get_scanner,
)
from apps.media.storage import get_media_storage
from apps.media.tests.helpers import (
    asset_url,
    make_animated_webp_bytes,
    make_jpeg_bytes,
    make_jpeg_with_trailing_archive_bytes,
    make_pdf_bytes,
    make_png_bytes,
    make_rgba_png_bytes,
    upload,
)
from apps.projects.tests.helpers import client_for, make_project, make_user


@pytest.fixture(autouse=True)
def _clear_cache() -> Any:
    cache.clear()
    yield
    cache.clear()


def _setup(email: str = "phase1@example.com") -> tuple[Any, Any, Any]:
    owner = make_user(email)
    project = make_project(owner)
    return owner, project, client_for(owner)


@pytest.mark.django_db
def test_s28_image_only_magic_allowlist_rejects_pdf_svg_heic_html_and_archives(
    tmp_path: Any,
) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("s28a@example.com")
        payloads = [
            (make_pdf_bytes(), "renamed.jpg", 415),
            (
                b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>',
                "x.svg",
                415,
            ),
            (b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00heic", "x.heic", 415),
            (b"<html><body><script>alert(1)</script></body></html>", "polyglot.jpg", 415),
            (b"PK\x03\x04archive-payload", "archive.png", 415),
            (b"Rar!\x1a\x07\x00", "archive.jpg", 415),
        ]
        for data, filename, expected in payloads:
            resp = upload(
                client,
                project.id,
                data,
                kind="photo",
                label="Hostile",
                filename=filename,
            )
            assert resp.status_code == expected, (filename, resp.status_code, resp.content)
        assert MediaAsset.objects.count() == 0


@pytest.mark.django_db
def test_s28_declared_detected_mismatch_missing_generic_and_spoofed_names(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("s28b@example.com")
        # Declared image/jpeg (from .jpg) but bytes are PNG -> mismatch rejected.
        resp = upload(
            client, project.id, make_png_bytes(), kind="photo", label="Mismatch", filename="x.jpg"
        )
        assert resp.status_code == 400
        # Missing/empty and generic octet-stream declared types rely on magic bytes.
        resp = upload(
            client,
            project.id,
            make_png_bytes(),
            kind="photo",
            label="Generic",
            filename="evil.exe",
            declared_type="application/octet-stream",
        )
        assert resp.status_code == 202, resp.content
        resp = upload(
            client,
            project.id,
            make_png_bytes(),
            kind="photo",
            label="Empty",
            filename="evil.exe",
            declared_type="",
        )
        assert resp.status_code == 202, resp.content
        # Common alias image/jpg normalises to image/jpeg.
        resp = upload(
            client,
            project.id,
            make_jpeg_bytes(),
            kind="photo",
            label="Alias",
            filename="pic.jpeg",
            declared_type="image/jpg",
        )
        assert resp.status_code == 202, resp.content


@pytest.mark.django_db
def test_s28_animated_webp_trailing_jpeg_and_truncated_rejected(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("s28c@example.com")
        animated = make_animated_webp_bytes()
        with Image.open(io.BytesIO(animated)) as img:
            assert int(getattr(img, "n_frames", 1) or 1) > 1
        resp = upload(
            client, project.id, animated, kind="photo", label="Anim", filename="anim.webp"
        )
        assert resp.status_code == 400
        resp = upload(
            client,
            project.id,
            make_jpeg_with_trailing_archive_bytes(),
            kind="photo",
            label="Trailing",
            filename="trailing.jpg",
        )
        assert resp.status_code == 400
        resp = upload(
            client,
            project.id,
            make_png_bytes()[:20],
            kind="photo",
            label="Truncated",
            filename="truncated.png",
        )
        assert resp.status_code == 400
        assert MediaAsset.objects.count() == 0


@pytest.mark.django_db
def test_s29_sandbox_decode_strips_exif_and_enforces_limits(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("s29@example.com")
        resp = upload(
            client,
            project.id,
            make_jpeg_bytes(exif=True),
            kind="photo",
            label="Exif",
            filename="exif.jpg",
        )
        assert resp.status_code == 202, resp.content
        asset = MediaAsset.objects.get(id=resp.json()["id"])
        assert asset.status == "ready"
        storage = get_media_storage()
        with storage.open(asset.storage_key, "rb") as handle:
            data = handle.read()
        assert b"TestCamera" not in data and b"TestModel" not in data
        with Image.open(io.BytesIO(data)) as img:
            exif = img.getexif()
            assert not exif.get(0x010F) and not exif.get(0x8825)

    # Limits are passed to the child environment and applied to resource.
    limits = sandbox.DecodeLimits(
        memory_mb=128, cpu_seconds=7, wall_timeout=2.5, max_pixels=123456, concurrency=1
    )
    env = sandbox.child_environment(limits)
    assert env["MEDIA_DECODE_MEMORY_MB"] == "128"
    assert env["MEDIA_DECODE_CPU_SECONDS"] == "7"
    assert env["MEDIA_MAX_PIXELS"] == "123456"
    assert "DJANGO_SECRET_KEY" not in env

    class _FakeResource:
        RLIMIT_AS = 1
        RLIMIT_CPU = 2

        def __init__(self) -> None:
            self.calls: list[tuple[int, tuple[int, int]]] = []

        def setrlimit(self, limit: int, values: tuple[int, int]) -> None:
            self.calls.append((limit, values))

    fake = _FakeResource()
    assert apply_limits(128, 7, fake) is True
    assert (fake.RLIMIT_AS, (128 * 1024 * 1024, 128 * 1024 * 1024)) in fake.calls
    assert (fake.RLIMIT_CPU, (7, 7)) in fake.calls


def test_s29_sandbox_timeout_failure_and_non_linux_guard() -> None:
    def _timeout_runner(*_args: Any, **_kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired("child", 0.01)

    with pytest.raises(sandbox.SandboxError):
        sandbox.decode_image(make_png_bytes(), runner=_timeout_runner)

    def _failing_runner(*_args: Any, **_kwargs: Any) -> Any:
        return SimpleNamespace(returncode=1, stdout="", stderr="")

    with pytest.raises(sandbox.SandboxError):
        sandbox.decode_image(make_png_bytes(), runner=_failing_runner)

    # Non-Linux/unsupported resource module is guarded, not fatal.
    assert apply_limits(64, 2, SimpleNamespace()) is False
    # Real child rejects malformed bytes and animated frames deterministically.
    with pytest.raises(sandbox.SandboxError):
        sandbox.decode_image(b"not-an-image")
    with pytest.raises(sandbox.SandboxError):
        sandbox.decode_image(make_animated_webp_bytes())


@pytest.mark.django_db
def test_s29_sandbox_failure_maps_to_invalid_image_rejection(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("s29b@example.com")
        with mock.patch(
            "apps.media.services.sandbox.decode_image",
            side_effect=sandbox.SandboxError("boom"),
        ):
            resp = upload(client, project.id, make_png_bytes(), kind="photo", label="Fail")
        asset = MediaAsset.objects.get(id=resp.json()["id"])
        assert asset.status == "rejected"
        assert asset.reject_reason == "invalid_image"
        assert not asset.storage_key


@pytest.mark.django_db
def test_s30_media_and_exports_serving_headers_and_304(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        owner, project, client = _setup("s30@example.com")
        resp = upload(client, project.id, make_png_bytes(), kind="photo", label="Headers")
        asset_id = resp.json()["id"]
        content = client.get(asset_url(project.id, asset_id) + "content/")
        assert content.status_code == 200
        assert content["Content-Type"] == "image/jpeg"
        assert content["X-Content-Type-Options"] == "nosniff"
        assert content["Content-Security-Policy"] == "sandbox; default-src 'none'"
        assert content["Cross-Origin-Resource-Policy"] == "same-origin"
        assert content["Cache-Control"] == "private, no-cache"
        assert content["Content-Disposition"].startswith("inline")
        attachment = client.get(asset_url(project.id, asset_id) + "content/?download=1")
        assert attachment["Content-Disposition"].startswith("attachment")
        asset = MediaAsset.objects.get(id=asset_id)
        cached = client.get(
            asset_url(project.id, asset_id) + "content/",
            HTTP_IF_NONE_MATCH=f'"{asset.sha256}-original"',
        )
        assert cached.status_code == 304
        assert cached["Cross-Origin-Resource-Policy"] == "same-origin"
        assert cached["X-Content-Type-Options"] == "nosniff"
        assert cached["Content-Security-Policy"] == "sandbox; default-src 'none'"
        assert "Content-Disposition" in cached
        # A browser tab that already has the picture asks like this (was a 500).
        in_a_tab = client.get(
            asset_url(project.id, asset_id) + "content/",
            HTTP_IF_NONE_MATCH=f'"{asset.sha256}-original"',
            HTTP_ACCEPT="text/html,application/xhtml+xml,image/webp,*/*;q=0.8",
        )
        assert (in_a_tab.status_code, in_a_tab.content) == (304, b"")
        assert in_a_tab["ETag"] == f'"{asset.sha256}-original"'

        # Never serve HTML/SVG stored content types (legacy rows included).
        for bad_type, key in (
            ("text/html", "legacy/evil.html"),
            ("image/svg+xml", "legacy/evil.svg"),
        ):
            bad = MediaAsset.objects.create(
                project=project,
                kind="other",
                label="Bad",
                content_type=bad_type,
                size_bytes=10,
                sha256="d" * 64,
                status="ready",
                storage_key=key,
                uploaded_by=owner,
            )
            get_media_storage().save(key, ContentFile(b"<script>alert(1)</script>"))
            assert client.get(asset_url(project.id, bad.id) + "content/").status_code == 404

        # Exports: revision CSV and report responses carry the same safe headers.
        issue = client.post(
            f"/api/v1/projects/{project.id}/schedule-revisions/",
            {"title": "S30 revision"},
            HTTP_X_CSRFTOKEN=csrf_token(client),
            HTTP_IDEMPOTENCY_KEY="s30-key",
            format="json",
        )
        assert issue.status_code == 201, issue.content
        revision = ScheduleRevision.objects.get(id=issue.json()["id"])
        generate_revision_files(str(revision.id))
        csv_resp = client.get(
            f"/api/v1/projects/{project.id}/schedule-revisions/{revision.id}/csv/"
        )
        assert csv_resp.status_code == 200
        for name, response in (
            ("revision-csv", csv_resp),
            ("report", client.get(f"/api/v1/projects/{project.id}/reports/requirements.csv")),
        ):
            assert response["X-Content-Type-Options"] == "nosniff", name
            assert response["Content-Security-Policy"] == "sandbox; default-src 'none'", name
            assert response["Cross-Origin-Resource-Policy"] == "same-origin", name
            assert response["Cache-Control"] == "private, no-cache", name
            assert "attachment" in response["Content-Disposition"], name


@pytest.mark.django_db
def test_s31_explicit_none_mode_records_and_still_validates(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path), SCAN_BACKEND="none"):
        owner, project, client = _setup("s31a@example.com")
        resp = upload(client, project.id, make_png_bytes(), kind="photo", label="NoScan")
        assert resp.status_code == 202, resp.content
        body = resp.json()
        assert body["status"] == "ready"
        assert body["scan_backend"] == "none"
        asset = MediaAsset.objects.get(id=body["id"])
        assert asset.scan_backend == "none"
        event = AuditEvent.objects.filter(event_type="asset.uploaded", target_id=asset.id).first()
        assert event is not None and event.metadata["scan_backend"] == "none"
        # Mandatory validation still rejects non-images/malformed files.
        assert (
            upload(
                client, project.id, make_pdf_bytes(), kind="photo", label="Pdf", filename="x.pdf"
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
    with override_settings(MEDIA_ROOT=str(tmp_path), SCAN_BACKEND="none"):
        assert isinstance(get_scanner(), NoneScanner)
        assert NoneScanner().scan_bytes(make_png_bytes()) is ScanOutcome.CLEAN
        assert EicarStubScanner().scan_bytes(EICAR) is ScanOutcome.INFECTED


@pytest.mark.django_db
def test_s31_clamav_outage_fails_closed_without_silent_fallback(tmp_path: Any) -> None:
    with override_settings(
        MEDIA_ROOT=str(tmp_path),
        SCAN_BACKEND="clamav",
        CLAMAV_HOST="scanner.invalid",
        CLAMAV_PORT=3310,
    ):
        owner, project, client = _setup("s31b@example.com")
        with mock.patch.object(
            scan.ClamAVScanner,
            "scan_stream",
            side_effect=ScannerUnavailable("clamav down"),
        ):
            resp = upload(client, project.id, make_png_bytes(), kind="photo", label="Outage")
        asset = MediaAsset.objects.get(id=resp.json()["id"])
        assert asset.status == "rejected"
        assert asset.reject_reason == "processing_failed"
        assert asset.scan_backend == "clamav"
        assert client.get(asset_url(project.id, asset.id) + "content/").status_code == 404
        assert not [p for p in Path(tmp_path).rglob("*") if p.is_file()]


def test_s31_unknown_backend_never_falls_back_to_none(monkeypatch: pytest.MonkeyPatch) -> None:
    with override_settings(SCAN_BACKEND="eicar_stub"):
        assert isinstance(get_scanner(), EicarStubScanner)
    with override_settings(SCAN_BACKEND="mystery"):
        with pytest.raises(ScannerUnavailable):
            get_scanner()
    with override_settings(SCAN_BACKEND="none"):
        scanner = get_scanner()
        assert isinstance(scanner, NoneScanner)
        out = io.BytesIO(make_rgba_png_bytes())
        assert scanner.scan_stream(out) is ScanOutcome.CLEAN


def test_s31_compose_ships_no_bundled_clamav_service_and_ci_job_is_optional() -> None:
    root = Path(__file__).resolve().parents[3]
    compose_text = (root / "compose.yaml").read_text()
    assert "clamav/clamav" not in compose_text
    assert 'profiles: ["scan"]' not in compose_text
    assert "clamavdb" not in compose_text
    ci = (root / ".github" / "workflows" / "ci.yml").read_text()
    assert "clamav-integration:" in ci
    assert "clamav/clamav:1.4.7" in ci


@pytest.mark.parametrize(
    ("mode", "size", "expected"),
    [
        ("RGB", (4000, 3000), (2048, 1536)),
        ("RGB", (3000, 4000), (1536, 2048)),
        ("RGB", (2048, 100), (2048, 100)),
        ("RGB", (640, 480), (640, 480)),
        ("RGBA", (4000, 1000), (2048, 512)),
        ("P", (4000, 1000), (2048, 512)),
        ("I;16", (4000, 1000), (2048, 512)),
    ],
)
def test_stored_original_is_at_most_2048_pixels(
    mode: str, size: tuple[int, int], expected: tuple[int, int]
) -> None:
    """Decision D10, ADR 0067: big photos are scaled down, small ones are not."""
    raw = io.BytesIO()
    Image.new(mode, size).save(raw, format="PNG")
    meta, original, display, thumb = decode_to_outputs(raw.getvalue(), max_pixels=50_000_000)
    assert (meta["width"], meta["height"]) == expected
    with Image.open(io.BytesIO(original)) as stored:
        assert stored.size == expected
    for data, longest in ((display, 1600), (thumb, 400)):
        with Image.open(io.BytesIO(data)) as variant:
            assert max(variant.size) == min(max(size), longest)
