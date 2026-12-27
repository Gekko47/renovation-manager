"""Free space where photos are stored (ADR 0067). Media disk only."""

import shutil

from django.conf import settings

MB = 1024 * 1024


def free_media_bytes() -> int | None:
    """Free bytes, or ``None`` when the disk cannot be read."""
    try:
        return shutil.disk_usage(str(settings.MEDIA_ROOT)).free
    except OSError:
        return None


def storage_warning() -> dict[str, int] | None:
    free = free_media_bytes()
    if free is None or free >= int(settings.MEDIA_LOW_SPACE_MB) * MB:
        return None
    return {"free_bytes": free}
