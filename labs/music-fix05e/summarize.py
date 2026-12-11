"""Independently recompute paired P95 from raw, uninstrumented chain samples."""
import json, math, statistics, sys
from pathlib import Path
out=Path(sys.argv[1])
trees=("fix05d","fix05e")
modes=("read","export","download","end_to_end")
def record(tree,i,mode):
    path=out/f"bench-{tree}-{i}-{mode}.log"
    records=[]
    for line in path.read_text().splitlines():
        if line.startswith("{"):
            j=json.loads(line)
            if j.get("mode")==mode:records.append(j)
    assert len(records)==1
    r=records[0]
    assert (r["tree"],r["sample"],r["mode"])==(tree,i,mode)
    return r
def stats(v):
    assert len(v)==20 and all(x>0 for x in v)
    v=sorted(v)
    return dict(n=len(v),min=v[0],median=statistics.median(v),p95=v[math.ceil(.95*len(v))-1],max=v[-1])
metrics={};identity={};profiles={}
for tree in trees:
    rows=[]
    for i in [21,*range(1,21)]:
        ident=json.loads((out/f"bench-{tree}-{i}-identity.json").read_text())
        assert ident["notes"]==100000 and ident["historical_bytes"]==16682116 and ident["historical_sha256"]=="4f70a82734a14359b0f0767f9fbf32e7bc182d34a4b6016000b0e158f6429e7d"
        setup=record(tree,i,"setup")
        assert all(setup[k]==v for k,v in ident.items())
        identity[tree,i]={k:v for k,v in ident.items() if k not in ("version_id","project_id")}
        r=record(tree,i,"profile" if i==21 else "sample")
        assert r["notes"]==100000 and r["digest"]==ident["expected_sha256"] and r["size"]==ident["expected_bytes"]
        assert r["chunks"]>1 and 0<r["largest_chunk"]<=65536
        assert set(r["metrics"])==set(modes)
        for m in r["metrics"].values():
            assert m["wall_s"]>0 and m["cpu_s"]>0
            assert 0<m["rss_highwater_bytes"]<=536870912 and 0<m["cgroup_highwater_bytes"]<=536870912
        if i==21:
            assert r["instrumented"] is True and r["total_tottime"]>0 and r["profile"] and r["db"]
            assert math.isclose(sum(x["tottime"] for x in r["profile"]),r["total_tottime"],rel_tol=1e-10)
            profiles[tree]={"functions":len(r["profile"]),"total_tottime":r["total_tottime"],"db":r["db"]}
        else:
            assert "profile" not in r and "instrumented" not in r
            rows.append((r,setup))
    metrics[tree]={}
    for mode in modes:
        metrics[tree][mode]={k:stats([r["metrics"][mode][k] for r,_ in rows]) for k in ("wall_s","cpu_s","rss_highwater_bytes","cgroup_highwater_bytes")}
    for mode in ("build","canonical","save"):
        metrics[tree]["setup_"+mode]={k:stats([r[mode][k] for _,r in rows]) for k in ("wall_s","cpu_s","rss_highwater_bytes","cgroup_highwater_bytes")}
for i in range(1,22):assert identity["fix05d",i]==identity["fix05e",i],"paired artifact identity"
target={}
for mode in modes:
    m=metrics["fix05e"][mode]
    target[mode]={"p95_lt_2s":m["wall_s"]["p95"]<2,
                  "max_rss_lt_256_mib":m["rss_highwater_bytes"]["max"]<256*2**20,
                  "max_cgroup_lt_256_mib":m["cgroup_highwater_bytes"]["max"]<256*2**20}
print(json.dumps({"status":"COMPLETE_DIAGNOSTIC_ONLY","paired_uninstrumented_chains":20,
    "total_uninstrumented_chains":40,"profile_runs":2,"paired_identity":21,
    "p95_method":"nearest rank, n=20 each; diagnostic, not statistical release qualification",
    "memory_scope":"process and application cgroup high-water cumulative within each chain",
    "end_to_end_scope":"persisted read + HTTP export + streamed HTTP download; separate build and save setup",
    "metrics":metrics,"profiles":profiles,"targets":target,"performance_qualification":"HOLD",
    "live_release_hold":"PRESERVED"},indent=2,sort_keys=True))
