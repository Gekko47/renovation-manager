"""Projects tasks: invitation email + daily expiry noting (ids only, recheck)."""

import hashlib
import logging

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

logger = logging.getLogger(__name__)


@shared_task(name="apps.projects.tasks.send_invitation_email")  # type: ignore[untyped-decorator]
def send_invitation_email(invitation_id: str, plain_token: str) -> bool:
    from apps.projects.models import Invitation

    try:
        invitation = Invitation.objects.select_related("project").get(id=invitation_id)
    except Invitation.DoesNotExist:
        return False
    if not invitation.is_pending_at(timezone.now()):
        return False
    if hashlib.sha256(plain_token.encode()).hexdigest() != invitation.token_hash:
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
        return False
    return True


@shared_task(name="apps.projects.tasks.note_expired_memberships")  # type: ignore[untyped-decorator]
def note_expired_memberships() -> int:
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
