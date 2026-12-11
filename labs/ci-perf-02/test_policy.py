"""Policy, cross-run provenance and full-shard admission tests; pure Python."""
import copy,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import cache_admission as c,resource_policy as p,calibrate
sys.path.insert(0,str(Path(__file__).resolve().parent))
import aggregate
import plan
def metadata():
    run=dict(id=c.ORIGIN_RUN,run_attempt=1,head_sha=c.ORIGIN_COMMIT,head_branch=c.ORIGIN_BRANCH,
             status="completed",conclusion="success",event="push",head_repository=dict(full_name=c.REPO),repository=dict(id=c.REPO_ID))
    artifact=dict(id=c.ORIGIN_ARTIFACT,name=c.ORIGIN_NAME,expired=False,digest="sha256:"+c.ZIP_SHA,
                  size_in_bytes=72988487,created_at="2026-12-11T04:47:13Z",
                  workflow_run=dict(id=c.ORIGIN_RUN,repository_id=c.REPO_ID,head_repository_id=c.REPO_ID,
                                    head_sha=c.ORIGIN_COMMIT,head_branch=c.ORIGIN_BRANCH))
    return run,artifact
class ResourceTests(unittest.TestCase):
    def test_full_low_even_on_large_host(self):
        self.assertEqual(p.choose("parallel",64,65536)["profile"],"low")
    def test_regression_low(self):
        self.assertEqual(p.choose("regression",4,6000)["app_mib"],512)
    def test_high_capacity(self):
        x=p.choose("high",4,5120)
        self.assertEqual((x["profile"],x["app_cpu"],x["pg_mib"]),("high",2,2048))
    def test_memory_adaptive(self):
        self.assertEqual(p.choose("high",4,5119)["profile"],"medium")
    def test_cpu_adaptive(self):
        self.assertEqual(p.choose("fast",2,10000)["profile"],"medium")
    def test_low_does_not_promote(self):
        self.assertEqual(p.choose("parallel",2,1800)["app_cpu"],.5)
    def test_no_unsafe_low_fallback_high(self):
        with self.assertRaises(ValueError):p.choose("high",2,3071)
    def test_insufficient_cpu(self):
        with self.assertRaises(ValueError):p.choose("parallel",1,10000)
    def test_insufficient_memory(self):
        with self.assertRaises(ValueError):p.choose("parallel",4,1799)
    def test_type_and_unknown_mode(self):
        for args in (("fast",True,6000),("fast",4,6000.0),("serial",4,6000)):
            with self.assertRaises(ValueError):p.choose(*args)
class CacheTests(unittest.TestCase):
    def test_exact_api_routes(self):
        base="https://api.github.com/repos/13640226/VORNEQ/actions"
        for path in ("/runs/48715697692","/artifacts/16487642038","/runs/48715697692/attempts/1/jobs?per_page=100"):
            self.assertEqual(c.api_url(path),base+path)
    def test_api_paths_fail_closed(self):
        for path in ("https://example.com","/actions/runs/1","/runs/1/../../secrets","/runs/1?extra=1",
                     "/runs/1/attempts/0/jobs?per_page=100","/artifacts/0","/runs/1/attempts/1/jobs?per_page=99",None):
            with self.assertRaises(ValueError):c.api_url(path)
    def test_exact_origin(self):
        r,a=metadata();self.assertEqual(c.admit_metadata(r,a)["origin_artifact"],c.ORIGIN_ARTIFACT)
    def test_run_not_successful(self):
        r,a=metadata();r["conclusion"]="failure"
        with self.assertRaises(ValueError):c.admit_metadata(r,a)
    def test_replay_attempt(self):
        r,a=metadata();r["run_attempt"]=2
        with self.assertRaises(ValueError):c.admit_metadata(r,a)
    def test_origin_commit_drift(self):
        r,a=metadata();r["head_sha"]="a"*40
        with self.assertRaises(ValueError):c.admit_metadata(r,a)
    def test_expired_artifact(self):
        r,a=metadata();a["expired"]=True
        with self.assertRaises(ValueError):c.admit_metadata(r,a)
    def test_wrong_artifact_id(self):
        r,a=metadata();a["id"]+=1
        with self.assertRaises(ValueError):c.admit_metadata(r,a)
    def test_artifact_digest_drift(self):
        r,a=metadata();a["digest"]="sha256:"+"0"*64
        with self.assertRaises(ValueError):c.admit_metadata(r,a)
    def test_artifact_repository_substitution(self):
        r,a=metadata();a["workflow_run"]["head_repository_id"]+=1
        with self.assertRaises(ValueError):c.admit_metadata(r,a)
    def test_artifact_run_substitution(self):
        r,a=metadata();a["workflow_run"]["id"]+=1
        with self.assertRaises(ValueError):c.admit_metadata(r,a)
    def test_unapproved_anchor_rejected_before_access(self):
        with self.assertRaises(ValueError):c.verified_bundle(Path("no-such-directory"),"0"*64)
class CoverageTests(unittest.TestCase):
    def test_full_coverage_no_overlap(self):
        shards=[plan.samples(plan.partition("full",i)) for i in range(1,9)]
        self.assertEqual(sum(map(len,shards)),960)
        self.assertEqual(set.union(*shards),plan.samples(range(1,61)))
        self.assertEqual(len(set.union(*shards)),960)
        self.assertEqual(sorted(map(len,shards)),[112]*4+[128]*4)
    def test_expected_job_scope(self):
        self.assertEqual(len(aggregate.expected_jobs()),14)
        self.assertNotIn(("serial","0"),aggregate.expected_jobs())
    def test_calibration_deterministic(self):
        self.assertEqual(calibrate.workload(),calibrate.workload())
    def test_timing_stagger(self):
        self.assertEqual(aggregate.timing([dict(a=1000000000,b=3000000000),dict(a=2000000000,b=5000000000)],"a","b"),4)
if __name__=="__main__":unittest.main(verbosity=2)
