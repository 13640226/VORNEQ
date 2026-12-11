"""Host-only scheduling, evidence admission and independent cross-arm checks."""
import hashlib,json,math,os,re,statistics,sys,time,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import plan,barrier,native_identity
from plan import need,canon,digest
for stage in ("ci-perf-01","ci-perf-02","ci-perf-03"):
    sys.path.append(str(Path(__file__).resolve().parents[1]/stage))
import evidence,lab,cache_admission
REPO_ID=1353191076
BASE="923addbd876516a6a224545601aa03d350896477"
def load(p):return json.loads(Path(p).read_text("utf-8"))
def write(p,x):
    with Path(p).open("xb") as f:f.write(canon(x)+b"\n")
def ident():return dict(commit=os.environ["GITHUB_SHA"],run=os.environ["GITHUB_RUN_ID"],attempt=os.environ["GITHUB_RUN_ATTEMPT"])
def host_id():return hashlib.sha256(Path("/proc/sys/kernel/random/boot_id").read_bytes()).hexdigest()
def api(path):
    need(re.fullmatch(r"/runs/[1-9][0-9]*/artifacts\?per_page=100",path),"API route")
    req=urllib.request.Request("https://api.github.com/repos/13640226/VORNEQ/actions"+path,headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"],"Accept":"application/vnd.github+json","User-Agent":"VORNEQ-CI-PERF-04"})
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*a,**k):return None
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as f:return json.load(f)
def name(arm,s,i):return f"perf04-{arm}-{s}-{i['run']}-{i['attempt']}"
def runtime(pg):
    return dict(uid=1001,memory=2*2**30,swap=0,cpu=2,pids=256,network="internal",capabilities=0,no_new_privileges=True,pg_id=pg,pg_version="180007",fsync="on",synchronous_commit="on")
def parse_task(p,unit,arm,pg):
    lines=p.read_text("utf-8").splitlines()
    def one(prefix):
        a=[l[len(prefix):] for l in lines if l.startswith(prefix)]
        need(len(a)==1,"missing/duplicate marker "+prefix);return a[0]
    r=json.loads(one("NATIVE_RESULT "))
    need(r["unit"]==unit and (r["domain"],r["label"])==plan.UNITS[unit] and r["runtime"]==runtime(pg),"native identity")
    need(type(r["exit"]) is int and r["exit"]==0,"native test failure")
    native_identity.validate_success(r)
    counts=[(i,int(m.group(1))) for i,l in enumerate(lines) if (m:=re.fullmatch(r"Ran (\d+) tests? in [0-9.]+s",l))]
    need(len(counts)==1 and counts[0][1]==r["tests"],"native unittest count")
    summary=next((x for x in lines[counts[0][0]+1:] if x.strip()),"")
    expected="OK" if not r["unittest_skipped"] else f'OK (skipped={r["unittest_skipped"]})'
    need(summary==expected,"native unittest summary")
    r.update(copy_s=float(one("COPY_S ")),check_s=float(one("CHECK_S ")),prepare_s=float(one("PREPARE_S ")))
    need(all(plan.positive(r[k]) for k in ("native_s","copy_s","check_s")),"invalid native timing")
    need(plan.positive(r["prepare_s"]) if arm=="static" else r["prepare_s"]==0,"preparation scope")
    return r
def validate_cal(r,slot,i):
    need(all(r[k]==v for k,v in i.items()) and r["slot"]==slot and r["profile"]=="low","calibration identity")
    need(r["runtime"]==dict(uid=1001,memory=536870912,swap=0,cpu=.5,pids=128,network="none",capabilities=0,no_new_privileges=True),"calibration runtime")
    a=r["rounds"];need(r["algorithm"]=="sha256-128MiB-and-500000-u32-iterations" and [x["index"] for x in a]==[1,2,3],"calibration shape")
    need(all(x["digest"]==lab.CAL_DIGEST and x["checksum"]==lab.CAL_CHECKSUM and plan.positive(x["wall_s"]) and plan.positive(x["cpu_s"]) for x in a),"calibration digest")
    med=statistics.median(x["wall_s"] for x in a)
    need(.02<=med<=10 and max(x["wall_s"] for x in a)<=3*min(x["wall_s"] for x in a),"unstable calibration")
    return med
def inspect(root,arm,slot,i,units,require_manifest=True):
    if require_manifest:evidence.final(root)
    r=load(root/"arm.json")
    need(all(r[k]==v for k,v in i.items()) and r["slot"]==slot and r["arm"]==arm and r["units"]==units,"arm identity")
    need(re.fullmatch(r"[0-9a-f]{64}",r["host"]) and r["cpu_model"] and re.fullmatch(r"sha256:[0-9a-f]{64}",r["image_id"]),"host/image")
    need(re.fullmatch(r"\d+",r["pg_id"]) and 0<r["start_ns"]<r["end_ns"],"DB/timing")
    need(load(root/"source-pre.json")==load(root/"source-post.json")==r["source"] and r["source"]["commit"]==BASE and r["source"]["files"]==1634,"source changed")
    need((root/"pg-id.txt").read_text().strip()==r["pg_id"] and (root/"db-before.txt").read_text()==(root/"db-after.txt").read_text(),"PG identity/cleanup")
    need(re.fullmatch(r"true\|1\|(null|\{\})\|1073741824\|1073741824\|1000000000", (root/"pg-isolation.txt").read_text().strip()),"PG isolation")
    need((root/"cleanup.log").read_text().strip()=="NO_LAB_CONTAINERS_OR_NETWORKS","cleanup")
    b=load(root/"bundle.json")
    need(b==r["bundle"] and b["manifest_sha256"]==cache_admission.ANCHOR and b["reuse"]=="PINNED_CROSS_RUN","bundle identity")
    need(evidence.sha(root/"packages.txt")==b["package_inventory_sha256"],"package drift")
    need((root/"image.txt").read_text().strip()==r["image_id"],"image readback")
    need(set(p.name for p in root.glob("task-*.log"))=={f"task-{u}.log" for u in units},"task log inventory")
    parsed={u:parse_task(root/f"task-{u}.log",u,arm,r["pg_id"]) for u in units}
    need(parsed==r["results"],"raw task receipt mismatch")
    if arm=="static":
        c=load(root/"calibration.json");validate_cal(c,slot,i);need(c["host"]==r["host"] and c["cpu_model"]==r["cpu_model"],"calibration moved")
        need(r["shared_prepare_s"]==0,"unexpected shared prep")
    else:
        need(load(root/"prepared-pre.json")==load(root/"prepared-post.json"),"prepared source drift")
        need(plan.positive(r["shared_prepare_s"]),"shared prepare timing")
        b=load(root/"barrier.json");barrier.validate_receipt(b,"static",slot,i)
        need(b["released_ns"]<=r["start_ns"],"adaptive began before barrier")
    return r
def roster(root,i):
    need({p.name for p in root.iterdir()}=={name("static",s,i) for s in plan.SLOTS},"static artifact roster")
    rows={};cal={};obs={}
    for s in plan.SLOTS:
        d=root/name("static",s,i);r=inspect(d,"static",s,i,plan.static()[str(s)])
        rows[s]=r;cal[s]=validate_cal(load(d/"calibration.json"),s,i)
        for u,v in r["results"].items():obs[u]=dict(slot=s,**{k:v[k] for k in ("native_s","copy_s","check_s","prepare_s")})
    need(len({r["host"] for r in rows.values()})==8 and len({r["pg_id"] for r in rows.values()})==8,"static isolation")
    need(len({plan.digest(r["source"]) for r in rows.values()})==1 and len({plan.digest(r["bundle"]) for r in rows.values()})==1,"source or cache drift")
    return rows,plan.predict(cal,obs)
def aggregate(root,out,i):
    static,sch=roster(root/"static",i);adaptive={};barriers=[]
    need({p.name for p in (root/"adaptive").iterdir()}=={name("adaptive",s,i) for s in plan.SLOTS},"adaptive artifact roster")
    for s in plan.SLOTS:
        d=root/"adaptive"/name("adaptive",s,i);r=inspect(d,"adaptive",s,i,sch["adaptive"][str(s)])
        need(load(d/"schedule.json")==sch,"schedule drift")
        need(all(r[k]==static[s][k] for k in ("host","cpu_model","image_id","bundle","source")),"worker moved")
        barriers.append(load(d/"barrier.json"));adaptive[s]=r
    need(len({r["pg_id"] for r in [*static.values(),*adaptive.values()]})==16,"PG cluster reused")
    need(all(x["artifacts"]==barriers[0]["artifacts"] for x in barriers),"barrier roster disagreement")
    need(max(r["end_ns"] for r in static.values())<=min(r["start_ns"] for r in adaptive.values()),"arm overlap")
    old={u:v for r in static.values() for u,v in r["results"].items()}
    new={u:v for r in adaptive.values() for u,v in r["results"].items()}
    need(set(old)==set(new)==set(plan.UNITS),"unit coverage")
    for u in old:
        need(all(old[u][k]==new[u][k] for k in ("identity_schema","discovered","outcomes","started","stopped","missing","fixture_events","diagnostics","tests","skipped","unittest_skipped","failure","error","expected_failures","unexpected_successes")),"native outcome drift "+u)
    domains={}
    for u,v in old.items():
        d=domains.setdefault(v["domain"],dict(units=0,tests=0,passed=0,skipped=0));d["units"]+=1;d["tests"]+=v["tests"];d["passed"]+=v["tests"]-v["skipped"];d["skipped"]+=v["skipped"]
    def timing(rs):
        return dict(makespan_s=(max(r["end_ns"] for r in rs.values())-min(r["start_ns"] for r in rs.values()))/1e9,
                    native_sum_s=sum(v["native_s"] for r in rs.values() for v in r["results"].values()),
                    preparation_sum_s=sum(r["shared_prepare_s"]+sum(v["prepare_s"] for v in r["results"].values()) for r in rs.values()),
                    copy_sum_s=sum(v["copy_s"] for r in rs.values() for v in r["results"].values()))
    st=timing(static);ad=timing(adaptive)
    cache=evidence.final(root/"cache");receipt=load(root/"cache"/"cache-receipt.json")
    need(all(receipt[k]==v for k,v in i.items()) and receipt["manifest_sha256"]==cache_admission.ANCHOR and receipt["current_locks"]=="MATCH"
         and receipt["source_run"]==48722915817 and receipt["source_artifact"]==16491311617
         and receipt["source_status"]=="SUCCESS" and receipt["cache_handoff_for_native_workers"] is True
         and receipt["dependency_reinstall"] is False,"cache admission")
    need(all(receipt[k]==v for k,v in static[1]["bundle"].items()),"cache receipt/worker mismatch")
    write(out/"qualification.json",dict(status="PASS_NATIVE_PILOT",**i,source=static[1]["source"],domains=domains,units_per_arm=20,
        test_methods_per_arm=sum(v["tests"] for v in old.values()),test_outcomes_equal=True,pg_clusters=16,hosts=8,calibrations=24,
        schedule=sch,static=st,adaptive=ad,observed_ratio=st["makespan_s"]/ad["makespan_s"],
        barrier_receipts=barriers,barrier_count_per_worker=1,barrier_total_elapsed_s=sum(r["elapsed_s"] for r in barriers),
        source_cache=cache,source_cache_receipt=receipt,static_workers=static,adaptive_workers=adaptive,
        scope="20 original PG18 modules; full existing CI unchanged; not whole-platform adaptive qualification",
        independent_audio_dsp="HOLD_NOT_IN_SNAPSHOT",production_release="HOLD",live_release_hold="PRESERVED"))
if __name__=="__main__":
    mode,*a=sys.argv[1:];i=ident()
    if mode=="bundle":
        root,ws=a;r=cache_admission.verified_bundle(Path(root));cache_admission.check_current_locks(Path(root),Path(ws));print(json.dumps(r,sort_keys=True))
    elif mode=="cal":
        slot,raw,out,model=a;s=int(slot);r=load(raw);r.update(**i,slot=s,host=host_id(),cpu_model=model);validate_cal(r,s,i);write(out,r)
    elif mode=="static-groups":print(" ".join(plan.static()[a[0]]))
    elif mode=="schedule":
        root,out=a;_,sch=roster(Path(root),i);write(out,sch)
    elif mode=="adaptive-groups":print(" ".join(load(a[0])["adaptive"][a[1]]))
    elif mode=="wait":
        slot,out=a;r=barrier.poll("static",i,REPO_ID,lambda:api(f"/runs/{i['run']}/artifacts?per_page=100"),slot=int(slot),log=lambda x:print(x,flush=True));barrier.validate_receipt(r,"static",int(slot),i);write(out,r)
    elif mode=="receipt":
        root,arm,slot,image,model,start,end,shared,*units=a;root=Path(root);s=int(slot);pg=(root/"pg-id.txt").read_text().strip()
        r=dict(**i,arm=arm,slot=s,host=host_id(),cpu_model=model,image_id=image,pg_id=pg,units=units,start_ns=int(start),end_ns=int(end),shared_prepare_s=float(shared),
            source=load(root/"source-pre.json"),bundle=load(root/"bundle.json"),results={u:parse_task(root/f"task-{u}.log",u,arm,pg) for u in units})
        write(root/"arm.json",r);inspect(root,arm,s,i,units,False)
    elif mode=="aggregate":aggregate(Path(a[0]),Path(a[1]),i)
    else:raise ValueError("unknown mode")
