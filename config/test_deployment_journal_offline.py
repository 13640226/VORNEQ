import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.deployment_reconciliation_offline import Scope, Grant, FakeProvider, Denied
from scripts.deployment_journal_offline import DurableJournal, payload
from scripts.deployment_witness_offline import Witness, WitnessClient, snapshot, verify_snapshot
from scripts.deployment_anchor_offline import Anchor
from scripts.deployment_gate_offline import issue_gate
from config.deployment_offline_fixtures import enroll, record

class DurableTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"journal.sqlite"
        self.key=Ed25519PrivateKey.generate()    # grant signer
        self.gkey=Ed25519PrivateKey.generate()   # gate authority (W-05)
        self.s=Scope("synthetic-repo","staging","fake-staging","a"*40)
        self.g=Grant("g","n",self.s,100,"synthetic-owner")
        self.wkey=Ed25519PrivateKey.generate()
        self.enrolled=enroll(self.tmp.name,record(self.wkey))
        self.j=self.open()
        # W-02: grant signing and checkpoint signing use distinct synthetic keys.
        self.signer=Witness(Path(self.tmp.name)/"witness.sqlite",self.wkey,journal=self.path)
        # W-03: the client publishes to and verifies against an independent anchor file.
        self.w=WitnessClient(self.signer,Anchor(Path(self.tmp.name)/"anchor.json"))
        self.p=FakeProvider()
    def open(self, hooks=None):
        return DurableJournal(self.path,self.key.public_key(),hooks=hooks,gate_public_key=self.gkey.public_key(),**self.enrolled)
    def gate(self, now=2, scope=None, key=None):
        return issue_gate(key or self.gkey, policy_epoch=1, gate_version=1,
                          revocation_version=self.j.revocation_count(), clock=now, generation=1,
                          scope=scope or self.s, grant_expires=self.g.expires, evidence_until=10**6)
    def reserve(self, gate=None):
        self.j.reserve(self.g,self.key.sign(payload(self.g)),self.s,1,gate=gate or self.gate(1))
    def checkpoint(self):
        last=self.w.latest()
        self.w.append(snapshot(self.path),last[3] if last else "0"*64)
    def dispatch(self, provider=None, now=2, gate=None):
        return self.j.dispatch("g",provider or self.p,"r",now,witness=self.w,gate=gate or self.gate(now))
    def test_signature_tamper(self):
        sig=self.key.sign(payload(self.g))
        for g in (replace(self.g,expires=200),replace(self.g,nonce="x"),replace(self.g,scope=replace(self.s,sha="b"*40))):
            with self.assertRaises(Denied):
                self.j.reserve(g,sig,g.scope,1,gate=self.gate(1))
    def test_wrong_key(self):
        with self.assertRaises(Denied):
            self.j.reserve(self.g,Ed25519PrivateKey.generate().sign(payload(self.g)),self.s,1,gate=self.gate(1))
    # DGR-T04..T06, T21: signature and gate are valid for the presented scope, so only the
    # named check can refuse the grant.
    def assert_scope_denied(self, grant, expected):
        with self.assertRaisesRegex(Denied, "scope or time"):
            self.j.reserve(grant,self.key.sign(payload(grant)),expected,1,gate=self.gate(1,scope=expected))
        self.reserve()  # the service slot was not consumed and the valid grant still works
    def test_unknown_environment_denied(self):
        s=replace(self.s,environment="qa",service="fake-qa")
        self.assert_scope_denied(replace(self.g,scope=s),s)
    def test_service_of_other_environment_denied(self):
        s=replace(self.s,service="fake-production")
        self.assert_scope_denied(replace(self.g,scope=s),s)
    def test_wrong_owner_denied(self):
        self.assert_scope_denied(replace(self.g,owner="someone-else"),self.s)
    def test_staging_grant_for_production_denied(self):
        self.assert_scope_denied(self.g,replace(self.s,environment="production",service="fake-production"))
    def test_reopen_replay(self):
        self.reserve()
        self.j=self.open()
        with self.assertRaises(Denied):
            self.reserve()
    def test_marker_crash(self):
        self.reserve()
        self.checkpoint()
        with self.assertRaises(SystemExit):
            self.j.dispatch("g",self.p,"r",2,witness=self.w,gate=self.gate(2),crash_after_marker=True)
        self.j=self.open()
        with self.assertRaises(Denied):
            self.dispatch()
        # No receipt exists for the unsent attempt: blocked, and never sent again.
        self.assertEqual(self.j.reconcile("g",self.p,witness=self.w),"BLOCKED")
        self.assertEqual(self.p.calls,0)
    def test_timeout(self):
        self.reserve()
        self.checkpoint()
        p=FakeProvider(timeout=True)
        self.assertEqual(self.dispatch(p),"UNKNOWN")
        self.j=self.open()
        self.assertEqual(self.j.reconcile("g",p,witness=self.w),"VERIFIED")
        verify_snapshot(self.path,self.w)
        with self.assertRaises(Denied):
            self.dispatch(p)
        self.assertEqual(p.calls,1)
    def test_expiry(self):
        self.reserve()
        self.checkpoint()
        with self.assertRaises(Denied):
            self.dispatch(now=100)
        self.assertEqual(self.p.calls,0)
    def test_revocation_persisted(self):
        self.reserve()
        self.j.revoke("g")
        self.checkpoint()
        with self.assertRaises(Denied):
            self.open().dispatch("g",self.p,"r",2,witness=self.w,gate=self.gate(2))
        self.assertEqual(self.p.calls,0)
    def test_concurrent(self):
        def attempt(_):
            try:
                self.reserve()
                return 1
            except Denied:
                return 0
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(attempt,range(32))),1)
    def test_receipt_mismatch(self):
        self.reserve()
        self.checkpoint()
        self.dispatch()
        self.p.records["g"]=(self.s,"wrong")
        self.assertEqual(self.j.reconcile("g",self.p,witness=self.w),"BLOCKED")
        # The conflict must not verify or change the persisted terminal state.
        self.assertFalse(self.j.reconcile("g",self.p,witness=self.w)=="VERIFIED")
    # DGR-T16: a missing receipt blocks, keeps the recorded state and never resubmits.
    def test_missing_receipt_blocks_and_preserves_uncertainty(self):
        for timeout,state in ((True,"UNKNOWN"),(False,"PROVIDER_ACCEPTED")):
            with self.subTest(state=state):
                self.setUp()
                p=FakeProvider(timeout=timeout)
                self.reserve()
                self.checkpoint()
                self.assertEqual(self.dispatch(p),state)
                late=p.records.pop("g")
                before=snapshot(self.path)
                self.assertEqual(self.j.reconcile("g",p,witness=self.w),"BLOCKED")
                self.assertEqual(snapshot(self.path),before)
                with self.assertRaises(Denied):
                    self.dispatch(p)
                with self.assertRaisesRegex(Denied,"replay or occupied service"):
                    self.reserve()
                self.assertEqual(p.calls,1)
                # Only a matching late receipt resolves the attempt.
                p.records["g"]=late
                self.assertEqual(self.j.reconcile("g",p,witness=self.w),"VERIFIED")
    # W-01: witness is mandatory and no submission occurs without proof.
    def test_dispatch_without_witness_denied(self):
        self.reserve()
        self.checkpoint()
        with self.assertRaises(Denied):
            self.j.dispatch("g",self.p,"r",2,witness=None,gate=self.gate(2))
        self.assertEqual(self.p.calls,0)
    def test_dispatch_without_reservation_checkpoint_denied(self):
        self.reserve()
        with self.assertRaises(Denied):
            self.dispatch()
        self.assertEqual(self.p.calls,0)
    def test_dispatch_with_stale_checkpoint_denied(self):
        self.reserve()
        self.checkpoint()
        self.j.revoke("g")
        with self.assertRaises(Denied):
            self.dispatch()
        self.assertEqual(self.p.calls,0)
    def test_successful_dispatch_is_checkpointed(self):
        self.reserve()
        self.checkpoint()
        self.assertEqual(self.dispatch(),"PROVIDER_ACCEPTED")
        self.assertEqual(self.p.calls,1)
        verify_snapshot(self.path,self.w)
    # W-02: a witness sharing the grant key is refused before any submission.
    def test_witness_sharing_grant_key_denied(self):
        same=Witness(Path(self.tmp.name)/"same.sqlite",self.key,journal=self.path)
        self.reserve()
        same.append(snapshot(self.path),"0"*64)
        with self.assertRaises(Denied):
            self.j.dispatch("g",self.p,"r",2,witness=WitnessClient(same,Anchor(Path(self.tmp.name)/"same-anchor.json")),gate=self.gate(2))
        self.assertEqual(self.p.calls,0)
    # W-01: provider evidence cannot verify a state the witness never recorded.
    def test_unwitnessed_state_not_verified_by_evidence(self):
        self.reserve()
        self.checkpoint()
        with self.assertRaises(SystemExit):
            self.j.dispatch("g",self.p,"r",2,witness=self.w,gate=self.gate(2),crash_after_marker=True)
        self.j=self.open()
        self.p.records["g"]=(self.s,"r")
        self.assertEqual(self.j.reconcile("g",self.p,witness=self.w),"UNKNOWN")
    def test_reconcile_requires_witness(self):
        self.reserve()
        self.checkpoint()
        self.dispatch()
        with self.assertRaises(Denied):
            self.j.reconcile("g",self.p,witness=None)
    # W-05: a signed, scoped gate is required; a caller boolean is not enough.
    def test_reserve_without_gate_denied(self):
        with self.assertRaises(Denied):
            self.j.reserve(self.g,self.key.sign(payload(self.g)),self.s,1,gate=None)
    def test_forged_gate_signed_by_grant_key_denied(self):
        self.reserve()
        self.checkpoint()
        with self.assertRaises(Denied):
            self.dispatch(gate=self.gate(2,key=self.key))
        self.assertEqual(self.p.calls,0)
    def test_gate_for_other_scope_denied(self):
        other=Scope("synthetic-repo","staging","fake-staging","b"*40)
        self.reserve()
        self.checkpoint()
        with self.assertRaises(Denied):
            self.dispatch(gate=self.gate(2,scope=other))
        self.assertEqual(self.p.calls,0)
    def test_stale_gate_after_revocation_denied(self):
        self.reserve()
        stale=self.gate(2)
        self.j.revoke("other")
        self.checkpoint()
        with self.assertRaises(Denied):
            self.dispatch(gate=stale)
        self.assertEqual(self.p.calls,0)
    def test_revocation_between_marker_and_egress_suppresses_send(self):
        self.reserve()
        self.checkpoint()
        revoker=lambda: self.open().revoke("g")
        j=DurableJournal(self.path,self.key.public_key(),hooks={"dispatch:post_marker_checkpoint":revoker},gate_public_key=self.gkey.public_key(),**self.enrolled)
        with self.assertRaises(Denied):
            j.dispatch("g",self.p,"r",2,witness=self.w,gate=self.gate(2))
        self.assertEqual(self.p.calls,0)
    def test_gate_key_sharing_grant_key_denied(self):
        self.reserve()
        self.checkpoint()
        j=DurableJournal(self.path,self.key.public_key(),gate_public_key=self.key.public_key(),**self.enrolled)
        with self.assertRaises(Denied):
            j.dispatch("g",self.p,"r",2,witness=self.w,gate=self.gate(2,key=self.key))
        self.assertEqual(self.p.calls,0)
