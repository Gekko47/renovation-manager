"""Operator create_user (ADR 0007 #13). No registration endpoint exists."""

import getpass
import os

from django.contrib.auth.password_validation import validate_password
from django.core.management.base import BaseCommand, CommandError
from django.db import IntegrityError

from apps.accounts.models import User, normalize_email


class Command(BaseCommand):
    help = "Create a user (operator only)."

    def add_arguments(self, parser):  # type: ignore[no-untyped-def]
        parser.add_argument("email")
        parser.add_argument("display_name")
        parser.add_argument(
            "--password-env",
            default="",
            help="Name of env var holding the password (CI/e2e only; never commit the secret).",
        )

    def handle(self, *args, **options):  # type: ignore[no-untyped-def]
        email = normalize_email(options["email"])
        display_name = str(options["display_name"]).strip()
        if not display_name:
            raise CommandError("Display name is required.")
        password_env = options.get("password_env") or ""
        if password_env:
            password = os.environ.get(password_env, "")
            if not password:
                raise CommandError("Password env var is empty or missing.")
        else:
            password = getpass.getpass("Password: ")
            confirm = getpass.getpass("Confirm password: ")
            if password != confirm:
                raise CommandError("Passwords do not match.")
        try:
            validate_password(password)
        except Exception as exc:
            raise CommandError("; ".join(getattr(exc, "messages", [str(exc)]))) from exc
        if User.objects.filter(email=email).exists():
            raise CommandError("A user with that email already exists.")
        try:
            User.objects.create_user(email=email, display_name=display_name, password=password)
        except IntegrityError as exc:
            raise CommandError("A user with that email already exists.") from exc
        self.stdout.write("User created.")
