import unittest
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from cryptography.hazmat.primitives.asymmetric import ec
from authority import sign
from persistent import Store
from admission import Admission

class AdmissionTests(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.s=Store(str(Path(t.name)/"lab.db"))
        self.s.initialize("A",2)
        a=ec.generate_private_key(ec.SECP256R1())
        keys={str(i):ec.generate_private_key(ec.SECP256R1()) for i in range(3)}
        self.g=Admission(self.s,a.public_key(),{i:k.public_key() for i,k in keys.items()},"A")
        self.p=dict(epoch="A",generation=2,nonce="N",held=False)
        self.sig=sign(a,"LAB-authority",self.p)
        self.votes=[(i,sign(k,"LAB-witness",self.p)) for i,k in keys.items()]
    def execute(self):
        return self.g.execute(self.p,self.sig,self.votes,2,"N")
    def test_direct_denied(self):
        with self.assertRaises(PermissionError): self.s.consume("A",2,"N")
    def test_replay(self):
        self.assertTrue(self.execute())
        self.assertFalse(self.execute())
    def test_concurrent(self):
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(lambda _:self.execute(),range(16))),1)
    def test_revoked_generation(self):
        self.assertTrue(self.s.advance("A",2))
        self.assertFalse(self.execute())
    def test_invalid_signature_no_consumption(self):
        self.assertFalse(self.g.execute(self.p,b"bad",self.votes,2,"N"))
        self.assertTrue(self.execute())
