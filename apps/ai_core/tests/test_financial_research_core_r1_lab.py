"""Adversarial and closed-wire tests; no market/network/engine dependencies."""
from dataclasses import FrozenInstanceError, replace
from datetime import timedelta
from decimal import Decimal
import unittest

from qualification.financial_research_core.core import (
    EPOCH, canonical_bytes, digest, generate, number, observe, simulated_pnl, Instrument,
)
from qualification.financial_research_core.contracts import (
    ALL_SCENARIOS, VALID_SCENARIOS, INVALID_SCENARIOS, BacktestConfig,
    DataProvenance, ExecutionMetadata, StrategyManifest, admit_research,
    decode_dataset, fixture_payload,
)


class FinancialResearchCoreR1Tests(unittest.TestCase):
    def setUp(self):
        self.ds = generate("uptrend", 43, 10)
        self.prov = DataProvenance.from_dataset(self.ds)
        self.strategy = StrategyManifest("sma-reference", "1", "a"*64, 2, 4)
        self.cfg = BacktestConfig(self.prov, self.strategy, Decimal("100"), Decimal(".2"))

    def decode(self, payload):
        return decode_dataset(canonical_bytes(payload), digest("dataset/v1", payload))

    def test_exact_closed_roundtrip(self):
        self.assertEqual(self.decode(self.ds.payload()), self.ds)

    def test_all_15_fixture_scenarios(self):
        self.assertEqual(len(set(ALL_SCENARIOS)), 15)
        for scenario in VALID_SCENARIOS:
            with self.subTest(scenario=scenario):
                self.decode(fixture_payload(scenario))
        for scenario in INVALID_SCENARIOS:
            with self.subTest(scenario=scenario), self.assertRaises(ValueError):
                self.decode(fixture_payload(scenario))

    def test_unknown_root_field(self):
        v = self.ds.payload()
        v["unexpected"] = True
        with self.assertRaisesRegex(ValueError, "SCHEMA"):
            self.decode(v)

    def test_unknown_nested_field(self):
        v = self.ds.payload()
        v["bars"][0]["instrument"]["extra"] = 1
        with self.assertRaisesRegex(ValueError, "SCHEMA"):
            self.decode(v)

    def test_missing_field(self):
        v = self.ds.payload()
        del v["bars"][0]["close"]
        with self.assertRaisesRegex(ValueError, "SCHEMA"):
            self.decode(v)

    def test_noncanonical_decimal_wire(self):
        v = self.ds.payload()
        v["bars"][0]["open"] = "1.09"
        with self.assertRaisesRegex(ValueError, "DOMAIN_NONCANONICAL"):
            self.decode(v)

    def test_wrong_dataset_digest(self):
        with self.assertRaisesRegex(ValueError, "DATASET_QUALITY"):
            decode_dataset(canonical_bytes(self.ds.payload()), "0"*64)

    def test_reject_real_data(self):
        v = self.ds.payload()
        v["synthetic"] = False
        with self.assertRaisesRegex(ValueError, "DATASET_SCOPE"):
            self.decode(v)

    def test_bool_seed(self):
        v = self.ds.payload()
        v["seed"] = True
        with self.assertRaisesRegex(ValueError, "SEED"):
            self.decode(v)

    def test_provenance_match(self):
        self.assertIsNone(self.prov.verify(self.ds))

    def test_provenance_wrong_seed(self):
        with self.assertRaisesRegex(ValueError, "PROVENANCE_MISMATCH"):
            replace(self.prov, seed=44).verify(self.ds)

    def test_rehashed_fabricated_dataset(self):
        from qualification.financial_research_core.core import Dataset
        first = replace(self.ds.bars[0], open=Decimal("1.2"),
                        high=Decimal("1.2"), low=Decimal("1.2"), close=Decimal("1.2"))
        ds = Dataset("uptrend", 43, (first,) + self.ds.bars[1:])
        with self.assertRaisesRegex(ValueError, "GENERATOR_MISMATCH"):
            DataProvenance.from_dataset(ds).verify(ds)

    def test_strategy_whitelist(self):
        with self.assertRaisesRegex(ValueError, "STRATEGY_NOT_WHITELISTED"):
            replace(self.strategy, strategy_id="arbitrary")

    def test_parameter_bounds(self):
        for fast, slow in ((4, 4), (True, 4), (0, 4), (2, 2049)):
            with self.subTest(fast=fast, slow=slow), self.assertRaises(ValueError):
                replace(self.strategy, fast=fast, slow=slow)

    def test_bad_hash(self):
        with self.assertRaisesRegex(ValueError, "DIGEST_FORMAT"):
            replace(self.strategy, code_digest="G"*64)

    def test_config_immutable(self):
        with self.assertRaises(FrozenInstanceError):
            self.cfg.strategy.fast = 8

    def test_config_reinitialize(self):
        with self.assertRaisesRegex(ValueError, "REINITIALIZATION"):
            self.cfg.__init__(self.prov, self.strategy, Decimal("2"), Decimal("0"))

    def test_config_currency(self):
        with self.assertRaisesRegex(ValueError, "ACCOUNT_CURRENCY"):
            replace(self.cfg, account_currency="EUR")

    def test_config_no_external_engine(self):
        with self.assertRaisesRegex(ValueError, "ENGINE_UNQUALIFIED"):
            replace(self.cfg, engine="vectorbt")

    def test_config_warmup(self):
        with self.assertRaisesRegex(ValueError, "INSUFFICIENT_BARS"):
            replace(self.cfg, strategy=replace(self.strategy, slow=11))

    def test_admission_binding(self):
        self.assertEqual(admit_research(self.cfg, self.ds, "a"*64), self.cfg.sha256)
        with self.assertRaisesRegex(ValueError, "STRATEGY_DIGEST_MISMATCH"):
            admit_research(self.cfg, self.ds, "b"*64)

    def test_admission_wrong_dataset(self):
        with self.assertRaisesRegex(ValueError, "PROVENANCE_MISMATCH"):
            admit_research(self.cfg, generate("uptrend", 44, 10), "a"*64)

    def test_spec_digest_sensitive_to_cost(self):
        self.assertNotEqual(self.cfg.sha256,
                            replace(self.cfg, total_cost_usd=Decimal(".3")).sha256)

    def test_execution_identity_not_spec_identity(self):
        meta1 = ExecutionMetadata("r1", EPOCH, EPOCH)
        meta2 = ExecutionMetadata("r2", EPOCH, EPOCH + timedelta(seconds=1))
        spec = self.cfg.sha256
        e1 = digest("execution-evidence/v1", {"spec": spec, "metadata": meta1.payload()})
        e2 = digest("execution-evidence/v1", {"spec": spec, "metadata": meta2.payload()})
        self.assertNotEqual(e1, e2)
        self.assertEqual(self.cfg.sha256, spec)

    def test_execution_time_reverse(self):
        with self.assertRaisesRegex(ValueError, "RUN_TIMING"):
            ExecutionMetadata("r", EPOCH + timedelta(seconds=1), EPOCH)

    def test_future_availability(self):
        from qualification.financial_research_core.core import Dataset
        b = replace(self.ds.bars[0], available_at=EPOCH + timedelta(hours=5))
        ds = Dataset("uptrend", 43, (b,))
        self.assertEqual(observe(ds, EPOCH + timedelta(hours=4)), ())
        self.assertEqual(observe(ds, EPOCH + timedelta(hours=5)), (b,))

    def test_bounded_shared_tree(self):
        value = "x"
        for _ in range(6):
            value = [value] * 16
        with self.assertRaisesRegex(ValueError, "NODE_BOUND"):
            canonical_bytes(value)

    def test_bounded_text_budget(self):
        with self.assertRaisesRegex(ValueError, "TEXT_BUDGET"):
            canonical_bytes(["x"*4096] * 1025)

    def test_scale_bound(self):
        for scale in (-1, 13, True):
            with self.subTest(scale=scale), self.assertRaisesRegex(ValueError, "SCALE"):
                number(Decimal("1"), scale)

    def test_half_even_reference(self):
        i = Instrument()
        self.assertEqual(simulated_pnl(i, Decimal("1.09"), Decimal("1.09001"),
                                       Decimal("500"), Decimal("0")), Decimal("0.00"))
        self.assertEqual(simulated_pnl(i, Decimal("1.09"), Decimal("1.09001"),
                                       Decimal("2500"), Decimal("0")), Decimal("0.02"))
