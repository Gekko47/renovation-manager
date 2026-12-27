"""Operator unlock after repeated failed sign-ins (ADR 0067)."""

from django.core.management.base import BaseCommand

from apps.accounts.services import clear_login_lock


class Command(BaseCommand):
    help = "End a sign-in lockout for an email address (operator only)."

    def add_arguments(self, parser):  # type: ignore[no-untyped-def]
        parser.add_argument("email")

    def handle(self, *args, **options):  # type: ignore[no-untyped-def]
        clear_login_lock(options["email"])
        # Same text for unknown addresses.
        self.stdout.write("Failed sign-ins cleared.")
