"""Helpers for keeping phone/account numbers out of persisted audit metadata."""

import re
from typing import Any


_PHONE_OR_ACCOUNT = re.compile(r"(?<![A-Za-z0-9])\+?(?:\d[ -]?){7,14}\d(?![A-Za-z0-9])")


def redact_sensitive_text(value: str) -> str:
    return _PHONE_OR_ACCOUNT.sub("[REDACTED_NUMBER]", value)


def redact_sensitive_data(value: Any) -> Any:
    """Recursively redact numeric identifiers from tool arguments before logging."""
    if isinstance(value, str):
        return redact_sensitive_text(value)
    if isinstance(value, dict):
        return {key: redact_sensitive_data(item) for key, item in value.items()}
    if isinstance(value, list):
        return [redact_sensitive_data(item) for item in value]
    return value
