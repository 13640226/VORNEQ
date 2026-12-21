import unittest
import tempfile
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import ec
from authority import admit, sign
from persistent import Store

class AuthorityTests(unittest.TestCase):
    def setUp(self):
        self.a=ec.generate_private_key(ec.SECP256R1())
        self.keys={str(i):ec.generate_private_key(ec.SECP256R1()) for i in range(3)}
        self.p=dict(epoch="A",generation=2,nonce="N",held=False)
    def check(self, change=None, mode=None):
        p=dict(self.p,**(change or {}))
        sig=sign(self.a,"LAB-authority",p)
        votes=[(i,sign(k,"LAB-witness",p)) for i,k in self.keys.items()]
        if mode=="missing": votes.pop()
        if mode=="duplicate": votes[2]=votes[0]
        if mode=="bad_sig": sig=b"invalid"
        if mode=="bad_vote": votes[0]=("0",b"invalid")
        return admit(p,sig,self.a.public_key(),{i:k.public_key() for i,k in self.keys.items()},votes,"A",2,"N")
    def test_valid(self): self.assertTrue(self.check())
    def test_old(self): self.assertFalse(self.check(dict(generation=1)))
    def test_future(self): self.assertFalse(self.check(dict(generation=3)))
    def test_epoch(self): self.assertFalse(self.check(dict(epoch="B")))
    def test_nonce(self): self.assertFalse(self.check(dict(nonce="X")))
    def test_hold(self): self.assertFalse(self.check(dict(held=True)))
    def test_missing(self): self.assertFalse(self.check(mode="missing"))
    def test_duplicate(self): self.assertFalse(self.check(mode="duplicate"))
    def test_signature(self): self.assertFalse(self.check(mode="bad_sig"))
    def test_vote(self): self.assertFalse(self.check(mode="bad_vote"))

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.s=Store(str(Path(self.tmp.name)/"lab.db"))
        self.s.initialize("A",2)
    def test_consume(self): self.assertTrue(self.s._consume_verified("A",2,"N"))
    def test_replay(self):
        self.assertTrue(self.s._consume_verified("A",2,"N"))
        self.assertFalse(self.s._consume_verified("A",2,"N"))
    def test_old(self): self.assertFalse(self.s._consume_verified("A",1,"N"))
    def test_epoch(self): self.assertFalse(self.s._consume_verified("B",2,"N"))
    def test_advance(self):
        self.assertTrue(self.s.advance("A",2))
        self.assertFalse(self.s.advance("A",2))
        self.assertTrue(self.s._consume_verified("A",3,"N"))
    def test_reopen(self):
        self.assertTrue(self.s._consume_verified("A",2,"N"))
        self.assertFalse(Store(self.s.path)._consume_verified("A",2,"N"))

if __name__=="__main__": unittest.main()
