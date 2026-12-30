"""Backtest on the paper account itself, so both follow the same rules.

A strategy sees completed bars only; its order fills at the next open. This
measures one rule on one series. It is no forecast and no recommendation.
"""
from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal, localcontext
from typing import Callable

from qualification.financial_research_core.core import require

from . import indicators
from .market import Series
from .paper import BUY, FILLED, LIMIT, MARKET, SELL, STOP, Costs, Limits, Order, PaperAccount, _share

ENTER, EXIT, HOLD = "ENTER", "EXIT", "HOLD"
MAX_BACKTEST_BARS = 3000  # indicators are recomputed per bar on purpose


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
    max_drawdown: Decimal
    exposure: Decimal
    win_rate: Decimal | None
    profit_factor: Decimal | None
    sharpe: Decimal | None
    sortino: Decimal | None
    benchmark_return: Decimal
    halted: str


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
    require(type(series) is Series and type(plan) is Plan, "INPUT")
    require(len(series.bars) <= MAX_BACKTEST_BARS, "TOO_MANY_BARS")
    require(type(start) is int and 0 <= start < len(series.bars) - 1, "START")
    instrument, decide = series.instrument, STRATEGIES[plan.strategy]
    account = PaperAccount(cash, currency=instrument.currency, costs=costs, limits=limits)
    equity, held_bars, serial = [account.equity], 0, 0
    step = Decimal(1).scaleb(-instrument.quantity_scale)

    def place(side, kind, quantity, price=None, group=None):
        nonlocal serial
        serial += 1
        account.submit(Order(f"backtest-{serial}", instrument, side, kind, quantity, price, group), bar.closed_at)

    for i in range(start, len(series.bars)):
        bar = series.bars[i]
        filled = account.on_bar(instrument, bar)
        equity.append(account.equity)
        position = account.positions.get(instrument)
        held_bars += position is not None
        if i == len(series.bars) - 1:
            break
        for ticket in filled:
            if ticket.status == FILLED and ticket.order.side == BUY and position:
                _protect(plan, instrument, ticket, position, f"exit-{serial}", place)
        signal = decide(series.bars[:i + 1], *plan.parameters)
        waiting = any(t.status == "OPEN" and t.order.kind == MARKET for t in account.tickets.values())
        if signal == ENTER and position is None and not waiting:
            quantity = (account.equity * plan.size / bar.close).quantize(step, rounding=ROUND_FLOOR)
            if quantity > 0:
                place(BUY, MARKET, quantity)
        elif signal == EXIT and position is not None and not waiting:
            for ticket in list(account.tickets.values()):
                if ticket.status == "OPEN":
                    account.cancel(ticket.order.client_id)
            place(SELL, MARKET, position.quantity)
    return _report(series, start, account, equity, held_bars, costs)


def _protect(plan, instrument, ticket, position, group, place):
    step = Decimal(1).scaleb(-instrument.price_scale)
    for share, kind, sign in ((plan.stop_loss, STOP, -1), (plan.take_profit, LIMIT, 1)):
        if share is not None:
            price = max((ticket.fill_price * (1 + sign * share)).quantize(step), step)
            place(SELL, kind, position.quantity, price, group)


def _report(series, start, account, equity, held_bars, costs) -> Report:
    closed = [t.realized for t in account.tickets.values() if t.realized is not None]
    wins, losses = sum(r for r in closed if r > 0), -sum(r for r in closed if r < 0)
    window = series.bars[start:]
    with localcontext() as context:
        context.prec = 40
        year = 252 if series.instrument.asset_class == "STOCK" else 365 if series.timeframe == "1d" else 8760
        sharpe, sortino = _ratios(equity, year)
        # Buy at the first open, value at the last close, same costs once.
        entry = costs.slip(window[0].open, BUY, series.instrument.price_scale)
        benchmark = window[-1].close / (entry * (1 + costs.fee_bps / 10000)) - 1
        return Report(series.source, series.synthetic, len(window), tuple(equity), len(closed),
                      sum((t.fee for t in account.tickets.values()), Decimal("0.00")),
                      equity[-1] / equity[0] - 1, _drawdown(equity), Decimal(held_bars) / len(window),
                      Decimal(sum(r > 0 for r in closed)) / len(closed) if closed else None,
                      wins / losses if losses else None, sharpe, sortino, benchmark, account.halted)


@dataclass(frozen=True)
class Fold:
    chosen: Plan
    in_sample: Report
    out_of_sample: Report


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
