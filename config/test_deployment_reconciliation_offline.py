import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from scripts.deployment_reconciliation_offline import Scope, Grant, Journal, FakeProvider, Denied

class OfflineTests(unittest.TestCase):
    def setUp(self):
        self.s = Scope("synthetic-repo", "staging", "fake-staging", "a"*40)
        self.g = Grant("g", "n", self.s, 100, "synthetic-owner")
        self.j = Journal()
        self.p = FakeProvider()

    def reserve(self, g=None):
        self.j.reserve(g or self.g, self.s, 1, fixture_verified=True, gates=True)

    def test_positive(self):
        self.reserve()
        self.assertEqual(self.j.dispatch("g", self.p, receipt="fake-receipt", gates=True), "PROVIDER_ACCEPTED")
        self.assertEqual(self.j.reconcile("g", self.p), "VERIFIED")
        self.assertEqual(self.p.calls, 1)

    def test_invalid(self):
        for g in (replace(self.g, owner="other"), replace(self.g, expires=1), replace(self.g, scope=replace(self.s, sha="b"*40)), replace(self.g, scope=replace(self.s, environment="production"))):
            with self.subTest(g=g), self.assertRaises(Denied):
                self.reserve(g)

    def test_default_deny(self):
        with self.assertRaises(Denied):
            self.j.reserve(self.g, self.s, 1)

    def test_replay(self):
        self.reserve()
        with self.assertRaises(Denied):
            self.reserve()
        with self.assertRaises(Denied):
            self.reserve(replace(self.g, id="other"))

    def test_concurrency(self):
        def attempt(_):
            try:
                self.reserve()
                return 1
            except Denied:
                return 0
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(attempt, range(32))), 1)

    def test_revocation(self):
        self.reserve()
        self.j.revoke("g")
        with self.assertRaises(Denied):
            self.j.dispatch("g", self.p, receipt="r", gates=True)
        self.assertEqual(self.p.calls, 0)

    def test_missing_receipt(self):
        self.reserve()
        with self.assertRaises(Denied):
            self.j.dispatch("g", self.p, receipt=None, gates=True)

    def test_timeout_no_replay(self):
        self.reserve()
        p = FakeProvider(timeout=True)
        self.assertEqual(self.j.dispatch("g", p, receipt="r", gates=True), "UNKNOWN")
        with self.assertRaises(Denied):
            self.j.dispatch("g", p, receipt="r", gates=True)
        self.assertEqual(self.j.reconcile("g", p), "VERIFIED")
        self.assertEqual(p.calls, 1)

    def test_mismatch(self):
        self.reserve()
        self.j.dispatch("g", self.p, receipt="r", gates=True)
        self.p.records["g"] = (self.s, "wrong")
        self.assertEqual(self.j.reconcile("g", self.p), "BLOCKED")

    def test_missing_observation(self):
        self.reserve()
        self.j.dispatch("g", self.p, receipt="r", gates=True)
        late = self.p.records.pop("g")
        self.assertEqual(self.j.reconcile("g", self.p), "BLOCKED")
        with self.assertRaises(Denied):
            self.j.dispatch("g", self.p, receipt="r", gates=True)
        self.assertEqual(self.p.calls, 1)
        self.p.records["g"] = late
        self.assertEqual(self.j.reconcile("g", self.p), "VERIFIED")

    def test_terminal(self):
        self.test_positive()
        with self.assertRaises(Denied):
            self.j.reconcile("g", self.p)
