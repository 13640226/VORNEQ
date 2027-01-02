"""Backtest on the paper account itself, so both follow the same rules.

A strategy sees completed bars only; its order fills at the next open. This
measures fixed rules on given series. It is no forecast and no recommendation.
"""
from dataclasses import dataclass, fields, replace
from datetime import date, datetime, timedelta
from decimal import ROUND_FLOOR, Decimal, localcontext
from typing import Callable

from qualification.financial_research_core.core import digest, require, stamp

from . import indicators
from .market import Series
from .paper import (
    ACTIVE, BUY, CENT, LIMIT, MARKET, SELL, STOP, ZERO, Breach, Costs, Fill, Limits, Order, PaperAccount, _money, _share, exact,
)

ENTER, EXIT, HOLD = "ENTER", "EXIT", "HOLD"
MAX_BACKTEST_BARS = 3000  # indicators are recomputed per bar on purpose
MAX_PARTS = 20
BLOCK = 1000  # items per digest, below the list limit of the digest functions
MIN_OBSERVATIONS = 30  # below this a ratio is not shown; above it, it is still no proof of anything
SELECTED, NOT_SELECTED, FAILED = "SELECTED", "NOT_SELECTED", "FAILED"
SELECTION = "HIGHEST_TOTAL_RETURN_THEN_FIRST_LISTED"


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
class Identity:
    """Digests of what went in and what came out. They show equality, not correctness."""
    data: str
    configuration: str  # costs, limits and first traded bar
    strategy: str
    starting_cash: Decimal
    seeds: tuple[str | None, ...]  # one per series; None when its source names none
    code_sha: str | None
    inputs: str  # all of the above together
    result: str

    @property
    def code_sha_status(self) -> str:
        """The core cannot see which code it is, so it never confirms this value."""
        return "NOT_STATED" if self.code_sha is None else "STATED_BY_CALLER"


@dataclass(frozen=True)
class Ratio:
    """A figure for display, together with how much it rests on."""
    name: str
    value: Decimal | None
    observations: int
    status: str  # SHOWN, TOO_FEW or UNDEFINED
    interval: str = "NOT_CALCULATED"  # there is no confidence interval


@dataclass(frozen=True)
class Benchmark:
    name: str
    rule: str
    equity: tuple[Decimal, ...]
    total_return: Decimal
    difference: Decimal  # return of the run minus return of the benchmark
    relative: Decimal | None  # final equity of the run divided by that of the benchmark
    observations: int
    sharpe: Decimal | None
    sharpe_difference: Decimal | None


@dataclass(frozen=True)
class RoundTrip:
    """From no position back to no position, in however many parts."""
    symbol: str
    entry: Fill  # the first one
    exit: Fill  # the last one
    exit_kind: str  # MARKET, LIMIT or STOP
    entries: int  # number of executions
    exits: int
    realized: Decimal


@dataclass(frozen=True)
class OpenPosition:
    symbol: str
    quantity: Decimal
    cost: Decimal  # including buy fees
    value: Decimal  # at the last close; selling would still cost something


@dataclass(frozen=True)
class Report:
    """Metrics are None when the sample cannot support them."""
    source: str
    synthetic: bool  # must be shown wherever the figures are shown
    bars: int
    equity: tuple[Decimal, ...]
    trades: int
    fees: Decimal
    slippage: Decimal  # money lost against the price before slippage
    total_return: Decimal
    annual_return: Decimal | None  # None below one full year of bars
    max_drawdown: Decimal
    time_in_market: Decimal  # share of bars that ended with any position, however small
    capital_exposure: Decimal  # average share of equity that was invested
    turnover: Decimal  # traded value divided by average equity
    win_rate: Decimal | None
    expectancy: Decimal | None  # average result of a closed trade
    profit_factor: Decimal | None
    sharpe: Decimal | None
    sortino: Decimal | None
    ratios: tuple[Ratio, ...]  # these are the ones to show
    benchmarks: tuple[Benchmark, ...]
    round_trips: tuple[RoundTrip, ...]
    partial_exits: int  # sales that left a part of the position
    open_positions: tuple[OpenPosition, ...]
    halted: str
    breaches: tuple[Breach, ...]  # every loss limit that was exceeded, with time and real loss
    identity: Identity

    @property
    def exposure(self) -> Decimal:
        """Older name of time_in_market."""
        return self.time_in_market

    @property
    def benchmark_return(self) -> Decimal:
        return next(b.total_return for b in self.benchmarks if b.name == "BUY_AND_HOLD")


def _plain(value):
    """One spelling per value, so equal inputs have equal digests."""
    if type(value) is Decimal:
        return format((value + 0).normalize(), "f")
    if type(value) is timedelta:
        return str(value // timedelta(microseconds=1))
    if type(value) is datetime:
        return stamp(value)
    if type(value) is date:
        return value.isoformat()
    if type(value) is int:
        return str(value)
    return [_plain(v) for v in value] if type(value) in (tuple, list) else value


def _record(item) -> dict:
    return {f.name: _plain(getattr(item, f.name)) for f in fields(item)}


def _blocks(domain, kind, items) -> list[str]:
    return [digest(domain, {"schema": "trading-block-1", "kind": kind, "first": n, "items": items[n:n + BLOCK]})
            for n in range(0, len(items), BLOCK)]


@exact
def data_identity(series: tuple[Series, ...]) -> str:
    return digest("dataset/v1", {"schema": "trading-data-1", "series": [{
        "symbol": s.instrument.symbol, "asset_class": s.instrument.asset_class, "currency": s.instrument.currency,
        "price_scale": s.instrument.price_scale, "quantity_scale": s.instrument.quantity_scale,
        "timeframe": s.timeframe, "source": s.source, "holidays": _plain(sorted(s.holidays)), "count": len(s.bars),
        "bars": _blocks("dataset/v1", "bars", [_plain((b.opened_at, b.closed_at, b.open, b.high, b.low, b.close, b.volume))
                                               for b in s.bars])} for s in series]})


def _inputs(parts, cash, costs, limits, start, code_sha) -> dict:
    """Every field of an Identity except the result."""
    require(code_sha is None or type(code_sha) is str and len(code_sha) == 40
            and all(c in "0123456789abcdef" for c in code_sha), "CODE_SHA")
    seeds = tuple(s.source.partition("?seed=")[2] or None for s, _ in parts)
    known = {
        "data": data_identity(tuple(s for s, _ in parts)),
        "configuration": digest("research-spec/v1", {"schema": "trading-configuration-1", "costs": _record(costs),
                                                     "limits": _record(limits), "start": start}),
        "strategy": digest("research-spec/v1", {"schema": "trading-strategy-1", "plans": [_record(p) for _, p in parts]}),
    }
    whole = digest("research-spec/v1", {"schema": "trading-inputs-1", **known, "starting_cash": _plain(cash),
                                        "seeds": list(seeds), "code_sha": code_sha})
    return {**known, "starting_cash": cash, "seeds": seeds, "code_sha": code_sha, "inputs": whole}


def _result(account, equity) -> str:
    domain = "canonical-result/v1"
    orders = [[*_plain((t.order.client_id, t.order.instrument.symbol, t.order.side, t.order.kind, t.order.quantity,
                        t.order.price, t.order.group)), t.status, t.reason, _plain(t.placed_at)]
              for t in account.tickets.values()]
    fills = [[order.client_id, *_record(fill).values()] for order, fill in account.executions]
    return digest(domain, {
        "schema": "trading-result-1", "equity": _blocks(domain, "equity", _plain(equity)),
        "orders": _blocks(domain, "orders", orders), "fills": _blocks(domain, "fills", fills),
        "halted": account.halted, "breaches": [_record(b) for b in account.breaches]})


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
        start: int = 0, code_sha: str | None = None) -> Report:
    """Trade from bar `start`; earlier bars only warm up the indicators."""
    return run_portfolio(((series, plan),), cash, costs=costs, limits=limits, start=start, code_sha=code_sha)


@exact
def run_portfolio(parts: tuple[tuple[Series, Plan], ...], cash: Decimal, *, costs: Costs = Costs(),
                  limits: Limits = Limits(), start: int = 0, code_sha: str | None = None) -> Report:
    """One account trades several instruments, each by its own plan.

    All series must have identical bar times. Mixing markets with different
    sessions would let a purchase use money that was only earned later.
    `code_sha` is only written down, never checked.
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
    inputs = _inputs(parts, account.initial, costs, limits, start, code_sha)
    equity, held_bars, invested = [account.equity], 0, {s.instrument: Decimal(0) for s, _ in parts}
    for i in range(start, size):
        touched = account.on_bars({s.instrument: s.bars[i] for s, _ in parts})
        equity.append(account.equity)
        held_bars += bool(account.positions)
        for instrument in account.positions:
            if equity[-1] > 0:
                invested[instrument] += account.value(instrument) / equity[-1]
        if i < size - 1:
            for series, plan in parts:
                _act(account, series, plan, i, touched)
    return _report(parts, start, account, equity, held_bars, invested, costs, inputs)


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


def _hold(parts, start, cash, costs, budgets) -> tuple[Decimal, ...]:
    """Equity when each budget is spent at the first open, costs included, and then left alone."""
    rest, held = cash, []
    for (series, _), budget in zip(parts, budgets):
        scale = series.instrument.quantity_scale
        price = costs.slip(series.bars[start].open, BUY, series.instrument.price_scale)
        spend = min(budget / (1 + costs.fee_bps / 10000), budget - costs.minimum_fee)
        while spend > 0:
            quantity = (spend / price).quantize(Decimal(1).scaleb(-scale), rounding=ROUND_FLOOR)
            value = _money(quantity * price)
            if quantity == 0 or value + costs.fee(value) <= budget:
                if quantity > 0:
                    rest -= value + costs.fee(value)
                    held.append((series, quantity))
                break
            spend -= CENT  # rounding went just above the budget
    return (cash, *(rest + sum((_money(q * s.bars[i].close) for s, q in held), ZERO)
                    for i in range(start, len(parts[0][0].bars))))


def _shown(equity, year):
    """Sharpe and Sortino, or None when there are too few returns or equity reached zero."""
    return _ratios(equity, year) if len(equity) > MIN_OBSERVATIONS and min(equity) > 0 else (None, None)


def _benchmarks(parts, start, equity, weights, costs, year, sharpe) -> tuple[Benchmark, ...]:
    cash, result = equity[0], []

    def cents(value):
        return value.quantize(CENT, rounding=ROUND_FLOOR)
    for name, budgets, rule in (
            ("CASH", [ZERO] * len(parts), "The starting cash is never invested and earns no interest."),
            ("BUY_AND_HOLD", [cents(cash / len(parts))] * len(parts),
             "All cash, equally per instrument, is spent at the first open including fee, minimum fee and slippage, and "
             "held to the last close. No sale, no volume limit."),
            ("EXPOSURE_MATCHED", [cents(cash * w) for w in weights],
             "As BUY_AND_HOLD, but with the average share of equity the run really held per instrument, never "
             "rebalanced. That share is known only afterwards, so nobody could have traded this.")):
        line = _hold(parts, start, cash, costs, budgets)
        total, own = line[-1] / cash - 1, _shown(line, year)[0]
        result.append(Benchmark(
            name, rule, line, total, equity[-1] / cash - 1 - total, equity[-1] / line[-1] if line[-1] > 0 else None,
            len(line) - 1, own, None if own is None or sharpe is None else sharpe - own))
    return tuple(result)


def _round_trips(executions) -> tuple[tuple[RoundTrip, ...], int]:
    """(completed round trips, number of partial exits)"""
    running, trips, partial = {}, [], 0
    for order, fill in executions:
        fills = running.setdefault(order.instrument, [])
        fills.append((order, fill))
        if order.side == SELL:
            if sum(f.quantity if o.side == BUY else -f.quantity for o, f in fills):
                partial += 1
                continue
            sales = [f for o, f in fills if o.side == SELL]
            trips.append(RoundTrip(order.instrument.symbol, fills[0][1], fill, order.kind, len(fills) - len(sales),
                                   len(sales), sum((f.realized for f in sales), ZERO)))
            del running[order.instrument]
    return tuple(trips), partial


def _ratio(name, value, observations) -> Ratio:
    if observations < MIN_OBSERVATIONS:
        return Ratio(name, None, observations, "TOO_FEW")
    return Ratio(name, value, observations, "UNDEFINED" if value is None else "SHOWN")


def _report(parts, start, account, equity, held_bars, invested, costs, inputs) -> Report:
    tickets = account.tickets.values()
    closed = [t.realized for t in tickets if t.realized is not None]
    wins, losses = sum(r for r in closed if r > 0), -sum(r for r in closed if r < 0)
    first, bars = parts[0][0], len(parts[0][0].bars) - start
    trips, partial = _round_trips(account.executions)
    identity = Identity(**inputs, result=_result(account, equity))
    with localcontext() as context:
        context.prec = 40
        year = 252 if first.instrument.asset_class == "STOCK" else 365 if first.timeframe == "1d" else 8760
        sharpe, sortino = _shown(equity, year)
        growth = equity[-1] / equity[0]
        weights = [invested[s.instrument] / bars for s, _ in parts]
        win_rate = Decimal(sum(r > 0 for r in closed)) / len(closed) if closed else None
        profit_factor = wins / losses if losses else None
        return Report(
            source="; ".join(s.source for s, _ in parts), synthetic=first.synthetic, bars=bars, equity=tuple(equity),
            trades=len(closed), fees=sum((t.fee for t in tickets), ZERO),
            slippage=sum((t.slippage for t in tickets), ZERO), total_return=growth - 1,
            annual_return=growth ** (Decimal(year) / bars) - 1 if bars >= year else None,
            max_drawdown=_drawdown(equity), time_in_market=Decimal(held_bars) / bars, capital_exposure=sum(weights),
            turnover=sum((t.value for t in tickets), Decimal(0)) / (sum(equity) / len(equity)),
            win_rate=win_rate, expectancy=sum(closed) / len(closed) if closed else None,
            profit_factor=profit_factor, sharpe=sharpe, sortino=sortino,
            ratios=(_ratio("SHARPE", sharpe, bars), _ratio("SORTINO", sortino, bars),
                    _ratio("WIN_RATE", win_rate, len(closed)), _ratio("PROFIT_FACTOR", profit_factor, len(closed))),
            benchmarks=_benchmarks(parts, start, equity, weights, costs, year, sharpe),
            round_trips=trips, partial_exits=partial,
            open_positions=tuple(OpenPosition(i.symbol, p.quantity, p.cost, account.value(i))
                                 for i, p in account.positions.items()),
            halted=account.halted, breaches=account.breaches, identity=identity)


@dataclass(frozen=True)
class Trial:
    """One attempt of one fold on the past bars, whatever came of it."""
    order: int
    plan: Plan
    identity: str  # of the inputs
    status: str  # SELECTED, NOT_SELECTED or FAILED
    error: str
    report: Report | None


@dataclass(frozen=True)
class Fold:
    """Cannot be created with a missing, repeated or contradictory attempt."""
    number: int
    folds: int  # how many there must be
    begin: int  # first bar
    train: int
    test: int
    planned: int  # number of attempts there must be
    trials: tuple[Trial, ...]
    chosen: Plan | None  # None when every attempt failed
    in_sample: Report | None
    out_of_sample: Report | None
    selection: str = SELECTION

    def __post_init__(self):
        best = _best(self.trials)
        require(len(self.trials) == self.planned > 0 and [t.order for t in self.trials] == list(range(self.planned))
                and 0 <= self.number < self.folds and self.selection == SELECTION
                and all(t.status == (FAILED if t.report is None else SELECTED if t is best else NOT_SELECTED)
                        and bool(t.error) == (t.report is None)
                        and (t.report is None or t.report.identity.inputs == t.identity) for t in self.trials)
                and (self.chosen, self.in_sample) == ((best.plan, best.report) if best else (None, None))
                and (self.out_of_sample is None) == (best is None), "TRIALS_INCOMPLETE")


def _best(trials):
    return max((t for t in trials if t.report), key=lambda t: (t.report.total_return, -t.order), default=None)


def check_trials(folds: tuple[Fold, ...], plans: tuple[Plan, ...]) -> None:
    """Refuse a record that lacks a fold or an attempt of these plans."""
    require(type(folds) is tuple and folds and all(
        type(f) is Fold and (f.number, f.folds, f.begin) == (n, len(folds), n * f.test)
        and (f.train, f.test) == (folds[0].train, folds[0].test)
        and tuple(t.plan for t in f.trials) == plans for n, f in enumerate(folds)), "TRIALS_INCOMPLETE")


@exact
def walk_forward(series: Series, plans: tuple[Plan, ...], cash: Decimal, *, train: int, test: int,
                 costs: Costs = Costs(), limits: Limits = Limits(), code_sha: str | None = None) -> tuple[Fold, ...]:
    """Choose on past bars only, then measure on the following unseen bars.

    An attempt that fails is recorded. Wrong settings that concern all attempts,
    or an error in the unseen bars, end the whole evaluation.
    """
    require(type(plans) is tuple and plans and all(type(p) is Plan for p in plans), "PLANS")
    require(all(type(v) is int and v >= 2 for v in (train, test)) and train + test <= len(series.bars), "WINDOWS")
    require(train + test <= MAX_BACKTEST_BARS, "TOO_MANY_BARS")
    PaperAccount(cash, currency=series.instrument.currency, costs=costs, limits=limits)
    settings = {"costs": costs, "limits": limits, "code_sha": code_sha}
    begins, folds = range(0, len(series.bars) - train - test + 1, test), []
    for number, begin in enumerate(begins):
        def cut(stop):
            return Series(series.instrument, series.timeframe, series.source, series.bars[begin:stop], series.holidays)
        past, trials = cut(begin + train), []
        for order, plan in enumerate(plans):
            identity = _inputs(((past, plan),), cash, start=0, **settings)["inputs"]
            try:
                trials.append(Trial(order, plan, identity, NOT_SELECTED, "", run(past, plan, cash, **settings)))
            except (ValueError, ArithmeticError) as exc:
                code = str(exc) if type(exc) is ValueError else type(exc).__name__
                trials.append(Trial(order, plan, identity, FAILED, code or "ERROR", None))
        best, unseen = _best(trials), None
        if best:
            best = trials[best.order] = replace(best, status=SELECTED)
            unseen = run(cut(begin + train + test), best.plan, cash, start=train, **settings)
        folds.append(Fold(number, len(begins), begin, train, test, len(plans), tuple(trials),
                          best and best.plan, best and best.report, unseen))
    return tuple(folds)
