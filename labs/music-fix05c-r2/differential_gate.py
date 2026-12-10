"""Independent, fail-closed candidate evidence gate. Parent HOLD stays recorded."""
import json, re, statistics, sys
from pathlib import Path
BACKENDS=("sqlite","pg18")
TREES=("fix05b","fix05c")
CASES={"positive","surrogate","bytes","none","integer"}
KNOWN={"test_invalid_unicode_rejected","test_non_text_inputs_rejected"}
METHODS=set("""test_disabled_studio_refuses_read test_failed_save_publishes_nothing
test_integrity_failure_is_consistent_and_generic test_invalid_digest_rejected
test_invalid_unicode_rejected test_non_text_inputs_rejected test_owner_mismatch_in_stored_score
test_ownership_isolation test_parent_chain_valid_third_version test_read_is_side_effect_free
test_size_and_decode_limits test_tampered_payload_rejected_even_with_matching_digest_of_tamper
test_unicode_roundtrip test_valid_read_exact_bytes_and_digest test_wrong_core_version_id_rejected
test_broken_or_missing_parent_rejected""".split())
# Actual inventory is read from the original suite; names below must match it.
def need(ok,why):
    if not ok: raise ValueError(why)
def read(out,name):return (out/name).read_text(encoding="utf-8")
def obj(out,name):return json.loads(read(out,name))
def lines(out,name):return [json.loads(x) for x in read(out,name).splitlines()]
def hex64(s):return type(s) is str and re.fullmatch(r"[a-f0-9]{64}",s) is not None
def check_observations(rows,db,tree):
    need(len(rows)==5 and {r["case"] for r in rows}==CASES,"observation inventory")
    for r in rows:
        need(r["backend"]==db and r["tree"]==tree and r["unchanged"] is True,"identity or DB changed")
        c=r["case"];p=r["public"];s=r["stored"]
        if c=="positive":
            need(p["exception"] is None and s["exception"] is None and hex64(p["digest"]) and p["digest"]==s["digest"] and s["bytes"]>0,"positive byte identity")
        else:
            need(p["exception"]=="ValueError" and p["message"]==("invalid canonical V2 score" if c=="surrogate" else "V2 canonical text required"),"public exception contract")
            need(p["queries"]==s["queries"]==0,"negative case touched database")
            if tree=="fix05c":
                need(s["exception"]=="IntegrityFailure" and s["message"]=="stored score integrity check failed","candidate normalization")
            else:
                expected="UnicodeEncodeError" if c=="surrogate" else "AttributeError"
                detail="surrogates not allowed" if c=="surrogate" else "has no attribute 'encode'"
                need(s["exception"]==expected and detail in s["message"],"parent defect not reproduced")
    return next(r["stored"] for r in rows if r["case"]=="positive")
def check_original(log,tree):
    need(re.findall(r"^Ran (\d+) tests? in ",log,re.M)==["16"],"original integration count")
    names=re.findall(r"(test_\w+) \(r2tests\.test_read_path\.ReadPathTests\.\1\) \.\.\.",log,re.M)
    need(len(names)==16 and set(names)==METHODS,"original integration inventory")
    if tree=="fix05c":
        need(re.search(r"^OK$",log,re.M) and not re.search(r"^(ERROR|FAIL): ",log,re.M),"candidate original integration")
    else:
        errors=re.findall(r"^ERROR: (test_\w+)",log,re.M)
        need(len(errors)==4 and set(errors)==KNOWN and re.search(r"^FAILED \(errors=4\)$",log,re.M) and not re.search(r"^FAIL: ",log,re.M),"parent original failures changed")
        need(len(re.findall(r"^UnicodeEncodeError: .*surrogates not allowed$",log,re.M))==1,"parent Unicode evidence")
        for typename in ("bytes","NoneType","int"):
            need(len(re.findall(r"^AttributeError: '"+typename+r"' object has no attribute 'encode'",log,re.M))==1,"parent non-text evidence "+typename)
def tests(out):
    gate=obj(out,"benchmark-gate.json")
    need(gate["benchmark"]=="DIAGNOSTIC_ONLY" and gate["qualification"]=="HOLD" and not gate["failures"],"original gate must preserve parent HOLD")
    need({x["phase"] for x in gate["known_parent_errors"]}=={d+"-fix05b" for d in BACKENDS},"parent gate inventory")
    phases=gate["phases"]
    need(len(phases)==4 and {(x["backend"],x["tree"]) for x in phases}=={(d,t) for d in BACKENDS for t in TREES},"phase inventory")
    observations=[]; positives={}
    for x in phases:
        d,t=x["backend"],x["tree"];tag=d+"-"+t
        need(x["preparation"]=="PASS" and x["exit"]==(1 if t=="fix05b" else 0),"phase result "+tag)
        for label,n,skip in (("core",94 if t=="fix05b" else 100,0),("studio",83,13 if d=="sqlite" else 5)):
            g=x["tests"][label]
            need(g["ran"]==n and g["exit"]==0 and g["skipped"]==skip and g["status"]=="PASS","regression "+tag+" "+label)
        g=x["tests"]["integration"]
        need(g["ran"]==16 and g["exit"]==(1 if t=="fix05b" else 0),"integration "+tag)
        check_original(read(out,tag+"-integration.log"),t)
        runner=read(out,tag+"-runner.log")
        need(re.findall(r"^TEST_EXIT differential (\d+)$",runner,re.M)==["0"] and re.findall(r"^TEST_START differential$",runner,re.M)==["TEST_START differential"],"differential exit "+tag)
        log=read(out,tag+"-differential.log")
        need(re.findall(r"^Ran (\d+) tests? in ",log,re.M)==["5"] and re.search(r"^OK$",log,re.M) and not re.search(r"^(ERROR|FAIL): ",log,re.M),"differential tests "+tag)
        rows=lines(out,tag+"-differential.jsonl")
        positives[d,t]=check_observations(rows,d,t)
        observations.extend(rows)
    for d in BACKENDS:
        need(positives[d,"fix05b"]==positives[d,"fix05c"],"positive equivalence "+d)
    return {"candidate_contract":"PASS_TESTS_PENDING_FINAL_EVIDENCE",
            "parent_contract":"HOLD_CONFIRMED","parent_original_errors":8,
            "original_integration_methods":64,"candidate_original_pass":32,"parent_original_pass":28,
            "differential_methods":20,"observations":observations,
            "overall_workflow":"HOLD_PARENT_FAILURE_PRESERVED","performance_qualification":"HOLD"}
def check_benchmark(out):
    s=obj(out,"benchmark-summary.json")
    setups=[]; total=0; profiles=0
    for t in TREES:
        rows=lines(out,"g-"+t+".jsonl")
        need(len(rows)==27 and all(r["tree"]==t for r in rows),"benchmark inventory")
        setup=[r for r in rows if r["result"]=="SETUP"]
        need(len(setup)==1 and setup[0]["historical_bytes"]==16682116 and setup[0]["historical_sha256"]=="4f70a82734a14359b0f0767f9fbf32e7bc182d34a4b6016000b0e158f6429e7d","historical fixture")
        q=setup[0];need(hex64(q["digest"]) and q["stored_bytes"]>0,"stored fixture")
        setups.append((q["digest"],q["stored_bytes"]))
        for mode,n in (("COLD",2),("WARM",3)):
            rr=[r for r in rows if r["result"]==mode]
            need(len(rr)==n+10,"sample count")
            total+=len(rr)
            for r in rr:
                need(r["notes"]==100000 and r["digest"]==q["digest"] and r["stored_bytes"]==q["stored_bytes"] and r["wall_s"]>0 and r["cpu_s"]>0,"sample identity")
            for label,subset in (("pilot",rr[:n]),("full",rr[n:])):
                metrics=s["trees"][t][mode.lower()+"_"+label]
                need(set(metrics)=={"wall_s","cpu_s","process_peak_after_read_bytes","process_peak_after_check_bytes"},"summary metrics")
                for k,v in metrics.items():
                    a=[r[k] for r in subset]
                    need(v=={"n":len(a),"min":min(a),"median":statistics.median(a),"max":max(a)},"summary recomputation")
        profile=[r for r in rows if r["result"]=="PROFILE"]
        need(len(profile)==1 and profile[0]["digest"]==q["digest"] and profile[0]["stored_bytes"]==q["stored_bytes"] and len(profile[0]["top"])==30 and profile[0]["total_tottime"]>0,"profiling evidence")
        profiles+=1
        raw=[]
        for path in out.glob("bench-*"+t+"*.log"):
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.startswith("{"):
                    try: record=json.loads(line)
                    except ValueError: continue
                    if "result" in record:raw.append(record)
        need(sorted(json.dumps(r,sort_keys=True) for r in raw)==sorted(json.dumps(r,sort_keys=True) for r in rows),"benchmark log correspondence")
    need(setups[0]==setups[1] and total==50 and profiles==2,"paired evidence")
    return {"samples":total,"profiles":profiles,"stored_identity":setups[0],"scope":"diagnostic only; no P95/P99 or full studio qualification"}
def final(out):
    result=tests(out)
    need(result==obj(out,"differential-test-gate.json"),"test gate readback")
    status=read(out,"status.log")
    for mark in ("FULL_SAMPLE_SET_COMPLETE","BENCHMARK_COMPLETE_NO_HISTORICAL_PERFORMANCE_PASS","CLEANUP containers=[] networks=[]","CLEANUP_VERIFICATION_EXIT=0","R2_RUN_END=1"):
        need(len(re.findall(re.escape(mark)+r"$",status,re.M))==1,"missing or duplicate "+mark)
    pre,post=obj(out,"pre-trees.json"),obj(out,"post-trees.json")
    need(pre.pop("phase")=="prepare" and post.pop("phase")=="post" and pre==post and pre["base"]=="923addbd876516a6a224545601aa03d350896477","pre/post tree verification")
    need(pre["fix05b"]=={"files":1664,"manifest_sha256":"b7b53ee0bea8e65ba24baab0acc4c5c7219afb86b2881daecc741b219d11fafb"} and pre["fix05c"]=={"files":1665,"manifest_sha256":"cb6fbc0d61f5bf3e9f9fd62046efe5c6dd07d84f549426835dbef783a9e6238b"},"candidate tree identity")
    need(not read(out,"post-trees.err").strip(),"post verification stderr")
    result["benchmark"]=check_benchmark(out)
    result["candidate_contract"]="PASS_FUNCTIONAL_READ_LAB_PENDING_FINAL_MANIFEST"
    result["parent_contract"]="HOLD_CONFIRMED"
    result["live_release_hold"]="PRESERVED"
    return result
if __name__=="__main__":
    try:
        mode,out=sys.argv[1],Path(sys.argv[2])
        need(mode in ("tests","final"),"mode")
        result=tests(out) if mode=="tests" else final(out)
        print(json.dumps(result,indent=2,sort_keys=True))
    except (OSError,ValueError,TypeError,KeyError,IndexError) as exc:
        print(json.dumps({"candidate_contract":"HOLD","parent_contract":"NOT_REQUALIFIED","performance_qualification":"HOLD","reason":str(exc)},indent=2))
        sys.exit(1)
