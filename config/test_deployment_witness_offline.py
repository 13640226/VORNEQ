import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.deployment_reconciliation_offline import Scope, Grant, Denied, FakeProvider
from scripts.deployment_journal_offline import DurableJournal,payload
from scripts.deployment_witness_offline import Witness,snapshot,verify_snapshot

class WitnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.path=self.root/"journal.db"
        self.key=Ed25519PrivateKey.generate()
        self.j=DurableJournal(self.path,self.key.public_key())
        self.w=Witness(self.root/"witness.db",self.key)
    def test_rollback(self):
        d=self.w.append(snapshot(self.path),"0"*64)
        backup=self.root/"backup.db"
        shutil.copyfile(self.path,backup)
        s=Scope("synthetic-repo","staging","fake-staging","a"*40)
        g=Grant("g","n",s,100,"synthetic-owner")
        self.j.reserve(g,self.key.sign(payload(g)),s,1,gates=True)
        self.w.append(snapshot(self.path),d)
        verify_snapshot(self.path,self.w)
        shutil.copyfile(backup,self.path)
        with self.assertRaises(Denied):
            verify_snapshot(self.path,self.w)
    def test_cas(self):
        self.w.append(snapshot(self.path),"0"*64)
        with self.assertRaises(Denied):
            self.w.append(snapshot(self.path),"0"*64)
    def test_missing(self):
        with self.assertRaises(Denied):
            verify_snapshot(self.path,self.w)
    def test_real_process_exit(self):
        seed=self.key.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption()).hex()
        code="""import os,sys
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.deployment_journal_offline import DurableJournal,payload
from scripts.deployment_reconciliation_offline import Scope,Grant,FakeProvider
from scripts.deployment_witness_offline import Witness,snapshot
k=Ed25519PrivateKey.from_private_bytes(bytes.fromhex(sys.argv[2]))
j=DurableJournal(sys.argv[1],k.public_key())
w=Witness(sys.argv[3],k)
s=Scope('synthetic-repo','staging','fake-staging','a'*40)
g=Grant('g','n',s,100,'synthetic-owner')
j.reserve(g,k.sign(payload(g)),s,1,gates=True)
w.append(snapshot(sys.argv[1]),'0'*64)
try:
    j.dispatch('g',FakeProvider(),'r',2,witness=w,gates=True,crash_after_marker=True)
except SystemExit:
    os._exit(73)
"""
        result=subprocess.run([sys.executable,"-c",code,str(self.path),seed,str(self.root/"witness.db")],timeout=20)
        self.assertEqual(result.returncode,73)
        p=FakeProvider()
        with self.assertRaises(Denied):
            self.j.dispatch("g",p,"r",2,witness=self.w,gates=True)
        self.assertEqual(p.calls,0)
