import unittest
import threading
import psycopg
import os

def connect():
    return psycopg.connect(os.environ["LAB_DSN"], autocommit=True)

class NativeTests(unittest.TestCase):
    def setUp(self):
        self.c=connect()
        self.addCleanup(self.c.close)
        self.c.execute("TRUNCATE lab_gate.consumed")
        self.c.execute("UPDATE lab_gate.state SET generation=1,held=false")
    def denied(self,role,sql):
        with connect() as c:
            c.execute("SET ROLE "+role)
            with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                c.execute(sql)
    def test_client_read(self): self.denied("lab_client","SELECT * FROM lab_gate.state")
    def test_client_insert(self): self.denied("lab_client","INSERT INTO lab_gate.consumed VALUES ('x',1)")
    def test_client_execute(self): self.denied("lab_client","SELECT lab_gate.consume_verified(1,'x')")
    def test_gateway_update(self): self.denied("lab_gateway","UPDATE lab_gate.state SET held=false")
    def test_gateway_insert(self): self.denied("lab_gateway","INSERT INTO lab_gate.consumed VALUES ('x',1)")
    def test_gateway_read(self): self.denied("lab_gateway","SELECT * FROM lab_gate.consumed")
    def gateway(self,nonce):
        with connect() as c:
            c.execute("SET ROLE lab_gateway")
            return c.execute("SELECT lab_gate.consume_verified(1,%s)",(nonce,)).fetchone()[0]
    def test_replay(self):
        self.assertTrue(self.gateway("x"))
        self.assertFalse(self.gateway("x"))
    def test_hold(self):
        self.c.execute("UPDATE lab_gate.state SET held=true")
        self.assertFalse(self.gateway("x"))
    def race(self, revoke_first):
        # Observe actual lock wait via pg_stat_activity before releasing holder.
        import time
        from concurrent.futures import ThreadPoolExecutor
        with connect() as holder, connect() as waiter, ThreadPoolExecutor(1) as pool:
            pid=waiter.info.backend_pid
            holder.execute("BEGIN")
            try:
                if revoke_first:
                    holder.execute("UPDATE lab_gate.state SET generation=2,held=true")
                    waiter.execute("SET ROLE lab_gateway")
                    f=pool.submit(lambda:waiter.execute("SELECT lab_gate.consume_verified(1,'race')").fetchone()[0])
                else:
                    holder.execute("SET ROLE lab_gateway")
                    self.assertTrue(holder.execute("SELECT lab_gate.consume_verified(1,'race')").fetchone()[0])
                    f=pool.submit(lambda:waiter.execute("UPDATE lab_gate.state SET generation=2,held=true").rowcount)
                deadline=time.monotonic()+10
                while time.monotonic()<deadline:
                    if self.c.execute("SELECT wait_event_type FROM pg_stat_activity WHERE pid=%s",(pid,)).fetchone()==("Lock",): break
                    time.sleep(.02)
                else: self.fail("no observed lock wait")
                holder.execute("COMMIT")
            finally:
                holder.execute("ROLLBACK")
            self.assertEqual(f.result(timeout=10),False if revoke_first else 1)
        self.assertEqual(self.c.execute("SELECT count(*) FROM lab_gate.consumed").fetchone()[0],0 if revoke_first else 1)
    def test_revoke_first(self): self.race(True)
    def test_admit_first(self): self.race(False)
