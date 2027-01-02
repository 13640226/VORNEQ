"""W-03: synthetic local anchor. Detects simultaneous journal+witness rollback while the
anchor file is intact. Full rollback of all three files is documented as NOT detected locally.
"""
import shutil
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.deployment_reconciliation_offline import Scope, Grant, Denied
from scripts.deployment_journal_offline import DurableJournal, payload
from scripts.deployment_witness_offline import Witness, WitnessClient, snapshot, verify_snapshot
from scripts.deployment_anchor_offline import Anchor
from scripts.deployment_gate_offline import issue_gate
from config.deployment_offline_fixtures import enroll, record

class AnchorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.jpath = self.root / "journal.db"
        self.wpath = self.root / "witness.db"
        self.apath = self.root / "anchor.json"
        self.key = Ed25519PrivateKey.generate()
        self.wkey = Ed25519PrivateKey.generate()
        self.s = Scope("synthetic-repo", "staging", "fake-staging", "a" * 40)
        self.g = Grant("g", "n", self.s, 100, "synthetic-owner")
        self.gkey = Ed25519PrivateKey.generate()  # W-05 gate authority
        self.j = DurableJournal(self.jpath, self.key.public_key(), gate_public_key=self.gkey.public_key(),
                                **enroll(self.root, record(self.wkey)))
        self.client = WitnessClient(Witness(self.wpath, self.wkey, journal=self.jpath), Anchor(self.apath))

    def gate(self, now):
        return issue_gate(self.gkey, policy_epoch=1, gate_version=1,
                          revocation_version=self.j.revocation_count(), clock=now, generation=1,
                          scope=self.s, grant_expires=self.g.expires, evidence_until=10**6)

    def checkpoint(self):
        last = self.client.latest()
        return self.client.append(snapshot(self.jpath), last[3] if last else "0" * 64)

    def backup(self, name):
        for src in (self.jpath, self.wpath):
            shutil.copyfile(src, self.root / f"{name}-{src.name}")

    def restore(self, name, which=("journal", "witness")):
        if "journal" in which:
            shutil.copyfile(self.root / f"{name}-{self.jpath.name}", self.jpath)
        if "witness" in which:
            shutil.copyfile(self.root / f"{name}-{self.wpath.name}", self.wpath)

    def test_client_publishes_anchor_on_checkpoint(self):
        d = self.checkpoint()
        self.assertEqual(Anchor(self.apath).read(), (1, d))

    # W-03: simultaneous rollback of journal and witness is detected while the anchor is intact.
    def test_simultaneous_journal_witness_rollback_detected(self):
        self.j.reserve(self.g, self.key.sign(payload(self.g)), self.s, 1, gate=self.gate(1))
        self.checkpoint()
        self.backup("seq1")
        self.j.revoke("x")
        self.checkpoint()
        self.restore("seq1")
        with self.assertRaises(Denied):
            self.client.latest()

    def test_witness_only_rollback_detected(self):
        self.j.reserve(self.g, self.key.sign(payload(self.g)), self.s, 1, gate=self.gate(1))
        self.checkpoint()
        self.backup("seq1")
        self.j.revoke("x")
        self.checkpoint()
        self.restore("seq1", which=("witness",))
        with self.assertRaises(Denied):
            self.client.latest()

    def test_journal_only_rollback_detected_by_snapshot(self):
        self.j.reserve(self.g, self.key.sign(payload(self.g)), self.s, 1, gate=self.gate(1))
        self.checkpoint()
        self.backup("seq1")
        self.j.revoke("x")
        self.checkpoint()
        self.restore("seq1", which=("journal",))
        # Journal-only rollback is caught by the snapshot comparison, not by latest().
        with self.assertRaises(Denied):
            verify_snapshot(self.jpath, self.client)

    def test_anchor_refuses_lower_sequence(self):
        self.checkpoint()
        self.checkpoint()
        with self.assertRaises(Denied):
            Anchor(self.apath).publish(1, "0" * 64)

    def test_anchor_refuses_fork_at_same_sequence(self):
        d = self.checkpoint()
        with self.assertRaises(Denied):
            Anchor(self.apath).publish(1, "f" * 64 if d != "f" * 64 else "e" * 64)

    def test_anchor_digest_mismatch_detected_by_client(self):
        self.checkpoint()
        self.apath.write_text('{"seq": 1, "digest": "' + "f" * 64 + '"}', encoding="utf-8")
        with self.assertRaises(Denied):
            self.client.latest()

    def test_missing_anchor_fails_closed(self):
        self.checkpoint()
        self.apath.unlink()
        with self.assertRaises(Denied):
            self.client.latest()

    def test_malformed_anchor_fails_closed(self):
        self.checkpoint()
        self.apath.write_text('{"seq": "1", "digest": 7}', encoding="utf-8")
        with self.assertRaises(Denied):
            self.client.latest()

    # Explicit boundary: if all three files roll back together, a purely local anchor cannot tell.
    # This is recorded as a limitation (NOT_QUALIFIED), not as proof of rollback resistance.
    def test_limitation_full_rollback_not_detected_locally(self):
        self.j.reserve(self.g, self.key.sign(payload(self.g)), self.s, 1, gate=self.gate(1))
        self.checkpoint()
        shutil.copyfile(self.apath, self.root / "seq1-anchor.json")
        self.backup("seq1")
        self.j.revoke("x")
        self.checkpoint()
        self.restore("seq1")
        shutil.copyfile(self.root / "seq1-anchor.json", self.apath)
        row = self.client.latest()
        self.assertEqual(row[0], 1)
