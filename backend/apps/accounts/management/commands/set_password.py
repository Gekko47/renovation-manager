"""Operator set_password (ADR 0007 #13): validators + epoch++."""

import getpass
import os

from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import SecurityEventType, User, normalize_email
from apps.accounts.services import consume_bootstrap_credentials, record_event


class Command(BaseCommand):
    help = "Set a user's password (operator only); revokes existing sessions."

    def add_arguments(self, parser):  # type: ignore[no-untyped-def]
        parser.add_argument("email")
        parser.add_argument("--password-env", default="")

    def handle(self, *args, **options):  # type: ignore[no-untyped-def]
        email = normalize_email(options["email"])
        password_env = options.get("password_env") or ""
        if password_env:
            password = os.environ.get(password_env, "")
            if not password:
                raise CommandError("Password env var is empty or missing.")
        else:
            password = getpass.getpass("New password: ")
            confirm = getpass.getpass("Confirm password: ")
            if password != confirm:
                raise CommandError("Passwords do not match.")
        try:
            user = User.objects.get(email=email)
        except User.DoesNotExist as exc:
            raise CommandError("No such user.") from exc
        try:
            validate_password(password, user=user)
        except Exception as exc:
            raise CommandError("; ".join(getattr(exc, "messages", [str(exc)]))) from exc
        with transaction.atomic():
            locked = User.objects.select_for_update().get(pk=user.pk)
            locked.set_password(password)
            locked.session_epoch = int(locked.session_epoch) + 1
            # Operator reset lifts a pending forced first-login change.
            locked.must_change_password = False
            locked.save(
                update_fields=["password", "session_epoch", "must_change_password", "updated_at"]
            )
            record_event(
                locked,
                SecurityEventType.PASSWORD_CHANGED,
                email_for_hash=locked.email,
                request_id="",
            )
        consume_bootstrap_credentials(user.email)
        self.stdout.write("Password updated.")
