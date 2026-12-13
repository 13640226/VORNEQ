"""Bounded synthetic research contracts. Not a trading or authorization engine."""
from dataclasses import dataclass, fields
from datetime import datetime, timedelta, timezone
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
import hashlib
import json
import unicodedata

MAX_BARS = 2048
MAX_BYTES = 4 * 1024 * 1024
MAX_DEPTH = 16
DOMAINS = frozenset(("research-spec/v1", "canonical-result/v1",
                     "execution-evidence/v1", "dataset/v1"))
EPOCH = datetime(2024, 1, 1, tzinfo=timezone.utc)


def require(condition, code):
    if not condition:
        raise ValueError(code)


def sealed(cls):
    # Adapt the one-shot construction lesson from Music Core V2, without
    # importing music-specific models. Trusted API, not an in-process sandbox.
    cls = dataclass(frozen=True, slots=True)(cls)
    init = cls.__init__
    names = tuple(f.name for f in fields(cls))

    def initialize(self, *args, **kwargs):
        require(not any(hasattr(self, name) for name in names), "REINITIALIZATION")
        init(self, *args, **kwargs)

    def deny(self, *args, **kwargs):
        raise ValueError("STATE_RESTORE_DENIED")

    cls.__init__ = initialize
    cls.__setstate__ = deny
    return cls


def text(value):
    require(type(value) is str and len(value) <= 4096, "TEXT")
    require(unicodedata.is_normalized("NFC", value), "NOT_NFC")
    require(not any(0xD800 <= ord(c) <= 0xDFFF for c in value), "SURROGATE")
    return value


def utc(value):
    require(type(value) is datetime and value.tzinfo is timezone.utc
            and value.fold == 0, "UTC_REQUIRED")
    return value


def stamp(value):
    return utc(value).isoformat(timespec="microseconds").replace("+00:00", "Z")


def number(value, scale, *, minimum=Decimal("0")):
    require(type(scale) is int and 0 <= scale <= 12, "SCALE")
    require(type(value) is Decimal and value.is_finite(), "FINITE_DECIMAL")
    require(len(value.as_tuple().digits) <= 32
            and abs(value.as_tuple().exponent) <= 32, "DECIMAL_BOUND")
    require(minimum <= value <= Decimal("1000000000000"), "DECIMAL_RANGE")
    with localcontext(Context(prec=50, rounding=ROUND_HALF_EVEN)):
        result = value.quantize(Decimal(1).scaleb(-scale))
    require(result == value, "EXCESS_PRECISION")
    return abs(result) if result.is_zero() else result


def _wire(value, depth=0, budget=None):
    if budget is None:
        budget = [120000, MAX_BYTES]
    budget[0] -= 1
    require(budget[0] >= 0, "NODE_BOUND")
    require(depth <= MAX_DEPTH, "DEPTH")
    t = type(value)
    if value is None or t is bool:
        return value
    if t is int:
        require(abs(value) <= 2**53 - 1, "INTEGER_RANGE")
        return value
    if t is str:
        text(value)
        budget[1] -= len(value.encode("utf-8"))
        require(budget[1] >= 0, "TEXT_BUDGET")
        return value
    if t in (list, tuple):
        require(len(value) <= MAX_BARS, "ARRAY_BOUND")
        return [_wire(v, depth+1, budget) for v in value]
    if t is dict:
        require(len(value) <= 128, "OBJECT_BOUND")
        for key in value:
            _wire(key, depth+1, budget)
        return {key: _wire(value[key], depth+1, budget)
                for key in sorted(value, key=lambda s: s.encode("utf-16-be"))}
    raise ValueError("WIRE_TYPE")


def canonical_bytes(value):
    # FRCP-1 subset: JSON-safe integers, NFC strings, explicit string
    # projection for Decimal/timestamps, UTF-16 key order. Not full JCS.
    raw = json.dumps(_wire(value), ensure_ascii=False, allow_nan=False,
                     separators=(",", ":")).encode("utf-8")
    require(len(raw) <= MAX_BYTES, "BYTE_BOUND")
    return raw


def decode_canonical(raw):
    require(type(raw) is bytes and len(raw) <= MAX_BYTES, "BYTE_BOUND")

    def pairs(items):
        result = {}
        for key, value in items:
            require(key not in result, "DUPLICATE_KEY")
            result[key] = value
        return result

    def refuse(_):
        raise ValueError("FLOAT_REFUSED")

    try:
        value = json.loads(raw.decode("utf-8"), object_pairs_hook=pairs,
                           parse_float=refuse, parse_constant=refuse)
    except (UnicodeError, RecursionError, OverflowError) as exc:
        raise ValueError("INVALID_WIRE") from exc
    require(canonical_bytes(value) == raw, "NONCANONICAL")
    return value


def digest(domain, payload):
    require(type(domain) is str and domain in DOMAINS, "DOMAIN")
    tag = hashlib.sha256(("vorneq/financial-research/" + domain).encode("ascii")).digest()
    return hashlib.sha256(tag + tag + canonical_bytes(payload)).hexdigest()


@sealed
class Instrument:
    symbol: str = "EURUSD"
    base: str = "EUR"
    quote: str = "USD"
    price_scale: int = 5
    pip: Decimal = Decimal("0.00010")

    def __post_init__(self):
        require(all(type(v) is str for v in (self.symbol, self.base, self.quote))
                and (self.symbol, self.base, self.quote) == ("EURUSD", "EUR", "USD"),
                "UNSUPPORTED_INSTRUMENT")
        require(type(self.price_scale) is int and self.price_scale == 5,
                "PRICE_SCALE")
        require(number(self.pip, 5) == Decimal("0.00010"), "PIP")
        object.__setattr__(self, "pip", number(self.pip, 5))

    def payload(self):
        return {"symbol": self.symbol, "base": self.base, "quote": self.quote,
                "price_scale": self.price_scale, "pip": format(self.pip, "f")}


@sealed
class MarketBar:
    instrument: Instrument
    opened_at: datetime
    closed_at: datetime
    available_at: datetime
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    volume_kind: str = "MISSING"
    volume: Decimal | None = None

    def __post_init__(self):
        require(type(self.instrument) is Instrument, "INSTRUMENT")
        for v in (self.opened_at, self.closed_at, self.available_at):
            utc(v)
        require(self.closed_at - self.opened_at == timedelta(hours=1)
                and self.available_at >= self.closed_at, "BAR_TIMING")
        require(self.opened_at.minute == self.opened_at.second == self.opened_at.microsecond == 0,
                "HOUR_ALIGNMENT")
        for name in ("open", "high", "low", "close"):
            value = number(getattr(self, name), self.instrument.price_scale,
                           minimum=Decimal("0.00001"))
            object.__setattr__(self, name, value)
        require(self.low <= self.open <= self.high and self.low <= self.close <= self.high,
                "OHLC")
        require(type(self.volume_kind) is str and self.volume_kind in
                ("MISSING", "TICK", "SYNTHETIC"), "VOLUME_KIND")
        if self.volume_kind == "MISSING":
            require(self.volume is None, "MISSING_VOLUME")
        else:
            require(self.volume is not None, "VOLUME_REQUIRED")
            object.__setattr__(self, "volume", number(self.volume, 0))

    def payload(self):
        return {"instrument": self.instrument.payload(),
                "opened_at": stamp(self.opened_at), "closed_at": stamp(self.closed_at),
                "available_at": stamp(self.available_at),
                **{name: format(getattr(self, name), "f")
                   for name in ("open", "high", "low", "close")},
                "volume_kind": self.volume_kind,
                "volume": None if self.volume is None else format(self.volume, "f")}


@sealed
class Dataset:
    scenario: str
    seed: int
    bars: tuple[MarketBar, ...]

    def __post_init__(self):
        require(type(self.scenario) is str and self.scenario in
                ("constant", "uptrend", "downtrend", "sideways", "volatile",
                 "price_gap", "extreme"), "SCENARIO")
        require(type(self.seed) is int and 0 <= self.seed < 2**32, "SEED")
        require(type(self.bars) in (tuple, list) and 0 < len(self.bars) <= MAX_BARS,
                "BARS")
        copied = tuple(self.bars)
        require(all(type(b) is MarketBar for b in copied), "BAR_TYPE")
        object.__setattr__(self, "bars", copied)

    def payload(self):
        return {"schema": "frcp-1", "source": "synthetic://vorneq/forex/v1",
                "synthetic": True, "calendar": "continuous_fixture_hours",
                "scenario": self.scenario, "seed": self.seed,
                "bars": [bar.payload() for bar in self.bars]}

    @property
    def sha256(self):
        return digest("dataset/v1", self.payload())


def generate(scenario, seed, count=100):
    require(type(count) is int and 1 <= count <= MAX_BARS, "COUNT")
    require(type(seed) is int and 0 <= seed < 2**32, "SEED")
    require(scenario in ("constant", "uptrend", "downtrend", "sideways",
                         "volatile", "price_gap", "extreme"), "SCENARIO")
    instrument = Instrument()
    bars = []
    state = seed
    for i in range(count):
        state = (1664525 * state + 1013904223) % 2**32
        offset = {"constant": 0, "uptrend": i, "downtrend": -i,
                  "sideways": state % 21 - 10, "volatile": state % 401 - 200,
                  "price_gap": 500 if i >= count//2 else 0,
                  "extreme": 25000 if i >= count//2 else 0}[scenario]
        # Fixed decimal construction from integer ticks, independent of ambient context.
        ticks = 109000 + offset
        digits = str(ticks)
        price = Decimal(digits[:-5] + "." + digits[-5:])
        opened = EPOCH + timedelta(hours=i)
        closed = opened + timedelta(hours=1)
        bars.append(MarketBar(instrument, opened, closed, closed,
                              price, price, price, price))
    return Dataset(scenario, seed, tuple(bars))


def quality(dataset, expected_digest):
    require(type(dataset) is Dataset, "DATASET")
    issues = []
    seen = set()
    previous = None
    for bar in dataset.bars:
        if bar.opened_at in seen:
            issues.append("DUPLICATE")
        seen.add(bar.opened_at)
        if previous is not None:
            delta = bar.opened_at - previous
            if delta <= timedelta(0):
                issues.append("OUT_OF_ORDER")
            elif delta != timedelta(hours=1):
                issues.append("MISSING_INTERVAL")
        previous = bar.opened_at
    if dataset.sha256 != expected_digest:
        issues.append("DATASET_DIGEST")
    return tuple(dict.fromkeys(issues))


def observe(dataset, decision_at):
    """Only bars whose availability time is not later than the decision."""
    require(type(dataset) is Dataset, "DATASET")
    utc(decision_at)
    return tuple(bar for bar in dataset.bars if bar.available_at <= decision_at)


def simulated_pnl(instrument, entry, exit_, quantity, cost, direction="long"):
    """USD-only reference calculation; cost is total explicit simulated USD cost."""
    require(type(instrument) is Instrument, "INSTRUMENT")
    require(type(direction) is str and direction in ("long", "short"), "DIRECTION")
    entry = number(entry, instrument.price_scale, minimum=Decimal("0.00001"))
    exit_ = number(exit_, instrument.price_scale, minimum=Decimal("0.00001"))
    quantity = number(quantity, 8, minimum=Decimal("0.00000001"))
    cost = number(cost, 8)
    with localcontext(Context(prec=50, rounding=ROUND_HALF_EVEN)):
        gross = (exit_ - entry) * quantity
        if direction == "short":
            gross = -gross
        settled = (gross - cost).quantize(Decimal("0.01"))
        return abs(settled) if settled.is_zero() else settled
