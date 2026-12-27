"""Bundled list of passwords known from public breaches (ADR 0059, ADR 0067).

Local lookup only: nothing here opens a connection, and a password is never
logged, stored or sent anywhere. The list is rebuilt with
``scripts/build_breached_passwords.py`` and pinned below.
"""

import gzip
import hashlib
import unicodedata
from functools import lru_cache
from pathlib import Path

from django.core.checks import Error, register
from django.core.exceptions import ImproperlyConfigured

LIST_PATH = Path(__file__).resolve().parent / "data" / "breached-passwords.txt.gz"
# SecLists 2026.2, xato-net-10-million-passwords-1000000, entries of 12-30 characters.
LIST_SHA256 = "887bcef339c5796a3601981601de71bbc653ffa97759f42f1d374b45ba3dc90c"


def _normalise(password: str) -> str:
    return unicodedata.normalize("NFKC", password).casefold()


@lru_cache(maxsize=1)
def breached_passwords() -> frozenset[str]:
    """Load once per process; a missing or altered list raises (fail closed)."""
    try:
        packed = LIST_PATH.read_bytes()
    except OSError as exc:
        raise ImproperlyConfigured("The bundled breached-password list is missing.") from exc
    if hashlib.sha256(packed).hexdigest() != LIST_SHA256:
        raise ImproperlyConfigured("The bundled breached-password list was altered.")
    return frozenset(gzip.decompress(packed).decode("utf-8").splitlines())


def is_breached(password: str) -> bool:
    return _normalise(password) in breached_passwords()


@register("production")
def breached_list_check(app_configs: object = None, **kwargs: object) -> list[Error]:
    """Stop the app from starting when new passwords could not be checked."""
    try:
        breached_passwords()
    except ImproperlyConfigured as exc:
        return [Error(str(exc), id="accounts.E001")]
    return []
