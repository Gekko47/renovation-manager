"""Guard the test-only throttle overrides (ADR 0037, ADR 0039)."""

from config.settings import base as base_settings
from config.settings import test as test_settings


def test_test_only_throttle_overrides_keep_production_and_scoped_rates() -> None:
    production_rates = base_settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]
    test_rates = test_settings.REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]

    assert production_rates["user"] == "600/min"
    assert production_rates["anon"] == "60/min"
    assert test_rates["user"] == "6000/min"
    assert test_rates["anon"] == "6000/min"
    for scope in ("uploads", "exports", "imports", "ocr", "sorting"):
        assert test_rates[scope] == production_rates[scope], scope
