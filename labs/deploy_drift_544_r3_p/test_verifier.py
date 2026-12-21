import unittest
import os
import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from test_gateway import GatewayTests
from pg_gateway import Gateway

class VerifierTests(unittest.TestCase):
    def setUp(self):
        self.fixture=GatewayTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.admin=self.fixture.admin
        d=conninfo_to_dict(os.environ["LAB_DSN"])
        d.update(user="lab_verifier_login",password="synthetic-verifier-only")
        self.dsn=make_conninfo(**d)
        self.fixture.g=Gateway(self.dsn,self.fixture.a.public_key(),{i:k.public_key() for i,k in self.fixture.keys.items()},"A")
    def denied(self,dsn,sql):
        with psycopg.connect(dsn,autocommit=True) as c:
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                c.execute(sql)
    def test_R301_gateway_denied(self):
        self.denied(self.fixture.dsn,"SELECT lab_gate.consume_verified(2,'unsigned')")
    def test_R302_escalation(self):
        self.denied(self.fixture.dsn,"SET ROLE lab_verifier_login")
    def test_R303_identity(self):
        with psycopg.connect(self.dsn) as c:
            self.assertEqual(c.execute("SELECT session_user,current_user").fetchone(),("lab_verifier_login",)*2)
    def test_R304_dml(self):
        self.denied(self.dsn,"INSERT INTO lab_gate.consumed VALUES ('x',2)")
        self.denied(self.dsn,"UPDATE lab_gate.state SET held=false")
    def test_R305_signed(self): self.fixture.test_GW01_valid()
    def test_R306_invalid(self): self.fixture.test_GW02_authority()
    def test_R307_quorum(self): self.fixture.test_GW04_missing()
    def test_R308_replay(self): self.fixture.test_GW08_replay()
    def test_R309_hold(self): self.fixture.test_GW09_hold()
    def test_R310_concurrent(self): self.fixture.test_GW10_concurrent()
    def test_R311_legacy_acl(self):
        self.assertFalse(self.admin.execute("SELECT has_function_privilege('lab_gateway_login','lab_gate.consume_verified(bigint,text)','EXECUTE')").fetchone()[0])
    def test_R312_residual_verifier_capability(self):
        # Negative control: verifier compromise still permits unsigned admission.
        with psycopg.connect(self.dsn,autocommit=True) as c:
            self.assertTrue(c.execute("SELECT lab_gate.consume_verified(2,'residual')").fetchone()[0])
        print("R312 RELEASE_BLOCKER: verifier credential remains trusted")
