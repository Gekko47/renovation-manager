"""Phase 4 media pipeline tests (S11-S14, S05, quota/purge/stale/links)."""

import hashlib
import io
import uuid
from datetime import timedelta
from typing import Any
from unittest import mock

import pytest
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.test import override_settings
from django.utils import timezone
from PIL import Image

from apps.accounts.tests.helpers import csrf_token, post
from apps.audit.models import AuditEvent
from apps.media import services
from apps.media.models import AssetLink, MediaAsset
from apps.media.scan import ScannerUnavailable
from apps.media.storage import get_media_storage
from apps.media.tests.helpers import (
    asset_url,
    assets_url,
    make_eicar_png_bytes,
    make_jpeg_bytes,
    make_pdf_bytes,
    make_png_bytes,
    make_rgba_png_bytes,
    upload,
)
from apps.projects.models import Role
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user, patch
from apps.requirements.tests.helpers import make_requirement, make_room


@pytest.fixture(autouse=True)
def _clear_cache() -> Any:
    cache.clear()
    yield
    cache.clear()


def _setup(email: str = "owner@example.com") -> tuple[Any, Any, Any]:
    owner = make_user(email)
    project = make_project(owner)
    return owner, project, client_for(owner)


@pytest.mark.django_db
def test_upload_png_processed_ready_and_served(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup()
        resp = upload(client, project.id, make_png_bytes(), kind="photo", label="Kitchen wall")
        assert resp.status_code == 202, resp.content
        body = resp.json()
        assert body["status"] == "ready"
        assert body["content_type"] == "image/jpeg"  # re-encoded (no alpha)
        assert body["width"] == 8 and body["height"] == 6
        assert "storage_key" not in body and "sha256" not in body
        assert "original_filename" not in body
        asset = MediaAsset.objects.get(id=body["id"])
        assert asset.storage_key.startswith(f"assets/{asset.id.hex[:2]}/{asset.id}/")
        assert asset.display_key and asset.thumb_key
        storage = get_media_storage()
        assert storage.exists(asset.storage_key)
        with storage.open(asset.storage_key, "rb") as handle:
            data = handle.read()
        assert hashlib.sha256(data).hexdigest() == asset.sha256
        assert asset.size_bytes == len(data)
        # Content serving: headers + ETag + 304.
        content = client.get(asset_url(project.id, asset.id) + "content/?variant=thumb")
        assert content.status_code == 200
        assert content["Content-Type"] == "image/jpeg"
        assert content["X-Content-Type-Options"] == "nosniff"
        assert "sandbox" in content["Content-Security-Policy"]
        assert content["Cache-Control"] == "private, no-cache"
        assert content["ETag"] == f'"{asset.sha256}-thumb"'
        not_modified = client.get(
            asset_url(project.id, asset.id) + "content/?variant=thumb",
            HTTP_IF_NONE_MATCH=f'"{asset.sha256}-thumb"',
        )
        assert not_modified.status_code == 304
        assert AuditEvent.objects.filter(event_type="asset.uploaded").exists()


@pytest.mark.django_db
def test_upload_rgba_png_stays_png(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("rgba@example.com")
        resp = upload(client, project.id, make_rgba_png_bytes(), kind="photo", label="Alpha")
        assert resp.status_code == 202
        assert resp.json()["content_type"] == "image/png"


@pytest.mark.django_db
def test_upload_pdf_ready_no_variants_and_attachment(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("pdf@example.com")
        resp = upload(
            client,
            project.id,
            make_pdf_bytes(),
            kind="quotation",
            label="Quote 1",
            filename="quote.pdf",
        )
        assert resp.status_code == 202, resp.content
        body = resp.json()
        assert body["status"] == "ready" and body["content_type"] == "application/pdf"
        assert body["width"] is None
        asset = MediaAsset.objects.get(id=body["id"])
        assert asset.storage_key.endswith("original.pdf")
        assert not asset.display_key and not asset.thumb_key
        content = client.get(asset_url(project.id, asset.id) + "content/")
        assert content.status_code == 200
        assert "attachment" in content["Content-Disposition"]
        assert "quote-1.pdf" in content["Content-Disposition"]
        thumb = client.get(asset_url(project.id, asset.id) + "content/?variant=thumb")
        assert thumb.status_code == 404


@pytest.mark.django_db
def test_s11_oversize_rejected_413_no_row(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path), UPLOAD_MAX_BYTES=100):
        _owner, project, client = _setup("big@example.com")
        resp = upload(client, project.id, make_png_bytes(50, 50), kind="photo", label="Big")
        assert resp.status_code == 413
        assert MediaAsset.objects.count() == 0


@pytest.mark.django_db
def test_s11_svg_and_heic_and_spoofed_rejected_415(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("svg@example.com")
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
        resp = upload(client, project.id, svg, kind="photo", label="Svg", filename="x.svg")
        assert resp.status_code == 415
        heic = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00heic"
        resp = upload(client, project.id, heic, kind="photo", label="Heic", filename="x.heic")
        assert resp.status_code == 415
        # Spoofed: PNG bytes named .exe with pdf content-type still detected as PNG.
        resp = upload(
            client, project.id, make_png_bytes(), kind="photo", label="Spoof", filename="evil.exe"
        )
        assert resp.status_code == 202
        assert MediaAsset.objects.count() == 1


@pytest.mark.django_db
def test_s11_kind_mismatch_and_schedule_export_400(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("kind@example.com")
        resp = upload(
            client, project.id, make_pdf_bytes(), kind="photo", label="PdfAsPhoto", filename="q.pdf"
        )
        assert resp.status_code == 400
        resp = upload(client, project.id, make_png_bytes(), kind="schedule_export", label="Sys")
        assert resp.status_code == 400


@pytest.mark.django_db
def test_s11_malformed_image_400(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("bad@example.com")
        resp = upload(
            client,
            project.id,
            b"\xff\xd8\xffnot-a-jpeg",
            kind="photo",
            label="Bad",
            filename="x.jpg",
        )
        assert resp.status_code == 400


@pytest.mark.django_db
def test_s11_pixel_bomb_rejected(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path), UPLOAD_MAX_PIXELS=100):
        _owner, project, client = _setup("bomb@example.com")
        resp = upload(client, project.id, make_png_bytes(50, 50), kind="photo", label="Bomb")
        assert resp.status_code == 400


@pytest.mark.django_db
def test_s12_eicar_rejected_bytes_removed(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("eicar@example.com")
        resp = upload(client, project.id, make_eicar_png_bytes(), kind="photo", label="Eicar")
        assert resp.status_code == 202
        asset = MediaAsset.objects.get(id=resp.json()["id"])
        assert asset.status == "rejected" and asset.reject_reason == "malware"
        assert not asset.storage_key
        # Quarantine bytes removed: quarantine keys are random UUIDs (never
        # asset.id), so assert no files remain anywhere under the media root.
        # This fails if infected bytes remain in quarantine or assets/.
        assert not [p for p in tmp_path.rglob("*") if p.is_file()]
        content = client.get(asset_url(project.id, asset.id) + "content/")
        assert content.status_code == 404


@pytest.mark.django_db
def test_s12_scanner_outage_fail_closed(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("outage@example.com")
        with mock.patch(
            "apps.media.services.get_scanner",
            side_effect=ScannerUnavailable("down"),
        ):
            resp = upload(client, project.id, make_png_bytes(), kind="photo", label="Outage")
        # Eager task retries exhaust -> rejected(scan_unavailable), never ready.
        asset = MediaAsset.objects.get(id=resp.json()["id"])
        assert asset.status == "rejected"
        assert asset.reject_reason == "scan_unavailable"
        content = client.get(asset_url(project.id, asset.id) + "content/")
        assert content.status_code == 404


@pytest.mark.django_db
def test_s13_exif_gps_stripped(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("exif@example.com")
        resp = upload(
            client,
            project.id,
            make_jpeg_bytes(exif=True),
            kind="photo",
            label="Exif",
            filename="x.jpg",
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


@pytest.mark.django_db
def test_s14_traversal_and_unknown_ids_never_bytes(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("trav@example.com")
        resp = upload(client, project.id, make_png_bytes(), kind="photo", label="Safe")
        asset_id = resp.json()["id"]
        for guess in (str(uuid.uuid4()), "..%2f..%2fetc", "quarantine"):
            r = client.get(f"/api/v1/projects/{project.id}/assets/{guess}/content/")
            assert r.status_code in (404, 400), (guess, r.status_code)
        # Cross-project id under this project -> 404.
        other_owner = make_user("other@example.com")
        other_project = make_project(other_owner)
        r = client.get(f"/api/v1/projects/{other_project.id}/assets/{asset_id}/content/")
        assert r.status_code == 404


@pytest.mark.django_db
def test_s05_external_shared_only_and_link_visibility(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        owner, project, client = _setup("s05@example.com")
        builder = make_user("builder@example.com", can_create=False)
        add_member(project, builder, Role.BUILDER)
        builder_client = client_for(builder)
        room = make_room(project)
        # Internal asset: invisible to builder.
        internal = upload(client, project.id, make_png_bytes(), kind="photo", label="Internal")
        internal_id = internal.json()["id"]
        assert builder_client.get(asset_url(project.id, internal_id)).status_code == 404
        assert (
            builder_client.get(asset_url(project.id, internal_id) + "content/").status_code == 404
        )
        # Shared + linked to a visible room: visible.
        shared = upload(
            client,
            project.id,
            make_png_bytes(),
            kind="photo",
            label="Shared",
            visibility="shared",
            link_type="room",
            link_id=str(room.id),
        )
        shared_id = shared.json()["id"]
        assert builder_client.get(asset_url(project.id, shared_id)).status_code == 200
        assert builder_client.get(asset_url(project.id, shared_id) + "content/").status_code == 200
        # Shared but linked only to a non-external-visible requirement: 404.
        req = make_requirement(project, name="DraftReq", status="researching")
        hidden = upload(
            client,
            project.id,
            make_png_bytes(),
            kind="photo",
            label="Hidden",
            visibility="shared",
            link_type="requirement",
            link_id=str(req.id),
        )
        hidden_id = hidden.json()["id"]
        assert builder_client.get(asset_url(project.id, hidden_id)).status_code == 404
        # Approved requirement becomes visible.
        req.status = "approved"
        req.save(update_fields=["status"])
        assert builder_client.get(asset_url(project.id, hidden_id)).status_code == 200


@pytest.mark.django_db
def test_m2_external_cannot_see_assets_of_archived_project(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        owner, project, client = _setup("m2arch@example.com")
        builder = make_user("m2builder@example.com", can_create=False)
        add_member(project, builder, Role.BUILDER)
        builder_client = client_for(builder)
        room = make_room(project)
        shared = upload(
            client,
            project.id,
            make_png_bytes(),
            kind="photo",
            label="SharedArch",
            visibility="shared",
            link_type="room",
            link_id=str(room.id),
        )
        shared_id = shared.json()["id"]
        # Visible to the external member while the project is active.
        assert builder_client.get(asset_url(project.id, shared_id)).status_code == 200
        assert builder_client.get(asset_url(project.id, shared_id) + "content/").status_code == 200
        # Archive the project: external members lose all asset visibility.
        project.status = "archived"
        project.save(update_fields=["status"])
        assert builder_client.get(asset_url(project.id, shared_id)).status_code == 404
        assert builder_client.get(asset_url(project.id, shared_id) + "content/").status_code == 404
        assert builder_client.get(assets_url(project.id)).json()["count"] == 0
        # Internal owner still retrieves and downloads per scoping.
        assert client.get(asset_url(project.id, shared_id)).status_code == 200
        assert client.get(asset_url(project.id, shared_id) + "content/").status_code == 200


@pytest.mark.django_db
def test_quota_413(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path), PROJECT_UPLOAD_QUOTA_BYTES=10):
        _owner, project, client = _setup("quota@example.com")
        resp = upload(client, project.id, make_png_bytes(), kind="photo", label="Quota")
        assert resp.status_code == 413
        assert MediaAsset.objects.count() == 0


@pytest.mark.django_db
def test_share_unshare_idempotent_audited(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("share@example.com")
        resp = upload(client, project.id, make_png_bytes(), kind="photo", label="ShareMe")
        asset_id = resp.json()["id"]
        url = asset_url(project.id, asset_id)
        assert post(client, url + "share/", {}).json()["visibility"] == "shared"
        assert post(client, url + "share/", {}).json()["visibility"] == "shared"
        assert AuditEvent.objects.filter(event_type="asset.shared").count() == 1
        assert post(client, url + "unshare/", {}).json()["visibility"] == "internal"
        assert AuditEvent.objects.filter(event_type="asset.unshared").count() == 1


@pytest.mark.django_db
def test_patch_label_caption_only(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("patch@example.com")
        resp = upload(client, project.id, make_png_bytes(), kind="photo", label="Old")
        asset_id = resp.json()["id"]
        patched = patch(
            client,
            asset_url(project.id, asset_id),
            {"label": "New", "caption": "Cap", "status": "deleted", "visibility": "shared"},
            format="json",
        )
        assert patched.status_code == 200
        body = patched.json()
        assert body["label"] == "New" and body["caption"] == "Cap"
        assert body["status"] == "ready" and body["visibility"] == "internal"


@pytest.mark.django_db
def test_link_unlink_cover_and_cross_project(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("link@example.com")
        room = make_room(project)
        other_owner = make_user("linkother@example.com")
        other_project = make_project(other_owner)
        other_room = make_room(other_project, name="OtherRoom")
        resp = upload(client, project.id, make_png_bytes(), kind="photo", label="Linked")
        asset_id = resp.json()["id"]
        url = asset_url(project.id, asset_id)
        # Cross-project target -> 400.
        bad = post(client, url + "links/", {"target_type": "room", "target_id": str(other_room.id)})
        assert bad.status_code == 400
        # Unregistered target type -> 400 (serializer choice allows enum, service rejects).
        bad2 = post(client, url + "links/", {"target_type": "supplier", "target_id": str(room.id)})
        assert bad2.status_code == 400
        link_payload: dict[str, Any] = {
            "target_type": "room",
            "target_id": str(room.id),
            "is_cover": True,
        }
        ok = client.post(
            url + "links/",
            link_payload,
            HTTP_X_CSRFTOKEN=csrf_token(client),
            format="json",
        )
        assert ok.status_code == 201, ok.content
        link_id = ok.json()["id"]
        # Duplicate -> 409.
        dup = post(client, url + "links/", {"target_type": "room", "target_id": str(room.id)})
        assert dup.status_code == 409
        # Second cover asset steals cover (partial unique maintained by service).
        resp2 = upload(client, project.id, make_png_bytes(), kind="photo", label="Cover2")
        asset2_id = resp2.json()["id"]
        client.post(
            asset_url(project.id, asset2_id) + "links/",
            link_payload,
            HTTP_X_CSRFTOKEN=csrf_token(client),
            format="json",
        )
        assert (
            AssetLink.objects.filter(
                project=project, target_type="room", target_id=room.id, is_cover=True
            ).count()
            == 1
        )
        # Unlink.
        deleted = client.delete(url + f"links/{link_id}/", HTTP_X_CSRFTOKEN=csrf_token(client))
        assert deleted.status_code == 204
        assert not AssetLink.objects.filter(id=link_id).exists()


@pytest.mark.django_db
def test_soft_delete_and_purge_bytes_only(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("purge@example.com")
        resp = upload(client, project.id, make_png_bytes(), kind="photo", label="Del")
        asset_id = resp.json()["id"]
        asset = MediaAsset.objects.get(id=asset_id)
        storage = get_media_storage()
        assert storage.exists(asset.storage_key)
        deleted = client.delete(
            asset_url(project.id, asset_id), HTTP_X_CSRFTOKEN=csrf_token(client)
        )
        assert deleted.status_code == 204
        asset.refresh_from_db()
        assert asset.status == "deleted" and asset.purge_after is not None
        assert client.get(asset_url(project.id, asset_id)).status_code == 404
        # Not yet due: purge keeps bytes.
        assert services.purge_deleted_assets() == 0
        assert storage.exists(asset.storage_key)
        MediaAsset.objects.filter(id=asset_id).update(
            purge_after=timezone.now() - timedelta(days=1)
        )
        assert services.purge_deleted_assets() == 1
        asset.refresh_from_db()
        assert asset.status == "deleted"  # row stays, bytes gone
        assert not asset.storage_key
        assert not storage.exists(f"assets/{asset.id.hex[:2]}/{asset.id}/original.jpg")
        assert AuditEvent.objects.filter(event_type="asset.purged").exists()


@pytest.mark.django_db
def test_stale_pending_rejected(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        owner, project, _client = _setup("stale@example.com")
        storage = get_media_storage()
        storage.save(
            "quarantine/stale1",
            ContentFile(make_png_bytes()),
        )
        asset = MediaAsset.objects.create(
            project=project,
            kind="photo",
            label="Stale",
            content_type="image/png",
            size_bytes=10,
            status="pending_scan",
            storage_key="quarantine/stale1",
            uploaded_by=owner,
        )
        MediaAsset.objects.filter(id=asset.id).update(created_at=timezone.now() - timedelta(days=2))
        assert services.reject_stale_pending_assets() == 1
        asset.refresh_from_db()
        assert asset.status == "rejected" and asset.reject_reason == "stale_pending"
        assert not storage.exists("quarantine/stale1")


@pytest.mark.django_db
def test_process_asset_idempotent_noop_on_ready(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("idem@example.com")
        resp = upload(client, project.id, make_png_bytes(), kind="photo", label="Idem")
        asset = MediaAsset.objects.get(id=resp.json()["id"])
        assert asset.status == "ready"
        services.process_asset(asset.id)
        asset.refresh_from_db()
        assert asset.status == "ready"


@pytest.mark.django_db
def test_archived_project_upload_409(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("arch@example.com")
        project.status = "archived"
        project.save(update_fields=["status"])
        resp = upload(client, project.id, make_png_bytes(), kind="photo", label="Arch")
        assert resp.status_code == 409


@pytest.mark.django_db
def test_list_filter_and_no_internal_fields_leak(tmp_path: Any) -> None:
    with override_settings(MEDIA_ROOT=str(tmp_path)):
        _owner, project, client = _setup("list@example.com")
        upload(client, project.id, make_png_bytes(), kind="photo", label="One")
        upload(
            client, project.id, make_pdf_bytes(), kind="quotation", label="Two", filename="q.pdf"
        )
        resp = client.get(assets_url(project.id) + "?kind=photo")
        assert resp.status_code == 200
        results = resp.json()["results"]
        assert len(results) == 1 and results[0]["label"] == "One"
        for item in results:
            assert "storage_key" not in item and "sha256" not in item
