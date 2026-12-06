"""Closed error type for the MUSIC-CORE-V2 contract layer.

Every rejection carries a fixed reason code; attacker-controlled text is never
copied into the message.
"""


class CoreError(ValueError):
    """A value violates the MUSIC-CORE-V2 contract."""

    def __init__(self, code):
        if type(code) is not str or not code.isascii() or not 1 <= len(code) <= 64:
            code = "CORE_INTERNAL"
        super().__init__(code)
        self.code = code


def require(condition, code):
    if not condition:
        raise CoreError(code)


def integer(value, low, high, code):
    """Strict int check: bool and int subclasses are rejected."""
    if type(value) is not int or not low <= value <= high:
        raise CoreError(code)
    return value


def boolean(value, code):
    if type(value) is not bool:
        raise CoreError(code)
    return value


def tuple_of(value, kind, max_len, code, min_len=0):
    """Exact tuple whose members are exactly `kind` (a type or tuple of types)."""
    if type(value) is not tuple or not min_len <= len(value) <= max_len:
        raise CoreError(code)
    kinds = kind if type(kind) is tuple else (kind,)
    for item in value:
        if type(item) not in kinds:
            raise CoreError(code)
    return value
