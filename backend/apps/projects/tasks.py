"""Projects tasks (Phase 5, ADR 0046): invitation email + expiry noting.

The invitation email task receives only the invitation id; the plain token is
re-derived in memory from the stored nonce + SECRET_KEY and verified against
the stored hash in constant time (never stored in the queue payload or logs).
"""

import logging
from typing import Any

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone
from procrastinate import RetryStrategy

from apps.core.tasking import task
from apps.core.tokens import INVITATION_TOKEN_PURPOSE, verify_email_token

logger = logging.getLogger(__name__)
_MAX_EMAIL_RETRIES = 5


@task(
    name="apps.projects.tasks.send_invitation_email",
    queue="default",
    pass_context=True,
    retry=RetryStrategy(max_attempts=_MAX_EMAIL_RETRIES, exponential_wait=2),
)
def send_invitation_email(context: Any, invitation_id: str) -> bool:
    from apps.projects.models import Invitation

    try:
        invitation = Invitation.objects.select_related("project").get(id=invitation_id)
    except (Invitation.DoesNotExist, ValueError, TypeError):
        return False
    if not invitation.is_pending_at(timezone.now()):
        return False
    plain_token = verify_email_token(
        INVITATION_TOKEN_PURPOSE,
        invitation.id,
        invitation.token_nonce,
        invitation.token_hash,
    )
    if plain_token is None:
        return False
    public_url = str(getattr(settings, "PUBLIC_APP_URL", "http://localhost:3000")).rstrip("/")
    link = f"{public_url}/invite/{plain_token}"
    subject = "You have been invited to a Renovation Manager project"
    body = (
        f"You were invited to join the project '{invitation.project.name}' "
        f"as {invitation.role}.\n\n"
        f"Open this link within 7 days to accept:\n{link}\n\n"
        "If you did not expect this invitation, ignore this email.\n"
    )
    from_email = str(getattr(settings, "DEFAULT_FROM_EMAIL", "") or "webmaster@localhost")
    try:
        send_mail(subject, body, from_email, [invitation.email], fail_silently=False)
    except Exception:
        logger.warning("send_invitation_email failed")
        attempts = int(getattr(getattr(context, "job", None), "attempts", 0) or 0)
        if attempts >= _MAX_EMAIL_RETRIES:
            return False
        raise
    return True


@task(
    name="apps.projects.tasks.note_expired_memberships",
    queue="default",
    retry=RetryStrategy(max_attempts=3, exponential_wait=2),
    periodic_cron="10 4 * * *",
    periodic_id="note-expired-memberships",
)
def note_expired_memberships(timestamp: int | None = None) -> int:
    """Note each expired, not-yet-noted membership once (ADR 0025).

    Selects ids only; the service reloads, locks and rechecks each row.
    Safe to run twice: already-noted memberships are skipped.
    """
    from apps.projects import services
    from apps.projects.models import Membership

    now = timezone.now()
    ids = list(
        Membership.objects.filter(
            revoked_at__isnull=True,
            expires_at__isnull=False,
            expires_at__lte=now,
            expired_noted_at__isnull=True,
        ).values_list("id", flat=True)
    )
    noted = 0
    for membership_id in ids:
        if services.note_expired_membership(membership_id):
            noted += 1
    return noted
