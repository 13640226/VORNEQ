"""Offline wire contract; NOT a provider factory or paid-call authorization."""
from dataclasses import dataclass

from .exceptions import ProviderInvalidResponse, ProviderUnavailable


@dataclass(frozen=True)
class WirePlan:
    provider_id: str
    model_id: str
    body: bytes
    max_output_tokens: int

    @property
    def input_bytes(self) -> int:
        return len(self.body)

    @property
    def paid_authorized(self) -> bool:
        return False


@dataclass(frozen=True)
class TextResult:
    text: str
    usage: tuple[int, int]


def bounded_utf8(value, cap, error=ProviderInvalidResponse):
    if not isinstance(value, str) or not value.strip() or len(value) > cap:
        raise error("invalid bounded text")
    try:
        if len(value.encode("utf-8")) > cap:
            raise error("invalid bounded text")
    except UnicodeError:
        raise error("invalid bounded text") from None
    return value


def token_count(value, maximum):
    if type(value) is not int or not 0 <= value <= maximum:
        raise ProviderInvalidResponse("invalid usage")
    return value
