"""Synthetic API snapshots, concurrent publication and adversarial admission."""
import copy,sys,threading,unittest,urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import barrier as b
I={"commit":"a"*40,"run":"123","attempt":"1"};RID=1353191076
def item(s,phase="cal"):
    return dict(name=f"perf04-{phase}-{s}-123-1",id=100+s+(100 if phase=="static" else 0),
        digest="sha256:"+f"{s:064x}",size_in_bytes=1000+s,expired=False,
        workflow_run=dict(id=123,repository_id=RID,head_repository_id=RID,head_sha=I["commit"],head_branch="test/ci-perf-04"))
def page(n=8,total=None,phase="cal"):
    return dict(total_count=n if total is None else total,artifacts=[item(s,phase) for s in range(1,n+1)])
class Clock:
    def __init__(self):self.t=0
    def now(self):return self.t
    def sleep(self,s):self.t+=s
    def ns(self):return 10**12+int(self.t*1e9)
def run(seq,phase="cal",limit=10,timeout=60,slot=1):
    c=Clock();calls=[];it=iter(seq)
    def fetch():
        x=next(it);calls.append(x)
        if isinstance(x,Exception):raise x
        return x
    r=b.poll(phase,I,RID,fetch,slot=slot,max_polls=limit,timeout=timeout,monotonic=c.now,sleep=c.sleep,clock_ns=c.ns)
    return r,calls
class Barrier(unittest.TestCase):
    def test_exact_roster_needs_two(self):
        r,c=run([page(),page()]);self.assertEqual(len(c),2);self.assertEqual(len(b.validate_receipt(r,"cal",1,I)),8)
    def test_count_race_then_success(self):
        r,c=run([page(7,8),page(8,7),page(),page()]);self.assertEqual(r["inconsistent_pages"],2);self.assertEqual(r["polls"],4)
    def test_missing_roster_waits(self):
        r,c=run([page(7),page(),page()]);self.assertEqual(r["incomplete_rosters"],1)
    def test_inconsistent_resets_confirmation(self):
        r,c=run([page(),page(8,9),page(),page()]);self.assertEqual(r["polls"],4)
    def test_disappearance_resets_confirmation(self):
        r,c=run([page(),page(7),page(),page()]);self.assertEqual(r["polls"],4)
    def test_order_does_not_change_fingerprint(self):
        p=page();q=copy.deepcopy(p);q["artifacts"].reverse()
        self.assertEqual(run([p,q])[0]["polls"],2)
    def test_unrelated_publication_does_not_block_expected_roster(self):
        q=page();q["artifacts"].append(dict(name="other-phase"));q["total_count"]=9
        self.assertEqual(run([page(),q])[0]["polls"],2)
    def test_poll_limit(self):
        with self.assertRaisesRegex(RuntimeError,"HOLD_BARRIER_TIMEOUT"):run([page(8,9)]*3,limit=3)
    def test_time_limit(self):
        with self.assertRaisesRegex(RuntimeError,"HOLD_BARRIER_TIMEOUT"):run([page(7),page(7)],timeout=6)
    def test_first_complete_at_deadline_not_ready(self):
        with self.assertRaisesRegex(RuntimeError,"HOLD_BARRIER_TIMEOUT"):run([page()],timeout=5)
    def test_duplicate_name_fatal_even_incomplete(self):
        p=page(7,8);p["artifacts"].append(copy.deepcopy(p["artifacts"][0]))
        with self.assertRaisesRegex(ValueError,"duplicate barrier artifact name"):run([p])
    def test_duplicate_id_fatal(self):
        p=page();p["artifacts"][1]["id"]=p["artifacts"][0]["id"]
        with self.assertRaisesRegex(ValueError,"duplicate barrier artifact ID"):run([p])
    def test_wrong_origin_fatal_even_inconsistent(self):
        p=page(7,8);p["artifacts"][0]["workflow_run"]["head_sha"]="b"*40
        with self.assertRaisesRegex(ValueError,"barrier origin"):run([p])
    def test_expired_fatal(self):
        p=page();p["artifacts"][0]["expired"]=True
        with self.assertRaisesRegex(ValueError,"barrier origin"):run([p])
    def test_changed_digest_fatal(self):
        p=page();q=copy.deepcopy(p);q["artifacts"][0]["digest"]="sha256:"+"b"*64
        with self.assertRaisesRegex(ValueError,"artifact substitution"):run([p,q])
    def test_changed_id_fatal_after_partial(self):
        p=page(7,8);q=page();q["artifacts"][0]["id"]=999
        with self.assertRaisesRegex(ValueError,"artifact substitution"):run([p,q])
    def test_reused_id_across_snapshots_fatal(self):
        p=page(1);q=page();q["artifacts"]=q["artifacts"][1:];q["total_count"]=7;q["artifacts"][0]["id"]=101
        with self.assertRaisesRegex(ValueError,"ID substitution"):run([p,q])
    def test_malformed_page_and_overflow_fatal(self):
        for p in ({"total_count":"8","artifacts":[]},page(8,101),{"total_count":8,"artifacts":None}):
            with self.assertRaises(ValueError):run([p])
    def test_invalid_metadata_fatal(self):
        for key,value in (("id",True),("digest","sha256:bad"),("size_in_bytes",0)):
            p=page();p["artifacts"][0][key]=value
            with self.assertRaisesRegex(ValueError,"invalid artifact metadata"):run([p])
    def test_retry_transport_resets_confirmation(self):
        r,c=run([page(),urllib.error.HTTPError("url",503,"transient",{},None),urllib.error.URLError("temporary"),page(),page()])
        self.assertEqual(r["transport_retries"],2);self.assertEqual(r["polls"],5)
    def test_auth_failure_not_retried(self):
        with self.assertRaises(urllib.error.HTTPError):run([urllib.error.HTTPError("url",403,"forbidden",{},None)])
    def test_static_phase_exact(self):
        r,c=run([page(8,phase="static"),page(8,phase="static")],phase="static",slot=5)
        self.assertEqual(len(b.validate_receipt(r,"static",5,I)),8)
    def test_receipt_wrong_run_slot_or_confirmation(self):
        r,_=run([page(),page()])
        for k,v in (("run","124"),("slot",5),("stable_snapshots",1),("polls",121),("inconsistent_pages",99)):
            q=copy.deepcopy(r);q[k]=v
            with self.assertRaises(ValueError):b.validate_receipt(q,"cal",1,I)
    def test_receipt_duplicate_metadata_rejected(self):
        r,_=run([page(),page()]);r["artifacts"][1]["id"]=r["artifacts"][0]["id"]
        with self.assertRaises(ValueError):b.validate_receipt(r,"cal",1,I)
    def test_concurrent_publication_two_readers(self):
        # Controlled interleaving: the publisher changes total_count after each reader
        # has captured its initial list. Both pollers see the same race, then the
        # complete immutable roster twice. No network or external state.
        captured=threading.Barrier(3);published=threading.Event()
        current=[item(s) for s in range(1,8)];lock=threading.Lock()
        def reader(slot):
            c=Clock();calls=0
            def fetch():
                nonlocal calls
                calls+=1
                if calls==1:
                    with lock:old=copy.deepcopy(current)
                    captured.wait(timeout=5);assert published.wait(5)
                    with lock:return dict(total_count=len(current),artifacts=old)
                with lock:return dict(total_count=len(current),artifacts=copy.deepcopy(current))
            return b.poll("cal",I,RID,fetch,slot=slot,timeout=60,max_polls=6,
                          monotonic=c.now,sleep=c.sleep,clock_ns=c.ns)
        with ThreadPoolExecutor(max_workers=2) as pool:
            f1=pool.submit(reader,1);f2=pool.submit(reader,2)
            captured.wait(timeout=5)
            with lock:current.append(item(8))
            published.set()
            a,c=f1.result(timeout=5),f2.result(timeout=5)
        self.assertEqual(a["artifacts"],c["artifacts"]);self.assertEqual(a["inconsistent_pages"],1)
        self.assertEqual(c["inconsistent_pages"],1);self.assertEqual(a["polls"],3);self.assertEqual(c["polls"],3)
if __name__=="__main__":unittest.main(verbosity=2)
