"""Bounded synthetic fixture integration; no operational authority or persistence."""
from datetime import datetime, timezone
from uuid import uuid4

from qualification.financial_research_core.contracts import ExecutionMetadata, VALID_SCENARIOS
from qualification.financial_research_core.core import generate
from qualification.financial_research_core.fixture import make_config, run_fixture
from qualification.financial_research_core.validity import evidence


def run_synthetic_fixture(scenario):
    if type(scenario) is not str or scenario not in VALID_SCENARIOS:
        raise ValueError("SCENARIO")
    # Fixed workload: ten generated bars, seed 42, fixed strategy/capital/cost.
    started = datetime.now(timezone.utc)
    dataset = generate(scenario, 42, 10)
    config = make_config(dataset)
    result = run_fixture(config, dataset)
    ended = datetime.now(timezone.utc)
    metadata = ExecutionMetadata(uuid4().hex, started, ended)
    bundle = evidence(config, dataset, result, metadata)
    return {
        "scenario": scenario,
        "bars": tuple((i, format(b.close, "f")) for i, b in enumerate(dataset.bars)),
        "bundle": bundle,
    }
