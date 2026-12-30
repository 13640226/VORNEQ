"""Paper account: simulated orders, fills, positions and risk limits.

Long only, no leverage, one account currency. All money is Decimal cents.
Fills use the first bar that opens at or after the order was placed, so a
decision can never trade at a price it has already seen.
"""
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, Decimal, localcontext
from functools import wraps
from threading import RLock

from qualification.financial_research_core.core import number, require, utc

from .market import Bar, Instrument, require_fresh

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
BUY, SELL = "BUY", "SELL"
MARKET, LIMIT, STOP = "MARKET", "LIMIT", "STOP"
OPEN, FILLED, REJECTED, CANCELLED = "OPEN", "FILLED", "REJECTED", "CANCELLED"
VENUE = "PAPER"


def _money(value: Decimal, rounding=ROUND_HALF_EVEN) -> Decimal:
    with localcontext() as context:
        context.prec = 50
        return value.quantize(CENT, rounding=rounding)


def _serial(method):
    """One change at a time per account, also when several threads call it."""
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

    def fee(self, value: Decimal) -> Decimal:
        return max(_money(value * self.fee_bps / 10000, ROUND_CEILING), self.minimum_fee)

    def slip(self, price: Decimal, side: str, scale: int) -> Decimal:
        """Always against the account, rounded against the account."""
        step = Decimal(1).scaleb(-scale)
        moved = price * (1 + (self.slippage_bps if side == BUY else -self.slippage_bps) / 10000)
        return max(moved.quantize(step, rounding=ROUND_CEILING if side == BUY else ROUND_FLOOR), step)


@dataclass(frozen=True)
class Limits:
    """Shares of current equity, except drawdown (peak) and daily loss (day start)."""
    max_position: Decimal = Decimal("0.25")
    max_exposure: Decimal = Decimal("1")
    max_daily_loss: Decimal = Decimal("0.05")
    max_drawdown: Decimal = Decimal("0.2")
    max_open_orders: int = 20
    max_price_age: timedelta = timedelta(days=4)

    def __post_init__(self):
        for name in ("max_position", "max_exposure", "max_daily_loss", "max_drawdown"):
            _share(getattr(self, name), "LIMIT_RANGE")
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
    group: str | None = None  # one fill cancels the other orders of the group
    venue: str = VENUE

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


@dataclass(frozen=True)
class Ticket:
    order: Order
    status: str
    placed_at: datetime
    sequence: int
    reason: str = ""
    fill_price: Decimal | None = None
    fee: Decimal = ZERO
    filled_at: datetime | None = None
    realized: Decimal | None = None


@dataclass(frozen=True)
class Position:
    quantity: Decimal
    cost: Decimal  # including buy fees


class PaperAccount:
    """One user's simulated account. The owner is checked by the caller."""

    def __init__(self, cash: Decimal, *, currency: str = "USD", costs: Costs = Costs(), limits: Limits = Limits()):
        self._lock = RLock()
        self.initial = self.cash = number(cash, 2, minimum=CENT)
        require(type(costs) is Costs and type(limits) is Limits, "CONFIGURATION")
        self.currency, self.costs, self.limits = currency, costs, limits
        self.positions: dict[Instrument, Position] = {}
        self.tickets: dict[str, Ticket] = {}
        self.prices: dict[Instrument, Bar] = {}
        self.realized = ZERO
        self.peak = self.day_start = self.initial
        self.day = None
        self.now: datetime | None = None
        self.halted = ""
        self.log: list[tuple[datetime | None, str, str]] = []

    # -- valuation ---------------------------------------------------------

    def value(self, instrument: Instrument) -> Decimal:
        held = self.positions.get(instrument)
        return _money(held.quantity * self.prices[instrument].close) if held else ZERO

    @property
    def exposure(self) -> Decimal:
        return sum((self.value(i) for i in self.positions), ZERO)

    @property
    def equity(self) -> Decimal:
        return self.cash + self.exposure

    @property
    def unrealized(self) -> Decimal:
        return self.exposure - sum((p.cost for p in self.positions.values()), ZERO)

    # -- risk ----------------------------------------------------------------

    @_serial
    def halt(self, reason: str) -> None:
        """Stop all new risk. Selling what is held stays possible."""
        require(type(reason) is str and 0 < len(reason) <= 64, "HALT_REASON")
        if not self.halted:
            self.halted = reason
            self._note("HALT", reason)
        for ticket in list(self.tickets.values()):
            if ticket.status == OPEN and ticket.order.side == BUY:
                self._close(ticket, CANCELLED, "HALTED")

    @_serial
    def resume(self) -> None:
        """Deliberate restart: loss limits are measured from here on."""
        self.halted, self.peak, self.day_start = "", self.equity, self.equity
        self._note("RESUME", "")

    def _risk(self, instrument: Instrument, value: Decimal, fee: Decimal) -> str:
        """Reason to refuse a purchase of this value, or an empty string."""
        equity = self.equity - fee
        if self.halted:
            return "HALTED"
        if value + fee > self.cash:
            return "INSUFFICIENT_FUNDS"
        if self.value(instrument) + value > equity * self.limits.max_position:
            return "POSITION_LIMIT"
        if self.exposure + value > equity * self.limits.max_exposure:
            return "EXPOSURE_LIMIT"
        return ""

    def _check_losses(self) -> None:
        equity = self.equity
        self.peak = max(self.peak, equity)
        if equity < self.day_start * (1 - self.limits.max_daily_loss):
            self.halt("DAILY_LOSS")
        if equity < self.peak * (1 - self.limits.max_drawdown):
            self.halt("DRAWDOWN")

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
        if sum(t.status == OPEN for t in self.tickets.values()) >= self.limits.max_open_orders:
            return "TOO_MANY_ORDERS"
        if order.side == SELL:
            held = self.positions.get(order.instrument)
            return "" if held and order.quantity <= held.quantity else "INSUFFICIENT_POSITION"
        value = _money(order.quantity * (order.price or bar.close))
        return self._risk(order.instrument, value, self.costs.fee(value))

    @_serial
    def cancel(self, client_id: str) -> Ticket:
        ticket = self.tickets.get(client_id)
        require(ticket is not None and ticket.status == OPEN, "ORDER_NOT_OPEN")
        return self._close(ticket, CANCELLED, "USER")

    # -- market ----------------------------------------------------------------

    @_serial
    def on_bar(self, instrument: Instrument, bar: Bar) -> tuple[Ticket, ...]:
        """Advance one completed bar: fill due orders, revalue, check limits."""
        require(type(bar) is Bar and type(instrument) is Instrument, "BAR")
        before = self.prices.get(instrument)
        require(before is None or bar.opened_at >= before.closed_at, "BAR_REPLAYED")
        for name in ("open", "high", "low", "close"):
            instrument.price(getattr(bar, name))
        if bar.opened_at.date() != self.day:
            self.day, self.day_start = bar.opened_at.date(), self.equity
        due = [t for t in self.tickets.values() if t.status == OPEN and t.order.instrument == instrument
               and t.placed_at <= bar.opened_at]
        # Pessimistic inside one bar: stops before everything else.
        due.sort(key=lambda t: (t.order.kind != STOP, t.sequence))
        filled = []
        for ticket in due:
            if self.tickets[ticket.order.client_id].status != OPEN:
                continue  # cancelled by its group in this very bar
            price = self._trigger(ticket.order, bar)
            if price is not None and ticket.order.quantity <= bar.volume * self.costs.max_volume_share:
                filled.append(self._fill(ticket, price, bar))
        self.prices[instrument] = bar
        self.now = bar.closed_at if self.now is None else max(self.now, bar.closed_at)
        self._check_losses()
        return tuple(filled)

    def _trigger(self, order: Order, bar: Bar) -> Decimal | None:
        scale, buy = order.instrument.price_scale, order.side == BUY
        if order.kind == MARKET:
            return self.costs.slip(bar.open, order.side, scale)
        if order.kind == LIMIT:
            # Trading exactly at the limit does not prove that this order was
            # served, so the price must go through it (or open beyond it).
            if buy:
                return min(bar.open, order.price) if min(bar.low, bar.open) < order.price else None
            return max(bar.open, order.price) if max(bar.high, bar.open) > order.price else None
        if buy:
            return self.costs.slip(max(bar.open, order.price), BUY, scale) if bar.high >= order.price else None
        return self.costs.slip(min(bar.open, order.price), SELL, scale) if bar.low <= order.price else None

    def _fill(self, ticket: Ticket, price: Decimal, bar: Bar) -> Ticket:
        order, instrument = ticket.order, ticket.order.instrument
        value = _money(order.quantity * price)
        fee = self.costs.fee(value)
        held = self.positions.get(instrument)
        realized = None
        if order.side == BUY:
            reason = self._risk(instrument, value, fee)  # price moved since the order
            if reason:
                return self._close(ticket, REJECTED, reason)
            self.cash -= value + fee
            self.positions[instrument] = Position((held.quantity if held else 0) + order.quantity,
                                                  (held.cost if held else ZERO) + value + fee)
        else:
            if held is None or order.quantity > held.quantity:
                return self._close(ticket, REJECTED, "INSUFFICIENT_POSITION")
            if self.cash + value - fee < 0:
                return self._close(ticket, REJECTED, "INSUFFICIENT_FUNDS")  # minimum fee above proceeds
            with localcontext() as context:
                context.prec = 50
                cost = (held.cost if order.quantity == held.quantity
                        else _money(held.cost * order.quantity / held.quantity))
            realized = value - fee - cost
            self.cash += value - fee
            self.realized += realized
            if order.quantity == held.quantity:
                del self.positions[instrument]
            else:
                self.positions[instrument] = Position(held.quantity - order.quantity, held.cost - cost)
        done = self._close(replace(ticket, fill_price=price, fee=fee, filled_at=bar.opened_at, realized=realized),
                           FILLED, "")
        if order.group:
            for other in list(self.tickets.values()):
                if other.status == OPEN and other.order.group == order.group:
                    self._close(other, CANCELLED, "GROUP_FILLED")
        return done

    def _close(self, ticket: Ticket, status: str, reason: str) -> Ticket:
        ticket = replace(ticket, status=status, reason=reason)
        self.tickets[ticket.order.client_id] = ticket
        self._note(status, f"{ticket.order.client_id} {reason}".strip())
        return ticket

    def _note(self, kind: str, text: str, at: datetime | None = None) -> None:
        self.log.append((at or self.now, kind, text))


def volatility_size(instrument: Instrument, equity: Decimal, risk_share: Decimal, atr: Decimal,
                    multiple: Decimal) -> Decimal:
    """Quantity that loses risk_share of equity if price falls multiple * ATR."""
    _share(risk_share, "RISK_SHARE")
    require(all(type(v) is Decimal and v.is_finite() and v > 0 for v in (equity, atr, multiple)), "SIZE_INPUT")
    step = Decimal(1).scaleb(-instrument.quantity_scale)
    return (equity * risk_share / (atr * multiple)).quantize(step, rounding=ROUND_FLOOR)
