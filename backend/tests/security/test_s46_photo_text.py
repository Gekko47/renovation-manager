"""Reading text from photos: sandbox, consent, locality, redaction (S46-S49)."""

import json
import subprocess
import sys
from collections.abc import Iterator
from datetime import timedelta
from io import BytesIO, StringIO
from pathlib import Path
from typing import Any

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone
from PIL import Image, ImageDraw, ImageFont

from apps.accounts.tests.helpers import post
from apps.audit.models import AuditEvent
from apps.media.models import MediaAsset
from apps.media.storage import get_media_storage
from apps.media.tests.helpers import make_jpeg_bytes, upload
from apps.ocr import sandbox, services
from apps.ocr.mapper import read_lines
from apps.ocr.models import OcrResult
from apps.products.models import ProductOption
from apps.projects.models import Membership
from apps.projects.tests.helpers import add_member, client_for, make_project, make_user

# Stands in for the reader: uses its real limits and notes how it was started.
FAKE = """
import json, os, resource, runpy, sys
runpy.run_path({child!r})["apply_limits"]()
report = {{
    "argv": sys.argv[1:],
    "env": sorted(os.environ),
    "memory": resource.getrlimit(resource.RLIMIT_DATA)[0],
    "cpu": resource.getrlimit(resource.RLIMIT_CPU)[0],
    "output": resource.getrlimit(resource.RLIMIT_FSIZE)[0],
    "oom": open("/proc/self/oom_score_adj").read().strip(),
}}
open({report!r}, "w").write(json.dumps(report))
if {fail!r}:
    sys.exit(1)
rows = [
    {{"text": text, "score": 0.95, "x": 0, "y": n * 50, "w": 200, "h": h}}
    for n, (text, h) in enumerate([("<b>Oak</b>", 40), ("\\u20ac24.95", 80)])
]
open(sys.argv[2], "w", encoding="utf-8").write(json.dumps(rows))
"""
REAL_CHILD = sandbox._CHILD_SCRIPT


@pytest.fixture
def fake_reader(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    report = tmp_path / "report.json"

    def install(fail: bool = False) -> Path:
        script = tmp_path / "reader.py"
        script.write_text(
            FAKE.format(child=str(REAL_CHILD), report=str(report), fail=fail), encoding="utf-8"
        )
        monkeypatch.setattr(sandbox, "_CHILD_SCRIPT", script)
        return report

    return install


@pytest.fixture(autouse=True)
def _enabled(settings: Any) -> Iterator[None]:
    settings.FEATURE_OCR_IMPORT = True
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def scene() -> dict[str, Any]:
    owner = make_user("ocr-owner@example.com")
    project = make_project(owner)
    client = client_for(owner)
    photo = upload(client, project.id, make_jpeg_bytes(exif=True), filename="label.jpg")
    return {
        "owner": owner,
        "project": project,
        "client": client,
        "asset": MediaAsset.objects.get(id=photo.json()["id"]),
        "url": f"/api/v1/projects/{project.id}/ocr-jobs/",
    }


def _start(scene: dict[str, Any], **extra: Any) -> Any:
    return post(
        scene["client"],
        scene["url"],
        {"asset": str(scene["asset"].id), "target": "product", **extra},
    )


# --- S46 ---------------------------------------------------------------------


def test_s46_child_has_limits_and_no_app_environment(
    fake_reader: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    report = fake_reader()
    monkeypatch.setenv("DJANGO_SECRET_KEY", "must-not-leak")
    sandbox.read_text(b"image")
    seen = json.loads(report.read_text())
    assert not [name for name in seen["env"] if "DJANGO" in name or "DATABASE" in name]
    assert {"PATH", "OMP_NUM_THREADS"} <= set(seen["env"])
    assert seen["memory"] == 2560 * 1024 * 1024
    assert seen["cpu"] == 60
    # Out of memory: the reader is stopped, not the web server.
    assert seen["oom"] == "1000"
    assert seen["output"] == 4 * 1024 * 1024


@pytest.mark.django_db
def test_s46_only_the_reencoded_copy_is_read(
    scene: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[bytes] = []
    monkeypatch.setattr(sandbox, "read_text", lambda image: seen.append(image) or "")
    assert _start(scene).status_code == 202
    with get_media_storage().open(scene["asset"].display_key, "rb") as stream:
        assert seen == [stream.read()]
    assert b"TestCamera" not in seen[0]


def test_s46_failures_have_safe_codes(
    fake_reader: Any, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_reader(fail=True)
    with pytest.raises(sandbox.OcrError, match="^failed$"):
        sandbox.read_text(b"image")
    (tmp_path / "reader.py").write_text("import time; time.sleep(5)", encoding="utf-8")
    monkeypatch.setattr(sandbox, "WALL_TIMEOUT_SECONDS", 0.5)
    with pytest.raises(sandbox.OcrError, match="^timeout$"):
        sandbox.read_text(b"image")


# --- S47 ---------------------------------------------------------------------


@pytest.mark.django_db
def test_s47_result_is_a_suggestion_and_saves_nothing(
    scene: dict[str, Any], fake_reader: Any
) -> None:
    fake_reader()
    job = _start(scene).json()
    found = scene["client"].get(f"{scene['url']}{job['id']}/")
    assert found["Content-Type"].startswith("application/json")
    body = found.json()
    assert body["status"] == "succeeded"
    # Markup from a photo is just text.
    assert {item["kind"]: item["values"] for item in body["suggestions"]} == {
        "name": {"name": "<b>Oak</b>"},
        "price": {"amount": "24.95", "currency": "EUR"},
    }
    assert not ProductOption.objects.exists()
    scene["asset"].refresh_from_db()
    assert scene["asset"].label == "" and scene["asset"].caption == ""


@pytest.mark.django_db
def test_s47_no_text_in_audit_or_logs(
    scene: dict[str, Any], fake_reader: Any, caplog: pytest.LogCaptureFixture
) -> None:
    fake_reader()
    _start(scene)
    event = AuditEvent.objects.get(event_type="ocr.requested")
    assert event.metadata == {}
    assert "Oak" not in caplog.text


# --- S48 ---------------------------------------------------------------------


@pytest.mark.django_db
def test_s48_off_by_default_and_closed(scene: dict[str, Any], settings: Any) -> None:
    from config.settings import base

    assert base.FEATURE_OCR_IMPORT is False
    settings.FEATURE_OCR_IMPORT = False
    assert _start(scene).status_code == 404
    assert scene["client"].get("/api/v1/auth/me/").json()["features"] == {"ocr_import": False}
    assert not OcrResult.objects.exists()


@pytest.mark.django_db
def test_s48_requests_cannot_choose_a_service_or_language(
    scene: dict[str, Any], fake_reader: Any
) -> None:
    report = fake_reader()
    started = _start(scene, endpoint="http://192.0.2.1/", language="../../etc/passwd")
    assert started.status_code == 202
    argv = json.loads(report.read_text())["argv"]
    # Only the two temporary files: there is no option for anything else.
    assert [Path(value).name for value in argv] == ["input.jpg", "out.json"]
    assert all("192.0.2.1" not in value and "passwd" not in value for value in argv)


@pytest.mark.django_db
def test_s48_switching_off_stops_waiting_jobs(
    scene: dict[str, Any], fake_reader: Any, settings: Any
) -> None:
    report = fake_reader()
    job = _job(scene)
    settings.FEATURE_OCR_IMPORT = False
    services.read_photo(str(job.id))
    job.refresh_from_db()
    assert (job.status, job.error_code) == ("failed", "feature_disabled")
    assert not report.exists()


# --- S49 ---------------------------------------------------------------------


def _job(scene: dict[str, Any], **fields: Any) -> OcrResult:
    return OcrResult.objects.create(
        project=scene["project"],
        asset=scene["asset"],
        requested_by=scene["owner"],
        target="product",
        **fields,
    )


DONE = {"status": "succeeded", "suggestions": [{"kind": "name", "values": {"name": "Oak"}}]}


@pytest.mark.django_db
def test_s49_deleting_the_photo_redacts_the_text(scene: dict[str, Any]) -> None:
    job = _job(scene, **DONE)
    asset_url = f"/api/v1/projects/{scene['project'].id}/assets/{scene['asset'].id}/"
    token = scene["client"].cookies["csrftoken"].value
    assert scene["client"].delete(asset_url, HTTP_X_CSRFTOKEN=token).status_code in (200, 204)
    job.refresh_from_db()
    assert job.suggestions == [] and job.redacted_at is not None
    assert scene["client"].get(f"{scene['url']}{job.id}/").status_code == 404


@pytest.mark.django_db
def test_s49_a_photo_deleted_while_reading_keeps_no_text(
    scene: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    job = _job(scene)

    def delete_then_answer(image: bytes) -> str:
        MediaAsset.objects.filter(id=scene["asset"].id).update(status="deleted")
        return '[{"text": "Oak", "score": 0.95, "x": 0, "y": 0, "w": 90, "h": 20}]'

    monkeypatch.setattr(sandbox, "read_text", delete_then_answer)
    services.read_photo(str(job.id))
    job.refresh_from_db()
    assert (job.status, job.error_code, job.suggestions) == ("failed", "photo_removed", [])


@pytest.mark.django_db
def test_s49_access_is_checked_again_by_the_worker(scene: dict[str, Any], fake_reader: Any) -> None:
    report = fake_reader()
    editor = make_user("ocr-editor@example.com")
    add_member(scene["project"], editor, "editor")
    job = _job({**scene, "owner": editor})
    Membership.objects.filter(user=editor).update(revoked_at=timezone.now())
    services.read_photo(str(job.id))
    job.refresh_from_db()
    assert (job.status, job.error_code) == ("failed", "forbidden")
    assert not report.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("role", ["builder", "viewer"])
def test_s49_external_members_get_nothing(scene: dict[str, Any], role: str) -> None:
    job = _job(scene, **DONE)
    guest = make_user(f"ocr-{role}@example.com")
    add_member(scene["project"], guest, role)
    client = client_for(guest)
    answers = [
        client.get(f"{scene['url']}{job.id}/"),
        post(client, scene["url"], {"asset": str(scene["asset"].id), "target": "product"}),
    ]
    assert [answer.status_code for answer in answers] == [403, 403]
    assert all(b"Oak" not in answer.content for answer in answers)


@pytest.mark.django_db
def test_s49_results_expire_after_a_week(scene: dict[str, Any]) -> None:
    old, new = _job(scene, **DONE), _job(scene, **DONE)
    OcrResult.objects.filter(id=old.id).update(created_at=timezone.now() - timedelta(days=8))
    assert services.redact_old() == 1
    old.refresh_from_db()
    new.refresh_from_db()
    assert old.suggestions == [] and new.suggestions


@pytest.mark.django_db
def test_photo_must_be_ready_and_from_this_project(scene: dict[str, Any]) -> None:
    other = make_project(scene["owner"], "Other")
    answer = post(
        scene["client"],
        f"/api/v1/projects/{other.id}/ocr-jobs/",
        {"asset": str(scene["asset"].id), "target": "product"},
    )
    assert answer.status_code == 400
    MediaAsset.objects.filter(id=scene["asset"].id).update(status="pending_scan")
    assert _start(scene).status_code == 400


def test_trial_command(fake_reader: Any, tmp_path: Path) -> None:
    fake_reader()
    folder = tmp_path / "photos"
    folder.mkdir()
    with pytest.raises(CommandError):
        call_command("ocr_try", str(folder))
    (folder / "a.jpg").write_bytes(make_jpeg_bytes())
    (folder / "b.jpg").write_bytes(b"not a photo")
    out = StringIO()
    call_command("ocr_try", str(folder), stdout=out)
    assert "price: amount=24.95, currency=EUR (95%)" in out.getvalue()
    assert "b.jpg\n  not read: not a usable photo" in out.getvalue()


def _drawn(text: str, tilt: int = 0) -> bytes:
    image = Image.new("RGB", (1600, 1200), "white")
    ImageDraw.Draw(image).text((200, 400), text, "black", ImageFont.load_default(100))
    buffer = BytesIO()
    image.rotate(tilt, fillcolor="white").save(buffer, "JPEG")
    return buffer.getvalue()


@pytest.mark.parametrize("tilt", [0, 12])
def test_s46_real_reader_works_within_the_limits(tilt: int) -> None:
    lines = read_lines(sandbox.read_text(_drawn("Oak worktop in natural\n24.95", tilt)))
    # In reading order, once each, although the halves of a photo overlap.
    assert [line.text for line in lines] == ["Oak worktop in natural", "24.95"]


def test_s48_reader_has_no_network(tmp_path: Path) -> None:
    script = f"""
import runpy, socket, sys
sys.addaudithook(runpy.run_path({str(REAL_CHILD)!r})["refuse_network"])
for attempt in (
    lambda: socket.create_connection(("127.0.0.1", 9)),
    lambda: socket.getaddrinfo("example.com", 443),
):
    try:
        attempt()
    except OSError as error:
        assert "no network" in str(error), error
    else:
        raise AssertionError("connected")
"""
    subprocess.run([sys.executable, "-I", "-c", script], check=True, cwd=tmp_path)
    # The hook is installed before the libraries are loaded.
    source = REAL_CHILD.read_text(encoding="utf-8")
    main = source[source.index("def main(") :]
    assert main.index("addaudithook(refuse_network)") < main.index("_engine()")
