"""Synthetic gate unit tests; no product import or database connection."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location("gate",Path(__file__).with_name("check_test_gate.py"))
gate=importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)
class GateTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.status={}
        for db,tree in sorted(gate.PAIRS):
            tag=f"{db}-{tree}"
            self.status[tag]=0
            self.runner(tag)
            for label,n in (("integration",16),("studio",40),("core",94 if tree=="fix05b" else 100)):
                self.write(tag+"-"+label+".log",f"Ran {n} tests in 0.1s\n\nOK\n")
        self.csv()
    def write(self,n,s): (self.root/n).write_text(s,encoding="utf-8")
    def csv(self):
        self.write("test-status.csv","backend,tree,exit\n"+"".join(f"{db},{tree},{self.status[f'{db}-{tree}']}\n" for db,tree in sorted(gate.PAIRS)))
    def runner(self,tag,rc=0,negative=False):
        self.write(tag+"-runner.log","PREPARATION_COMPLETE\n"+"".join(f"TEST_START {l}\nTEST_EXIT {l} {1 if negative and l=='integration' else 0}\n" for l in ("integration","studio","core"))+f"E_RUN_COMPLETE rc={rc}\nE_RUN_EXIT stage=complete code={rc}\n")
    def evaluate(self):return gate.evaluate(self.root)
    def test_all_pass(self): self.assertEqual(self.evaluate()["benchmark"],"ELIGIBLE")
    def test_missing_log(self):
        (self.root/"sqlite-fix05b-studio.log").unlink()
        r=self.evaluate(); self.assertEqual(r["benchmark"],"NOT_RUN")
        self.assertIn("MISSING_OR_UNREADABLE_TEST_LOG",[x["reason"] for x in r["failures"]])
    def test_preparation_failure(self):
        self.status["sqlite-fix05b"]=2; self.csv()
        self.write("sqlite-fix05b-runner.log","E_RUN_EXIT stage=translations code=2\n")
        r=self.evaluate(); self.assertEqual(r["benchmark"],"NOT_RUN")
        self.assertEqual(r["failures"][0]["reason"],"PREPARATION_FAILED_OR_UNVERIFIED")
    def test_wrong_count(self):
        self.write("pg18-fix05c-core.log","Ran 99 tests in 0.1s\nOK\n")
        self.assertEqual(self.evaluate()["benchmark"],"NOT_RUN")
    def test_missing_completion(self):
        self.write("pg18-fix05c-runner.log","PREPARATION_COMPLETE\n")
        self.assertEqual(self.evaluate()["benchmark"],"NOT_RUN")
    def test_known_parent_error_diagnostic_only(self):
        tag="sqlite-fix05b"; self.status[tag]=1; self.csv(); self.runner(tag,1,True)
        positive="".join(f"{n} (r2tests.T) ... ok\n" for n in ("test_valid_read_exact_bytes_and_digest","test_unicode_roundtrip","test_read_is_side_effect_free"))
        self.write(tag+"-integration.log",positive+"ERROR: test_invalid_unicode_rejected (r2tests.T)\nRan 16 tests in 0.1s\nFAILED (errors=1)\n")
        r=self.evaluate(); self.assertEqual(r["benchmark"],"DIAGNOSTIC_ONLY"); self.assertEqual(r["qualification"],"HOLD")
    def test_candidate_error_not_waived(self):
        tag="pg18-fix05c"; self.status[tag]=1; self.csv(); self.runner(tag,1,True)
        self.write(tag+"-integration.log","ERROR: test_invalid_unicode_rejected (r2tests.T)\nRan 16 tests in 0.1s\nFAILED (errors=1)\n")
        self.assertEqual(self.evaluate()["benchmark"],"NOT_RUN")
    def test_skip_not_allowed_in_core(self):
        self.write("sqlite-fix05c-core.log","Ran 100 tests in 0.1s\nOK (skipped=1)\n")
        self.assertEqual(self.evaluate()["benchmark"],"NOT_RUN")
    def test_duplicate_phase(self):
        with (self.root/"test-status.csv").open("a") as f:f.write("sqlite,fix05b,0\n")
        self.assertEqual(self.evaluate()["benchmark"],"NOT_RUN")
if __name__=="__main__":unittest.main(verbosity=2)
