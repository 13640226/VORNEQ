"""Technical indicators on Decimal input.

Every function returns one value per input position and None while there is
not enough data. Position i depends on input 0..i only, never on later bars.
Formulas follow the usual Wilder definitions where they exist.
"""
from decimal import Decimal, localcontext
from functools import wraps

from qualification.financial_research_core.core import require

HUNDRED = Decimal(100)
ZERO = Decimal(0)


def _exact(function):
    @wraps(function)
    def run(*args, **kwargs):
        with localcontext() as context:
            context.prec = 40
            return function(*args, **kwargs)
    return run


def _period(value, minimum=1):
    require(type(value) is int and minimum <= value <= 1000, "PERIOD")


def _values(values):
    require(all(type(v) is Decimal and v.is_finite() for v in values), "FINITE_DECIMAL")
    return list(values)


@_exact
def sma(values, period):
    _period(period)
    values, total, out = _values(values), ZERO, []
    for i, value in enumerate(values):
        total += value
        if i >= period:
            total -= values[i - period]
        out.append(total / period if i + 1 >= period else None)
    return out


@_exact
def ema(values, period):
    """Seeded with the SMA of the first `period` values."""
    _period(period)
    values, out, current = _values(values), [], None
    for i, value in enumerate(values):
        if i + 1 == period:
            current = sum(values[:period]) / period
        elif i + 1 > period:
            current += (value - current) * 2 / (period + 1)
        out.append(current)
    return out


def _wilder(values, period, start):
    """Wilder smoothing of values[start:], seeded with a plain average."""
    out, current = [None] * len(values), None
    for i in range(start + period - 1, len(values)):
        current = (sum(values[start:start + period]) / period if current is None
                   else (current * (period - 1) + values[i]) / period)
        out[i] = current
    return out


@_exact
def rsi(values, period=14):
    _period(period)
    values = _values(values)
    changes = [ZERO][:len(values)] + [b - a for a, b in zip(values, values[1:])]
    gains = _wilder([max(c, ZERO) for c in changes], period, 1)
    losses = _wilder([max(-c, ZERO) for c in changes], period, 1)
    out = []
    for gain, loss in zip(gains, losses):
        if gain is None:
            out.append(None)
        elif gain == loss == 0:
            out.append(Decimal(50))  # no movement: neutral by convention
        else:
            out.append(HUNDRED * gain / (gain + loss))
    return out


@_exact
def macd(values, fast=12, slow=26, signal=9):
    """(line, signal, histogram)."""
    _period(signal)
    require(type(fast) is int and type(slow) is int and fast < slow, "PERIOD")
    line = [None if a is None or b is None else a - b for a, b in zip(ema(values, fast), ema(values, slow))]
    start = next((i for i, v in enumerate(line) if v is not None), len(line))
    smooth = [None] * start + ema(line[start:], signal)
    return line, smooth, [None if s is None else v - s for v, s in zip(line, smooth)]


@_exact
def deviation(values, period):
    """Population standard deviation over a moving window."""
    out = []
    for i, mean in enumerate(sma(values, period)):
        window = values[i + 1 - period:i + 1] if mean is not None else ()
        out.append(None if mean is None else (sum((v - mean) ** 2 for v in window) / period).sqrt())
    return out


@_exact
def bollinger(values, period=20, width=Decimal(2)):
    """(lower, middle, upper)."""
    require(type(width) is Decimal and width.is_finite() and width > 0, "WIDTH")
    middle, spread = sma(values, period), deviation(values, period)
    return ([None if m is None else m - width * s for m, s in zip(middle, spread)], middle,
            [None if m is None else m + width * s for m, s in zip(middle, spread)])


def _ranges(bars):
    out = []
    for i, bar in enumerate(bars):
        before = bars[i - 1].close if i else bar.close
        out.append(max(bar.high - bar.low, abs(bar.high - before), abs(bar.low - before)))
    return out


@_exact
def atr(bars, period=14):
    _period(period)
    return _wilder(_ranges(bars), period, 0)


@_exact
def vwap(bars, period):
    """Rolling volume-weighted typical price; None when nothing was traded."""
    _period(period)
    out = []
    for i in range(len(bars)):
        window = bars[i + 1 - period:i + 1] if i + 1 >= period else ()
        volume = sum((b.volume for b in window), ZERO)
        out.append(sum((b.high + b.low + b.close) / 3 * b.volume for b in window) / volume if volume else None)
    return out


@_exact
def stochastic(bars, period=14, smooth=3):
    """(%K, %D). A window without any range is neutral (50)."""
    _period(period)
    _period(smooth)
    k = []
    for i, bar in enumerate(bars):
        if i + 1 < period:
            k.append(None)
            continue
        window = bars[i + 1 - period:i + 1]
        low, high = min(b.low for b in window), max(b.high for b in window)
        k.append(HUNDRED * (bar.close - low) / (high - low) if high > low else Decimal(50))
    start = min(period - 1, len(k))
    return k, [None] * start + sma(k[start:], smooth)


@_exact
def adx(bars, period=14):
    """(ADX, +DI, -DI) after Wilder."""
    _period(period, 2)
    if not bars:
        return [], [], []
    up, down = [ZERO], [ZERO]
    for before, bar in zip(bars, bars[1:]):
        rise, fall = bar.high - before.high, before.low - bar.low
        up.append(rise if rise > fall and rise > 0 else ZERO)
        down.append(fall if fall > rise and fall > 0 else ZERO)
    true = _wilder(_ranges(bars), period, 1)
    plus, minus, dx = [], [], []
    for a, b, t in zip(_wilder(up, period, 1), _wilder(down, period, 1), true):
        if t is None:
            plus.append(None)
            minus.append(None)
            dx.append(ZERO)
            continue
        p, m = (HUNDRED * a / t, HUNDRED * b / t) if t else (ZERO, ZERO)
        plus.append(p)
        minus.append(m)
        dx.append(HUNDRED * abs(p - m) / (p + m) if p + m else ZERO)
    return _wilder(dx, period, period), plus, minus


@_exact
def on_balance_volume(bars):
    total, out = ZERO, []
    for i, bar in enumerate(bars):
        if i:
            before = bars[i - 1].close
            total += bar.volume if bar.close > before else -bar.volume if bar.close < before else ZERO
        out.append(total)
    return out


def _windows(items, period):
    """Per position the last `period` items, or None while there are fewer."""
    _period(period)
    return [items[i + 1 - period:i + 1] if i + 1 >= period else None for i in range(len(items))]


def _typical(bars):
    return [(b.high + b.low + b.close) / 3 for b in bars]


@_exact
def rate_of_change(values, period=12):
    """Percent change against the value `period` positions earlier."""
    _period(period)
    values = _values(values)
    return [None if i < period or values[i - period] == 0 else HUNDRED * (v / values[i - period] - 1)
            for i, v in enumerate(values)]


@_exact
def commodity_channel_index(bars, period=20):
    """Lambert's factor 0.015; a window without any deviation is neutral (0)."""
    out = []
    for window in _windows(_typical(bars), period):
        if window is None:
            out.append(None)
            continue
        mean = sum(window) / period
        spread = sum(abs(v - mean) for v in window) / period
        out.append((window[-1] - mean) / (Decimal("0.015") * spread) if spread else ZERO)
    return out


@_exact
def money_flow_index(bars, period=14):
    """First value at position `period`; without any flow neutral (50)."""
    _period(period)
    typical, up, down = _typical(bars), [ZERO][:len(bars)], [ZERO][:len(bars)]
    for i in range(1, len(bars)):
        flow = typical[i] * bars[i].volume
        up.append(flow if typical[i] > typical[i - 1] else ZERO)
        down.append(flow if typical[i] < typical[i - 1] else ZERO)
    out = []
    for i in range(len(bars)):
        gain, loss = (sum(x[i + 1 - period:i + 1], ZERO) for x in (up, down))
        out.append(None if i < period else HUNDRED * gain / (gain + loss) if gain + loss else Decimal(50))
    return out


@_exact
def donchian(bars, period=20):
    """(lower, middle, upper) including the current bar.

    A breakout rule must compare the price with the previous position; the
    current bar can never leave a channel that already contains it.
    """
    windows = _windows(bars, period)
    lower = [None if w is None else min(b.low for b in w) for w in windows]
    upper = [None if w is None else max(b.high for b in w) for w in windows]
    return lower, [None if a is None else (a + b) / 2 for a, b in zip(lower, upper)], upper


@_exact
def keltner(bars, period=20, atr_period=10, width=Decimal(2)):
    """(lower, middle, upper): EMA of the close and a multiple of the ATR."""
    require(type(width) is Decimal and width.is_finite() and width > 0, "WIDTH")
    middle, spread = ema([b.close for b in bars], period), atr(bars, atr_period)
    middle = [None if s is None else m for m, s in zip(middle, spread)]
    return ([None if m is None else m - width * s for m, s in zip(middle, spread)], middle,
            [None if m is None else m + width * s for m, s in zip(middle, spread)])


@_exact
def parabolic_sar(bars, step=Decimal("0.02"), limit=Decimal("0.2")):
    """(stop, rising) after Wilder; the first position has no value.

    The first direction follows the first two closes; equal closes count as
    rising. The value of a bar uses earlier bars, except on the bar that
    touches it: there it becomes the extreme point of the ended trend.
    """
    require(all(type(v) is Decimal and v.is_finite() for v in (step, limit)) and 0 < step <= limit <= 1, "STEP")
    stops, rising = [None][:len(bars)], [None][:len(bars)]
    if len(bars) < 2:
        return stops, rising
    up = bars[1].close >= bars[0].close
    stop, extreme, speed = (bars[0].low, bars[1].high, step) if up else (bars[0].high, bars[1].low, step)
    for i in range(1, len(bars)):
        bar, recent = bars[i], bars[max(0, i - 2):i]
        if i > 1:
            stop += speed * (extreme - stop)
            stop = min(stop, *(b.low for b in recent)) if up else max(stop, *(b.high for b in recent))
        if bar.low <= stop if up else bar.high >= stop:
            up, stop = not up, extreme
            stop = max(stop, bar.high) if not up else min(stop, bar.low)
            extreme, speed = bar.high if up else bar.low, step
        elif bar.high > extreme if up else bar.low < extreme:
            extreme, speed = bar.high if up else bar.low, min(speed + step, limit)
        stops.append(stop)
        rising.append(up)
    return stops, rising


@_exact
def ichimoku(bars, fast=9, middle=26, slow=52):
    """(conversion, base, span A, span B) as visible at each position.

    Both spans are the values computed `middle` positions earlier, which is
    where a chart draws them. The lagging span is left out on purpose: it is
    the close moved back in time and would be a look into the future here.
    """
    require(all(type(v) is int for v in (fast, middle, slow)) and 0 < fast < middle < slow, "PERIOD")
    conversion, base, wide = (donchian(bars, n)[1] for n in (fast, middle, slow))
    leading = [None if b is None else (a + b) / 2 for a, b in zip(conversion, base)]
    delay = [None] * min(middle, len(bars))
    return conversion, base, (delay + leading)[:len(bars)], (delay + wide)[:len(bars)]


@_exact
def fibonacci_retracement(start, end, ratios=tuple(Decimal(r) for r in ("0.236", "0.382", "0.5", "0.618", "0.786"))):
    """Price levels between two known turning points, measured back from `end`.

    Choosing the points is the caller's job. A turning point is only known
    some bars after it happened; using it earlier would be a look ahead.
    """
    start, end, *ratios = _values((start, end, *ratios))
    require(start != end and ratios and all(0 <= r <= 1 for r in ratios), "RETRACEMENT")
    return tuple(end - r * (end - start) for r in ratios)
