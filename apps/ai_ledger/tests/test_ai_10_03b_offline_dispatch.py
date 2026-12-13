from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import threading
import unittest
import uuid

from apps.ai_core.providers import claude_offline as codec
from apps.ai_core.providers.exceptions import ProviderInvalidResponse
from apps.ai_ledger.offline_dispatch_contract import LabRefused, TARIFF, bind, observed_units
from apps.ai_ledger.offline_dispatch_lab import OfflineJournal


class BoundDispatchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "vorneq-offline-dispatch.sqlite3"
        self.plan = codec.prepare(model_id=codec.MODEL_ID, question="سلام", language="fa")
        self.request_id = uuid.uuid4()
        self.raw = json.dumps({
            "type": "message", "role": "assistant", "model": codec.MODEL_ID,
            "stop_reason": "end_turn", "content": [{"type": "text", "text": "سلام"}],
            "usage": {"input_tokens": 15, "output_tokens": 4},
        }).encode()
        self.bound = bind(self.plan, request_id=self.request_id, actor_id=1)
        self.journal = OfflineJournal(self.path, create_budget=self.bound.reserved_units * 2)

    def reserve(self):
        return self.journal.reserve(self.plan, request_id=self.request_id, actor_id=1)

    def send(self, **kw):
        args = dict(plan=self.plan, request_id=self.request_id, actor_id=1, raw=self.raw)
        args.update(kw)
        return self.journal.dispatch_fixture(**args)

    def test_exact_binding_and_synthetic_usage(self):
        self.assertEqual(self.reserve(), self.bound)
        self.assertEqual(len(self.bound.body_sha256), 64)
        self.assertEqual(len(self.bound.binding_sha256), 64)
        self.assertEqual(self.send().usage, (15, 4))
        self.assertEqual(self.journal.snapshot(self.request_id),
                         ("FINALIZED", self.bound.reserved_units, 50))

    def test_plan_and_actor_mismatch_does_not_consume(self):
        self.reserve()
        other = codec.prepare(model_id=codec.MODEL_ID, question="different", language="en")
        for kwargs in ({"plan": other}, {"actor_id": 2}, {"request_id": uuid.uuid4()}):
            with self.assertRaises(LabRefused):
                self.send(**kwargs)
        self.assertEqual(self.journal.snapshot(self.request_id)[0], "RESERVED")
        self.send()

    def test_tariff_and_wire_tamper(self):
        for plan, tariff in ((self.plan, replace(TARIFF, output_units_per_token=1)),
                             (replace(self.plan, body=self.plan.body + b" "), TARIFF),
                             (replace(self.plan, provider_id="other"), TARIFF),
                             (replace(self.plan, max_output_tokens=10), TARIFF)):
            with self.assertRaises(LabRefused):
                bind(plan, request_id=self.request_id, actor_id=1, tariff=tariff)
        for actor in (True, 0, -1):
            with self.assertRaises(LabRefused):
                bind(self.plan, request_id=self.request_id, actor_id=actor)

    def test_duplicate_and_reopen(self):
        self.reserve()
        with self.assertRaises(LabRefused):
            self.reserve()
        self.send()
        reopened = OfflineJournal(self.path)
        with self.assertRaises(LabRefused):
            reopened.dispatch_fixture(self.plan, request_id=self.request_id, actor_id=1, raw=self.raw)
        self.assertEqual(reopened.snapshot(self.request_id)[0], "FINALIZED")

    def test_uncertain_keeps_full_reservation(self):
        self.reserve()
        with self.assertRaises(ProviderInvalidResponse):
            self.send(raw=b"invalid")
        self.assertEqual(self.journal.snapshot(self.request_id),
                         ("UNCERTAIN", self.bound.reserved_units, None))
        with self.assertRaises(LabRefused):
            self.send()

    def test_crash_window_reopen_fails_closed(self):
        self.reserve()
        self.journal._consume(self.bound)
        reopened = OfflineJournal(self.path)
        self.assertEqual(reopened.snapshot(self.request_id),
                         ("DISPATCHED", self.bound.reserved_units, None))
        with self.assertRaises(LabRefused):
            reopened.dispatch_fixture(self.plan, request_id=self.request_id, actor_id=1, raw=self.raw)

    def test_budget_is_atomic(self):
        self.reserve()
        self.journal.reserve(self.plan, request_id=uuid.uuid4(), actor_id=1)
        with self.assertRaises(LabRefused):
            self.journal.reserve(self.plan, request_id=uuid.uuid4(), actor_id=1)
        self.send()
        # Remaining amount is reserve minus observed, still below another reserve.
        with self.assertRaises(LabRefused):
            self.journal.reserve(self.plan, request_id=uuid.uuid4(), actor_id=1)

    def test_concurrent_dispatch_exactly_one(self):
        self.reserve()
        barrier = threading.Barrier(2)
        def run():
            journal = OfflineJournal(self.path)
            barrier.wait(timeout=5)
            try:
                journal.dispatch_fixture(self.plan, request_id=self.request_id, actor_id=1, raw=self.raw)
                return "ok"
            except LabRefused:
                return "refused"
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda _: run(), range(2)))
        self.assertCountEqual(outcomes, ["ok", "refused"])

    def test_concurrent_budget_exactly_two(self):
        barrier = threading.Barrier(3)
        def run():
            journal = OfflineJournal(self.path)
            barrier.wait(timeout=5)
            try:
                journal.reserve(self.plan, request_id=uuid.uuid4(), actor_id=1)
                return "ok"
            except LabRefused:
                return "refused"
        with ThreadPoolExecutor(max_workers=3) as pool:
            outcomes = list(pool.map(lambda _: run(), range(3)))
        self.assertCountEqual(outcomes, ["ok", "ok", "refused"])

    def test_invalid_usage_and_no_overwrite(self):
        for usage in ((0, 1), (1, True), (8193, 1), (1, 129), (1, 1, 1)):
            with self.assertRaises(LabRefused):
                observed_units(self.bound, usage)
        with self.assertRaises(LabRefused):
            OfflineJournal(self.path, create_budget=1)
