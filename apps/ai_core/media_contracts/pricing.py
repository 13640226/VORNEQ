"""Integer multi-component pricing (MM-01-FIX).

Per component: billed = ceil(q / increment) * increment, then
cost = ceil(billed * numerator / denominator) in micro-currency. The total is
the sum of component costs. Every value is a plain ``int`` (``bool``, float,
Decimal and numeric strings are rejected) and bounded by the BigInteger column
limit 2**63 - 1. No real provider prices exist in this module.
"""
from dataclasses import dataclass
from enum import Enum

from .errors import PricingRejected

MAX_MICRO = 2**63 - 1


class PricingUnit(str, Enum):
    TOKEN_IN = "token_in"
    TOKEN_OUT = "token_out"
    IMAGE = "image"
    MILLISECOND_IN = "millisecond_in"
    MILLISECOND_OUT = "millisecond_out"
    FRAME = "frame"
    GENERATION = "generation"
    BYTE_SECOND = "byte_second"
    COMPUTE_MILLISECOND = "compute_millisecond"
    # CHARACTER / REQUEST only after verification against official provider docs.


def checked_int(value, name, *, minimum=0):
    if type(value) is not int or value < minimum or value > MAX_MICRO:
        raise PricingRejected(f"invalid {name}")
    return value


def _ceil_div(a, b):
    return -(-a // b)


@dataclass(frozen=True)
class PricingComponent:
    unit: PricingUnit
    numerator: int          # micro-currency per `denominator` billed units
    denominator: int
    billing_increment: int = 1

    def __post_init__(self):
        if type(self.unit) is not PricingUnit:
            raise PricingRejected("unknown pricing unit")
        checked_int(self.numerator, "numerator")
        checked_int(self.denominator, "denominator", minimum=1)
        checked_int(self.billing_increment, "billing increment", minimum=1)

    def cost(self, quantity):
        q = checked_int(quantity, "quantity")
        billed = _ceil_div(q, self.billing_increment) * self.billing_increment
        checked_int(billed, "billed quantity")
        result = _ceil_div(billed * self.numerator, self.denominator)
        if result > MAX_MICRO:
            raise PricingRejected("component cost overflow")
        return result


def total_cost(components, quantities):
    """Cost for exactly the units in ``components``; extra or missing units fail."""
    if type(components) is not tuple or not components:
        raise PricingRejected("components required")
    units = [c.unit for c in components if type(c) is PricingComponent]
    if len(units) != len(components) or len(set(units)) != len(units):
        raise PricingRejected("invalid or duplicate pricing component")
    if type(quantities) is not dict or not all(type(k) is PricingUnit for k in quantities):
        raise PricingRejected("quantities must be keyed by PricingUnit")
    if set(quantities) != set(units):
        raise PricingRejected("quantity units do not match tariff units")
    total = 0
    for component in components:
        total += component.cost(quantities[component.unit])
        if total > MAX_MICRO:
            raise PricingRejected("total cost overflow")
    return total


class SettlementOutcome(str, Enum):
    SETTLED = "settled"
    RECONCILIATION_REQUIRED = "reconciliation_required"


@dataclass(frozen=True)
class Settlement:
    outcome: SettlementOutcome
    reserved_micro: int
    observed_micro: int
    release_micro: int


def settle(reserved_micro, observed_micro):
    """Never caps silently: observed above reserved requires reconciliation."""
    reserved = checked_int(reserved_micro, "reserved amount")
    observed = checked_int(observed_micro, "observed amount")
    if observed > reserved:
        return Settlement(SettlementOutcome.RECONCILIATION_REQUIRED, reserved, observed, 0)
    return Settlement(SettlementOutcome.SETTLED, reserved, observed, reserved - observed)
