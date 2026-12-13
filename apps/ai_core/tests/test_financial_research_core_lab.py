"""Stdlib-only tests for the isolated synthetic foundation LAB."""
import dataclasses
from datetime import datetime, timedelta, timezone
from decimal import Decimal, localcontext
import subprocess
import sys
import unittest

from qualification.financial_research_core.core import (
    Dataset, Instrument, MarketBar, EPOCH, canonical_bytes, decode_canonical,
    digest, generate, number, observe, quality, simulated_pnl,
)


class FinancialResearchCoreLabTests(unittest.TestCase):
    def setUp(self):
        self.instrument = Instrument()
        self.dataset = generate("uptrend", 43, 10)
        self.bar = self.dataset.bars[0]

    def test_instrument_closed_scope(self):
        with self.assertRaises(ValueError):
            Instrument("USDJPY", "USD", "JPY", 3, Decimal(".01"))

    def test_pip_normalization(self):
        self.assertEqual(str(Instrument(pip=Decimal(".0001")).pip), "0.00010")

    def test_contract_immutable(self):
        with self.assertRaises(dataclasses.FrozenInstanceError):
            self.bar.close = Decimal("1.2")

    def test_reinitialize_denied(self):
        with self.assertRaises(ValueError):
            self.instrument.__init__()
        self.assertEqual(self.instrument.symbol, "EURUSD")

    def test_state_restore_denied(self):
        with self.assertRaises(ValueError):
            self.bar.__setstate__([])

    def test_defensive_copy(self):
        original = list(self.dataset.bars)
        ds = Dataset("uptrend", 43, original)
        original.clear()
        self.assertEqual(len(ds.bars), 10)

    def test_nested_type_denied(self):
        with self.assertRaises(ValueError):
            Dataset("uptrend", 43, [[]])

    def test_bad_ohlc(self):
        with self.assertRaises(ValueError):
            dataclasses.replace(self.bar, open=Decimal("1.20000"))

    def test_nonfinite_price(self):
        for v in (Decimal("NaN"), Decimal("Infinity"), Decimal("-Infinity")):
            with self.subTest(v=v), self.assertRaises(ValueError):
                dataclasses.replace(self.bar, open=v)

    def test_negative_price(self):
        with self.assertRaises(ValueError):
            dataclasses.replace(self.bar, open=Decimal("-1"))

    def test_excess_precision_not_silently_rounded(self):
        with self.assertRaises(ValueError):
            number(Decimal("1.090001"), 5)

    def test_float_refused(self):
        with self.assertRaises(ValueError):
            number(1.09, 5)

    def test_decimal_context_independent(self):
        with localcontext() as ctx:
            ctx.prec = 3
            self.assertEqual(str(number(Decimal("1.09"), 5)), "1.09000")

    def test_naive_timestamp(self):
        with self.assertRaises(ValueError):
            dataclasses.replace(self.bar, opened_at=datetime(2024, 1, 1))

    def test_unavailable_bar(self):
        with self.assertRaises(ValueError):
            dataclasses.replace(self.bar, available_at=self.bar.opened_at)

    def test_volume_missing_semantics(self):
        with self.assertRaises(ValueError):
            dataclasses.replace(self.bar, volume=Decimal("1"))

    def test_volume_negative(self):
        with self.assertRaises(ValueError):
            dataclasses.replace(self.bar, volume_kind="TICK", volume=Decimal("-1"))

    def test_volume_actual_not_claimed(self):
        with self.assertRaises(ValueError):
            dataclasses.replace(self.bar, volume_kind="ACTUAL", volume=Decimal("1"))

    def test_utf16_order(self):
        raw = canonical_bytes({"\ue000": 2, "\U00010000": 1})
        self.assertEqual(raw, '{"𐀀":1,"":2}'.encode("utf-8"))

    def test_unicode_rejected_not_silently_normalized(self):
        with self.assertRaises(ValueError):
            canonical_bytes({"x": "e\u0301"})

    def test_duplicate_keys_denied(self):
        with self.assertRaises(ValueError):
            decode_canonical(b'{"x":1,"x":2}')

    def test_noncanonical_denied(self):
        with self.assertRaises(ValueError):
            decode_canonical(b'{"x": 1}')

    def test_float_wire_denied(self):
        with self.assertRaises(ValueError):
            decode_canonical(b'{"x":1.0}')

    def test_canonical_roundtrip(self):
        raw = canonical_bytes(self.dataset.payload())
        self.assertEqual(canonical_bytes(decode_canonical(raw)), raw)

    def test_digest_domains_distinct(self):
        self.assertNotEqual(digest("research-spec/v1", {"a": 1}),
                            digest("canonical-result/v1", {"a": 1}))

    def test_digest_domain_closed(self):
        with self.assertRaises(ValueError):
            digest("unknown", {})

    def test_all_valid_scenarios(self):
        for scenario in ("constant", "uptrend", "downtrend", "sideways",
                         "volatile", "price_gap", "extreme"):
            with self.subTest(scenario=scenario):
                ds = generate(scenario, 42, 100)
                self.assertEqual(quality(ds, ds.sha256), ())
                self.assertEqual(ds.sha256, generate(scenario, 42, 100).sha256)

    def test_duplicate_detected(self):
        ds = Dataset("uptrend", 43, (self.bar, self.bar))
        self.assertIn("DUPLICATE", quality(ds, ds.sha256))

    def test_out_of_order_detected(self):
        ds = Dataset("uptrend", 43, tuple(reversed(self.dataset.bars)))
        self.assertIn("OUT_OF_ORDER", quality(ds, ds.sha256))

    def test_missing_interval_detected(self):
        ds = Dataset("uptrend", 43, (self.bar, self.dataset.bars[2]))
        self.assertIn("MISSING_INTERVAL", quality(ds, ds.sha256))

    def test_manifest_mismatch(self):
        self.assertIn("DATASET_DIGEST", quality(self.dataset, "0"*64))

    def test_observation_cutoff(self):
        self.assertEqual(observe(self.dataset, EPOCH), ())
        self.assertEqual(observe(self.dataset, EPOCH + timedelta(hours=1)), (self.bar,))

    def test_seed_bound(self):
        with self.assertRaises(ValueError):
            generate("constant", -1)

    def test_count_bound(self):
        with self.assertRaises(ValueError):
            generate("constant", 42, 2049)

    def test_independent_process_digest(self):
        command = [sys.executable, "-c",
                   "from qualification.financial_research_core.core import generate; "
                   "print(generate('uptrend',43,10).sha256)"]
        result = subprocess.check_output(command, text=True, timeout=30).strip()
        self.assertEqual(result, self.dataset.sha256)

    def test_reference_pnl_long(self):
        self.assertEqual(simulated_pnl(self.instrument, Decimal("1.09"),
                         Decimal("1.091"), Decimal("1000"), Decimal(".20")),
                         Decimal(".80"))

    def test_reference_pnl_short(self):
        self.assertEqual(simulated_pnl(self.instrument, Decimal("1.091"),
                         Decimal("1.09"), Decimal("1000"), Decimal(".20"), "short"),
                         Decimal(".80"))

    def test_reference_loss(self):
        self.assertEqual(simulated_pnl(self.instrument, Decimal("1.09"),
                         Decimal("1.089"), Decimal("1000"), Decimal(".20")),
                         Decimal("-1.20"))

    def test_settlement_rounding_at_boundary(self):
        self.assertEqual(simulated_pnl(self.instrument, Decimal("1.09"),
                         Decimal("1.09001"), Decimal("1500"), Decimal("0")),
                         Decimal(".02"))

    def test_quantity_positive(self):
        with self.assertRaises(ValueError):
            simulated_pnl(self.instrument, Decimal("1.09"), Decimal("1.091"),
                          Decimal("-1"), Decimal("0"))
