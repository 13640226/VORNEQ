"""Synthetic tests only: no real psql process, network or credentials."""
import json
import subprocess
import unittest
from unittest.mock import Mock, patch
from scripts import worker_03db_r1_readonly as a

class Worker03DBR1Tests(unittest.TestCase):
    def setUp(self):
        self.host,self.db=a.TARGETS["app"]
        self.dsn=f"postgresql://test:synthetic%21@{self.host}/{self.db}"
        self.identity=dict(scope="identity",database=self.db,version="180007",read_only="on",
            statement_timeout="5s",lock_timeout="1s",fsync="on",sync_commit="on",
            full_page_writes="on",other_sessions=0,role=[False]*5,acl=[True,False,False,False,False])
        self.evidence=dict(scope="app",target_migration=True,migrations=[],lease_fields=[],
            constraints=[],index=None,running=0,queued=0,uncertain=0)
    def fake(self, identity=None, evidence=None):
        return Mock(return_value=subprocess.CompletedProcess([],0,
            json.dumps(identity or self.identity)+"\n"+json.dumps(evidence or self.evidence),""))
    def test_exact_identity(self):
        e=a.connection_env("app",self.dsn)
        self.assertEqual(e["PGHOST"],self.host)
        self.assertEqual(e["PGDATABASE"],self.db)
        self.assertEqual(e["PGSSLMODE"],"verify-full")
        self.assertEqual(e["PGCONNECT_TIMEOUT"],"5")
    def test_reject_wrong_host(self):
        for h in ("localhost",self.host+".invalid","dpg-dagru1h42hec73eqr960-a.oregon-postgres.render.com"):
            with self.subTest(h=h),self.assertRaises(a.Hold):
                a.connection_env("app",self.dsn.replace(self.host,h))
    def test_reject_wrong_db(self):
        with self.assertRaises(a.Hold):a.connection_env("app",self.dsn.replace(self.db,"vorneq_production_db"))
    def test_reject_override(self):
        for suffix in ("?sslmode=disable","?hostaddr=127.0.0.1","?options=x","#x","?"):
            with self.subTest(suffix=suffix),self.assertRaises(a.Hold):a.connection_env("app",self.dsn+suffix)
    def test_reject_port(self):
        with self.assertRaises(a.Hold):a.connection_env("app",self.dsn.replace(self.host,self.host+":5433"))
    def test_receipt_mismatch_denial(self):
        runner=Mock()
        with self.assertRaises(a.Hold):a.collect("receipt",self.dsn,runner=runner)
        runner.assert_not_called()
    def test_missing_secret(self):
        with self.assertRaises(a.Hold):a.connection_env("app","")
    def test_no_inherited_pg_override(self):
        with patch.dict("os.environ",{"PGHOSTADDR":"127.0.0.1","PGOPTIONS":"evil"}):
            e=a.connection_env("app",self.dsn)
        self.assertNotIn("PGHOSTADDR",e)
        self.assertIn("default_transaction_read_only=on",e["PGOPTIONS"])
    def test_read_only_script_guard_order(self):
        s=a.query_script("app")
        self.assertTrue(s.startswith("BEGIN READ ONLY;"))
        self.assertLess(s.index(r"\if :verified"),s.index("FROM public.ai_core_aiimagejob"))
        self.assertTrue(s.strip().endswith("ROLLBACK;"))
    def test_scoped_success_not_live_pass(self):
        runner=self.fake()
        r=a.collect("app",self.dsn,runner=runner)
        self.assertEqual(r["status"],"SCOPED_READBACK_ONLY")
        self.assertEqual(r["live_qualification"],"NOT_ESTABLISHED")
        args,kw=runner.call_args
        self.assertNotIn(self.dsn,args[0])
        self.assertNotIn("synthetic!",str(args[0]))
        self.assertEqual(kw["timeout"],30)
        self.assertTrue(kw["capture_output"])
    def test_guard_readback_failure(self):
        for k,v in (("read_only","off"),("fsync","off"),("sync_commit","off"),
                    ("full_page_writes","off"),("version","170000"),("database","wrong"),
                    ("statement_timeout","0"),("lock_timeout","0")):
            with self.subTest(k=k),self.assertRaises(a.Hold):
                a.collect("app",self.dsn,runner=self.fake(dict(self.identity,**{k:v})))
    def test_error_no_secret(self):
        runner=Mock(return_value=subprocess.CompletedProcess([],1,"",self.dsn))
        with self.assertRaisesRegex(a.Hold,"^SQL_FAILED$"):
            a.collect("app",self.dsn,runner=runner)
    def test_timeout_no_retry(self):
        runner=Mock(side_effect=subprocess.TimeoutExpired("psql",30,stderr=self.dsn))
        with self.assertRaisesRegex(a.Hold,"^READBACK_UNAVAILABLE$"):
            a.collect("app",self.dsn,runner=runner)
        runner.assert_called_once()
    def test_unknown_output_denied(self):
        with self.assertRaises(a.Hold):a.collect("app",self.dsn,runner=self.fake(evidence=dict(self.evidence,unexpected="x")))
    def test_incomplete_output_denied(self):
        runner=Mock(return_value=subprocess.CompletedProcess([],0,"HOLD_SESSION_GUARD\n",""))
        with self.assertRaises(a.Hold):a.collect("app",self.dsn,runner=runner)
    def test_ledger_scope_separate(self):
        h,d=a.TARGETS["ledger"]
        self.assertEqual(a.connection_env("ledger",f"postgres://lab:fake@{h}/{d}")["PGDATABASE"],d)
        with self.assertRaises(a.Hold):a.connection_env("ledger",self.dsn)
        self.assertIn("WHERE environment='staging'",a.query_script("ledger"))
