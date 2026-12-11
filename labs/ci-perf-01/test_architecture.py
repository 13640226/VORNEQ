"""Synthetic tests for shard coverage, fail-closed artifact admission and timing."""
import hashlib,json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import aggregate,evidence,plan
class Shards(unittest.TestCase):
    def test_pilot_exact(self):
        self.check_plan("pilot",8,128)
    def test_full_exact(self):
        self.check_plan("full",60,960)
    def check_plan(self,name,n,count):
        sets=[set(plan.partition(name,s)) for s in range(1,9)]
        self.assertEqual(set.union(*sets),set(range(1,n+1)))
        self.assertEqual(sum(map(len,sets)),n)
        self.assertEqual(len(plan.samples(set.union(*sets))),count)
        self.assertTrue(all(sets))
        self.assertLessEqual(max(map(len,sets))-min(map(len,sets)),1)
    def test_invalid_shard(self):
        for x in (0,9,True,"1",None):
            with self.assertRaises(ValueError):plan.partition("full",x)
    def test_unknown_plan(self):
        with self.assertRaises(ValueError):plan.groups("unknown")
    def test_expected_artifact_jobs(self):
        self.assertEqual(len(aggregate.expected_jobs()),15)
    def test_timing_makespan_includes_stagger(self):
        jobs=[{"a":1_000_000_000,"b":4_000_000_000},{"a":2_000_000_000,"b":6_000_000_000}]
        self.assertEqual(aggregate.timing(jobs,"a","b"),5)
    def test_bad_timing(self):
        with self.assertRaises(ValueError):aggregate.timing([{"a":3,"b":1}],"a","b")
class Manifest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        (self.root/"a.log").write_bytes(b"synthetic")
        self.name="FINAL_SHA256SUMS.txt";self.verify="FINAL_MANIFEST_VERIFICATION.txt"
        self.freeze()
    def freeze(self):
        m=self.root/self.name
        m.write_text(f"{evidence.sha(self.root/'a.log')}  a.log\n",encoding="ascii")
        (self.root/self.verify).write_text(f"VERIFIED 1/1\nMANIFEST_SHA256 {evidence.sha(m)}\n",encoding="ascii")
    def test_valid(self):
        self.assertEqual(evidence.final(self.root)["files"],1)
    def test_tamper(self):
        (self.root/"a.log").write_bytes(b"changed")
        with self.assertRaises(ValueError):evidence.final(self.root)
    def test_missing(self):
        (self.root/"a.log").unlink()
        with self.assertRaises(ValueError):evidence.final(self.root)
    def test_extra(self):
        (self.root/"extra").touch()
        with self.assertRaises(ValueError):evidence.final(self.root)
    def test_bad_receipt(self):
        (self.root/self.verify).write_text("VERIFIED 1/1\n")
        with self.assertRaises(ValueError):evidence.final(self.root)
    def test_duplicate(self):
        p=self.root/self.name;raw=p.read_text();p.write_text(raw+raw)
        with self.assertRaises(ValueError):evidence.final(self.root)
    def test_path_escape(self):
        (self.root/self.name).write_text("0"*64+"  ../a.log\n")
        with self.assertRaises(ValueError):evidence.final(self.root)
    def test_self_reference(self):
        (self.root/self.name).write_text("0"*64+"  "+self.name+"\n")
        with self.assertRaises(ValueError):evidence.final(self.root)
class Bundle(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        for n in evidence.BUNDLE_FILES:(self.root/n).write_bytes(b"synthetic")
        (self.root/"identity.txt").write_text("c\n1\n1\nbase\nsha256:"+"a"*64+"\n")
        (self.root/"LOCKS.sha256").write_text("".join("0"*64+"  "+n+"\n" for n in sorted(evidence.LOCK_FILES)))
        self.freeze()
    def freeze(self):
        (self.root/"SHA256SUMS").write_text("".join(evidence.sha(self.root/n)+"  "+n+"\n" for n in sorted(evidence.BUNDLE_FILES)))
        self.anchor=evidence.sha(self.root/"SHA256SUMS")
    def check(self,anchor=None,commit="c",attempt="1"):
        return evidence.bundle(self.root,anchor or self.anchor,commit,"1",attempt,"base")
    def test_valid(self):
        self.assertEqual(self.check()["files"],7)
    def test_poisoned_bundle(self):
        (self.root/"venv.tar.gz").write_bytes(b"changed")
        with self.assertRaises(ValueError):self.check()
    def test_rehashed_bundle_still_refused(self):
        old=self.anchor;(self.root/"venv.tar.gz").write_bytes(b"changed");self.freeze()
        with self.assertRaises(ValueError):self.check(old)
    def test_wrong_commit(self):
        with self.assertRaises(ValueError):self.check(commit="other")
    def test_wrong_attempt(self):
        with self.assertRaises(ValueError):self.check(attempt="2")
    def test_wrong_lock_scope(self):
        (self.root/"LOCKS.sha256").write_text("0"*64+"  extra.lock\n");self.freeze()
        with self.assertRaises(ValueError):self.check()
if __name__=="__main__":unittest.main(verbosity=2)
