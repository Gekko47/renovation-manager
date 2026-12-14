"""Private filesystem storage (plan 7, ADR 0017 M4).

Application code only calls the Django storage API; ``url()`` always raises
so no public URL can ever be built for private media.
"""

from typing import Any

from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage


class PrivateFileSystemStorage(FileSystemStorage):
    def url(self, name: str) -> str:  # type: ignore[override]
        raise ValueError("Private media storage has no public URLs.")


def get_media_storage() -> PrivateFileSystemStorage:
    """Storage rooted at the current ``MEDIA_ROOT`` setting.

    Constructed per call so ``override_settings(MEDIA_ROOT=...)`` in tests
    (and per-environment roots) are honoured.
    """
    return PrivateFileSystemStorage(location=str(settings.MEDIA_ROOT))


def ensure_parent_dir(storage: Any, key: str) -> None:
    """Create the parent directory for ``key`` via the storage API only.

    ``FileSystemStorage.open(..., "wb")`` does not create directories, while
    ``save()`` does; a throwaway ``.keep`` file materialises the directory.
    """
    parent = key.rsplit("/", 1)[0] if "/" in key else ""
    if not parent:
        return
    keep = f"{parent}/.keep"
    storage.save(keep, ContentFile(b""))
    delete_quietly(storage, keep)


def delete_quietly(storage: Any, key: str) -> None:
    if not key:
        return
    try:
        if storage.exists(key):
            storage.delete(key)
    except OSError:
        pass
