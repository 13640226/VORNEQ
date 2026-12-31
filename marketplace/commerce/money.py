"""Integer minor units only; amounts of different currencies never mix."""
from dataclasses import dataclass

EXPONENTS = {"EUR": 2, "USD": 2, "GBP": 2, "CHF": 2, "JPY": 0}
FULL = 10_000  # basis points


class CommerceError(ValueError):
    """The request is refused and nothing was booked."""


def whole(value, name, minimum=0):
    if type(value) is not int or value < minimum:
        raise CommerceError(f"{name} must be a whole number of at least {minimum}")
    return value


def share(amount, basis_points):
    """Part of a non-negative amount, half a minor unit rounded up."""
    return (whole(amount, "amount") * whole(basis_points, "basis_points") + FULL // 2) // FULL


def net_of(gross, vat_bp):
    """Net part of a price that already includes VAT, half a unit rounded up."""
    divisor = FULL + whole(vat_bp, "vat_bp")
    return (2 * whole(gross, "gross") * FULL + divisor) // (2 * divisor)


@dataclass(frozen=True)
class Split:
    """gross = vat + commission + seller, exactly."""
    gross: int
    vat: int
    commission: int
    seller: int


def split(gross, vat_bp, commission_bp):
    if whole(commission_bp, "commission_bp") > FULL:
        raise CommerceError("commission_bp must not exceed 10000")
    net = net_of(gross, vat_bp)
    commission = share(net, commission_bp)
    return Split(gross, gross - net, commission, net - commission)


def show(amount, currency):
    exponent = EXPONENTS[currency]
    sign, digits = "-" if amount < 0 else "", str(abs(amount)).rjust(exponent + 1, "0")
    return f"{sign}{digits[:-exponent]}.{digits[-exponent:]} {currency}" if exponent else f"{sign}{digits} {currency}"
