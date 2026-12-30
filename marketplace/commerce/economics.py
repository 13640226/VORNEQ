"""What one sale leaves for the platform. Fees are inputs, not constants."""
from .money import FULL, CommerceError, share, split, whole


def provider_fee(gross, percent_bp, fixed):
    """Rounded up: a cost must not look smaller than it is."""
    return -(-whole(gross, "gross") * whole(percent_bp, "percent_bp") // FULL) + whole(fixed, "fixed")


def sale_contribution(gross, vat_bp, commission_bp, percent_bp, fixed):
    """Commission minus processing. Payout, support, tax and hosting come on top."""
    return split(gross, vat_bp, commission_bp).commission - provider_fee(gross, percent_bp, fixed)


def break_even_price(vat_bp, commission_bp, percent_bp, fixed, limit=100_000):
    """Lowest price from which no sale up to ``limit`` costs the platform money."""
    price = limit
    while price and sale_contribution(price, vat_bp, commission_bp, percent_bp, fixed) >= 0:
        price -= 1
    if price == limit:
        raise CommerceError("this commission never covers the provider fee")
    return price + 1


def creator_month(sales, price, vat_bp, commission_bp, percent_bp, fixed, account_fee, payout_bp, payout_fixed):
    """Contribution of one selling creator with one payout a month."""
    seller = split(price, vat_bp, commission_bp).seller * whole(sales, "sales")
    payout = share(seller, payout_bp) + payout_fixed if seller else 0
    return sales * sale_contribution(price, vat_bp, commission_bp, percent_bp, fixed) - account_fee - payout
