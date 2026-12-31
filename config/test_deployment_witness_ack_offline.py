"""A4: Witness dispatch acknowledgement binding (synthetic, offline).

The acknowledgement must bind grant, attempt, invocation, executor generation, scope, policy
epoch, request digest, checkpoint sequence, predecessor and dispatch marker. Any substitution
must fail. A reservation checkpoint must never verify as a dispatch acknowledgement, and an
acknowledgement from one invocation must never authorize another.
"""
import hashlib
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.deployment_journal_offline import DurableJournal
from scripts.deployment_witness_offline import (
    Witness, WitnessClient, snapshot, dispatch_ack_payload, GENESIS,
)
from scripts.deployment_anchor_offline import Anchor
from config.deployment_offline_fixtures import open_marker

REQUEST = hashlib.sha256(b"synthetic-receipt").hexdigest()

def meta(**overrides):
    m = {
        "grant_id": "grant-1", "attempt": "grant-1", "invocation": "inv-A", "generation": 1,
        "scope": {"repository": "synthetic-repo", "environment": "staging",
                  "service": "fake-staging", "sha": "a" * 40},
        "policy_epoch": 7,
    }
    m.update(overrides)
    return m

class AckBindingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.wkey = Ed25519PrivateKey.generate()
        self.jpath = self.root / "journal.db"
        DurableJournal(self.jpath, Ed25519PrivateKey.generate().public_key())
        open_marker(self.jpath, "grant-1", meta()["scope"], "synthetic-receipt")
        self.client = WitnessClient(Witness(self.root / "witness.db", self.wkey, journal=self.jpath),
                                    Anchor(self.root / "anchor.json"))
        self.digest, self.seq, self.pred, self.ack = self.client.checkpoint_marker(
            meta(), REQUEST, snapshot(self.jpath), GENESIS)

    def verify(self, m=None, request=REQUEST, seq=None, pred=None, digest=None, ack=None):
        return self.client.verify_dispatch_ack(
            m if m is not None else meta(), request,
            self.seq if seq is None else seq,
            self.pred if pred is None else pred,
            self.digest if digest is None else digest,
            self.ack if ack is None else ack)

    def test_exact_binding_verifies(self):
        self.assertTrue(self.verify())

    def test_sequence_and_predecessor_are_chosen_by_the_witness(self):
        self.assertEqual(self.seq, 1)
        self.assertEqual(self.pred, GENESIS)

    def test_each_bound_field_substitution_is_rejected(self):
        cases = {
            "grant_id": meta(grant_id="grant-2"),
            "attempt": meta(attempt="grant-2"),
            "invocation": meta(invocation="inv-B"),
            "generation": meta(generation=2),
            "scope_sha": meta(scope={"repository": "synthetic-repo", "environment": "staging",
                                     "service": "fake-staging", "sha": "b" * 40}),
            "policy_epoch": meta(policy_epoch=8),
        }
        for name, m in cases.items():
            with self.subTest(field=name):
                self.assertFalse(self.verify(m=m))

    def test_request_substitution_rejected(self):
        self.assertFalse(self.verify(request="s" * 64))

    def test_sequence_substitution_rejected(self):
        self.assertFalse(self.verify(seq=self.seq + 1))

    def test_predecessor_substitution_rejected(self):
        self.assertFalse(self.verify(pred="1" * 64))

    def test_checkpoint_digest_substitution_rejected(self):
        self.assertFalse(self.verify(digest="0" * 64))

    def test_tampered_signature_rejected(self):
        tampered = bytes([self.ack[0] ^ 1]) + self.ack[1:]
        self.assertFalse(self.verify(ack=tampered))

    def test_signature_from_other_witness_key_rejected(self):
        other = Ed25519PrivateKey.generate()
        forged = other.sign(dispatch_ack_payload(meta(), REQUEST, self.seq, self.pred, self.digest))
        self.assertFalse(self.verify(ack=forged))

    def test_reservation_style_signature_is_not_a_dispatch_ack(self):
        # Same fields, different record kind: the dispatch domain and kind must refuse it.
        from scripts.deployment_canonical_offline import canonical_bytes
        from scripts.deployment_witness_offline import DISPATCH_ACK_DOMAIN
        m = meta()
        as_reservation = DISPATCH_ACK_DOMAIN + canonical_bytes({
            "v": 1, "kind": "RESERVATION",
            "grant_id": m["grant_id"], "attempt": m["attempt"], "invocation": m["invocation"],
            "generation": m["generation"], "scope": m["scope"], "policy_epoch": m["policy_epoch"],
            "request": REQUEST, "seq": self.seq, "predecessor": self.pred, "checkpoint": self.digest})
        self.assertFalse(self.verify(ack=self.wkey.sign(as_reservation)))

    def test_ack_from_one_invocation_cannot_authorize_another(self):
        # The recovery case: a previously issued acknowledgement must not admit a new invocation.
        self.assertFalse(self.verify(m=meta(invocation="inv-recovery")))

    def test_second_checkpoint_binds_predecessor_to_first(self):
        d2, seq2, pred2, ack2 = self.client.checkpoint_marker(
            meta(invocation="inv-B"), REQUEST, snapshot(self.jpath), self.digest)
        self.assertEqual(seq2, 2)
        self.assertEqual(pred2, self.digest)
        self.assertTrue(self.client.verify_dispatch_ack(meta(invocation="inv-B"), REQUEST, seq2, pred2, d2, ack2))

if __name__ == "__main__":
    unittest.main()
