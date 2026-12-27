import hashlib
import json
from pathlib import Path
from typing import Any, cast

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connection
from django.db.migrations.recorder import MigrationRecorder

from apps.accounts.models import User
from apps.accounts.tests.helpers import PASSWORD
from apps.media.models import MediaAsset
from apps.projects.tests.helpers import make_project, make_user


def _write_summary(path: Path) -> dict[str, Any]:
    call_command("verify_restore", "--write-summary", str(path))
    return cast(dict[str, Any], json.loads(path.read_text()))


def _write_manifest(path: Path, assets: list[dict[str, Any]]) -> None:
    path.write_text(
        json.dumps({"schema_version": 1, "generated_at": "2026-01-01T00:00:00Z", "assets": assets})
    )


@pytest.mark.django_db
def test_write_summary_format_keys_and_sorted_counts(tmp_path: Any) -> None:
    user = User.objects.create_user(
        email="count@example.com", display_name="Count", password=PASSWORD
    )
    summary_path = tmp_path / "summary.json"
    data = _write_summary(summary_path)
    assert data["schema_version"] == 1
    assert data["generated_at"].endswith("Z")
    counts = data["counts"]
    assert counts["accounts.User"] == 1
    assert counts["otp_totp.TOTPDevice"] == 0
    assert counts["otp_static.StaticDevice"] == 0
    assert counts["otp_static.StaticToken"] == 0
    assert counts["media.MediaAsset"] == 0
    assert counts["projects.Project"] == 0
    assert "auth.Permission" not in counts
    assert "sessions.Session" not in counts
    assert "contenttypes.ContentType" not in counts
    assert list(counts) == sorted(counts)
    assert user.email == "count@example.com"


@pytest.mark.django_db
def test_verify_restore_passes_for_matching_summary(tmp_path: Any) -> None:
    owner = make_user("owner@example.com")
    make_project(owner)
    summary_path = tmp_path / "summary.json"
    _write_summary(summary_path)
    out = __import__("io").StringIO()
    call_command("verify_restore", "--summary", str(summary_path), stdout=out)
    text = out.getvalue()
    assert "verify_restore: PASS" in text
    assert "media verification skipped" in text


@pytest.mark.django_db
def test_verify_restore_fails_on_row_count_mismatch_and_missing_keys(tmp_path: Any) -> None:
    owner = make_user("owner@example.com")
    make_project(owner)
    summary_path = tmp_path / "summary.json"
    data = _write_summary(summary_path)
    data["counts"]["accounts.User"] += 1
    summary_path.write_text(json.dumps(data))
    with pytest.raises(CommandError, match="verify_restore failed"):
        call_command("verify_restore", "--summary", str(summary_path))

    data = _write_summary(summary_path)
    removed_key = sorted(data["counts"])[0]
    del data["counts"][removed_key]
    summary_path.write_text(json.dumps(data))
    with pytest.raises(CommandError, match="verify_restore failed"):
        call_command("verify_restore", "--summary", str(summary_path))

    data = _write_summary(summary_path)
    data["counts"]["not_a_model.Count"] = 1
    summary_path.write_text(json.dumps(data))
    with pytest.raises(CommandError, match="verify_restore failed"):
        call_command("verify_restore", "--summary", str(summary_path))


@pytest.mark.django_db
def test_verify_restore_fails_on_invalid_summary_input(tmp_path: Any) -> None:
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not json")
    with pytest.raises(CommandError, match="not valid JSON"):
        call_command("verify_restore", "--summary", str(bad_json))
    bad_schema = tmp_path / "schema.json"
    bad_schema.write_text(json.dumps({"schema_version": 2, "counts": {}}))
    with pytest.raises(CommandError, match="schema_version"):
        call_command("verify_restore", "--summary", str(bad_schema))
    with pytest.raises(CommandError, match="requires --summary"):
        call_command("verify_restore")
    summary = tmp_path / "summary.json"
    _write_summary(summary)
    with pytest.raises(CommandError, match="cannot be combined"):
        call_command("verify_restore", "--summary", str(summary), "--write-summary", str(summary))


@pytest.mark.django_db
def test_verify_restore_fails_when_migration_is_pending(tmp_path: Any) -> None:
    summary = tmp_path / "summary.json"
    _write_summary(summary)
    recorder = MigrationRecorder(connection)
    latest = recorder.migration_qs.order_by("-applied").first()
    assert latest is not None
    app_label = latest.app
    name = latest.name
    recorder.migration_qs.filter(app=app_label, name=name).delete()
    with pytest.raises(CommandError, match="verify_restore failed"):
        call_command("verify_restore", "--summary", str(summary))


@pytest.mark.django_db
def test_verify_restore_media_checks_pass_and_fail(tmp_path: Any) -> None:
    owner = make_user("owner@example.com")
    project = make_project(owner)
    asset = MediaAsset.objects.create(
        project=project,
        kind="photo",
        label="Demo",
        content_type="image/png",
        size_bytes=0,
        status="ready",
        uploaded_by=owner,
    )
    media_dir = tmp_path / "media"
    media_dir.mkdir()
    file_path = media_dir / "assets" / "aa" / "file.bin"
    file_path.parent.mkdir(parents=True)
    payload = b"demo-media-bytes"
    file_path.write_bytes(payload)
    manifest = tmp_path / "manifest.json"
    _write_manifest(
        manifest,
        [
            {
                "id": str(asset.id),
                "path": "assets/aa/file.bin",
                "size_bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        ],
    )
    summary = tmp_path / "summary.json"
    _write_summary(summary)
    out = __import__("io").StringIO()
    call_command(
        "verify_restore",
        "--summary",
        str(summary),
        "--manifest",
        str(manifest),
        "--media-dir",
        str(media_dir),
        stdout=out,
    )
    assert "verify_restore: PASS" in out.getvalue()
    assert "1 media files" in out.getvalue()

    # Corrupt bytes -> checksum/size mismatch.
    file_path.write_bytes(b"tampered-media-bytes")
    with pytest.raises(CommandError, match="verify_restore failed"):
        call_command(
            "verify_restore",
            "--summary",
            str(summary),
            "--manifest",
            str(manifest),
            "--media-dir",
            str(media_dir),
        )
    # Missing file.
    file_path.unlink()
    with pytest.raises(CommandError, match="verify_restore failed"):
        call_command(
            "verify_restore",
            "--summary",
            str(summary),
            "--manifest",
            str(manifest),
            "--media-dir",
            str(media_dir),
        )
    # Unsafe traversal path in manifest.
    _write_manifest(
        manifest,
        [
            {
                "id": str(asset.id),
                "path": "../outside.bin",
                "size_bytes": len(payload),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        ],
    )
    with pytest.raises(CommandError, match="verify_restore failed"):
        call_command(
            "verify_restore",
            "--summary",
            str(summary),
            "--manifest",
            str(manifest),
            "--media-dir",
            str(media_dir),
        )
    # media-dir without manifest is a usage error.
    with pytest.raises(CommandError, match="--media-dir requires --manifest"):
        call_command("verify_restore", "--summary", str(summary), "--media-dir", str(media_dir))


@pytest.mark.django_db
def test_verify_restore_manifest_without_media_dir_skips_media(tmp_path: Any) -> None:
    summary = tmp_path / "summary.json"
    _write_summary(summary)
    manifest = tmp_path / "manifest.json"
    _write_manifest(manifest, [])
    out = __import__("io").StringIO()
    call_command(
        "verify_restore",
        "--summary",
        str(summary),
        "--manifest",
        str(manifest),
        stdout=out,
    )
    assert "verify_restore: PASS" in out.getvalue()
    assert "media verification skipped (no --media-dir supplied)" in out.getvalue()


@pytest.mark.django_db
def test_summary_before_an_upgrade_leaves_out_tables_that_do_not_exist_yet(
    tmp_path: Any,
) -> None:
    """The backup before an upgrade runs new code on the old schema."""
    with connection.cursor() as cursor:
        cursor.execute("DROP TABLE ocr_ocrresult CASCADE")
    summary_path = tmp_path / "summary.json"

    # Without a pending migration a missing table is damage, not an upgrade.
    with pytest.raises(CommandError, match=r"tables missing from database: ocr\.OcrResult"):
        call_command("verify_restore", "--write-summary", str(summary_path))

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            "apps.core.management.commands.verify_restore._pending_migrations",
            lambda: ["ocr.0001_initial"],
        )
        counts = _write_summary(summary_path)["counts"]
    assert "ocr.OcrResult" not in counts
    assert "accounts.User" in counts

    out = __import__("io").StringIO()
    with pytest.raises(CommandError, match="verify_restore failed"):
        call_command("verify_restore", "--summary", str(summary_path), stdout=out)
    assert "table missing from database: ocr.OcrResult" in out.getvalue()
