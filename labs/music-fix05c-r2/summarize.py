"""Summarize paired synthetic samples, without unsupported percentile qualification."""
from pathlib import Path
import json,statistics,sys
out=Path(sys.argv[1]); rows={}
for t in ("fix05b","fix05c"):
    data=[json.loads(line) for line in (out/f"g-{t}.jsonl").read_text().splitlines()]
    setup=[x for x in data if x["result"]=="SETUP"]
    assert len(setup)==1 and setup[0]["historical_bytes"]==16682116
    assert setup[0]["historical_sha256"]=="4f70a82734a14359b0f0767f9fbf32e7bc182d34a4b6016000b0e158f6429e7d"
    for r in data:
        if r["result"] in ("COLD","WARM"):
            assert r["digest"]==setup[0]["digest"] and r["stored_bytes"]==setup[0]["stored_bytes"] and r["notes"]==100000
    rows[t]=data
assert rows["fix05b"][0]["digest"]==rows["fix05c"][0]["digest"]
assert rows["fix05b"][0]["stored_bytes"]==rows["fix05c"][0]["stored_bytes"]
def stats(v):return {"n":len(v),"min":min(v),"median":statistics.median(v),"max":max(v)}
result={"scope":"new hosted environment; fresh-process cold, warm within process; high-water RSS is cumulative; no historical P95/P99 qualification","trees":{}}
for t,data in rows.items():
    result["trees"][t]={}
    for mode,n in (("COLD",2),("WARM",3)):
        samples=[x for x in data if x["result"]==mode]
        assert len(samples) in (n,n+10),(t,mode,len(samples))
        for label,subset in (("pilot",samples[:n]),("full",samples[n:])):
            if not subset:continue
            result["trees"][t][f"{mode.lower()}_{label}"]={k:stats([x[k] for x in subset]) for k in ("wall_s","cpu_s","process_peak_after_read_bytes","process_peak_after_check_bytes")}
print(json.dumps(result,indent=2))
