"""Verify every expected artifact, re-evaluate all regression logs and paired pilot records."""
import csv,hashlib,json,math,os,re,shutil,statistics,subprocess,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import cache_admission,resource_policy,calibrate
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"ci-perf-01"))
import evidence,plan,samples
from evidence import need
REG=("sqlite-fix05e","sqlite-fix05e-r1","pg18-fix05e","pg18-fix05e-r1")
def expected_jobs():
    return {*(("regression",s) for s in REG),("fast","0"),("high","0"),
            *(("parallel",str(i)) for i in range(1,9))}
def identity_key(x):
    return {k:x[k] for k in ("owner","core_version_id","score_digest","expected_sha256","expected_bytes","historical_sha256","historical_bytes","notes")}
def timing(jobs,start,end):
    need(all(0<j[start]<j[end] for j in jobs),"invalid timing")
    return (max(j[end] for j in jobs)-min(j[start] for j in jobs))/1e9
def runtime(path,profile):
    text=path.read_text("utf-8")
    am,ac,*_=resource_policy.LIMITS[profile]
    mem,cpu=am*2**20,str(float(ac))
    marker=f"RUNTIME_LIMITS_VERIFIED profile={profile} memory={mem} additional_swap=0 cpu={cpu} pids=128 uid=1001"
    need(text.count(marker)==1,"runtime limits "+path.name)
    need(re.search(r"^DISPOSABLE_PG18_IDENTITY_VERIFIED vorneq vorneq 18\.7(?:[^\r\n]*) on on$",text,re.M),"database identity "+path.name)
def checked_job(root,mode,slot,plan_name,commit,run,attempt,bundle):
    receipt=evidence.final(root)
    j=json.loads((root/"job.json").read_text())
    need((j["mode"],j["slot"],j["plan"],j["commit"],j["run_id"],j["attempt"],j["bundle_sha"])==
         (mode,slot,plan_name,commit,run,attempt,bundle),"job identity mismatch")
    policy=json.loads((root/"resource-policy.json").read_text())
    need(policy==resource_policy.choose(mode,policy["host_cores"],policy["host_free_mib"]),"resource admission drift")
    profile=policy["profile"]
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
    need(b["origin_commit"]==cache_admission.ORIGIN_COMMIT and b["origin_run"]==cache_admission.ORIGIN_RUN and b["origin_artifact"]==cache_admission.ORIGIN_ARTIFACT and b["origin_zip_sha256"]==cache_admission.ZIP_SHA and b["reuse"]=="PINNED_CROSS_RUN","cross-run origin")
    j["receipt"]=receipt;j["bundle"]=b;j["policy"]=policy
    env=(root/"runner-environment.txt").read_text().splitlines()
    need(len(env)>=4 and env[0]=="x86_64" and int(env[1])==policy["host_cores"],"runner environment")
    j["cpu_model"]=env[2]
    pg=mode in ("parallel","high") or (mode=="regression" and slot.startswith("pg18-"))
    if pg:
        j["pg_id"]=(root/"pg-id.txt").read_text().strip()
        need(re.fullmatch(r"[0-9]+",j["pg_id"]),"PG cluster identifier")
        size,cpu=policy["pg_mib"]*2**20,policy["pg_cpu"]*10**9
        need(re.fullmatch(rf"true\|1\|(null|\{{\}})\|{size}\|{size}\|{cpu}",(root/"pg-isolation.txt").read_text().strip()),"PG isolation")
    else:
        need(not (root/"pg-id.txt").exists(),"unexpected PG")
    return j
def bench_job(root,j,ids):
    profile=j["profile"];app_root="/src"
    limit=j["policy"]["app_mib"]*2**20
    need(j["start_ns"]<=j["bench_start_ns"]<j["bench_end_ns"]<=j["end_ns"],"benchmark timing")
    expected=set();results={};identity={}
    if j["plan"]=="full" and j["mode"]=="parallel" and j["slot"]=="1":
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
def aggregate(root,out,cache_dir,plan_name,commit,run,attempt,bundle):
    need(out.is_dir() and plan_name=="full","missing output or wrong plan")
    need(bundle==cache_admission.ANCHOR,"wrong cache anchor")
    cache_manifest=evidence.final(cache_dir)
    admission=json.loads((cache_dir/"cache-receipt.json").read_text())
    need(admission["current_commit"]==commit and admission["current_run"]==run and admission["current_attempt"]==attempt
         and admission["manifest_sha256"]==bundle and admission["origin_artifact"]==cache_admission.ORIGIN_ARTIFACT
         and admission["origin_run"]==cache_admission.ORIGIN_RUN and admission["origin_commit"]==cache_admission.ORIGIN_COMMIT
         and admission["origin_zip_sha256"]==cache_admission.ZIP_SHA and admission["origin_status"]=="SUCCESS"
         and admission["current_locks"]=="MATCH" and admission["dependency_reinstall"] is False,"cache admission mismatch")
    shutil.copyfile(cache_dir/"cache-receipt.json",out/"cache-receipt.json")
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
    need(all(j["bundle"]==first for j in js.values()) and all(admission[k]==v for k,v in first.items()),"bundle identities differ")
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
    pr={};pi={};calibrations=[];hardware={};shard_metrics={}
    digest,checksum=calibrate.workload()
    for shard in range(1,9):
        key="parallel",str(shard)
        r,i=bench_job(paths[key],js[key],plan.partition(plan_name,shard))
        need(not (set(pr)&set(r)) and not (set(pi)&set(i)),"duplicate shard")
        pr.update(r);pi.update(i)
        shard_metrics[str(shard)]=metrics(r)
        root_shard=paths[key]
        text=(root_shard/"cpu-calibration.log").read_text()
        need(text.count("RUNTIME_LIMITS_VERIFIED profile=low memory=536870912 additional_swap=0 cpu=0.5 pids=128 uid=1001")==1
             and text.count("SQLITE_LAB")==1,"calibration isolation")
        records=[json.loads(line) for line in text.splitlines() if line.startswith("{")]
        need(len(records)==1,"calibration receipt")
        c=records[0]
        need(c["profile"]=="low" and c["algorithm"]=="sha256-128MiB-and-500000-u32-iterations"
             and [x["index"] for x in c["rounds"]]==[1,2,3],"calibration shape")
        need(all(x["digest"]==digest and x["checksum"]==checksum and 0<x["cpu_s"] and 0<x["wall_s"] for x in c["rounds"]),"calibration mismatch")
        model=js[key]["cpu_model"]
        calibrations.append(dict(slot=shard,cpu_model=model,rounds=c["rounds"],
                                 median_wall_s=statistics.median(x["wall_s"] for x in c["rounds"]),
                                 median_cpu_s=statistics.median(x["cpu_s"] for x in c["rounds"])))
        hardware.setdefault(model,[]).append(shard)
    need(set(pr)==plan.samples(ids) and len(pr)==960,"full sample coverage")
    need(set(pi)=={(g,i) for g in ("chain","isolated") for i in ids}|{("chain",0)},"fixture coverage")
    # The first eight groups have exactly the deterministic synthetic identity of the verified pilot.
    overlap=[[g,i,pi[g,i]] for g in ("chain","isolated") for i in range(1,9)]
    overlap_sha=hashlib.sha256(json.dumps(overlap,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    need(overlap_sha=="15e53413393730afafca9203ba00b859abd08f69b69547bc3a78cb303a6f33f5","pilot fixture identity changed")
    hr,hi=bench_job(paths["high","0"],js["high","0"],(1,))
    need(all(pi[k]==v for k,v in hi.items()),"adaptive high profile fixture identity")
    parallel=[js["parallel",str(i)] for i in range(1,9)]
    parallel_wall=timing(parallel,"start_ns","end_ns")
    parallel_bench=timing(parallel,"bench_start_ns","bench_end_ns")
    low=metrics(pr);high=metrics(hr)
    for t in plan.TREES:
        for temp in plan.TEMPS:
            for op in plan.OPS:
                need(low[t][temp][op]["wall_s"]["n"]==60,"percentile sample count")
    targets={}
    for temp in plan.TEMPS:
        targets[temp]={}
        for op,m in low["fix05e-r1"][temp].items():
            targets[temp][op]=dict(p95_lt_2s=m["wall_s"]["p95"]<2,p99_lt_2s=m["wall_s"]["p99"]<2,
                max_rss_lt_256_mib=m["rss_peak_bytes"]["max"]<256*2**20,
                max_cgroup_lt_256_mib=m["cgroup_peak_bytes"]["max"]<256*2**20)
    prior=json.loads(Path(__file__).with_name("parent-audit.json").read_text())
    need(prior["manifest_entries"]==922 and len(prior["archives"])==17
         and sum(x["files"] for x in prior["archives"])==922
         and prior["source_commit"]==cache_admission.ORIGIN_COMMIT
         and prior["pilot_identity_sha256"]==overlap_sha,"historical receipt")
    need(prior["historical_full"]["script_wall_s"]==12453 and prior["historical_full"]["sample_count"]==960,"historical full receipt")
    shutil.copyfile(Path(__file__).with_name("parent-audit.json"),out/"parent-audit.json")
    historical=12453.0
    grouped={}
    for model,slots in hardware.items():
        selected={k:v for k,v in pr.items() if (k[0]-1)%8+1 in slots}
        grouped[model]=dict(slots=slots,samples=len(selected),metrics=metrics(selected))
    result=dict(status="PASS_FULL_PARALLEL_LAB",plan=plan_name,regression_tests=total,regression=tests,fast_tests=37,
        full_parallel_samples=len(pr),cold_samples=sum(1 for k in pr if k[2]=="cold"),
        warm_samples=sum(1 for k in pr if k[2]=="warm"),high_samples=len(hr),distinct_pg_clusters=len(pg),
        parallel_profiles=2,identity_groups=len(pi),pilot_identity_groups=16,pilot_identity_sha256=overlap_sha,
        parallel_wall_s=parallel_wall,parallel_benchmark_s=parallel_bench,
        historical_full_script_s=historical,historical_observed_ratio=historical/parallel_wall,
        historical_comparison_scope="historical script versus current parallel runner makespan, not a matched hardware experiment; excludes shared cache/checkout/artifacts",
        historical_owner_identity="historical original owners differ; 100k fixture identical; first 8 groups match PERF-01 pilot identity",
        hardware_models=hardware,calibration=calibrations,same_cpu_model=len(hardware)==1,
        per_shard_metrics=shard_metrics,hardware_metrics_descriptive=grouped,
        target_4x_observed_historical=historical/parallel_wall>=4,target_4x_qualification="HOLD",
        low_metrics=low,adaptive_metrics_separate=high,adaptive_profile=js["high","0"]["profile"],
        low_performance_targets=targets,p95_p99_method="nearest rank n=60; p99 is observed maximum",
        cache_admission=admission,cache_manifest=cache_manifest,profiles_mixed=False,
        statistical_release_qualification="HOLD",production_release="HOLD",job_concurrency="HOLD",
        live_release_hold="PRESERVED",jobs=[{**j,"slot":s} for (m,s),j in sorted(js.items())])
    return result
if __name__=="__main__":
    root,out,cache_dir,plan_name,commit,run,attempt,bundle=sys.argv[1:]
    try:
        result=aggregate(Path(root),Path(out),Path(cache_dir),plan_name,commit,run,attempt,bundle)
        print(json.dumps(result,indent=2,sort_keys=True))
    except Exception as e:
        print(json.dumps(dict(status="HOLD",reason=str(e),error_type=type(e).__name__,live_release_hold="PRESERVED"),indent=2))
        sys.exit(1)
