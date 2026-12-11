"""Host-only barrier and evidence validation; read-only Actions API."""
import hashlib,json,math,os,re,statistics,sys,time,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import lab,barrier
from lab import need,canon,digest,load,write
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"ci-perf-01"))
import evidence
REPO="13640226/VORNEQ";REPO_ID=1353191076
def env_id():return dict(commit=os.environ["GITHUB_SHA"],run=os.environ["GITHUB_RUN_ID"],attempt=os.environ["GITHUB_RUN_ATTEMPT"])
def host_id():return digest(Path("/proc/sys/kernel/random/boot_id").read_bytes())
def api(path):
    need(re.fullmatch(r"/runs/[1-9][0-9]*(?:/artifacts\?per_page=100)?|/artifacts/[1-9][0-9]*",path),"API route")
    req=urllib.request.Request("https://api.github.com/repos/"+REPO+"/actions"+path,headers={"Authorization":"Bearer "+os.environ["GH_TOKEN"],"Accept":"application/vnd.github+json","User-Agent":"VORNEQ-CI-PERF-03","X-GitHub-Api-Version":"2022-11-28"})
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as f:return json.load(f)
def name(phase,s,ident):return f"perf03-{phase}-{s}-{ident['run']}-{ident['attempt']}"
def wait(phase,ident,out,slot,timeout=600):
    r=barrier.poll(phase,ident,REPO_ID,lambda:api(f"/runs/{ident['run']}/artifacts?per_page=100"),
                   slot=slot,timeout=timeout,log=lambda msg:print(msg,flush=True))
    barrier.validate_receipt(r,phase,slot,ident)
    write(out,r)
    print("BARRIER_READY",phase,"polls",r["polls"],"inconsistent",r["inconsistent_pages"],flush=True)
def identity(r,ident,s):
    need(all(r[k]==v for k,v in ident.items()) and r["slot"]==s,"receipt identity")
    need(re.fullmatch("[0-9a-f]{64}",r["host"]) and r["cpu_model"] and re.fullmatch("sha256:[0-9a-f]{64}",r["image_id"]),"host/image identity")
def cal_roster(root,ident):
    need({p.name for p in root.iterdir()}=={name("cal",s,ident) for s in lab.SLOTS},"calibration artifact scope")
    rr={}
    for s in lab.SLOTS:
        p=root/name("cal",s,ident);evidence.final(p);r=load(p/"calibration.json");identity(r,ident,s)
        need(r["runtime"]==runtime_expected(),"runtime receipt")
        rr[s]=r
    need(len({x["host"] for x in rr.values()})==8,"runner VM identity reused")
    return rr
def runtime_expected():return dict(uid=1001,memory=536870912,swap=0,cpu=.5,pids=128,network="none",capabilities=0,no_new_privileges=True)
def arm_receipt(root,phase,s,ident,cal,schedule):
    p=root/name(phase,s,ident);m=evidence.final(p);r=load(p/"result.json");identity(r,ident,s)
    need(r["host"]==cal[s]["host"] and r["image_id"]==cal[s]["image_id"] and r["cpu_model"]==cal[s]["cpu_model"],"runner moved")
    need(r["arm"]==phase and r["groups"]==schedule[phase][str(s)] and r["schedule_sha256"]==digest(canon(schedule)) and r["runtime"]==runtime_expected(),"assignment or runtime drift")
    need(load(p/"schedule.json")==schedule,"recorded schedule differs")
    previous_phase="cal" if phase=="static" else "static"
    receipt=load(p/"barrier.json")
    barrier.validate_receipt(receipt,previous_phase,s,ident)
    need(receipt["released_ns"]<=r["start_ns"],"arm started before barrier release")
    need(r["repetitions"]==lab.REPS and 0<r["start_ns"]<r["end_ns"] and 0<r["elapsed_ns"],"timing")
    need(abs((r["end_ns"]-r["start_ns"])-r["elapsed_ns"])<2*10**9,"clock discrepancy")
    rows={}
    for v in r["rows"]:
        k=(v["group"],v["domain"],v["variant"])
        need(k not in rows and re.fullmatch("[0-9a-f]{64}",v["sha256"]) and lab.finite(v["wall_s"]) and lab.finite(v["cpu_s"]),"sample identity")
        rows[k]=v
    need(set(rows)==lab.keys(r["groups"]),"missing or duplicate task")
    return r,rows,m,receipt
def aggregate(root,out,ident):
    cal=cal_roster(root/"cal",ident);sch=lab.schedule(cal);results={};arms={};barriers={}
    for phase in ("cal","static"):barriers[phase]=[]
    for phase in ("static","adaptive"):
        d=root/phase;need({p.name for p in d.iterdir()}=={name(phase,s,ident) for s in lab.SLOTS},"arm artifact scope")
        allrows={};jobs=[]
        for s in lab.SLOTS:
            r,rows,m,receipt=arm_receipt(d,phase,s,ident,cal,sch)
            barriers[receipt["phase"]].append(receipt)
            need(not set(allrows)&set(rows),"duplicate cross-shard tasks");allrows.update(rows)
            jobs.append(dict(slot=s,groups=len(r["groups"]),samples=len(rows),start_ns=r["start_ns"],end_ns=r["end_ns"],elapsed_ns=r["elapsed_ns"],manifest=m))
        need(set(allrows)==lab.keys(lab.GROUPS),"global task coverage")
        results[phase]=allrows;arms[phase]=dict(jobs=jobs,makespan_s=(max(j["end_ns"] for j in jobs)-min(j["start_ns"] for j in jobs))/1e9,max_runner_s=max(j["elapsed_ns"] for j in jobs)/1e9)
    for phase,receipts in barriers.items():
        need(len(receipts)==8 and {r["slot"] for r in receipts}==set(lab.SLOTS),"barrier evidence coverage")
        need(all(r["artifacts"]==receipts[0]["artifacts"] for r in receipts),"barrier roster disagreement")
    need(max(j["end_ns"] for j in arms["static"]["jobs"])<=min(j["start_ns"] for j in arms["adaptive"]["jobs"]),"arm overlap")
    for k in sorted(results["static"]):
        expected=lab.workload(*k)
        need(results["static"][k]["sha256"]==results["adaptive"][k]["sha256"]==expected,"workload digest mismatch")
    cache=evidence.final(root/"cache");c=load(root/"cache"/"cache-receipt.json")
    need(all(c[k]==v for k,v in ident.items()) and c["manifest_sha256"]=="345910fc6cf40ae7f780c80e74574f5d20ea97ca88cea11f8c5fae499ea0a599" and c["source_run"]==48722915817 and c["source_artifact"]==16491311617,"cache receipt")
    old=arms["static"]["makespan_s"];new=arms["adaptive"]["makespan_s"]
    write(out/"qualification.json",dict(status="PASS_SYNTHETIC_SCHEDULER_LAB",**ident,calibration=cal,schedule=sch,arms=arms,
        static_samples=960,adaptive_samples=960,independent_digest_checks=960,distinct_hosts=8,
        barrier_receipts=barriers,barrier_receipt_count=sum(map(len,barriers.values())),
        barrier_inconsistent_pages=sum(r["inconsistent_pages"] for rr in barriers.values() for r in rr),
        observed_synthetic_ratio=old/new,modeled_ratio=sch["modeled_ratio"],cache=cache,cache_receipt=c,
        synthetic_only=True,actual_product_workloads="NOT_QUALIFIED",matched_hardware_product_speed="HOLD",production_release="HOLD",live_release_hold="PRESERVED"))
if __name__=="__main__":
    mode,*a=sys.argv[1:];ident=env_id()
    if mode=="wait":
        phase,out,slot=a;wait(phase,ident,Path(out),int(slot))
    elif mode=="verify-barrier":
        phase,receipt,slot=a;barrier.validate_receipt(load(receipt),phase,int(slot),ident)
        print("BARRIER_RECEIPT_VERIFIED",phase,slot,flush=True)
    elif mode=="cal":
        slot,raw,out,image,model,prep=a;s=int(slot);r=load(raw)
        r.update(**ident,slot=s,host=host_id(),image_id=image,cpu_model=model,preparation_s=float(prep))
        need(r["runtime"]==runtime_expected(),"cal runtime");write(out,r)
    elif mode=="schedule":
        root,out=a;write(out,lab.schedule(cal_roster(Path(root),ident)))
    elif mode=="groups":
        sch,phase,slot=a;print(" ".join(map(str,load(sch)[phase][slot])))
    elif mode=="arm":
        slot,phase,raw,calfile,schfile,out,image,model=a;s=int(slot);r=load(raw);cal=load(calfile);sch=load(schfile)
        identity(cal,ident,s);need(cal["host"]==host_id() and cal["image_id"]==image and cal["cpu_model"]==model,"runner moved")
        need(r["groups"]==sch[phase][slot] and r["runtime"]==runtime_expected(),"arm mismatch")
        r.update(**ident,host=host_id(),image_id=image,cpu_model=model,schedule_sha256=digest(canon(sch)));write(out,r)
    elif mode=="aggregate":
        root,out=a;aggregate(Path(root),Path(out),ident)
    else:raise ValueError("unknown host mode")
