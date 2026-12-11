"""Independent test and completion gate for the synthetic FIX05D runner."""
import csv, json, re, sys
from pathlib import Path
D=("sqlite","pg18")
T=("fix05c","fix05d")
def need(ok,msg):
    if not ok:raise ValueError(msg)
def read(out,n):return (out/n).read_text(encoding="utf-8")
def obj(out,n):return json.loads(read(out,n))
def tests(out):
    rows=list(csv.DictReader((out/"test-status.csv").open()))
    need(len(rows)==4 and {(r["backend"],r["tree"]) for r in rows}=={(d,t) for d in D for t in T},"test phase inventory")
    result=[]
    positives={}
    for d in D:
        for t in T:
            tag=d+"-"+t
            need(next(r["exit"] for r in rows if (r["backend"],r["tree"])==(d,t))=="0","test phase exit "+tag)
            r=read(out,tag+"-runner.log")
            need(re.findall(r"^PREPARATION_COMPLETE$",r,re.M)==["PREPARATION_COMPLETE"] and re.findall(r"^E_RUN_COMPLETE rc=0$",r,re.M)==["E_RUN_COMPLETE rc=0"] and re.findall(r"^E_RUN_EXIT stage=complete code=0$",r,re.M)==["E_RUN_EXIT stage=complete code=0"],"runner markers "+tag)
            need(re.findall(r"^DJANGO_VERSION=(.*)$",r,re.M)==["5.2.19"],"Django version "+tag)
            wanted=[("integration",16,0),("studio",83,13 if d=="sqlite" else 5),("differential",5,0),("core",100,0)]
            if t=="fix05d":wanted.append(("streaming",18,0))
            counts={}
            for label,n,skip in wanted:
                need(re.findall(rf"^TEST_START {label}$",r,re.M)==[f"TEST_START {label}"] and re.findall(rf"^TEST_EXIT {label} (\d+)$",r,re.M)==["0"],"test exit "+tag+label)
                log=read(out,tag+"-"+label+".log")
                need(re.findall(r"^Ran (\d+) tests? in ",log,re.M)==[str(n)],"test count "+tag+label)
                ending="OK" if skip==0 else f"OK (skipped={skip})"
                need(re.findall(r"^OK(?: \([^)]*\))?$",log,re.M)==[ending] and not re.search(r"^(ERROR|FAIL): ",log,re.M),"test outcome "+tag+label)
                counts[label]={"tests":n,"passed":n-skip,"skipped":skip}
            obs=[json.loads(line) for line in read(out,tag+"-differential.jsonl").splitlines()]
            need(len(obs)==5 and {x["case"] for x in obs}=={"positive","surrogate","bytes","none","integer"},"differential inventory")
            for x in obs:
                need(x["tree"]==t and x["backend"]==d and x["unchanged"] is True,"differential identity")
                if x["case"]!="positive":
                    need(x["public"]["exception"]=="ValueError" and x["stored"]["exception"]=="IntegrityFailure" and x["stored"]["message"]=="stored score integrity check failed" and x["public"]["queries"]==x["stored"]["queries"]==0,"differential negative")
                else:
                    need(x["public"]["exception"] is None and x["stored"]["exception"] is None and x["public"]["digest"]==x["stored"]["digest"],"differential positive")
                    positives[d,t]=x["stored"]
            result.append({"backend":d,"tree":t,"counts":counts})
    for d in D:need(positives[d,"fix05c"]==positives[d,"fix05d"],"parent and candidate positive identity")
    return {"status":"PASS_TESTS_ONLY","phases":result,"targeted_streaming_tests":36}
def final(out):
    r=tests(out)
    need(r==obj(out,"test-gate.json"),"test gate readback")
    s=read(out,"status.log")
    for marker in ("EXACT_TREES_VERIFIED","RESOURCE_QUALIFICATION_PASS","FIX05D_TEST_GATE_PASS","FIX05D_BENCHMARK_COMPLETE","CLEANUP containers=[] networks=[]","CLEANUP_VERIFICATION_EXIT=0","FIX05D_RUN_END=0"):
        need(len(re.findall(re.escape(marker)+r"$",s,re.M))==1,"missing completion "+marker)
    for base in ("parent-trees","fix05d"):
        a,b=obj(out,"pre-"+base+".json"),obj(out,"post-"+base+".json")
        need(a.pop("phase")=="prepare" and b.pop("phase")=="post" and a==b,"pre/post integrity "+base)
        need(not read(out,"post-"+base+".err").strip(),"post verification errors "+base)
    bench=obj(out,"benchmark-summary.json")
    need(bench["status"]=="COMPLETE_DIAGNOSTIC_ONLY" and bench["samples"]==12,"benchmark evidence")
    r.update(status="PASS_FUNCTIONAL_STREAMING_LAB_PENDING_FINAL_MANIFEST",
             benchmark=bench,performance_qualification="HOLD",job_concurrency="HOLD",live_release_hold="PRESERVED")
    return r
if __name__=="__main__":
    try:
        mode,out=sys.argv[1],Path(sys.argv[2])
        need(mode in ("tests","final"),"mode")
        print(json.dumps(tests(out) if mode=="tests" else final(out),indent=2,sort_keys=True))
    except (OSError,ValueError,TypeError,KeyError,StopIteration,IndexError) as exc:
        print(json.dumps({"status":"HOLD","reason":str(exc),"performance_qualification":"HOLD","live_release_hold":"PRESERVED"},indent=2))
        sys.exit(1)
