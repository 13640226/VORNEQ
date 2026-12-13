"""VALIDATE fixtures: independent arithmetic, process replay and evidence."""
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal, localcontext
from fractions import Fraction
import unittest

from qualification.financial_research_core.core import EPOCH, generate, digest
from qualification.financial_research_core.contracts import ExecutionMetadata
from qualification.financial_research_core.fixture import make_config, run_fixture
from qualification.financial_research_core.validity import (
    validate, evidence, verify_evidence, replay_digest, source_inventory,
)


class FinancialResearchValidateTests(unittest.TestCase):
    def setUp(self):
        self.ds = generate("uptrend", 43, 10)
        self.cfg = make_config(self.ds)
        self.result = run_fixture(self.cfg, self.ds)
        self.meta = ExecutionMetadata("fixture-run-1", EPOCH, EPOCH + timedelta(seconds=1))

    def test_uptrend_expected_timing(self):
        trade = self.result.trades[0]
        self.assertEqual(trade.entry_decision, EPOCH + timedelta(hours=4))
        self.assertEqual(trade.entry_at, EPOCH + timedelta(hours=5))
        self.assertEqual(trade.exit_at, EPOCH + timedelta(hours=9))
        self.assertEqual(trade.exit_reason, "HORIZON")

    def test_uptrend_independent_hand_calculation(self):
        # 4 price ticks * 100 EUR = $0.004 gross; $0.20 cost.
        self.assertEqual(self.result.metric.value, Decimal("-.20"))

    def test_constant_no_entry(self):
        ds = generate("constant", 42, 10)
        r = run_fixture(make_config(ds), ds)
        self.assertEqual((r.status, r.trades, r.metric.value), ("NO_ENTRY", (), Decimal("0")))

    def test_downtrend_no_entry(self):
        ds = generate("downtrend", 42, 10)
        self.assertEqual(run_fixture(make_config(ds), ds).status, "NO_ENTRY")

    def test_insufficient_capital(self):
        r = run_fixture(make_config(self.ds, capital=Decimal("1")), self.ds)
        self.assertEqual((r.status, r.trades), ("INSUFFICIENT_CAPITAL", ()))

    def test_strategy_identity_mismatch(self):
        cfg = replace(self.cfg, strategy=replace(self.cfg.strategy, code_digest="a"*64))
        with self.assertRaisesRegex(ValueError, "STRATEGY_DIGEST_MISMATCH"):
            run_fixture(cfg, self.ds)

    def test_wrong_dataset(self):
        with self.assertRaisesRegex(ValueError, "PROVENANCE_MISMATCH"):
            run_fixture(self.cfg, generate("uptrend", 44, 10))

    def test_trade_time_contract(self):
        trade = self.result.trades[0]
        with self.assertRaisesRegex(ValueError, "EXECUTION_TIMING"):
            replace(trade, entry_at=trade.entry_decision)

    def test_replay_independent_process(self):
        self.assertEqual(replay_digest(self.cfg), self.result.sha256)

    def test_context_independence(self):
        with localcontext() as c:
            c.prec = 3
            self.assertEqual(run_fixture(self.cfg, self.ds).sha256, self.result.sha256)

    def test_oracle_and_gate(self):
        report = validate(self.cfg, self.ds, self.result)
        self.assertEqual(report.overall, "FIXTURE_PASS")
        self.assertEqual(dict(report.checks)["OUT_OF_SAMPLE"], "NOT_TESTED")

    def test_all_seven_scenarios_oracle(self):
        for scenario in ("constant", "uptrend", "downtrend", "sideways",
                         "volatile", "price_gap", "extreme"):
            with self.subTest(scenario=scenario):
                ds = generate(scenario, 42, 20)
                cfg = make_config(ds)
                r = run_fixture(cfg, ds)
                self.assertEqual(validate(cfg, ds, r).overall, "FIXTURE_PASS")

    def test_wrong_metric_detected(self):
        wrong = replace(self.result, metric=replace(self.result.metric, value=Decimal("99")))
        report = validate(self.cfg, self.ds, wrong)
        self.assertEqual(dict(report.checks)["ORACLE"], "FAIL")
        self.assertEqual(report.overall, "FAIL")

    def test_wrong_trade_price_detected(self):
        wrong_trade = replace(self.result.trades[0], entry_price=Decimal("1.2"))
        wrong = replace(self.result, trades=(wrong_trade,))
        self.assertEqual(dict(validate(self.cfg, self.ds, wrong).checks)["ORACLE"], "FAIL")

    def test_wrong_spec_detected(self):
        wrong = replace(self.result, spec_digest="0"*64)
        self.assertEqual(dict(validate(self.cfg, self.ds, wrong).checks)["SPEC_BINDING"], "FAIL")

    def test_result_defensive_copy(self):
        trades = list(self.result.trades)
        r = replace(self.result, trades=trades)
        trades.clear()
        self.assertEqual(r.sha256, self.result.sha256)

    def test_result_digest_separate_execution(self):
        a = evidence(self.cfg, self.ds, self.result, self.meta)
        b = evidence(self.cfg, self.ds, self.result, replace(self.meta, run_id="fixture-run-2"))
        self.assertEqual(a["payload"]["result_digest"], b["payload"]["result_digest"])
        self.assertEqual(a["payload"]["spec_digest"], b["payload"]["spec_digest"])
        self.assertNotEqual(a["execution_digest"], b["execution_digest"])

    def test_evidence_roundtrip_verification(self):
        a = evidence(self.cfg, self.ds, self.result, self.meta)
        self.assertTrue(verify_evidence(a, self.cfg, self.ds, self.result, self.meta))

    def test_evidence_rehashed_tampering(self):
        a = evidence(self.cfg, self.ds, self.result, self.meta)
        a["payload"]["profitability"] = "PASS"
        a["execution_digest"] = digest("execution-evidence/v1", a["payload"])
        self.assertFalse(verify_evidence(a, self.cfg, self.ds, self.result, self.meta))

    def test_failed_outcome_preserved(self):
        wrong = replace(self.result, metric=replace(self.result.metric, value=Decimal("99")))
        a = evidence(self.cfg, self.ds, wrong, self.meta)
        self.assertEqual(a["payload"]["research_conclusion"], "REJECTED")
        self.assertEqual(a["payload"]["result_digest"], wrong.sha256)

    def test_source_inventory(self):
        ids = source_inventory()
        self.assertEqual(len(ids), 7)
        self.assertEqual(len({name for name, _ in ids}), 7)
        self.assertTrue(all(len(h) == 64 for _, h in ids))

    def test_very_short_horizon(self):
        ds = generate("uptrend", 42, 4)
        self.assertEqual(run_fixture(make_config(ds), ds).status, "NO_ENTRY")
