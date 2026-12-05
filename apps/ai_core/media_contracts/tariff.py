"""Immutable, versioned tariff pinned to a request by digest (MM-01-FIX).

Only ``APPROVED`` tariffs are usable, inside ``[effective_from, effective_until)``
at an injected ``now``. A tariff whose source is ``synthetic`` can never price an
external dispatch. MM-01-FIX ships synthetic fixtures only; no real prices.
"""
from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from .errors import TariffRejected
from .identity import TARIFF_DOMAIN, digest
from .pricing import PricingComponent

SYNTHETIC_SOURCE = "synthetic"


class TariffStatus(str, Enum):
    DRAFT = "draft"
    VERIFIED = "verified"
    APPROVED = "approved"
    RETIRED = "retired"


def _aware(value):
    return type(value) is datetime and value.tzinfo is not None and value.utcoffset() is not None


def _ident(value, limit=100):
    return (type(value) is str and 0 < len(value) <= limit and value.isascii()
            and value.isprintable() and value == value.strip())


@dataclass(frozen=True)
class TariffVersion:
    tariff_id: str
    version: int
    provider_id: str
    model_id: str
    model_version: str
    operation: str
    currency: str
    components: tuple
    effective_from: datetime
    effective_until: datetime | None
    source_ref: str
    verified_at: datetime | None
    status: TariffStatus
    rounding: str = "ceil_per_component"

    def __post_init__(self):
        for name in ("tariff_id", "provider_id", "model_id", "model_version", "operation", "source_ref"):
            if not _ident(getattr(self, name), 200 if name == "source_ref" else 100):
                raise TariffRejected(f"invalid {name}")
        if type(self.version) is not int or self.version < 1:
            raise TariffRejected("invalid version")
        if not (type(self.currency) is str and len(self.currency) == 3
                and self.currency.isascii() and self.currency.isalpha() and self.currency.isupper()):
            raise TariffRejected("invalid currency")
        if (type(self.components) is not tuple or not self.components
                or not all(type(c) is PricingComponent for c in self.components)
                or len({c.unit for c in self.components}) != len(self.components)):
            raise TariffRejected("invalid components")
        if not _aware(self.effective_from):
            raise TariffRejected("effective_from must be timezone-aware")
        if self.effective_until is not None and (
                not _aware(self.effective_until) or self.effective_until <= self.effective_from):
            raise TariffRejected("invalid effective window")
        if type(self.status) is not TariffStatus:
            raise TariffRejected("invalid status")
        if self.status in (TariffStatus.VERIFIED, TariffStatus.APPROVED) and not _aware(self.verified_at):
            raise TariffRejected("verified tariff requires verified_at")
        if self.verified_at is not None and not _aware(self.verified_at):
            raise TariffRejected("verified_at must be timezone-aware")
        if self.rounding != "ceil_per_component":
            raise TariffRejected("unsupported rounding policy")

    @property
    def units(self):
        return frozenset(c.unit for c in self.components)

    @property
    def digest(self):
        return digest({
            "tariff_id": self.tariff_id, "version": self.version,
            "provider_id": self.provider_id, "model_id": self.model_id,
            "model_version": self.model_version, "operation": self.operation,
            "currency": self.currency, "rounding": self.rounding,
            "components": [[c.unit, c.numerator, c.denominator, c.billing_increment]
                           for c in self.components],
            "effective_from": self.effective_from, "effective_until": self.effective_until,
            "source_ref": self.source_ref, "verified_at": self.verified_at, "status": self.status,
        }, domain=TARIFF_DOMAIN)


def require_usable(tariff, *, tariff_id, version, pinned_digest, provider_id, model_id,
                   operation, now, external, model_version="synthetic-1"):
    """Reject anything but the exact pinned, approved, in-window, matching tariff."""
    if type(tariff) is not TariffVersion:
        raise TariffRejected("unknown tariff")
    if (type(version) is not int or type(external) is not bool
            or not _ident(tariff_id) or not _ident(provider_id) or not _ident(model_id)
            or not _ident(model_version) or not _ident(operation)):
        raise TariffRejected("invalid tariff version or execution class")
    if (tariff.tariff_id, tariff.version) != (tariff_id, version) or tariff.digest != pinned_digest:
        raise TariffRejected("tariff pin mismatch")
    if (tariff.provider_id, tariff.model_id, tariff.model_version, tariff.operation) != (
            provider_id, model_id, model_version, operation):
        raise TariffRejected("tariff does not cover this provider/model/operation")
    if tariff.status is not TariffStatus.APPROVED:
        raise TariffRejected("tariff not approved")
    if not _aware(now):
        raise TariffRejected("clock must be timezone-aware")
    if now < tariff.effective_from or (tariff.effective_until is not None and now >= tariff.effective_until):
        raise TariffRejected("tariff not effective")
    if tariff.verified_at > now:
        raise TariffRejected("verification cannot be in the future")
    if external:
        raise TariffRejected("external tariff admission is not implemented in the lab")
    if tariff.source_ref != SYNTHETIC_SOURCE or tariff.currency != "USD":
        raise TariffRejected("only synthetic USD tariffs are accepted in the lab")
    return tariff
