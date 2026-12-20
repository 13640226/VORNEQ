import unittest
import uuid
from datetime import datetime, timezone
import json
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from signed_registration_v2 import DOMAIN, verify_registration

class EnvelopeTests(unittest.TestCase):
    def setUp(self):
        self.key=Ed25519PrivateKey.generate()
        self.keys={"lab":self.key.public_key()}
        self.now=datetime(2026,1,1,0,1,tzinfo=timezone.utc)
        self.p=dict(domain=DOMAIN,auth_id="lab-A",comment_id=101,
            operation_id=str(uuid.uuid4()),epoch=str(uuid.uuid4()),service="image-worker",
            environment="lab",candidate="a"*40,evidence_digest="b"*64,witness_digest="c"*64,
            attempt_xid="123",database_identity="123:456",issued_at="2026-01-01T00:00:00Z",
            expires_at="2026-01-01T00:30:00Z",key_id="lab",
            incarnation=str(uuid.uuid4()),checkpoint=2)
    def sign(self,p):
        return self.key.sign(json.dumps(p,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii"))
    def verify(self,p,s):
        return verify_registration(p,s,self.keys,self.p,self.now)
    def test_valid(self):
        self.assertTrue(self.verify(self.p,self.sign(self.p)))
    def test_forgery(self):
        from cryptography.exceptions import InvalidSignature
        with self.assertRaises(InvalidSignature):
            self.verify(self.p,bytes(64))
    def test_context_substitution(self):
        for field,value in (("checkpoint",1),("incarnation",str(uuid.uuid4())),
                            ("candidate","d"*40),("database_identity","123:789"),
                            ("attempt_xid","124"),("comment_id",102)):
            with self.subTest(field=field):
                p=dict(self.p,**{field:value})
                with self.assertRaisesRegex(ValueError,"R4_CONTEXT"):
                    self.verify(p,self.sign(p))
    def test_v1_denied(self):
        p=dict(self.p,domain="VORNEQ-R4-LAB-REGISTRATION-V1")
        with self.assertRaisesRegex(ValueError,"R4_DOMAIN"):
            self.verify(p,self.sign(p))
    def test_expired(self):
        p=dict(self.p,expires_at="2026-01-01T00:01:00Z")
        with self.assertRaisesRegex(ValueError,"R4_FRESHNESS"):
            self.verify(p,self.sign(p))

if __name__=="__main__":
    unittest.main()
