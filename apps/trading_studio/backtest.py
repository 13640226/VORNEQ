"""Backtest on the paper account itself, so both follow the same rules.

A strategy sees completed bars only; its order fills at the next open. This
measures fixed rules on given series. It is no forecast and no recommendation.
"""
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal, localcontext
from typing import Callable

from qualification.financial_research_core.core import require

from . import indicators
from .market import Series
from .paper import ACTIVE, BUY, LIMIT, MARKET, SELL, STOP, Breach, Costs, Limits, Order, PaperAccount, _share, exact

ENTER, EXIT, HOLD = "ENTER", "EXIT", "HOLD"
MAX_BACKTEST_BARS = 3000  # indicators are recomputed per bar on purpose
MAX_PARTS = 20


def sma_cross(bars, fast: int, slow: int) -> str:
    require(type(fast) is int and type(slow) is int and 1 <= fast < slow, "PARAMETERS")
    closes = [b.close for b in bars[-slow:]]
    left, right = indicators.sma(closes, fast)[-1], indicators.sma(closes, slow)[-1]
    return HOLD if right is None else ENTER if left > right else EXIT


def rsi_reversion(bars, period: int, low: int, high: int) -> str:
    require(all(type(v) is int for v in (low, high)) and 0 < low < high < 100, "PARAMETERS")
    value = indicators.rsi([b.close for b in bars], period)[-1]
    return HOLD if value is None else ENTER if value < low else EXIT if value > high else HOLD


# Closed list. Strategies are reviewed code, never text from a user or a model.
STRATEGIES: dict[str, Callable] = {"sma_cross": sma_cross, "rsi_reversion": rsi_reversion}


@dataclass(frozen=True)
class Plan:
    strategy: str
    parameters: tuple[int, ...]
    size: Decimal = Decimal("0.2")  # share of equity per entry
    stop_loss: Decimal | None = None  # share below the entry price
    take_profit: Decimal | None = None

    def __post_init__(self):
        require(type(self.strategy) is str and self.strategy in STRATEGIES, "STRATEGY_NOT_LISTED")
        require(type(self.parameters) is tuple and all(type(p) is int for p in self.parameters), "PARAMETERS")
        _share(self.size, "SIZE")
        for value in (self.stop_loss, self.take_profit):
            if value is not None:
                _share(value, "EXIT_RANGE")
        require(self.stop_loss is None or self.stop_loss < 1, "EXIT_RANGE")


@dataclass(frozen=True)
class Report:
    """Metrics are None when the sample cannot support them."""
    source: str
    synthetic: bool  # must be shown wherever the figures are shown
    bars: int
    equity: tuple[Decimal, ...]
    trades: int
    fees: Decimal
    total_return: Decimal
    annual_return: Decimal | None  # None below one full year of bars
    max_drawdown: Decimal
    exposure: Decimal
    turnover: Decimal  # traded value divided by average equity
    win_rate: Decimal | None
    expectancy: Decimal | None  # average result of a closed trade
    profit_factor: Decimal | None
    sharpe: Decimal | None
    sortino: Decimal | None
    benchmark_return: Decimal
    halted: str
    breaches: tuple[Breach, ...]  # every loss limit that was exceeded, with time and real loss


def _ratios(equity, periods_per_year):
    """Annualised, zero risk-free rate, sample deviation."""
    steps = [b / a - 1 for a, b in zip(equity, equity[1:])]
    if len(steps) < 2:
        return None, None
    mean, year = sum(steps) / len(steps), Decimal(periods_per_year).sqrt()
    spread = (sum((s - mean) ** 2 for s in steps) / (len(steps) - 1)).sqrt()
    downside = (sum(min(s, Decimal(0)) ** 2 for s in steps) / len(steps)).sqrt()
    return mean / spread * year if spread else None, mean / downside * year if downside else None


def _drawdown(equity) -> Decimal:
    peak, worst = equity[0], Decimal(0)
    for value in equity:
        peak = max(peak, value)
        worst = max(worst, 1 - value / peak)
    return worst


def run(series: Series, plan: Plan, cash: Decimal, *, costs: Costs = Costs(), limits: Limits = Limits(),
        start: int = 0) -> Report:
    """Trade from bar `start`; earlier bars only warm up the indicators."""
    return run_portfolio(((series, plan),), cash, costs=costs, limits=limits, start=start)


@exact
def run_portfolio(parts: tuple[tuple[Series, Plan], ...], cash: Decimal, *, costs: Costs = Costs(),
                  limits: Limits = Limits(), start: int = 0) -> Report:
    """One account trades several instruments, each by its own plan.

    All series must have identical bar times. Mixing markets with different
    sessions would let a purchase use money that was only earned later.
    """
    require(type(parts) is tuple and 0 < len(parts) <= MAX_PARTS and all(
        type(p) is tuple and len(p) == 2 and type(p[0]) is Series and type(p[1]) is Plan for p in parts), "INPUT")
    first = parts[0][0]
    require(len({s.instrument for s, _ in parts}) == len(parts), "DUPLICATE_INSTRUMENT")
    require(all(s.synthetic == first.synthetic for s, _ in parts), "MIXED_ORIGIN")
    require(all((s.timeframe, s.instrument.asset_class) == (first.timeframe, first.instrument.asset_class)
                and [(b.opened_at, b.closed_at) for b in s.bars] == [(b.opened_at, b.closed_at) for b in first.bars]
                for s, _ in parts), "SERIES_NOT_ALIGNED")
    size = len(first.bars)
    require(size <= MAX_BACKTEST_BARS, "TOO_MANY_BARS")
    require(type(start) is int and 0 <= start < size - 1, "START")
    account = PaperAccount(cash, currency=first.instrument.currency, costs=costs, limits=limits)
    equity, held_bars = [account.equity], 0
    for i in range(start, size):
        touched = account.on_bars({s.instrument: s.bars[i] for s, _ in parts})
        equity.append(account.equity)
        held_bars += bool(account.positions)
        if i < size - 1:
            for series, plan in parts:
                _act(account, series, plan, i, touched)
    return _report(parts, start, account, equity, held_bars, costs)


def _act(account, series, plan, i, touched) -> None:
    """Decide after bar i closed; nothing here can trade before bar i + 1."""
    instrument, bar = series.instrument, series.bars[i]
    fills = [t for t in touched if t.order.instrument == instrument and t.fills
             and t.fills[-1].opened_at == bar.opened_at]
    bought = [t for t in fills if t.order.side == BUY]
    position = account.positions.get(instrument)

    def active():
        return [t for t in account.tickets.values() if t.status in ACTIVE and t.order.instrument == instrument]

    def withdraw(*sides):
        for ticket in active():
            if ticket.order.side in sides:
                account.cancel(ticket.order.client_id)

    def place(side, kind, quantity, price=None, group=None):
        account.submit(Order(f"backtest-{len(account.tickets) + 1}", instrument, side, kind, quantity, price, group),
                       bar.closed_at)

    stopped = any(t.triggered for t in active())
    if stopped or len(bought) < len(fills):
        withdraw(BUY)  # an exit has begun, so the rest of the entry is void
    if stopped and position:
        # Touched, but the volume limit was too small: leave completely at the next open.
        withdraw(SELL)
        place(SELL, MARKET, position.quantity)
    elif bought and position:
        # The position grew: protect all of it, not only the last part.
        withdraw(SELL)
        tick, group = Decimal(1).scaleb(-instrument.price_scale), f"exit-{len(account.tickets)}"
        for share, kind, sign in ((plan.stop_loss, STOP, -1), (plan.take_profit, LIMIT, 1)):
            if share is not None:
                price = max((bought[-1].fill_price * (1 + sign * share)).quantize(tick), tick)
                place(SELL, kind, position.quantity, price, group)
    signal = STRATEGIES[plan.strategy](series.bars[:i + 1], *plan.parameters)
    if signal == ENTER and position is None and not active():
        step = Decimal(1).scaleb(-instrument.quantity_scale)
        quantity = (account.equity * plan.size / bar.close).quantize(step, rounding=ROUND_FLOOR)
        if quantity > 0:
            place(BUY, MARKET, quantity)
    elif signal == EXIT and position is None:
        withdraw(BUY)
    elif signal == EXIT and not any(t.order.kind == MARKET and t.order.side == SELL for t in active()):
        withdraw(BUY, SELL)
        place(SELL, MARKET, position.quantity)


def _benchmark(series, start, costs) -> Decimal:
    """Buy at the first open, value at the last close, same costs once."""
    entry = costs.slip(series.bars[start].open, BUY, series.instrument.price_scale)
    return series.bars[-1].close / (entry * (1 + costs.fee_bps / 10000)) - 1


def _report(parts, start, account, equity, held_bars, costs) -> Report:
    tickets = account.tickets.values()
    closed = [t.realized for t in tickets if t.realized is not None]
    wins, losses = sum(r for r in closed if r > 0), -sum(r for r in closed if r < 0)
    first, bars = parts[0][0], len(parts[0][0].bars) - start
    with localcontext() as context:
        context.prec = 40
        year = 252 if first.instrument.asset_class == "STOCK" else 365 if first.timeframe == "1d" else 8760
        sharpe, sortino = _ratios(equity, year)
        growth = equity[-1] / equity[0]
        return Report(
            source="; ".join(s.source for s, _ in parts), synthetic=first.synthetic, bars=bars, equity=tuple(equity),
            trades=len(closed), fees=sum((t.fee for t in tickets), Decimal("0.00")), total_return=growth - 1,
            annual_return=growth ** (Decimal(year) / bars) - 1 if bars >= year else None,
            max_drawdown=_drawdown(equity), exposure=Decimal(held_bars) / bars,
            turnover=sum((t.value for t in tickets), Decimal(0)) / (sum(equity) / len(equity)),
            win_rate=Decimal(sum(r > 0 for r in closed)) / len(closed) if closed else None,
            expectancy=sum(closed) / len(closed) if closed else None,
            profit_factor=wins / losses if losses else None, sharpe=sharpe, sortino=sortino,
            # Several instruments: the same share of money in each.
            benchmark_return=sum(_benchmark(s, start, costs) for s, _ in parts) / len(parts), halted=account.halted,
            breaches=account.breaches)


@dataclass(frozen=True)
class Fold:
    chosen: Plan
    in_sample: Report
    out_of_sample: Report


@exact
def walk_forward(series: Series, plans: tuple[Plan, ...], cash: Decimal, *, train: int, test: int,
                 costs: Costs = Costs(), limits: Limits = Limits()) -> tuple[Fold, ...]:
    """Choose on past bars only, then measure on the following unseen bars."""
    require(type(plans) is tuple and plans and all(type(p) is Plan for p in plans), "PLANS")
    require(all(type(v) is int and v >= 2 for v in (train, test)) and train + test <= len(series.bars), "WINDOWS")
    folds = []
    for begin in range(0, len(series.bars) - train - test + 1, test):
        def cut(stop):
            return Series(series.instrument, series.timeframe, series.source, series.bars[begin:stop], series.holidays)
        past = cut(begin + train)
        tried = [run(past, plan, cash, costs=costs, limits=limits) for plan in plans]
        best = max(range(len(plans)), key=lambda n: (tried[n].total_return, -n))
        folds.append(Fold(plans[best], tried[best], run(cut(begin + train + test), plans[best], cash,
                                                        costs=costs, limits=limits, start=train)))
    return tuple(folds)
