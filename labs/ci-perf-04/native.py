"""Run the original Django discovery and test lifecycle with an exact outcome receipt."""
import hashlib,json,os,sys,time,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan
sys.path.insert(0,os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE","config.settings")
import django
django.setup()
from django.test.runner import DiscoverRunner
from django.conf import settings
from django.db import connections
def need(ok,msg):
    if not ok:raise RuntimeError(msg)
def runtime():
    need(os.getuid()==1001,"uid")
    cg=Path("/sys/fs/cgroup")
    need((cg/"memory.max").read_text().strip()==str(2*2**30) and (cg/"memory.swap.max").read_text().strip()=="0","memory boundary")
    quota,period=map(int,(cg/"cpu.max").read_text().split())
    need(quota==2*period and (cg/"pids.max").read_text().strip()=="256","CPU/PID boundary")
    st=dict(l.split(":",1) for l in Path("/proc/self/status").read_text().splitlines() if ":" in l)
    need(int(st["CapEff"].strip(),16)==0 and st["NoNewPrivs"].strip()=="1","privileges")
    need(not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","OPENAI_API_KEY","ANTHROPIC_API_KEY","RENDER_API_KEY","VORNEQ_AI_LEDGER_DATABASE_URL")),"credential boundary")
    need(os.environ.get("VORNEQ_ENV")=="development","environment boundary")
    root=[line.split() for line in Path("/proc/self/mountinfo").read_text().splitlines() if line.split()[4]=="/"]
    need(len(root)==1 and "ro" in root[0][5].split(","),"read-only root")
    from urllib.parse import urlparse
    u=urlparse(os.environ["DATABASE_URL"])
    need((u.hostname,u.path,u.username)==("postgres","/vorneq","vorneq"),"database URL")
    import ipaddress,socket
    for host in ("pypi.org","github.com","api.openai.com"):
        try:socket.create_connection((host,443),timeout=2).close()
        except OSError:continue
        raise RuntimeError("egress available")
    with connections["default"].cursor() as cur:
        cur.execute("SELECT current_database(), current_user, host(inet_server_addr()), current_setting('server_version_num'), current_setting('fsync'), current_setting('synchronous_commit'), (SELECT system_identifier::text FROM pg_control_system())")
        db,user,addr,version,fsync,sync,identity=cur.fetchone()
    need(db==user=="vorneq" and ipaddress.ip_address(addr).is_private and not ipaddress.ip_address(addr).is_loopback and version=="180007" and fsync==sync=="on","database runtime")
    connections.close_all()
    return dict(uid=1001,memory=2*2**30,swap=0,cpu=2,pids=256,network="internal",capabilities=0,no_new_privileges=True,pg_id=identity,pg_version=version,fsync=fsync,synchronous_commit=sync)
class Result(unittest.TextTestResult):
    def __init__(self,*a,**kw):
        super().__init__(*a,**kw);self.outcomes={}
    def put(self,test,status,reason=""):
        k=test.id();need(k not in self.outcomes,"duplicate test outcome "+k)
        self.outcomes[k]={"id":k,"status":status,"reason":reason}
    def addSuccess(self,test):super().addSuccess(test);self.put(test,"ok")
    def addSkip(self,test,reason):super().addSkip(test,reason);self.put(test,"skip",reason)
    def addFailure(self,test,err):super().addFailure(test,err);self.put(test,"failure")
    def addError(self,test,err):super().addError(test,err);self.put(test,"error")
    def addExpectedFailure(self,test,err):super().addExpectedFailure(test,err);self.put(test,"expected_failure")
    def addUnexpectedSuccess(self,test):super().addUnexpectedSuccess(test);self.put(test,"unexpected_success")
def flatten(suite):
    if isinstance(suite,unittest.TestSuite):
        for test in suite:yield from flatten(test)
    else:yield suite.id()
class Runner(DiscoverRunner):
    def get_resultclass(self):return Result
    def build_suite(self,*a,**kw):
        suite=super().build_suite(*a,**kw)
        self.ids=sorted(flatten(suite));need(self.ids and len(self.ids)==len(set(self.ids)),"invalid discovered test roster")
        return suite
    def suite_result(self,suite,result,**kw):
        self.result=result
        return super().suite_result(suite,result,**kw)
if __name__=="__main__":
    unit=sys.argv[1];need(unit in plan.UNITS,"unknown unit")
    r=runtime()
    start=time.perf_counter()
    runner=Runner(verbosity=2,interactive=False,parallel=0,failfast=False)
    rc=runner.run_tests([plan.UNITS[unit][1]])
    elapsed=time.perf_counter()-start
    rows=sorted(runner.result.outcomes.values(),key=lambda x:x["id"])
    need([x["id"] for x in rows]==runner.ids and len(rows)==runner.result.testsRun,"test coverage mismatch")
    receipt=dict(unit=unit,label=plan.UNITS[unit][1],domain=plan.UNITS[unit][0],discovered=runner.ids,
        outcomes=rows,tests=runner.result.testsRun,exit=rc,native_s=elapsed,runtime=r,
        failure=len(runner.result.failures),error=len(runner.result.errors),
        skipped=len(runner.result.skipped),expected_failures=len(runner.result.expectedFailures),
        unexpected_successes=len(runner.result.unexpectedSuccesses))
    print("NATIVE_RESULT "+json.dumps(receipt,sort_keys=True),flush=True)
    need(rc==0 and all(x["status"] in ("ok","skip") for x in rows),"native regression failed")
