"""Independent raw-sample validation, nearest-rank P95/P99 per operation."""
import json, math, statistics, sys
from pathlib import Path
trees=("fix05e","fix05e-r1")
def record(out,name):
    rows=[]
    for line in (out/name).read_text().splitlines():
        if line.startswith("{"):
            j=json.loads(line)
            if "mode" in j:rows.append(j)
    assert len(rows)==1,name
    return rows[0]
def ident(out,group,i):
    x=json.loads((out/f"identity-{group}-{i}.json").read_text())
    assert x["owner"]==100000+2*i+int(group=="chain")
    assert x["notes"]==100000 and x["historical_bytes"]==16682116 and x["historical_sha256"]=="4f70a82734a14359b0f0767f9fbf32e7bc182d34a4b6016000b0e158f6429e7d"
    assert len({v["version"] for vv in x["versions"].values() for v in vv.values()})==6
    setup=record(out,f"bench-{group}-{i}-setup.log")
    assert setup["mode"]=="setup" and setup["tree"]=="fix05e" and all(setup[k]==v for k,v in x.items())
    cleanup=record(out,f"bench-{group}-{i}-cleanup.log")
    assert cleanup["mode"]=="cleanup" and cleanup["removed_synthetic_projects"]==6 and cleanup["remaining"]==0
    return x
def validate(r,x,t,g,i,temp,op,mode,limit,root,profile):
    assert (r["tree"],r["group"],r["sample"],r["temperature"],r["operation"],r["mode"])==(t,g,i,temp,op,mode)
    assert r["notes"]==100000 and r["warmup_count"]==int(temp=="warm")
    assert r["source_root"]==root and r["resource_profile"]==profile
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
    assert 0<r["rss_before_bytes"]<=r["rss_peak_bytes"]<=limit
    assert 0<r["cgroup_before_bytes"]<=r["cgroup_peak_bytes"]<=limit
    if op in ("read","chain"):
        assert r["core_version_id"]==x["core_version_id"] and r["score_digest"]==x["score_digest"]
    if op in ("export","download","chain"):
        assert r["digest"]==x["expected_sha256"] and r["size"]==x["expected_bytes"]
    if op in ("download","chain"):
        assert r["chunks"]>1 and 0<r["largest_chunk"]<=65536
