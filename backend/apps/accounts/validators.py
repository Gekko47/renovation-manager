"""Password rules on top of Django's own (ADR 0059 C4, ADR 0067)."""

from typing import Any

from django.core.exceptions import ValidationError

from apps.accounts.breached_passwords import is_breached


class MaximumLengthValidator:
    def __init__(self, max_length: int = 30) -> None:
        self.max_length = max_length

    def validate(self, password: str, user: Any = None) -> None:
        if len(password) > self.max_length:
            raise ValidationError(
                f"This password is too long. Use at most {self.max_length} characters.",
                code="password_too_long",
            )

    def get_help_text(self) -> str:
        return f"Your password can have at most {self.max_length} characters."


class BreachedPasswordValidator:
    def validate(self, password: str, user: Any = None) -> None:
        if is_breached(password):
            raise ValidationError(
                "This password appears in a list of leaked passwords. Choose another one.",
                code="password_breached",
            )

    def get_help_text(self) -> str:
        return "Your password can't be one that is known from a data leak."
