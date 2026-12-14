"""Media test helpers: fictional image/PDF builders + upload client calls."""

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


def make_pdf_bytes() -> bytes:
    return b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< /Root 1 0 R >>\n%%EOF\n"


def make_eicar_png_bytes() -> bytes:
    # Valid PNG signature + EICAR string appended (stub detects the string).
    return make_png_bytes() + EICAR


def uploaded(
    data: bytes, name: str = "photo.png", content_type: str = "image/png"
) -> SimpleUploadedFile:
    return SimpleUploadedFile(name, data, content_type=content_type)


def upload(client: Any, project_id: Any, data: bytes, **fields: Any) -> Any:
    payload: dict[str, Any] = {"file": uploaded(data, str(fields.pop("filename", "photo.png")))}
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
