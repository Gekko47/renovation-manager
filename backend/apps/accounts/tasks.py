"""Accounts tasks (Phase 5, ADR 0046): send_email + purge.

send_email takes only the reset-token id. The plain token is re-derived in
memory from the stored nonce and SECRET_KEY, verified against the stored
SHA-256 hash in constant time, and never appears in the queue payload or logs.
"""

import logging
from typing import Any

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone
from procrastinate import RetryStrategy

from apps.core.tasking import task
from apps.core.tokens import RESET_TOKEN_PURPOSE, verify_email_token

logger = logging.getLogger(__name__)
_MAX_EMAIL_RETRIES = 5


@task(
    name="apps.accounts.tasks.send_email",
    queue="default",
    pass_context=True,
    retry=RetryStrategy(max_attempts=_MAX_EMAIL_RETRIES, exponential_wait=2),
)
def send_email(context: Any, token_id: str) -> bool:
    from apps.accounts.models import PasswordResetToken

    try:
        token = PasswordResetToken.objects.select_related("user").get(id=token_id)
    except (PasswordResetToken.DoesNotExist, ValueError, TypeError):
        return False
    now = timezone.now()
    if token.used_at is not None or token.expires_at <= now:
        return False
    plain_token = verify_email_token(
        RESET_TOKEN_PURPOSE, token.id, token.token_nonce, token.token_hash
    )
    if plain_token is None:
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
        # Redacted: never log recipient/token/body. Re-raise for retry until
        # the final attempt, then return False.
        logger.warning("send_email failed for reset token")
        attempts = int(getattr(getattr(context, "job", None), "attempts", 0) or 0)
        if attempts >= _MAX_EMAIL_RETRIES:
            return False
        raise
    return True


@task(
    name="apps.accounts.tasks.send_lockout_notice",
    queue="default",
    pass_context=True,
    retry=RetryStrategy(max_attempts=_MAX_EMAIL_RETRIES, exponential_wait=2),
)
def send_lockout_notice(context: Any, user_id: str) -> bool:
    """Tell the account holder about repeated failed sign-ins (ADR 0067)."""
    from apps.accounts.models import User

    user = User.objects.filter(id=user_id, is_active=True, anonymised_at__isnull=True).first()
    if user is None:
        return False
    public_url = str(getattr(settings, "PUBLIC_APP_URL", "http://localhost:3000")).rstrip("/")
    subject = "Failed sign-ins to your Renovation Manager account"
    body = (
        "Someone entered a wrong password for your account several times in a row, "
        "so signing in is paused for up to 15 minutes.\n\n"
        "If this was you, wait a little and try again, or choose a new password:\n"
        f"{public_url}/reset-password\n\n"
        "If it was not you, your password was not guessed and you don't need to do anything.\n"
    )
    from_email = str(getattr(settings, "DEFAULT_FROM_EMAIL", "") or "webmaster@localhost")
    try:
        send_mail(subject, body, from_email, [user.email], fail_silently=False)
    except Exception:
        logger.warning("send_lockout_notice failed")
        attempts = int(getattr(getattr(context, "job", None), "attempts", 0) or 0)
        if attempts >= _MAX_EMAIL_RETRIES:
            return False
        raise
    return True


@task(
    name="apps.accounts.tasks.purge_security_events",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
    periodic_cron="30 3 * * *",
    periodic_id="purge-security-events",
)
def purge_security_events(timestamp: int | None = None) -> dict[str, int]:
    from apps.accounts.services import purge_expired

    return purge_expired()
