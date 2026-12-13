"""Independent engineering checks and content-bound execution evidence."""
from decimal import Decimal
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

from . import core, contracts, fixture, oracle, replay, strategy
from .contracts import BacktestConfig, ExecutionMetadata, sha
from .core import canonical_bytes, digest, require, sealed
from .fixture import BacktestResult

REQUIRED = ("PROVENANCE", "SPEC_BINDING", "TIMING", "ORACLE", "PROCESS_REPLAY")
DEFERRED = ("DATA_LEAKAGE_GENERAL", "PARAMETER_STABILITY", "MULTIPLE_TESTING",
            "OUT_OF_SAMPLE", "OVERFITTING", "STATISTICAL_QUALIFICATION")


def replay_digest(config):
    p = config.provenance
    request = {"scenario": p.scenario, "seed": p.seed, "count": p.count,
               "capital": format(config.initial_capital, "f"),
               "cost": format(config.total_cost_usd, "f"),
               "fast": config.strategy.fast, "slow": config.strategy.slow,
               "spec": config.sha256}
    output = subprocess.run([sys.executable, "-m",
                             "qualification.financial_research_core.replay"],
                            input=canonical_bytes(request), stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, check=True, timeout=30)
    return sha(output.stdout.decode("ascii").strip())


@sealed
class ValidityReport:
    result_digest: str
    checks: tuple

    def __post_init__(self):
        sha(self.result_digest)
        require(type(self.checks) in (tuple, list), "CHECKS")
        checks = tuple(tuple(x) if type(x) in (tuple, list) else () for x in self.checks)
        require(all(len(x) == 2 and type(x[0]) is str and type(x[1]) is str
                    and x[1] in ("PASS", "FAIL", "NOT_TESTED") for x in checks), "CHECK_TYPE")
        require(tuple(x[0] for x in checks) == REQUIRED + DEFERRED, "CHECK_INVENTORY")
        require(all(status == "NOT_TESTED" for _, status in checks[len(REQUIRED):]),
                "STATISTICAL_SCOPE")
        object.__setattr__(self, "checks", checks)

    @property
    def overall(self):
        required = tuple(status for _, status in self.checks[:len(REQUIRED)])
        if "FAIL" in required:
            return "FAIL"
        return "FIXTURE_PASS" if all(x == "PASS" for x in required) else "INCOMPLETE"

    def payload(self):
        return {"result_digest": self.result_digest, "checks": [list(x) for x in self.checks],
                "engineering": self.overall, "statistical": "NOT_TESTED",
                "operational": "HOLD"}


def validate(config, dataset, result):
    require(type(config) is BacktestConfig and type(result) is BacktestResult, "INPUT")
    checks = dict.fromkeys(REQUIRED + DEFERRED, "NOT_TESTED")
    try:
        contracts.admit_research(config, dataset, fixture.strategy_digest())
    except (ValueError, OSError):
        checks["PROVENANCE"] = "FAIL"
    else:
        checks["PROVENANCE"] = "PASS"
    checks["SPEC_BINDING"] = "PASS" if result.spec_digest == config.sha256 else "FAIL"
    if checks["PROVENANCE"] == "PASS":
        status, trade, cents = oracle.expected(config, dataset)
        actual = result.trades[0] if result.trades else None
        observed = None if actual is None else (
            actual.entry_decision, actual.entry_at, actual.exit_decision, actual.exit_at,
            Fraction(actual.entry_price), Fraction(actual.exit_price), Fraction(actual.quantity),
            Fraction(actual.cost_usd), actual.exit_reason)
        # Compare actual times against independently derived schedule.
        timing = ((trade is None and observed is None)
                  or (trade is not None and observed is not None and trade[:4] == observed[:4]))
        checks["TIMING"] = "PASS" if timing else "FAIL"
        amounts = (Fraction(result.metric.value)*100 == cents and
                   (actual is None or Fraction(actual.pnl_usd)*100 == cents))
        checks["ORACLE"] = "PASS" if (result.status == status and observed == trade and amounts) else "FAIL"
        try:
            rerun = replay_digest(config)
        except (ValueError, OSError, UnicodeError, subprocess.SubprocessError):
            checks["PROCESS_REPLAY"] = "FAIL"
        else:
            checks["PROCESS_REPLAY"] = "PASS" if rerun == result.sha256 else "FAIL"
    return ValidityReport(result.sha256, tuple(checks.items()))


def source_inventory():
    return tuple(sorted((m.__name__, sha256(Path(m.__file__).read_bytes()).hexdigest())
                        for m in (core, contracts, fixture, oracle, replay, strategy,
                                  sys.modules[__name__])))


def evidence(config, dataset, result, metadata):
    """Preserve both passed and rejected outcomes. No signature or storage claim."""
    require(type(metadata) is ExecutionMetadata, "METADATA")
    report = validate(config, dataset, result)
    payload = {"schema": "fixture-evidence-v1", "spec": config.payload(),
               "spec_digest": config.sha256, "dataset_digest": dataset.sha256,
               "result": result.payload(), "result_digest": result.sha256,
               "validity": report.payload(), "execution": metadata.payload(),
               "python": sys.version, "source_inventory": [list(x) for x in source_inventory()],
               "research_conclusion": "FIXTURE_ONLY" if report.overall == "FIXTURE_PASS" else "REJECTED",
               "profitability": "NOT_TESTED", "live_trading": "DISABLED"}
    return {"payload": payload, "execution_digest": digest("execution-evidence/v1", payload)}


def verify_evidence(bundle, config, dataset, result, metadata):
    require(type(bundle) is dict and set(bundle) == {"payload", "execution_digest"},
            "BUNDLE_SHAPE")
    expected = evidence(config, dataset, result, metadata)
    return canonical_bytes(bundle) == canonical_bytes(expected)
