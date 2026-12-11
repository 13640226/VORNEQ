"""Synthetic tests of exact native-unit coverage, timing prediction and outcome receipts."""
import copy,json,math,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan,host
def fixtures():
    cal={s:.25+s*.01 for s in plan.SLOTS}
    obs={u:dict(slot=s,native_s=1+i*3,copy_s=.2,check_s=.7,prepare_s=1.5)
         for s in plan.SLOTS for i,u in enumerate(plan.static()[str(s)])}
    return cal,obs
class Predictor(unittest.TestCase):
    def test_exact_native_scope(self):
        self.assertEqual(len(plan.UNITS),20)
        self.assertEqual({d for d,l in plan.UNITS.values()},{"AI","VOICE_MEDIA","MUSIC","IMAGE","LEDGER"})
        self.assertEqual(len({l for d,l in plan.UNITS.values()}),20)
        plan.validate(plan.static())
    def test_exact_adaptive_coverage(self):
        c,o=fixtures();r=plan.predict(c,o);plan.validate(r["adaptive"])
        self.assertGreaterEqual(r["modeled_ratio"],1)
    def test_determinism(self):
        c,o=fixtures();self.assertEqual(plan.predict(c,o),plan.predict(dict(reversed(list(c.items()))),dict(reversed(list(o.items())))))
    def test_missing_unit(self):
        c,o=fixtures();o.pop("voice")
        with self.assertRaises(ValueError):plan.predict(c,o)
    def test_missing_runner(self):
        c,o=fixtures();c.pop(8)
        with self.assertRaises(ValueError):plan.predict(c,o)
    def test_wrong_owner(self):
        c,o=fixtures();u=next(iter(o));o[u]["slot"]=8
        with self.assertRaises(ValueError):plan.predict(c,o)
    def test_timing_admission(self):
        for v in (0,-1,float("nan"),float("inf"),True):
            c,o=fixtures();o["voice"]["native_s"]=v
            with self.assertRaises(ValueError):plan.predict(c,o)
    def test_duplicate_task(self):
        a=plan.static();a["2"][0]=a["1"][0]
        with self.assertRaises(ValueError):plan.validate(a)
    def test_heterogeneous_cost(self):
        c,o=fixtures();c[1]=100;c[8]=.01
        r=plan.predict(c,o);plan.validate(r["adaptive"]);self.assertGreaterEqual(r["modeled_ratio"],1)
    def test_original_labels_unchanged(self):
        self.assertEqual(plan.UNITS["ledger-postgres"][1],"apps.ai_ledger.tests.test_ledger_postgres")
        self.assertEqual(plan.UNITS["music-studio"][1],"apps.music_studio.tests.test_music_studio_01")
class Evidence(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.p=Path(self.tmp.name)/"test.log"
        self.r=dict(unit="voice",label=plan.UNITS["voice"][1],domain="VOICE_MEDIA",
          discovered=["A.test_a","A.test_b"],outcomes=[dict(id="A.test_a",status="ok",reason="",events=[dict(status="ok",reason="")],subtests=[]),dict(id="A.test_b",status="skip",reason="synthetic",events=[dict(status="skip",reason="synthetic")],subtests=[])],
          identity_schema="frozen-discovery-v1",started=["A.test_a","A.test_b"],stopped=["A.test_a","A.test_b"],missing=[],fixture_events=[],diagnostics=[],unittest_skipped=1,
          tests=2,exit=0,native_s=2.0,runtime=host.runtime("123"),failure=0,error=0,skipped=1,expected_failures=0,unexpected_successes=0)
    def parse(self,arm="static",prep="1.0",extra="",count=2):
        self.p.write_text(f"COPY_S 0.1\nPREPARE_S {prep}\nCHECK_S 0.2\nRan {count} tests in 0.005s\nOK (skipped=1)\nNATIVE_RESULT "+json.dumps(self.r)+"\n"+extra,encoding="utf-8")
        return host.parse_task(self.p,"voice",arm,"123")
    def test_exact_receipt(self):self.assertEqual(self.parse()["tests"],2)
    def test_adaptive_no_repeated_prep(self):self.assertEqual(self.parse("adaptive","0")["prepare_s"],0)
    def test_adaptive_repeated_prep_rejected(self):
        with self.assertRaises(ValueError):self.parse("adaptive","1")
    def test_missing_method(self):
        self.r["outcomes"].pop()
        with self.assertRaises(ValueError):self.parse()
    def test_failure_not_admitted(self):
        self.r["failure"]=1
        with self.assertRaises(ValueError):self.parse()
    def test_skip_inventory(self):
        self.r["skipped"]=0
        with self.assertRaises(ValueError):self.parse()
    def test_log_count_mismatch(self):
        with self.assertRaises(ValueError):self.parse(count=1)
    def test_duplicate_marker(self):
        with self.assertRaises(ValueError):self.parse(extra="COPY_S 1\n")
    def test_wrong_db(self):
        self.r["runtime"]["pg_id"]="456"
        with self.assertRaises(ValueError):self.parse()
    def test_fsync_required(self):
        self.r["runtime"]["fsync"]="off"
        with self.assertRaises(ValueError):self.parse()
if __name__=="__main__":unittest.main(verbosity=2)
