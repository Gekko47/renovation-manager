"""Guard the test-only authenticated throttle override (ADR 0037)."""

from config.settings import base as base_settings
from config.settings import test as test_settings


def test_test_only_user_throttle_override_keeps_other_scopes_and_production() -> None:
    production_rates = base_settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    test_rates = test_settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]

    assert production_rates["user"] == "600/min"
    assert test_rates["user"] == "6000/min"
    for scope in ("anon", "uploads", "exports", "imports"):
        assert test_rates[scope] == production_rates[scope], scope
