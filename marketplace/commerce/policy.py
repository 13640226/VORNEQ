"""Commission hypotheses of program V6.0. No tariff is approved."""
from dataclasses import dataclass
from types import MappingProxyType

from .money import FULL, CommerceError, whole


@dataclass(frozen=True)
class CommissionPolicy:
    version: str
    rates: MappingProxyType  # category -> basis points of the net price
    approved: bool = False

    def __post_init__(self):
        for category, rate in self.rates.items():
            if whole(rate, category) > FULL:
                raise CommerceError(f"rate of {category} exceeds the price")
        object.__setattr__(self, "rates", MappingProxyType(dict(self.rates)))

    def rate(self, category):
        if category not in self.rates:
            raise CommerceError(f"no commission rate for {category!r}")
        return self.rates[category]


HYPOTHESIS_V6 = CommissionPolicy("V6-HYPOTHESIS", {
    "digital": 1500, "application": 1500, "game": 1500, "music": 1500, "video": 1500,
    "animation": 1500, "education": 1500, "ai_agent": 1500,
    "service": 1000, "membership": 1000, "support": 500,
})

# Existing Product.category values. "other" needs a decision and stays unmapped.
PRODUCT_CATEGORY = MappingProxyType({
    "ebook": "digital", "template": "digital", "artwork": "digital",
    "course": "education", "audio": "music", "software": "application",
})
