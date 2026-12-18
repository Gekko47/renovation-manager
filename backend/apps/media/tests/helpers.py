"""Media test helpers: fictional image builders + upload client calls."""

import io
from typing import Any

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.accounts.tests.helpers import csrf_token
from apps.media.scan import EICAR


def make_png_bytes(width: int = 8, height: int = 6, color: str = "red") -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color).save(buf, format="PNG")
    return buf.getvalue()


def make_rgba_png_bytes(width: int = 8, height: int = 6) -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (width, height), (10, 20, 30, 128)).save(buf, format="PNG")
    return buf.getvalue()


def make_jpeg_bytes(width: int = 8, height: int = 6, exif: bool = False) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (width, height), "blue")
    if exif:
        exif_data = img.getexif()
        exif_data[0x010F] = "TestCamera"  # Make
        exif_data[0x0110] = "TestModel"  # Model
        exif_data[0x8825] = {1: 0, 2: (51.5, 0.0, 0.0), 3: "N", 4: (0.1, 0.0, 0.0)}  # GPS
        img.save(buf, format="JPEG", exif=exif_data.tobytes())
    else:
        img.save(buf, format="JPEG")
    return buf.getvalue()


def make_legacy_pdf_bytes() -> bytes:
    """Legacy PDF fixture for rejection/report/legacy-download tests only."""
    return b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"


make_pdf_bytes = make_legacy_pdf_bytes


def make_animated_webp_bytes(width: int = 8, height: int = 6) -> bytes:
    buf = io.BytesIO()
    first = Image.new("RGB", (width, height), "red")
    second = Image.new("RGB", (width, height), "blue")
    first.save(
        buf,
        format="WEBP",
        save_all=True,
        append_images=[second],
        duration=100,
        loop=0,
    )
    return buf.getvalue()


def make_jpeg_with_trailing_archive_bytes() -> bytes:
    return make_jpeg_bytes() + b"PK\x03\x04hidden-archive-payload"


def make_eicar_png_bytes() -> bytes:
    # Valid PNG signature + EICAR string appended (stub detects the string).
    return make_png_bytes() + EICAR


_EXT_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
    ".svg": "image/svg+xml",
    ".heic": "image/heic",
    ".exe": "application/octet-stream",
}


def uploaded(
    data: bytes, name: str = "photo.png", content_type: str | None = None
) -> SimpleUploadedFile:
    if content_type is None:
        suffix = ("." + name.rsplit(".", 1)[-1].lower()) if "." in name else ""
        content_type = _EXT_CONTENT_TYPES.get(suffix, "application/octet-stream")
    return SimpleUploadedFile(name, data, content_type=content_type)


def upload(client: Any, project_id: Any, data: bytes, **fields: Any) -> Any:
    filename = str(fields.pop("filename", "photo.png"))
    declared_type = fields.pop("declared_type", None)
    payload: dict[str, Any] = {"file": uploaded(data, filename, declared_type)}
    payload.update(fields)
    return client.post(
        f"/api/v1/projects/{project_id}/assets/",
        payload,
        HTTP_X_CSRFTOKEN=csrf_token(client),
        format="multipart",
    )


def assets_url(project_id: Any) -> str:
    return f"/api/v1/projects/{project_id}/assets/"


def asset_url(project_id: Any, asset_id: Any) -> str:
    return f"/api/v1/projects/{project_id}/assets/{asset_id}/"
