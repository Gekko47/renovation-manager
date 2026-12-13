"""Accounts Celery tasks (ADR 0007): send_email + purge.

send_email takes the reset-token id (reload + recheck expiry/used,
idempotent). The plain token is passed alongside the id because only its
SHA-256 hash is stored; the task re-hashes and verifies it matches the
reloaded row before sending, and never logs it.
"""

import hashlib
import logging

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

logger = logging.getLogger(__name__)


@shared_task(name="apps.accounts.tasks.send_email")
def send_email(token_id: str, plain_token: str) -> bool:
    from apps.accounts.models import PasswordResetToken

    try:
        token = PasswordResetToken.objects.select_related("user").get(id=token_id)
    except PasswordResetToken.DoesNotExist:
        return False
    now = timezone.now()
    if token.used_at is not None or token.expires_at <= now:
        return False
    expected = hashlib.sha256(plain_token.encode()).hexdigest()
    if expected != token.token_hash:
        return False
    user = token.user
    if not user.is_active or user.anonymised_at is not None:
        return False
    public_url = str(getattr(settings, "PUBLIC_APP_URL", "http://localhost:3000")).rstrip("/")
    link = f"{public_url}/reset-password/confirm?token={plain_token}"
    subject = "Reset your Renovation Manager password"
    body = (
        "A password reset was requested for your account.\n\n"
        f"Open this link within 1 hour to choose a new password:\n{link}\n\n"
        "If you did not request this, ignore this email.\n"
    )
    from_email = str(getattr(settings, "DEFAULT_FROM_EMAIL", "") or "webmaster@localhost")
    try:
        send_mail(subject, body, from_email, [user.email], fail_silently=False)
    except Exception:
        # Redacted: never log recipient/token/body.
        logger.warning("send_email failed for reset token")
        return False
    return True


@shared_task(name="apps.accounts.tasks.purge_security_events")
def purge_security_events() -> dict[str, int]:
    from apps.accounts.services import purge_expired

    return purge_expired()
