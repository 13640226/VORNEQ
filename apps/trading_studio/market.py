"""Instruments, validated price bars and a synthetic data source."""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from typing import Protocol

from qualification.financial_research_core.core import number, require, utc

STOCK, CRYPTO = "STOCK", "CRYPTO"
TIMEFRAMES = {"1h": timedelta(hours=1), "1d": timedelta(days=1)}
MAX_BARS = 20000
SYNTHETIC = "synthetic://"
PRICE_MIN = Decimal("0.00000001")


@dataclass(frozen=True)
class Instrument:
    symbol: str
    asset_class: str
    currency: str
    price_scale: int
    quantity_scale: int

    def __post_init__(self):
        require(type(self.symbol) is str and 1 <= len(self.symbol) <= 24 and self.symbol.isascii()
                and all(c.isupper() or c.isdigit() or c in "-./" for c in self.symbol), "SYMBOL")
        require(self.asset_class in (STOCK, CRYPTO), "ASSET_CLASS")
        require(type(self.currency) is str and len(self.currency) == 3 and self.currency.isascii()
                and self.currency.isupper(), "CURRENCY")
        require(type(self.price_scale) is int and 0 <= self.price_scale <= 8, "PRICE_SCALE")
        require(type(self.quantity_scale) is int and 0 <= self.quantity_scale <= 8, "QUANTITY_SCALE")

    def price(self, value) -> Decimal:
        return number(value, self.price_scale, minimum=PRICE_MIN)

    def quantity(self, value) -> Decimal:
        return number(value, self.quantity_scale, minimum=Decimal(1).scaleb(-self.quantity_scale))


@dataclass(frozen=True)
class Bar:
    opened_at: datetime
    closed_at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume: Decimal

    def __post_init__(self):
        utc(self.opened_at)
        utc(self.closed_at)
        require(self.opened_at < self.closed_at, "BAR_TIMING")
        for name in ("open", "high", "low", "close"):
            number(getattr(self, name), 8, minimum=PRICE_MIN)
        number(self.volume, 8)
        require(self.low <= min(self.open, self.close) and max(self.open, self.close) <= self.high, "OHLC")


@dataclass(frozen=True)
class Series:
    """Complete, ordered bars of one instrument, with their origin.

    A crypto market never closes, so any gap is an error. A stock series must
    contain every weekday except the holidays it names. Splits and dividends
    are not modelled: a raw series that contains one must not be used.
    """
    instrument: Instrument
    timeframe: str
    source: str
    bars: tuple[Bar, ...]
    holidays: frozenset[date] = frozenset()

    def __post_init__(self):
        require(type(self.instrument) is Instrument, "INSTRUMENT")
        require(type(self.timeframe) is str and self.timeframe in TIMEFRAMES, "TIMEFRAME")
        require(self.instrument.asset_class == CRYPTO or self.timeframe == "1d", "STOCK_TIMEFRAME")
        require(type(self.source) is str and 0 < len(self.source) <= 200, "SOURCE")
        # Invented instruments and synthetic origin belong together, both ways.
        require(self.synthetic == self.instrument.symbol.startswith("DEMO-"), "SYNTHETIC_LABEL")
        require(type(self.bars) is tuple and 0 < len(self.bars) <= MAX_BARS
                and all(type(b) is Bar for b in self.bars), "BARS")
        for bar in self.bars:
            for name in ("open", "high", "low", "close"):
                self.instrument.price(getattr(bar, name))
        for before, after in zip(self.bars, self.bars[1:]):
            require(after.opened_at > before.opened_at, "BAR_ORDER")
            require(after.opened_at >= before.closed_at, "BAR_OVERLAP")
        if self.instrument.asset_class == CRYPTO:
            step = TIMEFRAMES[self.timeframe]
            require(all(b.closed_at - b.opened_at == step for b in self.bars), "BAR_LENGTH")
            require(all(b.opened_at - a.opened_at == step for a, b in zip(self.bars, self.bars[1:])), "BAR_GAP")
        else:
            days = [b.opened_at.date() for b in self.bars]
            require(all(self._session(d) for d in days), "BAR_ON_CLOSED_DAY")
            require(all(b.closed_at.date() == b.opened_at.date() for b in self.bars), "BAR_LENGTH")
            for a, b in zip(days, days[1:]):
                missing = (a + timedelta(days=n) for n in range(1, (b - a).days))
                require(not any(self._session(d) for d in missing), "BAR_GAP")

    @property
    def synthetic(self) -> bool:
        return self.source.startswith(SYNTHETIC)

    def _session(self, day: date) -> bool:
        return day.weekday() < 5 and day not in self.holidays


def require_fresh(bar: Bar, now: datetime, max_age: timedelta) -> None:
    """Refuse a price from the future or one that is too old to act on."""
    utc(now)
    require(type(max_age) is timedelta and max_age > timedelta(0), "MAX_AGE")
    require(bar.closed_at <= now, "BAR_NOT_CLOSED")
    require(now - bar.closed_at <= max_age, "STALE_MARKET_DATA")


class MarketDataSource(Protocol):
    """Every future provider must return a validated Series with its origin."""
    def history(self, instrument: Instrument, timeframe: str, count: int) -> Series: ...


# Invented instruments. They are not quotes of any real security or coin.
DEMO_STOCK = Instrument("DEMO-STOCK", STOCK, "USD", 2, 0)
DEMO_COIN = Instrument("DEMO-COIN", CRYPTO, "USD", 2, 8)


@dataclass(frozen=True)
class SyntheticSource:
    """Repeatable pseudo-random prices from integer arithmetic only."""
    seed: int = 42

    def history(self, instrument: Instrument, timeframe: str, count: int) -> Series:
        require(instrument in (DEMO_STOCK, DEMO_COIN), "UNKNOWN_SYNTHETIC_INSTRUMENT")
        require(type(self.seed) is int and 0 <= self.seed < 2**32, "SEED")
        require(type(count) is int and 0 < count <= MAX_BARS, "COUNT")
        require(timeframe in TIMEFRAMES, "TIMEFRAME")
        state, cents, bars = self.seed, 10000, []
        stock = instrument.asset_class == STOCK
        opened = datetime(2024, 1, 1, tzinfo=timezone.utc)
        if stock:
            opened = datetime.combine(opened.date(), time(14, 30), timezone.utc)

        def draw(span):
            nonlocal state
            state = (1664525 * state + 1013904223) % 2**32
            return (state >> 8) % (2 * span + 1) - span

        while len(bars) < count:
            if not stock or opened.weekday() < 5:
                first = max(100, cents + draw(max(1, cents // 200)))
                last = max(100, first + draw(max(1, cents // 50)))
                high = max(first, last) + abs(draw(max(1, cents // 100)))
                low = max(1, min(first, last) - abs(draw(max(1, cents // 100))))
                bars.append(Bar(opened, opened + (timedelta(hours=6, minutes=30) if stock else TIMEFRAMES[timeframe]),
                                *(Decimal(v).scaleb(-2) for v in (first, high, low, last)),
                                Decimal(100000 + draw(50000))))
                cents = last
            opened += timedelta(days=1) if stock else TIMEFRAMES[timeframe]
        return Series(instrument, timeframe, f"{SYNTHETIC}vorneq/trading/v1?seed={self.seed}", tuple(bars))
