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
from scripts.deployment_witness_offline import Witness,WitnessClient,snapshot,verify_snapshot
from scripts.deployment_anchor_offline import Anchor
from scripts.deployment_gate_offline import issue_gate

def _seed(key):
    return key.private_bytes(serialization.Encoding.Raw,serialization.PrivateFormat.Raw,serialization.NoEncryption()).hex()

class WitnessTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.path=self.root/"journal.db"
        self.key=Ed25519PrivateKey.generate()      # grant signer
        self.wkey=Ed25519PrivateKey.generate()     # witness signer (W-02)
        self.gkey=Ed25519PrivateKey.generate()     # gate authority (W-05)
        self.j=DurableJournal(self.path,self.key.public_key(),gate_public_key=self.gkey.public_key())
        self.w=Witness(self.root/"witness.db",self.wkey)
    def gate(self, clock, s, rev=0, key=None):
        return issue_gate(key or self.gkey,policy_epoch=1,gate_version=1,revocation_version=rev,clock=clock,generation=1,scope=s,grant_expires=100,evidence_until=10**6)
    def test_rollback(self):
        d=self.w.append(snapshot(self.path),"0"*64)
        backup=self.root/"backup.db"
        shutil.copyfile(self.path,backup)
        s=Scope("synthetic-repo","staging","fake-staging","a"*40)
        g=Grant("g","n",s,100,"synthetic-owner")
        self.j.reserve(g,self.key.sign(payload(g)),s,1,gate=self.gate(1,s))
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
    # W-01: marker acknowledgement binds attempt, request and exact checkpoint.
    def test_ack_binds_exact_checkpoint_and_request(self):
        d=self.w.append(snapshot(self.path),"0"*64)
        ack=self.w.acknowledge("g","r"*64,d)
        self.assertTrue(self.w.verify_ack("g","r"*64,d,ack))
        self.assertFalse(self.w.verify_ack("h","r"*64,d,ack))
        self.assertFalse(self.w.verify_ack("g","s"*64,d,ack))
        self.assertFalse(self.w.verify_ack("g","r"*64,"0"*64,ack))
        self.assertFalse(self.w.verify_ack("g","r"*64,d,b"\x00"*64))
    # W-02: the executor-facing client holds no signing key and cannot mint acknowledgements.
    def test_client_has_no_signing_capability(self):
        client=WitnessClient(self.w,Anchor(self.root/"anchor-client.json"))
        self.assertFalse(hasattr(client,"key"))
        self.assertFalse(hasattr(client,"acknowledge"))
        d,ack=client.checkpoint_marker("g","r"*64,snapshot(self.path),"0"*64)
        self.assertTrue(client.verify_ack("g","r"*64,d,ack))
        self.assertFalse(client.verify_ack("g","s"*64,d,ack))
    # W-02: a checkpoint signed with the grant key is not accepted as witness evidence.
    def test_grant_key_checkpoint_rejected(self):
        forged=Witness(self.root/"forged.db",self.key)
        forged.append(snapshot(self.path),"0"*64)
        with self.assertRaises(Denied):
            Witness(self.root/"forged.db",self.wkey).latest()
    def test_real_process_exit(self):
        code="""import os,sys
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from scripts.deployment_journal_offline import DurableJournal,payload
from scripts.deployment_reconciliation_offline import Scope,Grant,FakeProvider
from scripts.deployment_witness_offline import Witness,WitnessClient,snapshot
from scripts.deployment_anchor_offline import Anchor
from scripts.deployment_gate_offline import issue_gate
k=Ed25519PrivateKey.from_private_bytes(bytes.fromhex(sys.argv[2]))
wk=Ed25519PrivateKey.from_private_bytes(bytes.fromhex(sys.argv[3]))
gk=Ed25519PrivateKey.from_private_bytes(bytes.fromhex(sys.argv[6]))
j=DurableJournal(sys.argv[1],k.public_key(),gate_public_key=gk.public_key())
client=WitnessClient(Witness(sys.argv[4],wk),Anchor(sys.argv[5]))
s=Scope('synthetic-repo','staging','fake-staging','a'*40)
g=Grant('g','n',s,100,'synthetic-owner')
def gate(clock):
    return issue_gate(gk,policy_epoch=1,gate_version=1,revocation_version=0,clock=clock,generation=1,scope=s,grant_expires=100,evidence_until=10**6)
j.reserve(g,k.sign(payload(g)),s,1,gate=gate(1))
client.append(snapshot(sys.argv[1]),'0'*64)
try:
    j.dispatch('g',FakeProvider(),'r',2,witness=client,gate=gate(2),crash_after_marker=True)
except SystemExit:
    os._exit(73)
"""
        result=subprocess.run([sys.executable,"-c",code,str(self.path),_seed(self.key),_seed(self.wkey),str(self.root/"witness.db"),str(self.root/"anchor.json"),_seed(self.gkey)],timeout=20,cwd=Path(__file__).resolve().parents[1])
        self.assertEqual(result.returncode,73)
        p=FakeProvider()
        s=Scope("synthetic-repo","staging","fake-staging","a"*40)
        with self.assertRaises(Denied):
            self.j.dispatch("g",p,"r",2,witness=WitnessClient(self.w,Anchor(self.root/"anchor.json")),gate=self.gate(2,s))
        self.assertEqual(p.calls,0)
