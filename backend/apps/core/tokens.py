"""Deterministic email link tokens without plaintext at rest (ADR 0046).

The plain token in a reset/invitation link is derived from ``SECRET_KEY``,
the token row UUID and a random non-secret nonce stored on the row. The
database keeps only the nonce and the SHA-256 hash; the task queue receives
only the row id. A worker re-derives the token, verifies the stored hash and
sends the email without ever logging the token.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

from django.conf import settings

RESET_TOKEN_PURPOSE = "password-reset"
INVITATION_TOKEN_PURPOSE = "project-invitation"


def new_token_nonce() -> str:
    return secrets.token_hex(16)


def token_hash(plain: str) -> str:
    return hashlib.sha256(plain.encode()).hexdigest()


def derive_email_token(purpose: str, entity_id: object, nonce: str) -> str:
    if not nonce:
        raise ValueError("missing token nonce")
    message = f"{purpose}:{entity_id}:{nonce}".encode()
    digest = hmac.new(str(settings.SECRET_KEY).encode(), message, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def verify_email_token(
    purpose: str,
    entity_id: object,
    nonce: str,
    stored_hash: str,
) -> str | None:
    """Re-derive a link token and verify its stored hash in constant time.

    Fails closed (returns ``None``) when the stored nonce is blank/legacy,
    when ``SECRET_KEY`` rotated since the row was created, or when the nonce
    or stored hash was tampered with. Returns the plain token only on an
    exact constant-time match so worker tasks can send it and consumption
    paths can accept it.
    """
    if not isinstance(nonce, str) or not nonce.strip():
        return None
    if not isinstance(stored_hash, str) or not stored_hash:
        return None
    try:
        plain = derive_email_token(purpose, entity_id, nonce)
    except ValueError:
        return None
    expected = token_hash(plain)
    try:
        if not hmac.compare_digest(expected.encode("utf-8"), stored_hash.encode("utf-8")):
            return None
    except TypeError:
        return None
    return plain
