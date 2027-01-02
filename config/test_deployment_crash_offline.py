"""W-06: subprocess crash matrix for the synthetic journal/witness path.

Each point kills a real child process with os._exit(73). The parent then checks
the invariants that must hold after any crash: no consumed grant is reusable,
no duplicate or automatic resend, and no VERIFIED state without witnessed evidence.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.deployment_reconciliation_offline import Scope, Grant, FakeProvider, Denied
from scripts.deployment_journal_offline import DurableJournal, payload
from scripts.deployment_witness_offline import Witness, WitnessClient
from scripts.deployment_anchor_offline import Anchor
from scripts.deployment_gate_offline import issue_gate
from config.deployment_offline_fixtures import enroll, load, record

REPO = Path(__file__).resolve().parents[1]

POINTS = [
    "reserve:pre_commit",
    "reserve:post_commit",
    "harness:before_reservation_checkpoint",
    "harness:after_reservation_checkpoint",
    "dispatch:pre_marker_commit",
    "dispatch:post_marker_commit",
    "dispatch:pre_marker_checkpoint",
    "dispatch:post_marker_checkpoint",
    "dispatch:pre_egress",
    "dispatch:post_accept",
    "dispatch:post_final_write",
    "dispatch:post_final_checkpoint",
    "reconcile:pre_write",
    "reconcile:post_write",
    "checkpoint:pre_commit",
    "checkpoint:post_commit",
]

CHILD = r'''
import json, os, sys
from dataclasses import asdict
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.deployment_journal_offline import DurableJournal, payload
from scripts.deployment_reconciliation_offline import Scope, Grant, FakeProvider
from scripts.deployment_witness_offline import Witness, WitnessClient, snapshot
from scripts.deployment_anchor_offline import Anchor
from scripts.deployment_gate_offline import issue_gate
from config.deployment_offline_fixtures import load
jp, seed, wseed, gseed, wp, point, ev, ap = sys.argv[1:9]
k = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(seed))
wk = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(wseed))
gk = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(gseed))
p = FakeProvider()
def die():
    with open(ev, "w") as f:
        json.dump({gid: [asdict(sc), r] for gid, (sc, r) in p.records.items()}, f)
    os._exit(73)
hooks = {} if point.startswith("harness:") else {point: die}
j = DurableJournal(jp, k.public_key(), hooks=hooks, gate_public_key=gk.public_key(), **load(os.path.dirname(jp)))
client = WitnessClient(Witness(wp, wk, hooks=hooks, journal=jp), Anchor(ap))
s = Scope("synthetic-repo", "staging", "fake-staging", "a" * 40)
g = Grant("g", "n", s, 100, "synthetic-owner")
def gate(clock):
    return issue_gate(gk, policy_epoch=1, gate_version=1, revocation_version=j.revocation_count(), clock=clock, generation=1, scope=s, grant_expires=100, evidence_until=10**6)
j.reserve(g, k.sign(payload(g)), s, 1, gate=gate(1))
if point == "harness:before_reservation_checkpoint":
    die()
client.append(snapshot(jp), "0" * 64)
if point == "harness:after_reservation_checkpoint":
    die()
j.dispatch("g", p, "r", 2, witness=client, gate=gate(2))
if point.startswith("reconcile:"):
    j.reconcile("g", p, witness=client)
'''

class CrashMatrixTests(unittest.TestCase):
    def setUp(self):
        self.key = Ed25519PrivateKey.generate()
        self.wkey = Ed25519PrivateKey.generate()
        self.gkey = Ed25519PrivateKey.generate()
        self.seeds = [self._seed(k) for k in (self.key, self.wkey, self.gkey)]
        self.s = Scope("synthetic-repo", "staging", "fake-staging", "a" * 40)
        self.g = Grant("g", "n", self.s, 100, "synthetic-owner")

    def _seed(self, key):
        return key.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption()).hex()

    def check_point(self, point):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            jp, wp, ev, ap = root / "journal.sqlite", root / "witness.sqlite", root / "evidence.json", root / "anchor.json"
            enroll(root, record(self.wkey))
            seed, wseed, gseed = self.seeds
            proc = subprocess.run([sys.executable, "-c", CHILD, str(jp), seed, wseed, gseed, str(wp), point, str(ev), str(ap)],
                                  cwd=REPO, timeout=60, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 73, f"{point}: {proc.stderr[-800:]}")
            # Persistent synthetic provider evidence, as written by the crashed child.
            evidence = json.loads(ev.read_text()) if ev.exists() else {}
            provider = FakeProvider()
            provider.records = {gid: (Scope(**sc), r) for gid, (sc, r) in evidence.items()}
            journal = DurableJournal(jp, self.key.public_key(), gate_public_key=self.gkey.public_key(), **load(root))
            witness = WitnessClient(Witness(wp, self.wkey, journal=jp), Anchor(ap))
            def gate():
                return issue_gate(self.gkey, policy_epoch=1, gate_version=1, revocation_version=journal.revocation_count(), clock=2, generation=1, scope=self.s, grant_expires=100, evidence_until=10**6)
            # Consumed grants never return to ACTIVE.
            if point != "reserve:pre_commit":
                with self.assertRaises(Denied):
                    journal.reserve(self.g, self.key.sign(payload(self.g)), self.s, 1, gate=gate())
            # No automatic resend or duplicate side effect after egress happened.
            if evidence:
                with self.assertRaises(Denied):
                    journal.dispatch("g", provider, "r", 2, witness=witness, gate=gate())
                self.assertEqual(provider.calls, 0)
            # Reconciliation: VERIFIED only with evidence; unknown never becomes a confirmed failure.
            try:
                outcome = journal.reconcile("g", provider, witness=witness)
            except Denied:
                outcome = "DENIED"
            if outcome == "VERIFIED":
                self.assertTrue(evidence, f"{point}: VERIFIED without provider evidence")
            self.assertNotEqual(outcome, "FAILED_CONFIRMED")
            self.assertLessEqual(len(evidence) + provider.calls, 1, f"{point}: duplicate submission")

# W-06 recovery: a second process resumes reconciliation and is itself killed mid-write.
RECOVERY = r'''
import json, os, sys
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.deployment_journal_offline import DurableJournal
from scripts.deployment_reconciliation_offline import Scope, FakeProvider
from scripts.deployment_witness_offline import Witness, WitnessClient
from scripts.deployment_anchor_offline import Anchor
from config.deployment_offline_fixtures import load
jp, seed, wseed, gseed, wp, ev, ap = sys.argv[1:8]
k = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(seed))
wk = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(wseed))
gk = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(gseed))
p = FakeProvider()
p.records = {gid: (Scope(**sc), r) for gid, (sc, r) in json.load(open(ev)).items()}
def die():
    os._exit(73)
j = DurableJournal(jp, k.public_key(), hooks={"reconcile:pre_write": die}, gate_public_key=gk.public_key(), **load(os.path.dirname(jp)))
j.reconcile("g", p, witness=WitnessClient(Witness(wp, wk, journal=jp), Anchor(ap)))
'''

def _crash_during_recovery(self):
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        jp, wp, ev, ap = root / "journal.sqlite", root / "witness.sqlite", root / "evidence.json", root / "anchor.json"
        enroll(root, record(self.wkey))
        seed, wseed, gseed = self.seeds
        first = subprocess.run([sys.executable, "-c", CHILD, str(jp), seed, wseed, gseed, str(wp), "dispatch:post_accept", str(ev), str(ap)],
                               cwd=REPO, timeout=60, capture_output=True, text=True)
        self.assertEqual(first.returncode, 73, first.stderr[-800:])
        rec = subprocess.run([sys.executable, "-c", RECOVERY, str(jp), seed, wseed, gseed, str(wp), str(ev), str(ap)],
                             cwd=REPO, timeout=60, capture_output=True, text=True)
        self.assertEqual(rec.returncode, 73, rec.stderr[-800:])
        # A third, clean recovery completes without any second submission.
        evidence = json.loads(ev.read_text())
        provider = FakeProvider()
        provider.records = {gid: (Scope(**sc), r) for gid, (sc, r) in evidence.items()}
        journal = DurableJournal(jp, self.key.public_key(), gate_public_key=self.gkey.public_key(), **load(root))
        witness = WitnessClient(Witness(wp, self.wkey, journal=jp), Anchor(ap))
        self.assertEqual(journal.reconcile("g", provider, witness=witness), "VERIFIED")
        self.assertEqual(provider.calls, 0)
        self.assertEqual(len(evidence), 1)

CrashMatrixTests.test_crash_during_recovery = _crash_during_recovery

def _make(point):
    def test(self):
        self.check_point(point)
    return test

for _point in POINTS:
    setattr(CrashMatrixTests, "test_crash_" + _point.replace(":", "_"), _make(_point))
