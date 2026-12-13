"""CSV formula-injection defence (plan 9).

Literal spec: prefix `'` to any *string* cell starting with `=`, `+`, `-`, `@`,
tab or carriage return. Numeric/Decimal cells are exempt (returned unchanged).
"""

from decimal import Decimal

_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def csv_safe(value: object) -> object:
    if isinstance(value, str) and value[:1] in _PREFIXES:
        return "'" + value
    return value


def csv_safe_str(value: str) -> str:
    result = csv_safe(value)
    assert isinstance(result, str)
    return result


__all__ = ["csv_safe", "csv_safe_str", "Decimal"]
