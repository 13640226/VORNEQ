import tempfile
import unittest
from pathlib import Path
from dataclasses import replace
from concurrent.futures import ThreadPoolExecutor
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.deployment_reconciliation_offline import Scope, Grant, FakeProvider, Denied
from scripts.deployment_journal_offline import DurableJournal, payload

class DurableTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"journal.sqlite"
        self.key=Ed25519PrivateKey.generate()
        self.s=Scope("synthetic-repo","staging","fake-staging","a"*40)
        self.g=Grant("g","n",self.s,100,"synthetic-owner")
        self.j=self.open()
        self.p=FakeProvider()
    def open(self):
        return DurableJournal(self.path,self.key.public_key())
    def reserve(self):
        self.j.reserve(self.g,self.key.sign(payload(self.g)),self.s,1,gates=True)
    def test_signature_tamper(self):
        sig=self.key.sign(payload(self.g))
        for g in (replace(self.g,expires=200),replace(self.g,nonce="x"),replace(self.g,scope=replace(self.s,sha="b"*40))):
            with self.assertRaises(Denied):
                self.j.reserve(g,sig,g.scope,1,gates=True)
    def test_wrong_key(self):
        with self.assertRaises(Denied):
            self.j.reserve(self.g,Ed25519PrivateKey.generate().sign(payload(self.g)),self.s,1,gates=True)
    def test_reopen_replay(self):
        self.reserve()
        self.j=self.open()
        with self.assertRaises(Denied):
            self.reserve()
    def test_marker_crash(self):
        self.reserve()
        with self.assertRaises(SystemExit):
            self.j.dispatch("g",self.p,"r",2,gates=True,crash_after_marker=True)
        self.j=self.open()
        with self.assertRaises(Denied):
            self.j.dispatch("g",self.p,"r",2,gates=True)
        self.assertEqual(self.j.reconcile("g",self.p),"UNKNOWN")
        self.assertEqual(self.p.calls,0)
    def test_timeout(self):
        self.reserve()
        p=FakeProvider(timeout=True)
        self.assertEqual(self.j.dispatch("g",p,"r",2,gates=True),"UNKNOWN")
        self.j=self.open()
        self.assertEqual(self.j.reconcile("g",p),"VERIFIED")
        with self.assertRaises(Denied):
            self.j.dispatch("g",p,"r",2,gates=True)
        self.assertEqual(p.calls,1)
    def test_expiry(self):
        self.reserve()
        with self.assertRaises(Denied):
            self.j.dispatch("g",self.p,"r",100,gates=True)
    def test_revocation_persisted(self):
        self.reserve()
        self.j.revoke("g")
        with self.assertRaises(Denied):
            self.open().dispatch("g",self.p,"r",2,gates=True)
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
        self.j.dispatch("g",self.p,"r",2,gates=True)
        self.p.records["g"]=(self.s,"wrong")
        self.assertEqual(self.j.reconcile("g",self.p),"MISMATCH")
