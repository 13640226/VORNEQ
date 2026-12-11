"""Verify the synthetic runtime boundary before any app import."""
import ipaddress, os
from pathlib import Path
from urllib.parse import urlparse
cg=Path("/sys/fs/cgroup")
profile=os.environ.get("CI_PERF_PROFILE")
assert profile in ("low","medium","high")
mem, cpu_num, cpu_den = {"low":(536870912,1,2),"medium":(1073741824,1,1),"high":(2147483648,2,1)}[profile]
def read(p): return (cg/p).read_text().strip()
assert os.getuid()==1001
assert os.environ.get("VORNEQ_ENV")=="development"
assert not os.environ.get("VORNEQ_AI_LEDGER_DATABASE_URL")
if (cg/"memory.max").is_file():
    assert read("memory.max")==str(mem)
    assert read("memory.swap.max")=="0"
    quota,period=map(int,read("cpu.max").split())
    assert read("pids.max")=="128"
else:
    assert read("memory/memory.limit_in_bytes")==str(mem)
    assert read("memory/memory.memsw.limit_in_bytes")==str(mem)
    cpu="cpu" if (cg/"cpu/cpu.cfs_quota_us").is_file() else "cpu,cpuacct"
    quota=int(read(cpu+"/cpu.cfs_quota_us"))
    period=int(read(cpu+"/cpu.cfs_period_us"))
    assert read("pids/pids.max")=="128"
assert quota*cpu_den==period*cpu_num
st=dict(line.split(":",1) for line in Path("/proc/self/status").read_text().splitlines() if ":" in line)
assert int(st["CapEff"].strip(),16)==0 and st["NoNewPrivs"].strip()=="1"
u=os.environ.get("DATABASE_URL","")
if u:
    import psycopg2
    p=urlparse(u)
    assert p.hostname=="postgres" and p.port==5432 and p.path=="/vorneq"
    with psycopg2.connect(u,connect_timeout=5) as conn, conn.cursor() as c:
        c.execute("SELECT current_database(),current_user,host(inet_server_addr()),current_setting('server_version'),current_setting('fsync'),current_setting('synchronous_commit')")
        db,user,addr,version,fsync,sync=c.fetchone()
        a=ipaddress.ip_address(addr)
        assert (db,user)==("vorneq","vorneq") and a.is_private and not a.is_loopback
        assert version.startswith("18.7") and fsync==sync=="on"
        print("DISPOSABLE_PG18_IDENTITY_VERIFIED",db,user,version,fsync,sync,flush=True)
else:
    print("SQLITE_LAB")
print(f"RUNTIME_LIMITS_VERIFIED profile={profile} memory={mem} additional_swap=0 cpu={cpu_num/cpu_den} pids=128 uid=1001")
