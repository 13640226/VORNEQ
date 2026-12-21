import os
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from cryptography.hazmat.primitives.asymmetric import ec
from authority import sign
from pg_gateway import Gateway

class GatewayTests(unittest.TestCase):
    def setUp(self):
        self.admin=psycopg.connect(os.environ["LAB_DSN"],autocommit=True)
        self.addCleanup(self.admin.close)
        self.admin.execute("TRUNCATE lab_gate.consumed")
        self.admin.execute("UPDATE lab_gate.state SET generation=2,held=false")
        d=conninfo_to_dict(os.environ["LAB_DSN"])
        d.update(user="lab_gateway_login",password="synthetic-gateway-only")
        self.dsn=make_conninfo(**d)
        self.a=ec.generate_private_key(ec.SECP256R1())
        self.keys={str(i):ec.generate_private_key(ec.SECP256R1()) for i in range(3)}
        self.g=Gateway(self.dsn,self.a.public_key(),{i:k.public_key() for i,k in self.keys.items()},"A")
        self.p=dict(epoch="A",generation=2,nonce="N",held=False)
    def execute(self,mode=None):
        p=self.p.copy()
        if mode=="epoch": p["epoch"]="B"
        if mode=="stale": p["generation"]=1
        s=sign(self.a,"LAB-authority",p)
        v=[(i,sign(k,"LAB-witness",p)) for i,k in self.keys.items()]
        g=self.g
        if mode=="authority": s=b"invalid"
        if mode=="witness": v[0]=("0",b"invalid")
        if mode=="missing": v.pop()
        if mode=="alias":
            k=self.keys["0"]
            g=Gateway(self.dsn,self.a.public_key(),{i:k.public_key() for i in self.keys},"A")
            v=[(i,sign(k,"LAB-witness",p)) for i in self.keys]
        return g.execute(p,s,v,p["generation"],"N")
    def denied(self,mode):
        self.assertEqual(self.execute(mode),"DENIED")
        self.assertEqual(self.admin.execute("SELECT count(*) FROM lab_gate.consumed").fetchone()[0],0)
    def test_GW01_valid(self): self.assertEqual(self.execute(),"ACCEPTED")
    def test_GW02_authority(self): self.denied("authority")
    def test_GW03_witness(self): self.denied("witness")
    def test_GW04_missing(self): self.denied("missing")
    def test_GW05_alias(self): self.denied("alias")
    def test_GW06_epoch(self): self.denied("epoch")
    def test_GW07_stale(self): self.denied("stale")
    def test_GW08_replay(self):
        self.assertEqual(self.execute(),"ACCEPTED")
        self.assertEqual(self.execute(),"DENIED")
    def test_GW09_hold(self):
        self.admin.execute("UPDATE lab_gate.state SET held=true")
        self.denied(None)
    def test_GW10_concurrent(self):
        with ThreadPoolExecutor(8) as pool:
            results=list(pool.map(lambda _:self.execute(),range(16)))
        self.assertEqual(results.count("ACCEPTED"),1)
        self.assertEqual(results.count("DENIED"),15)
    def test_GW11_unknown(self):
        # Inject lost response AFTER a real committed synthetic admission.
        real_connect=psycopg.connect
        class LostReply:
            def __enter__(self): return self
            def __exit__(self,*args): return False
            def execute(self,*args):
                with real_connect(self_dsn,autocommit=True) as c:
                    c.execute(*args).fetchone()
                raise psycopg.OperationalError("synthetic lost reply")
        self_dsn=self.dsn
        with patch("pg_gateway.psycopg.connect",return_value=LostReply()) as connect:
            self.assertEqual(self.execute(),"UNKNOWN_QUARANTINE")
            self.assertEqual(connect.call_count,1)
        self.assertEqual(self.admin.execute("SELECT count(*) FROM lab_gate.consumed").fetchone()[0],1)
    def test_GW12_known_bypass_negative_control(self):
        # PASS means vulnerability reproduced, NOT security qualification.
        with psycopg.connect(self.dsn,autocommit=True) as c:
            self.assertTrue(c.execute("SELECT lab_gate.consume_verified(2,'unsigned-negative-control')").fetchone()[0])
        print("GW12 RELEASE_BLOCKER: unsigned direct gateway admission accepted")
