import hashlib
import json
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import override_settings

from apps.media import services
from apps.media.models import MediaAsset
from apps.media.tests.helpers import make_png_bytes
from apps.projects.tests.helpers import make_project, make_user


def _make_ready_asset(owner: Any, project: Any, label: str = "Photo") -> MediaAsset:
    uploaded = SimpleUploadedFile("photo.png", make_png_bytes(), content_type="image/png")
    return services.upload_asset(owner, project, uploaded, {"kind": "photo", "label": label})


@pytest.mark.django_db
def test_verify_media_manifest_contents_and_deterministic_order(tmp_path: Any) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    with override_settings(MEDIA_ROOT=str(media_root)):
        owner = make_user("owner@example.com")
        project = make_project(owner)
        first = _make_ready_asset(owner, project, "First")
        second = _make_ready_asset(owner, project, "Second")
        manifest_one = tmp_path / "manifest-one.json"
        manifest_two = tmp_path / "manifest-two.json"
        call_command("verify_media", "--write-manifest", str(manifest_one))
        call_command("verify_media", "--write-manifest", str(manifest_two))

        payload = json.loads(manifest_one.read_text())
        assert payload["schema_version"] == 1
        assert payload["generated_at"].endswith("Z")
        assets = payload["assets"]
        assert len(assets) == 2
        by_id = {entry["id"]: entry for entry in assets}
        for asset in (first, second):
            asset.refresh_from_db()
            entry = by_id[str(asset.id)]
            assert entry["path"] == asset.storage_key
            assert not Path(entry["path"]).is_absolute()
            assert entry["size_bytes"] == asset.size_bytes
            assert entry["sha256"] == asset.sha256
            stored = media_root / asset.storage_key
            data = stored.read_bytes()
            assert hashlib.sha256(data).hexdigest() == entry["sha256"]
        second_payload = json.loads(manifest_two.read_text())
        assert second_payload["assets"] == payload["assets"]


@pytest.mark.django_db
def test_verify_media_refuses_manifest_inside_media_root(tmp_path: Any) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    with override_settings(MEDIA_ROOT=str(media_root)):
        with pytest.raises(CommandError, match="outside MEDIA_ROOT"):
            call_command("verify_media", "--write-manifest", str(media_root / "manifest.json"))
    assert not (media_root / "manifest.json").exists()


@pytest.mark.django_db
def test_verify_media_reports_missing_and_corrupt_bytes(tmp_path: Any) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    with override_settings(MEDIA_ROOT=str(media_root)):
        owner = make_user("owner@example.com")
        project = make_project(owner)
        asset = _make_ready_asset(owner, project)
        stored = media_root / asset.storage_key
        stored.write_bytes(b"corrupt")
        out = __import__("io").StringIO()
        with pytest.raises(CommandError, match="mismatches"):
            call_command("verify_media", stdout=out)
        assert "FAIL:" in out.getvalue()
        manifest = tmp_path / "manifest.json"
        with pytest.raises(CommandError, match="mismatches"):
            call_command("verify_media", "--write-manifest", str(manifest))
        assert not manifest.exists()
        stored.unlink()
        out = __import__("io").StringIO()
        with pytest.raises(CommandError, match="mismatches"):
            call_command("verify_media", stdout=out)
        assert "missing original" in out.getvalue()
        # Report-only mode never creates or deletes DB rows/files.
        assert MediaAsset.objects.filter(id=asset.id).exists()


@pytest.mark.django_db
def test_storage_check_passes_with_marker_and_probe_cleaned(tmp_path: Any) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    (media_root / ".renovation-media-ok").write_text("ok\n")
    out = __import__("io").StringIO()
    with override_settings(MEDIA_ROOT=str(media_root), MEDIA_MIN_FREE_MB=0):
        call_command("storage_check", stdout=out)
    text = out.getvalue()
    assert "OK: media marker present" in text
    assert "OK: MEDIA_ROOT writable" in text
    assert "OK: free space" in text
    assert "storage_check: OK" in text
    assert not list(media_root.glob(".storage-check-*"))


@pytest.mark.django_db
def test_storage_check_fails_on_missing_marker(tmp_path: Any) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    out = __import__("io").StringIO()
    with override_settings(MEDIA_ROOT=str(media_root), MEDIA_MIN_FREE_MB=0):
        with pytest.raises(CommandError, match="marker missing"):
            call_command("storage_check", stdout=out)
    assert "FAIL: media marker missing" in out.getvalue()


@pytest.mark.django_db
def test_storage_check_fails_when_not_writable(tmp_path: Any) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    (media_root / ".renovation-media-ok").write_text("ok\n")

    class UnwritableStorage:
        location = str(media_root)

        def exists(self, name: str) -> bool:
            return name == ".renovation-media-ok"

        def open(self, name: str, mode: str = "rb") -> Any:
            raise OSError("read-only filesystem")

        def delete(self, name: str) -> None:
            raise AssertionError("no probe file should exist")

    with override_settings(MEDIA_ROOT=str(media_root), MEDIA_MIN_FREE_MB=0):
        with mock.patch(
            "apps.media.management.commands.storage_check.get_media_storage",
            return_value=UnwritableStorage(),
        ):
            with pytest.raises(CommandError, match="not writable"):
                call_command("storage_check")


@pytest.mark.django_db
def test_storage_check_fails_below_free_space_threshold(tmp_path: Any) -> None:
    media_root = tmp_path / "media"
    media_root.mkdir()
    (media_root / ".renovation-media-ok").write_text("ok\n")
    out = __import__("io").StringIO()
    with override_settings(MEDIA_ROOT=str(media_root), MEDIA_MIN_FREE_MB=10**9):
        with pytest.raises(CommandError, match="MEDIA_MIN_FREE_MB"):
            call_command("storage_check", stdout=out)
    assert "FAIL: free space" in out.getvalue()
