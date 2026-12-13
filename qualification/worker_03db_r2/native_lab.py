"""Run the unchanged R1 SQL and parser via real psql on an internal network.
Lab-only transport adapter substitutes Docker psql and a synthetic CA.
The exact proposed live hostnames, real TLS trust, and real ACL are NOT tested.
"""
import json
import os
from pathlib import Path
import subprocess
import time
import unittest
from unittest.mock import patch
from scripts import worker_03db_r1_readonly as r1

IMAGE="postgres:18.7-bookworm@sha256:e742a2668255221388004f3a42b6150a2103f5054ab3a4a93ae9e4f01e551c35"
ROOT=Path(os.environ["LAB_DIR"]).resolve()
TARGETS={"app":("lab-pg","lab_app"),"ledger":("lab-pg","lab_ledger")}
DSN={k:f"postgresql://lab_reader:synthetic-reader-only@{h}/{d}" for k,(h,d) in TARGETS.items()}

def run_client(args, *, input, env, text, capture_output, timeout, check, ca="ca.crt"):
    if (env["PGHOST"] not in ("lab-pg","wrong-host") or env["PGDATABASE"] not in ("lab_app","lab_ledger")
            or env["PGUSER"]!="lab_reader" or env["PGPASSWORD"]!="synthetic-reader-only"):
        raise AssertionError("non-lab target")
    e=dict(env,PGSSLROOTCERT="/lab-ca.crt")
    cmd=["docker","run","--rm","-i","--network","worker-r2-net","--user","1001:1001",
         "--cap-drop","ALL","--security-opt","no-new-privileges","--read-only",
         "--tmpfs","/tmp:rw,noexec,nosuid,size=16m",
         "-v",f"{ROOT/ca}:/lab-ca.crt:ro"]
    for k,v in e.items():
        cmd+=["-e",f"{k}={v}"]
    cmd+=["--entrypoint","/usr/bin/psql",IMAGE,*args[1:]]
    return subprocess.run(cmd,input=input,text=text,capture_output=capture_output,timeout=timeout,check=check)

def sql(scope, statement, *, overrides=None, ca="ca.crt"):
    e=r1.connection_env(scope,DSN[scope])
    e.update(overrides or {})
    return run_client(["/usr/bin/psql","-X","-w","-qAt","-v","ON_ERROR_STOP=1"],
                      input=statement,env=e,text=True,capture_output=True,timeout=30,check=False,ca=ca)

def admin(statement):
    return subprocess.run(["docker","exec","-i","worker-r2-pg","psql","-X","-qAt","-v","ON_ERROR_STOP=1",
        "-U","lab_admin","-d","lab_app"],input=statement,text=True,capture_output=True,timeout=20,check=True).stdout.strip()

class NativePG18Tests(unittest.TestCase):
    def setUp(self):
        p=patch.object(r1,"TARGETS",TARGETS)
        p.start()
        self.addCleanup(p.stop)
    def test_application_readback(self):
        r=r1.collect("app",DSN["app"],runner=run_client)
        i,e=r["identity"],r["evidence"]
        self.assertEqual(i["version"],"180007")
        self.assertEqual(i["role"],[False]*5)
        self.assertEqual(i["acl"],[True,False,False,False,False])
        self.assertEqual((e["running"],e["queued"],e["uncertain"]),(1,1,1))
        self.assertTrue(e["target_migration"])
        self.assertEqual(len(e["lease_fields"]),7)
        self.assertEqual(len(e["constraints"]),2)
        self.assertTrue(all(x[1] for x in e["constraints"]))
        self.assertEqual(e["index"][:2],[True,True])
        self.assertEqual(r["live_qualification"],"NOT_ESTABLISHED")
    def test_ledger_staging_scope(self):
        r=r1.collect("ledger",DSN["ledger"],runner=run_client)
        self.assertEqual(r["identity"]["acl"],[True,False,False,False,False])
        self.assertEqual((r["evidence"]["reserved"],r["evidence"]["uncertain"]),(1,1))
        self.assertTrue(r["evidence"]["target_migration"])
    def test_tls_verified_session(self):
        r=sql("app","SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid();")
        self.assertEqual((r.returncode,r.stdout.strip()),(0,"t"))
    def test_wrong_ca(self):
        r=sql("app","SELECT 1;",ca="wrong.crt")
        self.assertNotEqual(r.returncode,0)
        self.assertIn("certificate",r.stderr.lower())
    def test_wrong_hostname(self):
        r=sql("app","SELECT 1;",overrides={"PGHOST":"wrong-host"})
        self.assertNotEqual(r.returncode,0)
        self.assertIn("certificate",r.stderr.lower())
    def test_readonly_denies_write(self):
        r=sql("app","BEGIN READ ONLY; UPDATE public.ai_core_aiimagejob SET status='failed'; ROLLBACK;")
        self.assertNotEqual(r.returncode,0)
        self.assertIn("read-only transaction",r.stderr)
    def test_acl_denies_write_even_without_readonly(self):
        r=sql("app","BEGIN READ WRITE; UPDATE public.ai_core_aiimagejob SET status='failed'; ROLLBACK;")
        self.assertNotEqual(r.returncode,0)
        self.assertIn("permission denied",r.stderr)
    def test_statement_timeout(self):
        start=time.monotonic()
        r=sql("app","SELECT pg_sleep(8);")
        self.assertNotEqual(r.returncode,0)
        self.assertIn("statement timeout",r.stderr)
        self.assertLess(time.monotonic()-start,15)
    def test_lock_timeout(self):
        holder=subprocess.Popen(["docker","exec","-i","worker-r2-pg","psql","-X","-qAt",
            "-U","lab_admin","-d","lab_app"],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        try:
            holder.stdin.write("BEGIN; LOCK public.ai_core_aiimagejob IN ACCESS EXCLUSIVE MODE; SELECT 'LOCK_HELD';\n")
            holder.stdin.flush()
            # Bound readiness wait independently from psql readback.
            import select
            ready,_,_=select.select([holder.stdout],[],[],10)
            self.assertTrue(ready)
            self.assertEqual(holder.stdout.readline().strip(),"LOCK_HELD")
            r=sql("app","SELECT count(*) FROM public.ai_core_aiimagejob;")
            self.assertNotEqual(r.returncode,0)
            self.assertIn("lock timeout",r.stderr)
        finally:
            try:holder.communicate("ROLLBACK;\n",timeout=10)
            except subprocess.TimeoutExpired:
                holder.kill();holder.communicate()
    def test_guard_rejects_non_durable_session(self):
        r=sql("app",r1.query_script("app"),overrides={"PGOPTIONS":r1.connection_env("app",DSN["app"])["PGOPTIONS"]+" -c synchronous_commit=off"})
        self.assertEqual(r.returncode,0)
        self.assertEqual(r.stdout.strip(),"HOLD_SESSION_GUARD")
    def test_guard_rejects_wrong_database(self):
        r=sql("ledger",r1.query_script("app"))
        self.assertEqual(r.returncode,0)
        self.assertEqual(r.stdout.strip(),"HOLD_SESSION_GUARD")
    def test_no_fixture_mutation(self):
        self.assertEqual(admin("SELECT string_agg(status,',' ORDER BY id) FROM public.ai_core_aiimagejob;"),"queued,running,uncertain")

if __name__=="__main__":
    if os.getenv("GITHUB_ACTIONS")!="true" or os.getenv("PG_IMAGE")!=IMAGE:
        raise SystemExit("LAB_MODE_REQUIRED")
    unittest.main(verbosity=2)
