"""A narrowly scoped diagnostic-only benchmark gate; never waives a failed test."""
import csv,json,re,sys
from pathlib import Path
out=Path(sys.argv[1])
rows=list(csv.DictReader((out/"test-status.csv").open()))
assert {(r["backend"],r["tree"]) for r in rows}=={(db,t) for db in ("sqlite","pg18") for t in ("fix05b","fix05c")}
known={"test_invalid_unicode_rejected","test_non_text_inputs_rejected"}
findings=[]
for r in rows:
    db,t,rc=r["backend"],r["tree"],int(r["exit"])
    if t=="fix05c":
        assert rc==0,(db,t,rc)
        continue
    if rc==0:continue
    for label in ("studio","core"):
        text=(out/f"{db}-{t}-{label}.log").read_text("utf-8",errors="strict")
        assert re.search(r"^OK(?: \([^)]*\))?$",text,re.M),(db,label)
        assert not re.search(r"^(?:ERROR|FAIL): ",text,re.M)
        if label == "core":
            assert re.search(r"^Ran 94 tests? in ",text,re.M) and re.search(r"^OK$",text,re.M)
    text=(out/f"{db}-{t}-integration.log").read_text("utf-8",errors="strict")
    assert re.search(r"^Ran 16 tests? in ",text,re.M)
    assert not re.search(r"^FAIL: ",text,re.M)
    names=set(re.findall(r"^ERROR: (test_\w+)",text,re.M))
    assert names and names<=known,(db,names)
    assert re.search(r"^FAILED \(errors=\d+\)$",text,re.M)
    for name in ("test_valid_read_exact_bytes_and_digest","test_unicode_roundtrip","test_read_is_side_effect_free"):
        assert re.search(r"^"+name+r" .* \.\.\. ok$",text,re.M),name
    findings.append({"backend":db,"parent_errors":sorted(names)})
assert findings
print(json.dumps({"benchmark":"DIAGNOSTIC_ONLY","qualification":"HOLD","known_parent_errors":findings}))
