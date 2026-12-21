import os
import unittest
import psycopg
from psycopg.conninfo import conninfo_to_dict

class LoginTests(unittest.TestCase):
    def login(self,role):
        d=conninfo_to_dict(os.environ["LAB_DSN"])
        d.update(user="lab_"+role+"_login",password="synthetic-"+role+"-only")
        c=psycopg.connect(**d,autocommit=True)
        self.addCleanup(c.close)
        return c
    def denied(self,role,sql):
        c=self.login(role)
        with self.assertRaises(psycopg.errors.InsufficientPrivilege):
            c.execute(sql)
    def identity(self,role):
        c=self.login(role)
        self.assertEqual(c.execute("SELECT session_user,current_user").fetchone(),("lab_"+role+"_login",)*2)
        self.assertEqual(c.execute("SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls FROM pg_roles WHERE rolname=current_user").fetchone(),(False,)*5)
    def test_client_identity(self): self.identity("client")
    def test_gateway_identity(self): self.identity("gateway")
    def test_client_read(self): self.denied("client","SELECT * FROM lab_gate.state")
    def test_client_insert(self): self.denied("client","INSERT INTO lab_gate.consumed VALUES ('login',1)")
    def test_client_execute(self): self.denied("client","SELECT lab_gate.consume_verified(1,'login')")
    def test_client_escalation(self): self.denied("client","SET ROLE lab_gateway")
    def test_gateway_read(self): self.denied("gateway","SELECT * FROM lab_gate.state")
    def test_gateway_insert(self): self.denied("gateway","INSERT INTO lab_gate.consumed VALUES ('login',1)")
    def test_gateway_update(self): self.denied("gateway","UPDATE lab_gate.state SET held=false")
    def test_gateway_escalation(self): self.denied("gateway","SET ROLE lab_authority")
    def test_gateway_set_group(self): self.denied("gateway","SET ROLE lab_gateway")
    def test_gateway_admission(self):
        with psycopg.connect(os.environ["LAB_DSN"],autocommit=True) as admin:
            admin.execute("UPDATE lab_gate.state SET generation=1,held=false")
            admin.execute("DELETE FROM lab_gate.consumed WHERE nonce='login-test'")
        c=self.login("gateway")
        self.assertTrue(c.execute("SELECT lab_gate.consume_verified(1,'login-test')").fetchone()[0])
        self.assertFalse(c.execute("SELECT lab_gate.consume_verified(1,'login-test')").fetchone()[0])
