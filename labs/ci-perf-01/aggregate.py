"""Verify every expected artifact, re-evaluate all regression logs and paired pilot records."""
import csv,json,math,os,re,shutil,statistics,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import evidence,plan,samples
from evidence import need
REG=("sqlite-fix05e","sqlite-fix05e-r1","pg18-fix05e","pg18-fix05e-r1")
def expected_jobs():
    return {*(("regression",s) for s in REG),("fast","0"),("serial","0"),("high","0"),
            *(("parallel",str(i)) for i in range(1,9))}
def identity_key(x):
    return {k:x[k] for k in ("owner","core_version_id","score_digest","expected_sha256","expected_bytes","historical_sha256","historical_bytes","notes")}
def timing(jobs,start,end):
    need(all(0<j[start]<j[end] for j in jobs),"invalid timing")
    return (max(j[end] for j in jobs)-min(j[start] for j in jobs))/1e9
def runtime(path,profile):
    text=path.read_text("utf-8")
    mem,cpu=(536870912,"0.5") if profile=="low" else (2147483648,"2.0")
    marker=f"RUNTIME_LIMITS_VERIFIED profile={profile} memory={mem} additional_swap=0 cpu={cpu} pids=128 uid=1001"
    need(text.count(marker)==1,"runtime limits "+path.name)
    need(re.search(r"^DISPOSABLE_PG18_IDENTITY_VERIFIED vorneq vorneq 18\.7(?:[^\r\n]*) on on$",text,re.M),"database identity "+path.name)
def checked_job(root,mode,slot,plan_name,commit,run,attempt,bundle):
    receipt=evidence.final(root)
    j=json.loads((root/"job.json").read_text())
    need((j["mode"],j["slot"],j["plan"],j["commit"],j["run_id"],j["attempt"],j["bundle_sha"])==
         (mode,slot,plan_name,commit,run,attempt,bundle),"job identity mismatch")
    profile="high" if mode in ("high","fast") else "low"
    need(j["profile"]==profile and j["exit"]==0 and 0<j["start_ns"]<j["end_ns"],"job unsuccessful")
    need(re.fullmatch(r"sha256:[0-9a-f]{64}",j["image_id"]),"image identity missing")
    need((root/"app-image.txt").read_text().split("|")[0]==j["image_id"],"image readback mismatch")
    b=json.loads((root/"bundle-verification.json").read_text())
    need(b["manifest_sha256"]==bundle and evidence.sha(root/"packages.txt")==b["package_inventory_sha256"],"dependency bundle mismatch")
    s=(root/"status.log").read_text()
    for marker in ("EXACT_TREES_VERIFIED","IMMUTABLE_IMAGE_VERIFIED","CLEANUP containers=[] networks=[]",
                   "CLEANUP_VERIFICATION_EXIT=0","CI_PERF_RUN_END=0"):
        need(len(re.findall(re.escape(marker)+r"$",s,re.M))==1,"missing "+marker)
    for name in ("parent-trees","fix05d","fix05e","fix05e-r1"):
        a=json.loads((root/f"pre-{name}.json").read_text())
        z=json.loads((root/f"post-{name}.json").read_text())
        need(a.pop("phase")=="prepare" and z.pop("phase")=="post" and a==z,"tree changed "+name)
        need(not (root/f"post-{name}.err").read_text().strip(),"post verification error")
    j["receipt"]=receipt;j["bundle"]=b
    env=(root/"runner-environment.txt").read_text().splitlines()
    need(len(env)>=4 and env[0]=="x86_64" and int(env[1])>0,"runner environment")
    j["cpu_model"]=env[2]
    pg=mode in ("serial","parallel","high") or (mode=="regression" and slot.startswith("pg18-"))
    if pg:
        j["pg_id"]=(root/"pg-id.txt").read_text().strip()
        need(re.fullmatch(r"[0-9]+",j["pg_id"]),"PG cluster identifier")
        size,cpu=(536870912,1000000000) if profile=="low" else (2147483648,2000000000)
        need(re.fullmatch(rf"true\|1\|(null|\{{\}})\|{size}\|{size}\|{cpu}",(root/"pg-isolation.txt").read_text().strip()),"PG isolation")
    else:
        need(not (root/"pg-id.txt").exists(),"unexpected PG")
    return j
def bench_job(root,j,ids):
    profile=j["profile"];app_root="/tmp/app" if j["mode"]=="serial" else "/src"
    limit=536870912 if profile=="low" else 2147483648
    need(j["start_ns"]<=j["bench_start_ns"]<j["bench_end_ns"]<=j["end_ns"],"benchmark timing")
    expected=set();results={};identity={}
    if j["plan"]=="full" and (j["mode"]=="serial" or (j["mode"]=="parallel" and j["slot"]=="1")):
        x=samples.ident(root,"chain",0)
        identity["chain",0]=identity_key(x)
        for phase in ("setup","cleanup"):
            name=f"bench-chain-0-{phase}.log";expected.add(name)
            runtime(root/name,profile)
            r=samples.record(root,name)
            need((r["tree"],r["group"],r["sample"],r["mode"],r["source_root"],r["resource_profile"])==
                ("fix05e","chain",0,phase,app_root,profile),"profile fixture identity")
        for t in plan.TREES:
            name=f"bench-chain-0-{t}-cold-chain-profile.log";expected.add(name)
            runtime(root/name,profile)
            r=samples.record(root,name)
            samples.validate(r,x,t,"chain",0,"cold","chain","profile",limit,app_root,profile)
            need(r["instrumented"] is True and r["profile"] and r["db"] and r["total_tottime"]>0,
                 "profile missing")
            need(math.isclose(sum(a["tottime"] for a in r["profile"]),r["total_tottime"],rel_tol=1e-10),
                 "profile total")
    for i in ids:
        for group in ("isolated","chain"):
            x=samples.ident(root,group,i)
            need(all(re.fullmatch(r"[0-9a-f]{64}",x[k]) for k in ("core_version_id","score_digest","expected_sha256")),"artifact digest shape")
            need(0<x["expected_bytes"]<=64*2**20,"artifact size")
            identity[group,i]=identity_key(x)
            for phase in ("setup","cleanup"):
                name=f"bench-{group}-{i}-{phase}.log";expected.add(name)
                runtime(root/name,profile)
                r=samples.record(root,name)
                need((r["tree"],r["group"],r["sample"],r["mode"],r["source_root"],r["resource_profile"])==
                     ("fix05e",group,i,phase,app_root,profile),"fixture phase identity")
        for t in plan.TREES:
            for temp in plan.TEMPS:
                for op in plan.OPS:
                    group="chain" if op=="chain" else "isolated"
                    name=f"bench-{group}-{i}-{t}-{temp}-{op}-sample.log";expected.add(name)
                    runtime(root/name,profile)
                    r=samples.record(root,name)
                    x=json.loads((root/f"identity-{group}-{i}.json").read_text())
                    samples.validate(r,x,t,group,i,temp,op,"sample",limit,app_root,profile)
                    need("profile" not in r and "instrumented" not in r,"instrumented sample")
                    results[i,t,temp,op]=r
    actual={p.name for p in root.glob("bench-*.log")}-{ "bench-migrate.log" }
    need(actual==expected,"benchmark log inventory mismatch")
    need(set(results)==plan.samples(ids),"sample coverage")
    need({p.name for p in root.glob("identity-*.json")}=={f"identity-{g}-{i}.json" for g,i in identity},"fixture inventory")
    for i in ids:
        need((root/"status.log").read_text().count(f"PAIRED_100K_GROUP_{i} COMPLETE")==1,"missing group completion")
    return results,identity
def metrics(rows):
    out={}
    for t in plan.TREES:
        out[t]={}
        for temp in plan.TEMPS:
            out[t][temp]={}
            for op in plan.OPS:
                a=[r for (i,tt,te,o),r in rows.items() if (tt,te,o)==(t,temp,op)]
                need(bool(a),"missing metrics")
                out[t][temp][op]={}
                for k in ("wall_s","cpu_s","rss_peak_bytes","cgroup_peak_bytes"):
                    v=sorted(r[k] for r in a)
                    m=dict(n=len(v),median=statistics.median(v),max=v[-1])
                    if len(v)==60:
                        m.update(p95=v[math.ceil(.95*len(v))-1],p99=v[math.ceil(.99*len(v))-1])
                    out[t][temp][op][k]=m
    return out
def aggregate(root,out,plan_name,commit,run,attempt,bundle):
    need(out.is_dir(),"missing output")
    names={f"ci-perf-evidence-{m}-{s}-{run}-{attempt}" for m,s in expected_jobs()}
    need(root.is_dir() and {p.name for p in root.iterdir()}==names,"missing, extra or mixed-attempt artifact")
    js={};paths={};pg=set()
    for mode,slot in sorted(expected_jobs()):
        path=root/f"ci-perf-evidence-{mode}-{slot}-{run}-{attempt}"
        j=checked_job(path,mode,slot,plan_name,commit,run,attempt,bundle)
        if "pg_id" in j:
            need(j["pg_id"] not in pg,"PG cluster reused");pg.add(j["pg_id"])
        js[mode,slot]=j;paths[mode,slot]=path
    first=next(iter(js.values()))["bundle"]
    need(all(j["bundle"]==first for j in js.values()),"bundle identities differ")
    # Keep every original regression suite and evaluate using the existing independent gate.
    dst=out/"regression-combined";dst.mkdir()
    with (dst/"test-status.csv").open("w",newline="") as f:
        writer=csv.writer(f);writer.writerow(["backend","tree","exit"])
        for slot in REG:
            path=paths["regression",slot];d,t=slot.split("-",1)
            rows=list(csv.DictReader((path/"test-status.csv").open()))
            need(rows==[{"backend":d,"tree":t,"exit":"0"}],"test phase status")
            writer.writerow([d,t,0])
            for p in path.glob(slot+"-*"):
                if p.is_file():shutil.copyfile(p,dst/p.name)
    old=Path(__file__).resolve().parents[1]/"music-fix05e-r1"/"verify_results.py"
    tests=json.loads(subprocess.check_output([sys.executable,"-I","-B",str(old),"tests",str(dst)]))
    total=sum(x["tests"] for p in tests["phases"] for x in p["counts"].values())
    need(total==948,"regression coverage changed")
    fast=paths["fast","0"]
    for label,n in (("streaming",18),("optimization",11),("hotpath",8)):
        log=(fast/f"sqlite-fix05e-r1-{label}.log").read_text()
        need(re.findall(r"^Ran (\d+) tests? in ",log,re.M)==[str(n)] and re.findall(r"^OK$",log,re.M)==["OK"],"fast test gate")
    ids=plan.groups(plan_name)
    sr,si=bench_job(paths["serial","0"],js["serial","0"],ids)
    pr={};pi={}
    for shard in range(1,9):
        key="parallel",str(shard)
        r,i=bench_job(paths[key],js[key],plan.partition(plan_name,shard))
        need(not (set(pr)&set(r)) and not (set(pi)&set(i)),"duplicate shard")
        pr.update(r);pi.update(i)
    need(set(sr)==set(pr)==plan.samples(ids) and si==pi,"serial and parallel coverage/fixture mismatch")
    hr,hi=bench_job(paths["high","0"],js["high","0"],(1,))
    need(all(si[k]==v for k,v in hi.items()),"high profile fixture identity")
    serial=js["serial","0"];parallel=[js["parallel",str(i)] for i in range(1,9)]
    serial_wall=timing([serial],"start_ns","end_ns")
    parallel_wall=timing(parallel,"start_ns","end_ns")
    serial_bench=timing([serial],"bench_start_ns","bench_end_ns")
    parallel_bench=timing(parallel,"bench_start_ns","bench_end_ns")
    same_cpu=len({j["cpu_model"] for j in [serial,*parallel]})==1
    # Timing is measured from runner script entry to post-validation; excludes shared build,
    # checkout, artifact transport, and queue before the first runner starts.
    ratio=serial_wall/parallel_wall
    result=dict(status="PASS_ARCHITECTURE_PILOT" if plan_name=="pilot" else "PASS_FULL_SHARD_COVERAGE",
        plan=plan_name,regression_tests=total,regression=tests,fast_tests=37,
        serial_samples=len(sr),parallel_samples=len(pr),high_samples=len(hr),distinct_pg_clusters=len(pg),
        serial_profiles=2 if plan_name=="full" else 0,parallel_profiles=2 if plan_name=="full" else 0,
        serial_wall_s=serial_wall,parallel_wall_s=parallel_wall,runner_speedup=ratio,
        serial_benchmark_s=serial_bench,parallel_benchmark_s=parallel_bench,benchmark_speedup=serial_bench/parallel_bench,
        same_cpu_model=same_cpu,target_4x_observed=ratio>=4,
        target_4x_qualification="OBSERVED_PILOT_ONLY" if ratio>=4 and same_cpu else "HOLD",
        serial_metrics=metrics(sr),parallel_metrics=metrics(pr),high_metrics_separate=metrics(hr),
        profiles_mixed=False,statistical_release_qualification="HOLD",production_release="HOLD",
        job_concurrency="HOLD",live_release_hold="PRESERVED",
        jobs=[{**j,"slot":s} for (m,s),j in sorted(js.items())])
    return result
if __name__=="__main__":
    root,out,plan_name,commit,run,attempt,bundle=sys.argv[1:]
    try:
        result=aggregate(Path(root),Path(out),plan_name,commit,run,attempt,bundle)
        print(json.dumps(result,indent=2,sort_keys=True))
    except Exception as e:
        print(json.dumps(dict(status="HOLD",reason=str(e),error_type=type(e).__name__,live_release_hold="PRESERVED"),indent=2))
        sys.exit(1)
