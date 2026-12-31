"""Anchor recovery after a crash between witness commit and anchor publish (W-03 gap).

Raw Witness appends simulate a commit that was never published to the anchor. Each append
changes the journal snapshot by revoking a synthetic marker, so every checkpoint is distinct.
"""
import sqlite3
import tempfile
from contextlib import closing
import unittest
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.deployment_reconciliation_offline import Denied
from scripts.deployment_journal_offline import DurableJournal
from scripts.deployment_witness_offline import Witness, WitnessClient, snapshot
from scripts.deployment_anchor_offline import Anchor, catch_up

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.jpath = self.root / "journal.db"
        self.apath = self.root / "anchor.json"
        self.key = Ed25519PrivateKey.generate()
        DurableJournal(self.jpath, self.key.public_key())   # creates the journal tables
        self.raw = Witness(self.root / "witness.db", Ed25519PrivateKey.generate(), journal=self.jpath)
        self.anchor = Anchor(self.apath)

    def raw_append(self, marker):
        with closing(sqlite3.connect(self.jpath)) as c, c:
            c.execute("INSERT OR IGNORE INTO revoked VALUES (?)", (marker,))
        last = self.raw.latest()
        return self.raw.append(snapshot(self.jpath), last[3] if last else "0" * 64)

    def test_catch_up_after_commit_without_publish(self):
        d1 = self.raw_append("a")
        self.anchor.publish(1, d1)
        d2 = self.raw_append("b")                     # committed, publish never happened
        client = WitnessClient(self.raw, self.anchor)
        self.assertEqual(client.latest()[0], 2)       # the client tolerates a one-step lag
        self.assertEqual(catch_up(self.anchor, self.raw), "CAUGHT_UP")
        self.assertEqual(self.anchor.read(), (2, d2))

    def test_catch_up_is_noop_when_current(self):
        d1 = self.raw_append("a")
        self.anchor.publish(1, d1)
        self.assertEqual(catch_up(self.anchor, self.raw), "CURRENT")

    def test_missing_anchor_requires_operator_ack(self):
        d1 = self.raw_append("a")
        with self.assertRaises(Denied):
            catch_up(self.anchor, self.raw)
        self.assertIsNone(self.anchor.read())
        self.assertEqual(catch_up(self.anchor, self.raw, operator_ack=True), "PUBLISHED_BY_OPERATOR")
        self.assertEqual(self.anchor.read(), (1, d1))

    def test_missing_anchor_with_several_checkpoints_refused_even_with_ack(self):
        self.raw_append("a")
        self.raw_append("b")
        with self.assertRaises(Denied):
            catch_up(self.anchor, self.raw, operator_ack=True)
        self.assertIsNone(self.anchor.read())

    def test_fork_at_head_refused(self):
        self.raw_append("a")
        self.anchor.publish(1, "f" * 64)
        with self.assertRaises(Denied):
            catch_up(self.anchor, self.raw)

    def test_head_not_chaining_from_anchor_refused(self):
        self.raw_append("a")
        self.raw_append("b")
        self.anchor.publish(1, "e" * 64)              # wrong base for the seq-2 head
        with self.assertRaises(Denied):
            catch_up(self.anchor, self.raw)
        self.assertEqual(self.anchor.read(), (1, "e" * 64))

    def test_gap_larger_than_one_refused(self):
        d1 = self.raw_append("a")
        self.anchor.publish(1, d1)
        self.raw_append("b")
        self.raw_append("c")
        with self.assertRaises(Denied):
            catch_up(self.anchor, self.raw)
        self.assertEqual(self.anchor.read(), (1, d1))
