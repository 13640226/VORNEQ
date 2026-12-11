"""Independent raw-sample validation, nearest-rank P95/P99 per operation."""
import json, math, statistics, sys
from pathlib import Path
out=Path(sys.argv[1]);trees=("fix05e","fix05e-r1")
def record(name):
    rows=[]
    for line in (out/name).read_text().splitlines():
        if line.startswith("{"):
            j=json.loads(line)
            if "mode" in j:rows.append(j)
    assert len(rows)==1,name
    return rows[0]
def ident(group,i):
    x=json.loads((out/f"identity-{group}-{i}.json").read_text())
    assert x["notes"]==100000 and x["historical_bytes"]==16682116 and x["historical_sha256"]=="4f70a82734a14359b0f0767f9fbf32e7bc182d34a4b6016000b0e158f6429e7d"
    assert len({v["version"] for vv in x["versions"].values() for v in vv.values()})==6
    setup=record(f"bench-{group}-{i}-setup.log")
    assert setup["mode"]=="setup" and setup["tree"]=="fix05e" and all(setup[k]==v for k,v in x.items())
    cleanup=record(f"bench-{group}-{i}-cleanup.log")
    assert cleanup["mode"]=="cleanup" and cleanup["removed_synthetic_projects"]==6 and cleanup["remaining"]==0
    return x
def validate(r,x,t,g,i,temp,op,mode):
    assert (r["tree"],r["group"],r["sample"],r["temperature"],r["operation"],r["mode"])==(t,g,i,temp,op,mode)
    assert r["notes"]==100000 and r["warmup_count"]==int(temp=="warm")
    assert r["measured_version_id"]==x["versions"][t][temp]["version"]
    if temp=="warm":
        assert r["warmup_version_id"]==x["versions"][t]["prime"]["version"]!=r["measured_version_id"]
        w=r["warmup_result"]
        if op in ("read","chain"):
            assert w["core_version_id"]==x["core_version_id"] and w["score_digest"]==x["score_digest"]
        if op in ("export","download","chain"):
            assert w["digest"]==x["expected_sha256"] and w["size"]==x["expected_bytes"]
        if op in ("download","chain"):
            assert w["chunks"]>1 and 0<w["largest_chunk"]<=65536
    else:
        assert r["warmup_version_id"] is None and r["warmup_result"] is None
    assert 0<r["wall_s"] and 0<r["cpu_s"]
    assert 0<r["rss_before_bytes"]<=r["rss_peak_bytes"]<=536870912
    assert 0<r["cgroup_before_bytes"]<=r["cgroup_peak_bytes"]<=536870912
    if op in ("read","chain"):
        assert r["core_version_id"]==x["core_version_id"] and r["score_digest"]==x["score_digest"]
    if op in ("export","download","chain"):
        assert r["digest"]==x["expected_sha256"] and r["size"]==x["expected_bytes"]
    if op in ("download","chain"):
        assert r["chunks"]>1 and 0<r["largest_chunk"]<=65536
def stats(v):
    assert len(v)==60
    v=sorted(v)
    return dict(n=len(v),min=v[0],median=statistics.median(v),p95=v[math.ceil(.95*len(v))-1],p99=v[math.ceil(.99*len(v))-1],max=v[-1])
all_ident={(g,i):ident(g,i) for g in ("isolated","chain") for i in range(1,61)}
profile_ident=ident("chain",0)
metrics={};targets={};profiles={}
for t in trees:
    metrics[t]={}
    r=record(f"bench-chain-0-{t}-cold-chain-profile.log")
    validate(r,profile_ident,t,"chain",0,"cold","chain","profile")
    assert r["instrumented"] is True and r["profile"] and r["db"] and r["total_tottime"]>0
    assert math.isclose(sum(x["tottime"] for x in r["profile"]),r["total_tottime"],rel_tol=1e-10)
    profiles[t]={"functions":len(r["profile"]),"total_tottime":r["total_tottime"],"db":r["db"]}
    for temp in ("cold","warm"):
        metrics[t][temp]={}
        for op in ("read","export","download","chain"):
            group="chain" if op=="chain" else "isolated"
            rows=[]
            for i in range(1,61):
                r=record(f"bench-{group}-{i}-{t}-{temp}-{op}-sample.log")
                validate(r,all_ident[group,i],t,group,i,temp,op,"sample")
                assert "profile" not in r and "instrumented" not in r
                rows.append(r)
            metrics[t][temp][op]={k:stats([r[k] for r in rows]) for k in ("wall_s","cpu_s","rss_peak_bytes","cgroup_peak_bytes")}
for temp in ("cold","warm"):
    targets[temp]={}
    for op,m in metrics["fix05e-r1"][temp].items():
        targets[temp][op]={"p95_lt_2s":m["wall_s"]["p95"]<2,"p99_lt_2s":m["wall_s"]["p99"]<2,
            "max_rss_lt_256_mib":m["rss_peak_bytes"]["max"]<256*2**20,
            "max_cgroup_lt_256_mib":m["cgroup_peak_bytes"]["max"]<256*2**20}
print(json.dumps({"status":"COMPLETE_DIAGNOSTIC_ONLY","samples":960,"samples_per_tree_temperature_operation":60,
    "profile_runs":2,"paired_identity_groups":121,"metrics":metrics,"profiles":profiles,"targets":targets,
    "p95_p99_method":"nearest rank, n=60; p99 is observed maximum",
    "cold_scope":"fresh application container/process, DB cache not flushed",
    "warm_scope":"fresh container with one identical unmeasured operation on equivalent separate version",
    "memory_scope":"per-operation container/process high-water including same-operation warmup; chain measured separately",
    "performance_qualification":"HOLD","live_release_hold":"PRESERVED"},indent=2,sort_keys=True))
