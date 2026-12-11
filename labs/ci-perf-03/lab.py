"""Synthetic-only, deterministic two-arm scheduler qualification."""
import collections,hashlib,json,math,os,re,statistics,struct,sys,time
from pathlib import Path
SLOTS=tuple(range(1,9))
GROUPS=tuple(range(1,61))
DOMAINS=("ai","audio","image","ledger")
VARIANTS=tuple(range(4))
REPS=8
CAL_DIGEST="a626d17da2e502f5b4b8e3ebd23f0bf9daef6255688d8e0bb482b3ae3794a682"
CAL_CHECKSUM=3411896080
PARENT="1acf4dc603fe462595e61eb4d1e2a23716901c35"
PY_IMAGE="python:3.14.3-bookworm@sha256:084a6aca614be8c886f856f671010adeb3658b1bf64b76bbcb81eeca28bf46e0"
def need(ok,msg):
    if not ok:raise ValueError(msg)
def canon(x):return json.dumps(x,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")
def digest(x):return hashlib.sha256(x).hexdigest()
def load(p):return json.loads(Path(p).read_text("utf-8"))
def write(p,x):
    with Path(p).open("xb") as f:f.write(canon(x)+b"\n")
def finite(v):return type(v) in (int,float) and math.isfinite(v) and v>0
def keys(groups):return {(g,d,v) for g in groups for d in DOMAINS for v in VARIANTS}
def static():return {s:[g for g in GROUPS if (g-1)%8+1==s] for s in SLOTS}
def costs(receipts):
    need(set(receipts)==set(SLOTS),"exact calibration roster")
    out={}
    for s,r in receipts.items():
        need(r["slot"]==s and r["profile"]=="low" and r["algorithm"]=="sha256-128MiB-and-500000-u32-iterations","calibration identity")
        a=r["rounds"]
        need([x["index"] for x in a]==[1,2,3],"round inventory")
        need(all(x["digest"]==CAL_DIGEST and x["checksum"]==CAL_CHECKSUM and finite(x["wall_s"]) and finite(x["cpu_s"]) and x["wall_s"]>=x["cpu_s"]*.99 for x in a),"calibration invalid")
        med=statistics.median(x["wall_s"] for x in a)
        need(.02<=med<=10 and max(x["wall_s"] for x in a)<=3*min(x["wall_s"] for x in a),"unstable calibration")
        out[s]=round(med*10**9)
    # Bound noisy measurements: cost floor = one half of median, ceiling = twice median.
    center=round(statistics.median(out.values()))
    return {s:max(center//2,min(2*center,out[s])) for s in SLOTS}
def adaptive(cost):
    need(set(cost)==set(SLOTS) and all(type(x) is int and x>0 for x in cost.values()),"invalid costs")
    n={s:4 for s in SLOTS}
    for _ in range(60-32):
        s=min((i for i in SLOTS if n[i]<12),key=lambda i:((n[i]+1)*cost[i],i))
        n[s]+=1
    # Round-robin interleave group IDs among weighted capacities, keep paired operations together.
    r={s:[] for s in SLOTS}
    for g in GROUPS:
        s=min((i for i in SLOTS if len(r[i])<n[i]),key=lambda i:((len(r[i])+1)/n[i],i))
        r[s].append(g)
    validate_assignment(r)
    return r
def validate_assignment(a):
    need(set(a)==set(SLOTS),"assignment slots")
    flat=[g for s in SLOTS for g in a[s]]
    need(sorted(flat)==list(GROUPS) and len(flat)==len(set(flat)),"missing or duplicate group")
    need(all(4<=len(a[s])<=12 and a[s]==sorted(a[s]) for s in SLOTS),"assignment bound")
def schedule(receipts):
    c=costs(receipts);a=adaptive(c);b=static()
    # Do not accept a worse modeled makespan, but preserve deterministic fixed-arm comparison.
    old=max(len(b[s])*c[s] for s in SLOTS);new=max(len(a[s])*c[s] for s in SLOTS)
    if new>old:a=b;new=old
    return dict(policy="bounded-weighted-v1",cost_ns={str(s):c[s] for s in SLOTS},
        static={str(s):b[s] for s in SLOTS},adaptive={str(s):a[s] for s in SLOTS},
        modeled_static_ns=old,modeled_adaptive_ns=new,modeled_ratio=old/new,
        calibration_sha256={str(s):digest(canon(receipts[s])) for s in SLOTS})
def workload(g,d,v):
    need(type(g) is int and g in GROUPS and d in DOMAINS and type(v) is int and v in VARIANTS,"task identity")
    seed=g*101+v*13
    if d=="ai":
        # Synthetic token-frequency / canonical request processing, no model or provider.
        tokens=[(seed+i*17+(i//11)*7)%2048 for i in range(16000+v*2000)]
        req=canon({"tokens":tokens,"budget":len(tokens)})
        parsed=json.loads(req)
        need(len(parsed["tokens"])==parsed["budget"],"token conservation")
        return digest(canon(sorted(collections.Counter(parsed["tokens"]).items())))
    if d=="audio":
        # Fixed-point PCM mixing with saturation, deterministic sample clock.
        n=20000+v*2000
        out=bytearray()
        for i in range(n):
            a=((i*seed*7)%65536)-32768;b=((i*23+seed*79)%65536)-32768
            out.extend(struct.pack("<h",max(-32768,min(32767,(3*a+2*b)//4))))
        need(len(out)==2*n,"PCM length")
        return digest(out)
    if d=="image":
        # Synthetic grayscale pixels, bounded box filtering and exact dimensions.
        n=96+v*16
        src=bytes((i*17+seed+i//n*19)%256 for i in range(n*n))
        out=bytearray()
        for y in range(1,n-1):
            for x in range(1,n-1):
                k=y*n+x;out.append((src[k]+src[k-1]+src[k+1]+src[k-n]+src[k+n])//5)
        need(len(out)==(n-2)**2,"image extent")
        return digest(out)
    # Synthetic ledger: isolated integers only, chained journal, balance conservation.
    bal=[1000000]*16;h=bytes(32)
    for i in range(3000+v*500):
        a=(i+seed)%16;b=(a+1+i%15)%16;amount=1+(i*19+seed)%83
        need(a!=b and bal[a]>=amount,"invalid synthetic debit")
        bal[a]-=amount;bal[b]+=amount
        h=hashlib.sha256(h+struct.pack(">IIII",i,a,b,amount)).digest()
    need(sum(bal)==16000000 and min(bal)>=0,"ledger conservation")
    return digest(h+canon(bal))
def execute(groups,arm,slot):
    need(arm in ("static","adaptive") and slot in SLOTS,"arm identity")
    need(groups==sorted(set(groups)) and 4<=len(groups)<=12 and set(groups)<=set(GROUPS),"groups")
    rows=[];start=time.time_ns();mon=time.perf_counter_ns()
    for g in groups:
        for d in DOMAINS:
            for v in VARIANTS:
                t=time.perf_counter();cpu=time.process_time()
                h=workload(g,d,v)
                for _ in range(REPS-1):need(workload(g,d,v)==h,"nondeterministic task")
                rows.append(dict(group=g,domain=d,variant=v,sha256=h,wall_s=time.perf_counter()-t,cpu_s=time.process_time()-cpu))
    return dict(arm=arm,slot=slot,groups=groups,start_ns=start,end_ns=time.time_ns(),elapsed_ns=time.perf_counter_ns()-mon,repetitions=REPS,rows=rows)
def calibration():
    # Identical algorithm to PERF-02.
    payload=bytes(range(256))*65536;rows=[]
    for i in range(3):
        t=time.perf_counter();cpu=time.process_time();h=hashlib.sha256()
        for _ in range(8):h.update(payload)
        acc=0
        for j in range(500000):acc=(acc*1664525+j+1013904223)&0xffffffff
        rows.append(dict(index=i+1,digest=h.hexdigest(),checksum=acc,wall_s=time.perf_counter()-t,cpu_s=time.process_time()-cpu))
    return dict(profile="low",algorithm="sha256-128MiB-and-500000-u32-iterations",rounds=rows)
def runtime():
    need(os.getuid()==1001,"uid")
    cg=Path("/sys/fs/cgroup")
    need((cg/"memory.max").read_text().strip()=="536870912" and (cg/"memory.swap.max").read_text().strip()=="0","memory boundary")
    quota,period=map(int,(cg/"cpu.max").read_text().split())
    need(quota*2==period and (cg/"pids.max").read_text().strip()=="128","cpu/pids boundary")
    st=dict(l.split(":",1) for l in Path("/proc/self/status").read_text().splitlines() if ":" in l)
    need(int(st["CapEff"].strip(),16)==0 and st["NoNewPrivs"].strip()=="1","privileges")
    need(not any(k in os.environ for k in ("GH_TOKEN","GITHUB_TOKEN","DATABASE_URL","OPENAI_API_KEY")),"credential boundary")
    need(set(os.listdir("/sys/class/net"))=={"lo"},"network boundary")
    return dict(uid=1001,memory=536870912,swap=0,cpu=.5,pids=128,network="none",capabilities=0,no_new_privileges=True)
if __name__=="__main__":
    mode,*args=sys.argv[1:]
    env=runtime()
    if mode=="calibrate":result=calibration()
    elif mode=="execute":
        arm,slot,*groups=args;result=execute([int(x) for x in groups],arm,int(slot))
    else:raise ValueError("unknown mode")
    print(json.dumps({**result,"runtime":env},sort_keys=True),flush=True)
