"""MEMORY-01 feature flags and limits.

Every flag is OFF unless the setting is exactly ``True`` (settings parse the
environment strictly: only the literal string "true"). Each layer requires the
one before it: enabled -> retrieval -> context. No flag authorizes a paid
provider, changes LIVE_RELEASE_HOLD or touches the AI ledger. Malformed limits
fall back to the conservative defaults.
"""
from django.conf import settings

LIMIT_DEFAULTS = {
    "max_records": 500,
    "max_content_bytes": 4096,
    "max_total_bytes": 524288,
    "trash_days": 30,
    "rate_read_per_minute": 120,
    "rate_write_per_minute": 30,
}
LIMIT_CEILINGS = {
    "max_records": 5000,
    "max_content_bytes": 16384,
    "max_total_bytes": 8388608,
    "trash_days": 365,
    "rate_read_per_minute": 600,
    "rate_write_per_minute": 120,
}


def _strict(name):
    return getattr(settings, name, False) is True


def enabled():
    return _strict("VORNEQ_MEMORY_ENABLED")


def retrieval_enabled():
    return enabled() and _strict("VORNEQ_MEMORY_RETRIEVAL_ENABLED")


def context_enabled():
    return retrieval_enabled() and _strict("VORNEQ_MEMORY_CONTEXT_ENABLED")


def auto_capture_enabled():
    """Reserved. Automatic capture from chats is NOT implemented in MEMORY-01."""
    return False


def limit(name):
    configured = getattr(settings, "VORNEQ_MEMORY_LIMITS", {})
    value = configured.get(name, LIMIT_DEFAULTS[name]) if isinstance(configured, dict) else LIMIT_DEFAULTS[name]
    if type(value) is not int or not 1 <= value <= LIMIT_CEILINGS[name]:
        return LIMIT_DEFAULTS[name]
    return value
