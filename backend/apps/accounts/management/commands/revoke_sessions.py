"""Operator revoke_sessions (ADR 0007 #13): epoch++ for target user."""

from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import User, normalize_email
from apps.accounts.services import revoke_sessions_for_user


class Command(BaseCommand):
    help = "Revoke all sessions for a user (operator only)."

    def add_arguments(self, parser):  # type: ignore[no-untyped-def]
        parser.add_argument("email")

    def handle(self, *args, **options):  # type: ignore[no-untyped-def]
        email = normalize_email(options["email"])
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist as exc:
            raise CommandError("No such user.") from exc
        revoke_sessions_for_user(user, request_id="")
        self.stdout.write("Sessions revoked.")
