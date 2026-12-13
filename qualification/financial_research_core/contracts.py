"""Closed synthetic research contracts and admission checks; no execution authority."""
from dataclasses import replace
from datetime import datetime
from decimal import Decimal
import re

from .core import (
    Dataset, Instrument, MarketBar, MAX_BARS, canonical_bytes, decode_canonical,
    digest, generate, number, quality, require, sealed, stamp, text, utc,
)

VALID_SCENARIOS = ("constant", "uptrend", "downtrend", "sideways",
                   "volatile", "price_gap", "extreme")
INVALID_SCENARIOS = ("missing", "duplicate", "out_of_order", "bad_ohlc",
                     "bad_volume", "bad_currency", "bad_timestamp", "nonfinite")
ALL_SCENARIOS = VALID_SCENARIOS + INVALID_SCENARIOS
SOURCE = "synthetic://vorneq/forex/v1"


def sha(value):
    require(type(value) is str and re.fullmatch(r"[0-9a-f]{64}", value) is not None,
            "DIGEST_FORMAT")
    return value


def closed(value, names):
    require(type(value) is dict and set(value) == set(names.split()), "SCHEMA")
    return value


def decimal_wire(value):
    require(type(value) is str and len(value) <= 64
            and re.fullmatch(r"-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?", value) is not None,
            "DECIMAL_WIRE")
    return Decimal(value)


def time_wire(value):
    require(type(value) is str and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}\.[0-9]{6}Z", value
    ) is not None, "TIMESTAMP_WIRE")
    result = datetime.fromisoformat(value[:-1] + "+00:00")
    require(stamp(result) == value, "TIMESTAMP_CANONICAL")
    return result


def decode_instrument(value):
    v = closed(value, "symbol base quote price_scale pip")
    return Instrument(v["symbol"], v["base"], v["quote"], v["price_scale"],
                      decimal_wire(v["pip"]))


def decode_bar(value):
    v = closed(value, "instrument opened_at closed_at available_at open high low close volume_kind volume")
    return MarketBar(decode_instrument(v["instrument"]), time_wire(v["opened_at"]),
                     time_wire(v["closed_at"]), time_wire(v["available_at"]),
                     *(decimal_wire(v[k]) for k in ("open", "high", "low", "close")),
                     v["volume_kind"], None if v["volume"] is None else decimal_wire(v["volume"]))


def decode_dataset(raw, expected_digest):
    sha(expected_digest)
    v = closed(decode_canonical(raw), "schema source synthetic calendar scenario seed bars")
    require(v["schema"] == "frcp-1" and v["source"] == SOURCE
            and v["synthetic"] is True and v["calendar"] == "continuous_fixture_hours",
            "DATASET_SCOPE")
    require(type(v["bars"]) is list and 0 < len(v["bars"]) <= MAX_BARS, "BARS")
    result = Dataset(v["scenario"], v["seed"], tuple(decode_bar(x) for x in v["bars"]))
    require(canonical_bytes(result.payload()) == raw, "DOMAIN_NONCANONICAL")
    require(not quality(result, expected_digest), "DATASET_QUALITY")
    return result


@sealed
class DataProvenance:
    dataset_digest: str
    generator_version: str
    scenario: str
    seed: int
    count: int

    def __post_init__(self):
        sha(self.dataset_digest)
        require(type(self.generator_version) is str and self.generator_version == "1",
                "GENERATOR_VERSION")
        require(type(self.scenario) is str and self.scenario in VALID_SCENARIOS, "SCENARIO")
        require(type(self.seed) is int and 0 <= self.seed < 2**32, "SEED")
        require(type(self.count) is int and 1 <= self.count <= MAX_BARS, "COUNT")

    @classmethod
    def from_dataset(cls, dataset):
        require(type(dataset) is Dataset, "DATASET")
        return cls(dataset.sha256, "1", dataset.scenario, dataset.seed, len(dataset.bars))

    def verify(self, dataset):
        require(type(dataset) is Dataset, "DATASET")
        require(self == DataProvenance.from_dataset(dataset), "PROVENANCE_MISMATCH")
        require(not quality(dataset, self.dataset_digest), "DATASET_QUALITY")
        # A digest only binds content; this check also verifies generator identity.
        require(generate(self.scenario, self.seed, self.count).sha256 == self.dataset_digest,
                "GENERATOR_MISMATCH")

    def payload(self):
        return {"source": SOURCE, "synthetic": True, "generator_version": self.generator_version,
                "scenario": self.scenario, "seed": self.seed, "count": self.count,
                "dataset_digest": self.dataset_digest}


@sealed
class StrategyManifest:
    strategy_id: str
    version: str
    code_digest: str
    fast: int
    slow: int

    def __post_init__(self):
        require(type(self.strategy_id) is str and self.strategy_id == "sma-reference",
                "STRATEGY_NOT_WHITELISTED")
        require(type(self.version) is str and self.version == "1", "STRATEGY_VERSION")
        sha(self.code_digest)
        require(type(self.fast) is int and type(self.slow) is int
                and 1 <= self.fast < self.slow <= MAX_BARS, "STRATEGY_PARAMETERS")

    def payload(self):
        return {"id": self.strategy_id, "version": self.version, "code_digest": self.code_digest,
                "parameters": {"fast": self.fast, "slow": self.slow},
                "rules": "sma-reference-v1", "timeframe": "1h"}


@sealed
class BacktestConfig:
    provenance: DataProvenance
    strategy: StrategyManifest
    initial_capital: Decimal
    total_cost_usd: Decimal
    account_currency: str = "USD"
    engine: str = "reference-contract-only"

    def __post_init__(self):
        require(type(self.provenance) is DataProvenance
                and type(self.strategy) is StrategyManifest, "CONTRACT_TYPE")
        require(type(self.account_currency) is str and self.account_currency == "USD",
                "ACCOUNT_CURRENCY")
        require(type(self.engine) is str and self.engine == "reference-contract-only",
                "ENGINE_UNQUALIFIED")
        object.__setattr__(self, "initial_capital",
                           number(self.initial_capital, 2, minimum=Decimal(".01")))
        object.__setattr__(self, "total_cost_usd", number(self.total_cost_usd, 8))
        require(self.strategy.slow <= self.provenance.count, "INSUFFICIENT_BARS")

    def payload(self):
        return {"schema": "frcp-1", "provenance": self.provenance.payload(),
                "strategy": self.strategy.payload(), "initial_capital": format(self.initial_capital, "f"),
                "total_cost_usd": format(self.total_cost_usd, "f"),
                "account_currency": self.account_currency, "engine": self.engine}

    @property
    def sha256(self):
        return digest("research-spec/v1", self.payload())


@sealed
class ExecutionMetadata:
    run_id: str
    started_at: datetime
    ended_at: datetime

    def __post_init__(self):
        text(self.run_id)
        require(0 < len(self.run_id) <= 128, "RUN_ID")
        utc(self.started_at)
        utc(self.ended_at)
        require(self.ended_at >= self.started_at, "RUN_TIMING")

    def payload(self):
        return {"run_id": self.run_id, "started_at": stamp(self.started_at),
                "ended_at": stamp(self.ended_at)}


def fixture_payload(scenario, seed=42):
    """Return disposable raw payload; negative fixtures never become valid bars."""
    require(type(scenario) is str and scenario in ALL_SCENARIOS, "SCENARIO")
    if scenario in VALID_SCENARIOS:
        return generate(scenario, seed, 10).payload()
    payload = generate("uptrend", seed, 10).payload()
    bars = payload["bars"]
    if scenario == "missing":
        del bars[1]
    elif scenario == "duplicate":
        bars[1] = bars[0]
    elif scenario == "out_of_order":
        bars[0], bars[1] = bars[1], bars[0]
    elif scenario == "bad_ohlc":
        bars[0]["high"] = "0.90000"
    elif scenario == "bad_volume":
        bars[0].update(volume_kind="TICK", volume="-1")
    elif scenario == "bad_currency":
        bars[0]["instrument"]["base"] = "ZZZ"
    elif scenario == "bad_timestamp":
        bars[0]["available_at"] = "2024-01-01T01:00:00.000000"
    elif scenario == "nonfinite":
        bars[0]["close"] = "NaN"
    return payload


def admit_research(config, dataset, expected_strategy_code_digest):
    """Contract-only check; does not execute strategy or grant financial authority."""
    require(type(config) is BacktestConfig, "CONFIG")
    sha(expected_strategy_code_digest)
    require(config.strategy.code_digest == expected_strategy_code_digest,
            "STRATEGY_DIGEST_MISMATCH")
    config.provenance.verify(dataset)
    return config.sha256
