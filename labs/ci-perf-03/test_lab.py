"""Pure tests for weighting, conservation, identity and deterministic adapters."""
import copy,math,sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import lab
def roster(values):
    return {i:dict(slot=i,profile="low",algorithm="sha256-128MiB-and-500000-u32-iterations",
        rounds=[dict(index=j,digest=lab.CAL_DIGEST,checksum=lab.CAL_CHECKSUM,wall_s=v,cpu_s=v/2) for j in (1,2,3)])
        for i,v in enumerate(values,1)}
class Scheduling(unittest.TestCase):
    def test_equal(self):
        a=lab.schedule(roster([.3]*8));self.assertEqual(a["modeled_ratio"],1)
    def test_historical_replay(self):
        a=lab.schedule(roster([.300960779,.297504516,.298805410,.370039454,.281968785,.203852859,.283972621,.203714031]))
        self.assertEqual([len(a["adaptive"][str(s)]) for s in lab.SLOTS],[7,7,7,5,7,10,7,10])
        self.assertGreater(a["modeled_ratio"],1.4)
    def test_exact_960(self):
        a=lab.schedule(roster([.2,.3,.4,.5,.3,.4,.2,.3]))
        for phase in ("static","adaptive"):
            groups=[g for v in a[phase].values() for g in v];self.assertEqual(sorted(groups),list(lab.GROUPS))
            self.assertEqual(len(lab.keys(groups)),960)
    def test_bounds(self):
        a=lab.schedule(roster([.02,.02,1,1,1,1,1,1]))
        self.assertTrue(all(4<=len(v)<=12 for v in a["adaptive"].values()))
    def test_missing(self):
        r=roster([.3]*8);del r[8]
        with self.assertRaises(ValueError):lab.schedule(r)
    def test_duplicate_group(self):
        a=lab.static();a[1][0]=a[2][0]
        with self.assertRaises(ValueError):lab.validate_assignment(a)
    def test_wrong_digest(self):
        r=roster([.3]*8);r[1]["rounds"][0]["digest"]="0"*64
        with self.assertRaises(ValueError):lab.schedule(r)
    def test_nan(self):
        r=roster([.3]*8);r[1]["rounds"][0]["wall_s"]=float("nan")
        with self.assertRaises(ValueError):lab.schedule(r)
    def test_unstable(self):
        r=roster([.3]*8);r[1]["rounds"][0]["wall_s"]=3
        with self.assertRaises(ValueError):lab.schedule(r)
    def test_wrong_profile(self):
        r=roster([.3]*8);r[1]["profile"]="high"
        with self.assertRaises(ValueError):lab.schedule(r)
    def test_wrong_slot(self):
        r=roster([.3]*8);r[1]["slot"]=2
        with self.assertRaises(ValueError):lab.schedule(r)
    def test_reproducibility(self):
        r=roster([.2,.3,.4,.5,.3,.4,.2,.3])
        self.assertEqual(lab.schedule(r),lab.schedule(dict(reversed(list(r.items())))))
    def test_invalid_cost(self):
        with self.assertRaises(ValueError):lab.adaptive({i:0 for i in lab.SLOTS})
class Adapters(unittest.TestCase):
    def test_all_domains_deterministic(self):
        for d in lab.DOMAINS:
            for v in lab.VARIANTS:
                self.assertEqual(lab.workload(1,d,v),lab.workload(1,d,v))
                self.assertNotEqual(lab.workload(1,d,v),lab.workload(2,d,v))
    def test_invalid_task(self):
        for args in ((0,"ai",0),(1,"live",0),(1,"ledger",4),(True,"ai",0)):
            with self.assertRaises(ValueError):lab.workload(*args)
    def test_calibration_exact(self):
        x=lab.calibration()
        self.assertEqual([r["digest"] for r in x["rounds"]],[lab.CAL_DIGEST]*3)
        self.assertEqual([r["checksum"] for r in x["rounds"]],[lab.CAL_CHECKSUM]*3)
class Admission(unittest.TestCase):
    def test_bad_api_routes(self):
        import control
        for path in ("https://example.com","/runs/1/../../secrets","/runs/0","/artifacts/1?x=1"):
            with self.assertRaises(ValueError):control.api(path)
    def test_cache_origin_tampered(self):
        import cache
        with self.assertRaises(ValueError):cache.metadata({"id":0},{})
    def test_exact_artifact_directory(self):
        import cache,tempfile
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);child=root/"ci-perf02-deps-48722915817-1";child.mkdir()
            self.assertEqual(cache.artifact_root(root),child)
            (root/"extra").touch()
            with self.assertRaises(ValueError):cache.artifact_root(root)
    def test_exact_cache_origin(self):
        import cache,control
        r=dict(id=cache.SOURCE_RUN,run_attempt=1,head_sha=cache.SOURCE_COMMIT,head_branch="test/ci-perf-02",status="completed",conclusion="success",event="push",repository=dict(id=control.REPO_ID),head_repository=dict(full_name=control.REPO))
        a=dict(id=cache.SOURCE_ARTIFACT,name="ci-perf02-deps-48722915817-1",expired=False,digest="sha256:"+cache.SOURCE_ZIP,size_in_bytes=72988487,workflow_run=dict(id=cache.SOURCE_RUN,repository_id=control.REPO_ID,head_repository_id=control.REPO_ID,head_sha=cache.SOURCE_COMMIT,head_branch="test/ci-perf-02"))
        self.assertEqual(cache.metadata(r,a)["source_status"],"SUCCESS")
        a["expired"]=True
        with self.assertRaises(ValueError):cache.metadata(r,a)
if __name__=="__main__":unittest.main(verbosity=2)
