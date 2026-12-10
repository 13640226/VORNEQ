"""Validate complete paired benchmark evidence; no percentile or release claim."""
import json, statistics, sys
from pathlib import Path
out=Path(sys.argv[1]);rows={}
for tree in ("fix05c","fix05d"):
    records=[]
    for i in range(1,4):
        ident=json.loads((out/f"bench-{tree}-{i}-identity.json").read_text())
        assert ident["historical_bytes"]==16682116 and ident["historical_sha256"]=="4f70a82734a14359b0f0767f9fbf32e7bc182d34a4b6016000b0e158f6429e7d" and ident["notes"]==100000
        for mode in ("setup","export","download"):
            recs=[]
            for line in (out/f"bench-{tree}-{i}-{mode}.log").read_text().splitlines():
                if line.startswith("{"):
                    j=json.loads(line)
                    if j.get("mode")==mode:recs.append(j)
            assert len(recs)==1
            r=recs[0];assert r["tree"]==tree and r["sample"]==i
            if mode=="setup":
                assert all(r[k]==v for k,v in ident.items())
            else:
                assert r["digest"]==ident["expected_sha256"] and r["size"]==ident["expected_bytes"] and r["notes"]==100000
                assert r["wall_s"]>0 and r["cpu_s"]>0 and r["rss_bytes"]>0 and 0<r["cgroup_peak_bytes"]<=536870912
                if mode=="download":
                    assert r["streaming"]==(tree=="fix05d")
                    if tree=="fix05d":assert r["chunks"]>1 and r["largest_chunk"]<=65536
                records.append(r)
    rows[tree]=records
allrows=rows["fix05c"]+rows["fix05d"]
assert len(allrows)==12 and len({(r["digest"],r["size"]) for r in allrows})==1
def stats(v):return dict(n=len(v),min=min(v),median=statistics.median(v),max=max(v))
summary={}
for tree,records in rows.items():
    summary[tree]={}
    for mode in ("export","download"):
        rs=[r for r in records if r["mode"]==mode]
        assert len(rs)==3
        summary[tree][mode]={k:stats([r[k] for r in rs]) for k in ("wall_s","cpu_s","rss_bytes","cgroup_peak_bytes")}
print(json.dumps({"status":"COMPLETE_DIAGNOSTIC_ONLY","samples":12,"identical_artifact_sha256":allrows[0]["digest"],
                  "artifact_bytes":allrows[0]["size"],"metrics":summary,
                  "performance_qualification":"HOLD","live_release_hold":"PRESERVED"},indent=2,sort_keys=True))
