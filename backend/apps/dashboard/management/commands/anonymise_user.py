"""Anonymise a user in place without deleting history (ADR 0007/0035)."""

from typing import Any
from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import User, normalize_email
from apps.accounts.services import anonymise_account
from apps.audit import events as audit_events
from apps.audit import services as audit_services
from apps.projects.models import Invitation, Membership
from apps.projects.services import (
    revoke_invitations_for_anonymisation,
    revoke_memberships_for_anonymisation,
)


def _resolve_user(identifier: str) -> User:
    value = identifier.strip()
    if not value:
        raise CommandError("User identifier must be an email address or UUID.")
    if "@" in value:
        email = normalize_email(value)
        try:
            return User.objects.get(email=email)
        except User.DoesNotExist:
            raise CommandError("No user matches that email address.") from None
    try:
        user_id = UUID(value)
    except ValueError:
        raise CommandError("User identifier must be an email address or UUID.") from None
    try:
        return User.objects.get(id=user_id)
    except User.DoesNotExist:
        raise CommandError("No user matches that UUID.") from None


class Command(BaseCommand):
    help = "Anonymise and deactivate a user without deleting records or audit history."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("identifier", help="User email address or UUID.")

    def handle(self, *args: Any, **options: Any) -> None:
        identifier = str(options.get("identifier") or "")
        user = _resolve_user(identifier)
        old_email = user.email
        with transaction.atomic():
            affected_projects = set(
                Membership.objects.filter(user=user).values_list("project_id", flat=True)
            )
            if old_email:
                affected_projects |= set(
                    Invitation.objects.filter(email=old_email).values_list("project_id", flat=True)
                )
            changed = anonymise_account(user)
            if not changed:
                self.stdout.write("anonymise_user: user already anonymised; no changes.")
                return
            revoked_memberships = revoke_memberships_for_anonymisation(user)
            revoked_invitations = revoke_invitations_for_anonymisation(old_email)
            for project_id in sorted(affected_projects, key=str):
                audit_services.record(
                    project_id,
                    None,
                    audit_events.USER_ANONYMISED,
                    "user",
                    user.id,
                    {},
                    "",
                )
        self.stdout.write(
            self.style.SUCCESS(
                "anonymise_user: account anonymised; "
                f"memberships revoked: {len(revoked_memberships)}; "
                f"invitations revoked: {len(revoked_invitations)}"
            )
        )
