"""One round-trip synthetic contract fixture; not a general backtest engine."""
from datetime import datetime
from decimal import Context, Decimal, localcontext
from hashlib import sha256
from pathlib import Path

from . import strategy
from .contracts import BacktestConfig, StrategyManifest, DataProvenance, admit_research, sha
from .core import (Dataset, digest, number, observe, require, sealed, simulated_pnl,
                   stamp, utc)

QUANTITY = Decimal("100")
ZERO = Decimal("0")


def strategy_digest():
    return sha256(Path(strategy.__file__).read_bytes()).hexdigest()


def make_config(dataset, capital=Decimal("1000"), cost=Decimal(".20"), fast=2, slow=4):
    return BacktestConfig(DataProvenance.from_dataset(dataset),
                          StrategyManifest("sma-reference", "1", strategy_digest(), fast, slow),
                          capital, cost)


@sealed
class SimulatedTrade:
    entry_decision: datetime
    entry_at: datetime
    exit_decision: datetime
    exit_at: datetime
    entry_price: Decimal
    exit_price: Decimal
    quantity: Decimal
    cost_usd: Decimal
    pnl_usd: Decimal
    exit_reason: str

    def __post_init__(self):
        for value in (self.entry_decision, self.entry_at, self.exit_decision, self.exit_at):
            utc(value)
        require(self.entry_decision < self.entry_at <= self.exit_decision < self.exit_at,
                "EXECUTION_TIMING")
        require(type(self.exit_reason) is str and self.exit_reason in ("REGIME", "HORIZON"),
                "EXIT_REASON")
        for key in ("entry_price", "exit_price"):
            object.__setattr__(self, key, number(getattr(self, key), 5, minimum=Decimal(".00001")))
        object.__setattr__(self, "quantity", number(self.quantity, 8, minimum=Decimal(".00000001")))
        require(self.quantity == QUANTITY, "FIXTURE_QUANTITY")
        object.__setattr__(self, "cost_usd", number(self.cost_usd, 8))
        object.__setattr__(self, "pnl_usd", number(self.pnl_usd, 2, minimum=Decimal("-1000000000000")))

    def payload(self):
        return {**{k: stamp(getattr(self, k)) for k in
                   ("entry_decision", "entry_at", "exit_decision", "exit_at")},
                **{k: format(getattr(self, k), "f") for k in
                   ("entry_price", "exit_price", "quantity", "cost_usd", "pnl_usd")},
                "exit_reason": self.exit_reason, "currency": "USD", "direction": "long"}


@sealed
class PerformanceMetric:
    name: str
    value: Decimal
    sample_size: int

    def __post_init__(self):
        require(type(self.name) is str and self.name == "net_pnl_usd", "METRIC")
        require(type(self.sample_size) is int and self.sample_size in (0, 1), "SAMPLE")
        object.__setattr__(self, "value", number(self.value, 2, minimum=Decimal("-1000000000000")))

    def payload(self):
        return {"name": self.name, "value": format(self.value, "f"),
                "sample_size": self.sample_size, "statistical_qualification": "NOT_TESTED"}


@sealed
class BacktestResult:
    spec_digest: str
    status: str
    trades: tuple
    metric: PerformanceMetric

    def __post_init__(self):
        sha(self.spec_digest)
        require(type(self.status) is str and self.status in
                ("COMPLETED", "NO_ENTRY", "INSUFFICIENT_CAPITAL"), "RESULT_STATUS")
        require(type(self.trades) in (tuple, list) and len(self.trades) <= 1, "TRADE_COUNT")
        trades = tuple(self.trades)
        require(all(type(t) is SimulatedTrade for t in trades), "TRADE_TYPE")
        require((self.status == "COMPLETED") == bool(trades), "STATUS_COUNT")
        require(type(self.metric) is PerformanceMetric and self.metric.sample_size == len(trades),
                "METRIC_COUNT")
        object.__setattr__(self, "trades", trades)

    def payload(self):
        return {"schema": "frcp-fixture-result-1", "spec_digest": self.spec_digest,
                "status": self.status, "trades": [t.payload() for t in self.trades],
                "metric": self.metric.payload(), "synthetic": True,
                "fixture_only": True}

    @property
    def sha256(self):
        return digest("canonical-result/v1", self.payload())


def _result(config, status, trade=None):
    trades = () if trade is None else (trade,)
    return BacktestResult(config.sha256, status, trades,
                          PerformanceMetric("net_pnl_usd",
                                            ZERO if trade is None else trade.pnl_usd, len(trades)))


def run_fixture(config, dataset):
    """One long, fixed 100 EUR; no leverage, strict later open, horizon exit."""
    require(type(config) is BacktestConfig and type(dataset) is Dataset, "INPUT")
    admit_research(config, dataset, strategy_digest())
    bars = dataset.bars
    s = config.strategy
    last = len(bars) - 1
    entry = None
    for i, current in enumerate(bars):
        decision = current.available_at
        # The rule never receives the dataset or any future bars.
        observation = observe(dataset, decision)
        if strategy.regime(observation, s.fast, s.slow) <= 0:
            continue
        j = next((k for k in range(i + 1, last) if bars[k].opened_at > decision), None)
        if j is not None:
            entry = (decision, j)
            break
    if entry is None:
        return _result(config, "NO_ENTRY")
    decision, j = entry
    with localcontext(Context(prec=50)):
        affordable = bars[j].open * QUANTITY + config.total_cost_usd <= config.initial_capital
    if not affordable:
        return _result(config, "INSUFFICIENT_CAPITAL")
    exit_decision, exit_index, reason = bars[j].opened_at, last, "HORIZON"
    for i in range(j, last):
        current = bars[i]
        t = current.available_at
        if strategy.regime(observe(dataset, t), s.fast, s.slow) >= 0:
            continue
        k = next((k for k in range(i + 1, last + 1) if bars[k].opened_at > t), None)
        if k is not None:
            exit_decision, exit_index, reason = t, k, "REGIME"
            break
    a, b = bars[j], bars[exit_index]
    pnl = simulated_pnl(a.instrument, a.open, b.open, QUANTITY, config.total_cost_usd)
    trade = SimulatedTrade(decision, a.opened_at, exit_decision, b.opened_at,
                          a.open, b.open, QUANTITY, config.total_cost_usd, pnl, reason)
    return _result(config, "COMPLETED", trade)
