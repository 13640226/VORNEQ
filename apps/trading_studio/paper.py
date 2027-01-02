"""Paper account: simulated orders, fills, positions and risk limits.

Long only, no leverage, one account currency. All money is Decimal cents.
Fills use the first bar that opens at or after the order was placed, so a
decision can never trade at a price it has already seen. All orders of the
account together share one volume limit per bar. It comes from the last completed
bar, because nobody knows a bar's own volume at its open. What does not fit stays open.

A bar shows that a price was reached, not when. A fill inside a bar therefore has an
interval and no time, and the order of such fills (stops before targets) is a cautious
assumption, not an observation.
"""
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, Context, Decimal, localcontext
from functools import wraps
from threading import RLock

from qualification.financial_research_core.core import number, require, utc

from .market import Bar, Instrument, require_fresh

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
BUY, SELL = "BUY", "SELL"
MARKET, LIMIT, STOP = "MARKET", "LIMIT", "STOP"
OPEN, PARTIALLY_FILLED, FILLED = "OPEN", "PARTIALLY_FILLED", "FILLED"
REJECTED, CANCELLED, EXPIRED = "REJECTED", "CANCELLED", "EXPIRED"
ACTIVE = (OPEN, PARTIALLY_FILLED)
VENUE = "PAPER"
AT_OPEN, INSIDE_BAR = "AT_OPEN", "INSIDE_BAR"
ARITHMETIC = Context(prec=50, rounding=ROUND_HALF_EVEN)


def exact(function):
    """Fixed decimal settings, whatever the calling program uses."""
    @wraps(function)
    def run(*args, **kwargs):
        with localcontext(ARITHMETIC):
            return function(*args, **kwargs)
    return run


def _money(value: Decimal, rounding=ROUND_HALF_EVEN) -> Decimal:
    return value.quantize(CENT, rounding=rounding)


def _serial(method):
    """One change at a time per account, also when several threads call it."""
    method = exact(method)

    @wraps(method)
    def run(self, *args, **kwargs):
        with self._lock:
            return method(self, *args, **kwargs)
    return run


def _share(value, code):
    require(type(value) is Decimal and value.is_finite() and 0 < value <= 1, code)


@dataclass(frozen=True)
class Costs:
    """Fee and slippage in basis points of the traded value or price."""
    fee_bps: Decimal = Decimal(10)
    minimum_fee: Decimal = Decimal("0.00")
    slippage_bps: Decimal = Decimal(5)
    max_volume_share: Decimal = Decimal("0.1")

    def __post_init__(self):
        for value in (self.fee_bps, self.slippage_bps):
            require(number(value, 4) <= 1000, "COST_RANGE")
        number(self.minimum_fee, 2)
        _share(self.max_volume_share, "VOLUME_SHARE")

    @exact
    def fee(self, value: Decimal) -> Decimal:
        return max(_money(value * self.fee_bps / 10000, ROUND_CEILING), self.minimum_fee)

    @exact
    def slip(self, price: Decimal, side: str, scale: int) -> Decimal:
        """Always against the account, rounded against the account."""
        step = Decimal(1).scaleb(-scale)
        moved = price * (1 + (self.slippage_bps if side == BUY else -self.slippage_bps) / 10000)
        return max(moved.quantize(step, rounding=ROUND_CEILING if side == BUY else ROUND_FLOOR), step)


@dataclass(frozen=True)
class Limits:
    """Shares of current equity, except drawdown (peak), daily loss (day start) and total loss (start).

    The loss limits are triggers, checked when a bar ends. The real loss can be larger.
    """
    max_position: Decimal = Decimal("0.25")
    max_exposure: Decimal = Decimal("1")
    max_asset_class: Decimal = Decimal("1")
    max_daily_loss: Decimal = Decimal("0.05")
    max_drawdown: Decimal = Decimal("0.2")
    max_open_orders: int = 20
    max_price_age: timedelta = timedelta(days=4)
    max_total_loss: Decimal | None = None  # of the initial cash; off unless set, and no resume lifts it

    def __post_init__(self):
        for name in ("max_position", "max_exposure", "max_asset_class", "max_daily_loss", "max_drawdown"):
            _share(getattr(self, name), "LIMIT_RANGE")
        if self.max_total_loss is not None:
            _share(self.max_total_loss, "LIMIT_RANGE")
        require(type(self.max_open_orders) is int and 1 <= self.max_open_orders <= 1000, "LIMIT_RANGE")
        require(type(self.max_price_age) is timedelta and self.max_price_age > timedelta(0), "LIMIT_RANGE")


@dataclass(frozen=True)
class Order:
    client_id: str
    instrument: Instrument
    side: str
    kind: str
    quantity: Decimal
    price: Decimal | None = None
    group: str | None = None  # alternatives: what one order fills, the others lose
    venue: str = VENUE
    expires_at: datetime | None = None  # no bar that ends later can fill the order

    def __post_init__(self):
        for value in (self.client_id,) if self.group is None else (self.client_id, self.group):
            require(type(value) is str and 0 < len(value) <= 64 and value.isascii() and value.isprintable(),
                    "ORDER_ID")
        require(self.venue == VENUE, "REAL_EXECUTION_FORBIDDEN")
        require(type(self.instrument) is Instrument, "INSTRUMENT")
        require(self.side in (BUY, SELL) and self.kind in (MARKET, LIMIT, STOP), "ORDER_KIND")
        self.instrument.quantity(self.quantity)
        require((self.kind == MARKET) == (self.price is None), "ORDER_PRICE")
        if self.price is not None:
            self.instrument.price(self.price)
        if self.expires_at is not None:
            utc(self.expires_at)


@dataclass(frozen=True)
class Fill:
    quantity: Decimal
    price: Decimal
    value: Decimal
    fee: Decimal
    at: datetime | None  # only an opening has a known time
    realized: Decimal | None
    timing: str  # AT_OPEN or INSIDE_BAR
    opened_at: datetime  # the bar that served the order
    closed_at: datetime
    reference: Decimal  # price before slippage
    slippage: Decimal  # money lost to slippage, never negative


@dataclass(frozen=True)
class Ticket:
    order: Order
    status: str
    placed_at: datetime
    sequence: int
    reason: str = ""
    fills: tuple[Fill, ...] = ()
    reduced: Decimal = Decimal(0)  # filled by another order of the same group
    triggered: bool = False  # a stop that was touched stays a market order

    @property
    @exact
    def filled(self) -> Decimal:
        return sum((f.quantity for f in self.fills), Decimal(0))

    @property
    @exact
    def remaining(self) -> Decimal:
        return self.order.quantity - self.filled - self.reduced

    @property
    @exact
    def value(self) -> Decimal:
        return sum((f.value for f in self.fills), ZERO)

    @property
    @exact
    def fee(self) -> Decimal:
        return sum((f.fee for f in self.fills), ZERO)

    @property
    @exact
    def slippage(self) -> Decimal:
        return sum((f.slippage for f in self.fills), ZERO)

    @property
    @exact
    def fill_price(self) -> Decimal | None:
        """Exact for one price, otherwise the average rounded to 8 digits."""
        if len({f.price for f in self.fills}) < 2:
            return self.fills[0].price if self.fills else None
        return (sum(f.quantity * f.price for f in self.fills) / self.filled).quantize(Decimal("1E-8"))

    @property
    def filled_at(self) -> datetime | None:
        """Time of the last fill; None also when it happened inside a bar."""
        return self.fills[-1].at if self.fills else None

    @property
    @exact
    def realized(self) -> Decimal | None:
        results = [f.realized for f in self.fills if f.realized is not None]
        return sum(results, ZERO) if results else None


@dataclass(frozen=True)
class Position:
    quantity: Decimal
    cost: Decimal  # including buy fees


@dataclass(frozen=True)
class Breach:
    """A loss limit was exceeded when a bar ended."""
    reason: str
    at: datetime  # end of the bar, when it was noticed
    limit: Decimal  # allowed share
    reference: Decimal  # equity the loss is measured from
    equity: Decimal

    @property
    @exact
    def observed(self) -> Decimal:
        """Share that was really lost."""
        return 1 - self.equity / self.reference

    @property
    @exact
    def overshoot(self) -> Decimal:
        return self.observed - self.limit


@dataclass(frozen=True)
class Resume:
    reason: str
    halted: str  # what had stopped the account
    at: datetime | None


class PaperAccount:
    """One user's simulated account. The owner is checked by the caller.

    It lives in memory only: when the program ends, the account is gone, with its
    limits and everything measured against them. That is no ``resume``.
    """

    def __init__(self, cash: Decimal, *, currency: str = "USD", costs: Costs = Costs(), limits: Limits = Limits()):
        self._lock = RLock()
        self.initial = self.cash = number(cash, 2, minimum=CENT)
        require(type(costs) is Costs and type(limits) is Limits, "CONFIGURATION")
        require(type(currency) is str and len(currency) == 3 and currency.isascii() and currency.isupper(), "CURRENCY")
        self.currency, self.costs, self.limits = currency, costs, limits
        self.positions: dict[Instrument, Position] = {}
        self.tickets: dict[str, Ticket] = {}
        self.prices: dict[Instrument, Bar] = {}
        self.realized = ZERO
        self.peak = self.day_start = self.initial
        self.day: date | None = None
        self.now: datetime | None = None
        self.halted = ""
        self.breaches: tuple[Breach, ...] = ()
        self.resumes: tuple[Resume, ...] = ()
        self._noticed: set[str] = set()  # limits already reported since the last resume
        # In the order the account worked through them. Inside a bar that is no observed order.
        self.executions: list[tuple[Order, Fill]] = []
        self.log: list[tuple[datetime | None, str, str]] = []

    # -- valuation ---------------------------------------------------------

    @exact
    def value(self, instrument: Instrument) -> Decimal:
        held = self.positions.get(instrument)
        return _money(held.quantity * self.prices[instrument].close) if held else ZERO

    @property
    @exact
    def exposure(self) -> Decimal:
        return sum((self.value(i) for i in self.positions), ZERO)

    @property
    @exact
    def equity(self) -> Decimal:
        return self.cash + self.exposure

    @property
    @exact
    def unrealized(self) -> Decimal:
        return self.exposure - sum((p.cost for p in self.positions.values()), ZERO)

    @property
    @exact
    def reserved(self) -> Decimal:
        """Cash that open purchases may still need, including their fees."""
        return sum((value + fee for _, value, fee in self._purchases()), ZERO)

    @property
    @exact
    def buying_power(self) -> Decimal:
        return max(self.cash - self.reserved, ZERO)

    def _active(self) -> list[Ticket]:
        return [t for t in self.tickets.values() if t.status in ACTIVE]

    def _alternatives(self, side: str, size, *more: Ticket) -> list[Ticket]:
        """Active orders of one side; of each group only the largest counts."""
        best: dict[tuple, Ticket] = {}
        for ticket in [*self._active(), *more]:
            order = ticket.order
            if order.side == side:
                key = (order.group is None, order.group or order.client_id)
                if key not in best or size(ticket) > size(best[key]):
                    best[key] = ticket
        return list(best.values())

    def _estimate(self, ticket: Ticket) -> tuple[Instrument, Decimal, Decimal]:
        """(instrument, value, fee) that the open rest of a purchase may cost."""
        order, instrument = ticket.order, ticket.order.instrument
        price = self.prices[instrument].close if order.price is None or ticket.triggered else order.price
        if order.kind != LIMIT:
            price = self.costs.slip(price, BUY, instrument.price_scale)
        value = _money(ticket.remaining * price)
        return instrument, value, self.costs.fee(ticket.value + value) - ticket.fee

    def _purchases(self, *more: Ticket) -> list[tuple[Instrument, Decimal, Decimal]]:
        return [self._estimate(t) for t in self._alternatives(BUY, lambda t: sum(self._estimate(t)[1:]), *more)]

    # -- risk ----------------------------------------------------------------

    @_serial
    def halt(self, reason: str) -> None:
        """Stop all new risk. Selling what is held stays possible."""
        require(type(reason) is str and 0 < len(reason) <= 64, "HALT_REASON")
        if not self.halted:
            self.halted = reason
            self._note("HALT", reason)
        for ticket in self._active():
            if ticket.order.side == BUY:
                self._close(ticket, CANCELLED, "HALTED")

    @_serial
    def resume(self, reason: str = "UNSPECIFIED") -> None:
        """Deliberate restart: daily loss and drawdown are measured from here on.

        The total loss always counts from the initial cash, so it cannot be resumed.
        """
        require(type(reason) is str and 0 < len(reason) <= 64, "RESUME_REASON")
        require("TOTAL_LOSS" not in self._noticed, "TOTAL_LOSS")
        self.resumes += (Resume(reason, self.halted, self.now),)
        self.halted, self.peak, self.day_start = "", self.equity, self.equity
        self._noticed.clear()
        self._note("RESUME", reason)

    def _risk(self, instrument: Instrument, purchases) -> str:
        """Reason to refuse these purchases together, or an empty string."""
        fees = sum((fee for _, _, fee in purchases), ZERO)
        equity = self.equity - fees

        def total(match):
            return (sum((self.value(i) for i in self.positions if match(i)), ZERO)
                    + sum((value for i, value, _ in purchases if match(i)), ZERO))
        if self.halted:
            return "HALTED"
        if sum((value for _, value, _ in purchases), ZERO) + fees > self.cash:
            return "INSUFFICIENT_FUNDS"
        if total(lambda i: i == instrument) > equity * self.limits.max_position:
            return "POSITION_LIMIT"
        if total(lambda i: i.asset_class == instrument.asset_class) > equity * self.limits.max_asset_class:
            return "ASSET_CLASS_LIMIT"
        if total(lambda i: True) > equity * self.limits.max_exposure:
            return "EXPOSURE_LIMIT"
        return ""

    def _check_losses(self) -> None:
        equity = self.equity
        self.peak = max(self.peak, equity)
        for reason, limit, reference in (("TOTAL_LOSS", self.limits.max_total_loss, self.initial),
                                         ("DAILY_LOSS", self.limits.max_daily_loss, self.day_start),
                                         ("DRAWDOWN", self.limits.max_drawdown, self.peak)):
            if limit is not None and reason not in self._noticed and equity < reference * (1 - limit):
                self._noticed.add(reason)
                self.breaches += (Breach(reason, self.now, limit, reference, equity),)
                self.halt(reason)

    # -- orders --------------------------------------------------------------

    @_serial
    def submit(self, order: Order, now: datetime) -> Ticket:
        """Accept, refuse or recognise an order. A repeated ID never trades twice."""
        require(type(order) is Order, "ORDER")
        utc(now)
        known = self.tickets.get(order.client_id)
        if known is not None:
            require(known.order == order, "ORDER_ID_CONFLICT")
            return known
        require(self.now is None or now >= self.now, "TIME_REVERSED")
        reason = self._refusal(order, now)
        ticket = Ticket(order, REJECTED if reason else OPEN, now, len(self.tickets) + 1, reason)
        self.tickets[order.client_id] = ticket
        self._note(ticket.status, f"{order.client_id} {reason}".strip(), now)
        return ticket

    def _refusal(self, order: Order, now: datetime) -> str:
        if order.instrument.currency != self.currency:
            return "CURRENCY"
        bar = self.prices.get(order.instrument)
        if bar is None:
            return "NO_MARKET_DATA"
        try:
            require_fresh(bar, now, self.limits.max_price_age)
        except ValueError as exc:
            return str(exc)
        if order.expires_at is not None and order.expires_at <= now:
            return "ALREADY_EXPIRED"
        active = self._active()
        if len(active) >= self.limits.max_open_orders:
            return "TOO_MANY_ORDERS"
        if order.group and any(t.order.group == order.group and (t.order.side, t.order.instrument)
                               != (order.side, order.instrument) for t in active):
            return "GROUP_MISMATCH"
        ticket = Ticket(order, OPEN, now, 0)
        if order.side == SELL:
            held = self.positions.get(order.instrument)
            selling = sum((t.remaining for t in self._alternatives(SELL, lambda t: t.remaining, ticket)
                           if t.order.instrument == order.instrument), Decimal(0))
            return "" if held and selling <= held.quantity else "INSUFFICIENT_POSITION"
        return self._risk(order.instrument, self._purchases(ticket))

    @_serial
    def cancel(self, client_id: str) -> Ticket:
        ticket = self.tickets.get(client_id)
        require(ticket is not None and ticket.status in ACTIVE, "ORDER_NOT_OPEN")
        return self._close(ticket, CANCELLED, "USER")

    # -- market ----------------------------------------------------------------

    def on_bar(self, instrument: Instrument, bar: Bar) -> tuple[Ticket, ...]:
        """Advance one completed bar of one instrument."""
        return self.on_bars({instrument: bar})

    @_serial
    def on_bars(self, bars: dict[Instrument, Bar]) -> tuple[Ticket, ...]:
        """Advance completed bars of one period: fill, revalue, check limits.

        Everything is validated before anything changes. Orders that execute at
        the open come first, so nothing at the open can spend money or use a
        position that only appears later inside the bar.
        """
        require(type(bars) is dict and bars and all(type(i) is Instrument and type(b) is Bar
                                                    for i, b in bars.items()), "BAR")
        opened, closed = next((b.opened_at, b.closed_at) for b in bars.values())
        require(all((b.opened_at, b.closed_at) == (opened, closed) for b in bars.values()), "BARS_NOT_ALIGNED")
        for instrument, bar in bars.items():
            before = self.prices.get(instrument)
            require(before is None or opened >= before.closed_at, "BAR_REPLAYED")
            for name in ("open", "high", "low", "close"):
                instrument.price(getattr(bar, name))
        require(self.now is None or closed >= self.now, "BAR_OUT_OF_ORDER")
        if self.day is None or opened.date() > self.day:
            self.day, self.day_start = opened.date(), self.equity
        for ticket in self._active():
            limit = ticket.order.expires_at
            if limit is not None and (limit <= opened or ticket.order.instrument in bars and limit < closed):
                self._close(ticket, EXPIRED, "TIME")
        due = []
        for ticket in self._active():
            order = ticket.order
            if order.instrument in bars and ticket.placed_at <= opened:
                hit = self._trigger(ticket, bars[order.instrument])
                if hit is not None:
                    # Pessimistic inside the bar: stops before targets.
                    due.append(((hit[0], order.kind != STOP, order.side == BUY, ticket.sequence),
                                order.client_id, hit[1], hit[2]))
        left = {i: self.prices[i].volume * self.costs.max_volume_share for i in bars if i in self.prices}
        touched = []
        for (inside, *_), client_id, price, reference in sorted(due):
            ticket = self.tickets[client_id]
            if ticket.status not in ACTIVE:
                continue  # its group was filled in this very bar
            instrument = ticket.order.instrument
            if ticket.order.kind == STOP and not ticket.triggered:
                ticket = self.tickets[client_id] = replace(ticket, triggered=True)
            step = Decimal(1).scaleb(-instrument.quantity_scale)
            quantity = min(ticket.remaining, left[instrument].quantize(step, rounding=ROUND_FLOOR))
            if quantity > 0:
                done = self._fill(ticket, quantity, price, reference, INSIDE_BAR if inside else AT_OPEN, opened, closed)
                left[instrument] -= done.filled - ticket.filled
                touched.append(client_id)
        self.prices.update(bars)
        self.now = closed
        self._check_losses()
        return tuple(self.tickets[client_id] for client_id in touched)

    def _trigger(self, ticket: Ticket, bar: Bar) -> tuple[int, Decimal, Decimal] | None:
        """(0 at the open or 1 inside the bar, price, price before slippage), or None."""
        order, buy = ticket.order, ticket.order.side == BUY

        def slip(price):
            return self.costs.slip(price, order.side, order.instrument.price_scale)
        if order.kind == MARKET or ticket.triggered:
            return 0, slip(bar.open), bar.open
        if order.kind == LIMIT:
            # Trading exactly at the limit does not prove that this order was
            # served, so the price must go through it (or open beyond it).
            if bar.open < order.price if buy else bar.open > order.price:
                return 0, bar.open, bar.open
            return (1, order.price, order.price) if (bar.low < order.price if buy else bar.high > order.price) else None
        if bar.open >= order.price if buy else bar.open <= order.price:
            return 0, slip(bar.open), bar.open
        return ((1, slip(order.price), order.price)
                if (bar.high >= order.price if buy else bar.low <= order.price) else None)

    def _fill(self, ticket: Ticket, quantity: Decimal, price: Decimal, reference: Decimal, timing: str,
              opened: datetime, closed: datetime) -> Ticket:
        order, instrument = ticket.order, ticket.order.instrument
        failed = CANCELLED if ticket.fills else REJECTED
        value = _money(quantity * price)
        fee = self.costs.fee(ticket.value + value) - ticket.fee  # the minimum applies once per order
        held = self.positions.get(instrument)
        realized = None
        if order.side == BUY:
            reason = self._risk(instrument, [(instrument, value, fee)])  # price moved since the order
            if reason:
                return self._close(ticket, failed, reason)
            self.cash -= value + fee
            self.positions[instrument] = Position((held.quantity if held else 0) + quantity,
                                                  (held.cost if held else ZERO) + value + fee)
        else:
            if held is None or quantity > held.quantity:
                return self._close(ticket, failed, "INSUFFICIENT_POSITION")
            if self.cash + value - fee < 0:
                return self._close(ticket, failed, "INSUFFICIENT_FUNDS")  # minimum fee above proceeds
            cost = held.cost if quantity == held.quantity else _money(held.cost * quantity / held.quantity)
            realized = value - fee - cost
            self.cash += value - fee
            self.realized += realized
            if quantity == held.quantity:
                del self.positions[instrument]
            else:
                self.positions[instrument] = Position(held.quantity - quantity, held.cost - cost)
        fill = Fill(quantity, price, value, fee, opened if timing == AT_OPEN else None, realized, timing,
                    opened, closed, reference, abs(value - _money(quantity * reference)))
        self.executions.append((order, fill))
        ticket = replace(ticket, fills=(*ticket.fills, fill))
        complete = ticket.remaining == 0
        ticket = self._close(ticket, FILLED if complete else PARTIALLY_FILLED, "")
        for other in self._active():
            if order.group and other.order.group == order.group and other.order.client_id != order.client_id:
                if complete or other.remaining <= quantity:
                    self._close(other, CANCELLED, "GROUP_FILLED")
                else:
                    self.tickets[other.order.client_id] = replace(other, reduced=other.reduced + quantity)
        return ticket

    def _close(self, ticket: Ticket, status: str, reason: str) -> Ticket:
        ticket = replace(ticket, status=status, reason=reason)
        self.tickets[ticket.order.client_id] = ticket
        self._note(status, f"{ticket.order.client_id} {reason}".strip())
        return ticket

    def _note(self, kind: str, text: str, at: datetime | None = None) -> None:
        self.log.append((at or self.now, kind, text))


@exact
def volatility_size(instrument: Instrument, equity: Decimal, risk_share: Decimal, atr: Decimal,
                    multiple: Decimal) -> Decimal:
    """Quantity that loses risk_share of equity if price falls multiple * ATR."""
    _share(risk_share, "RISK_SHARE")
    require(all(type(v) is Decimal and v.is_finite() and v > 0 for v in (equity, atr, multiple)), "SIZE_INPUT")
    step = Decimal(1).scaleb(-instrument.quantity_scale)
    return (equity * risk_share / (atr * multiple)).quantize(step, rounding=ROUND_FLOOR)


@exact
def risk_reward(entry: Decimal, stop: Decimal, target: Decimal) -> Decimal:
    """Planned gain per unit of planned loss of a purchase, before costs."""
    require(all(type(v) is Decimal and v.is_finite() for v in (entry, stop, target))
            and 0 < stop < entry < target, "RISK_REWARD_INPUT")
    return (target - entry) / (entry - stop)
