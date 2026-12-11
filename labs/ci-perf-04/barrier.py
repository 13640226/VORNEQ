"""Bounded fail-closed barrier for concurrently published GitHub Actions artifacts.

An incomplete list is retryable, never sufficient for admission. Metadata substitution,
duplicate IDs/names, malformed pages and expired/foreign artifacts are fatal.
"""
import re,time,urllib.error
SLOTS=tuple(range(1,9))
MAX_POLLS=120
MAX_SECONDS=600
POLL_SECONDS=5
def need(ok,msg):
    if not ok:raise ValueError(msg)
def names(phase,ident):
    need(phase in ("cal","static"),"barrier phase")
    return {f"perf04-{phase}-{s}-{ident['run']}-{ident['attempt']}" for s in SLOTS}
def metadata(x,ident,repo_id):
    w=x["workflow_run"]
    need(type(x["id"]) is int and x["id"]>0 and type(x["size_in_bytes"]) is int and x["size_in_bytes"]>0
         and isinstance(x["digest"],str) and re.fullmatch(r"sha256:[0-9a-f]{64}",x["digest"]),
         "invalid artifact metadata")
    need(x["expired"] is False and w["id"]==int(ident["run"]) and w["repository_id"]==repo_id
         and w["head_repository_id"]==repo_id and w["head_sha"]==ident["commit"]
         and w["head_branch"]=="test/ci-perf-04","barrier origin")
    return dict(name=x["name"],id=x["id"],digest=x["digest"],size_in_bytes=x["size_in_bytes"])
def page_state(page,expected,ident,repo_id):
    need(isinstance(page,dict) and type(page.get("total_count")) is int and isinstance(page.get("artifacts"),list),
         "malformed artifact page")
    a=page["artifacts"];total=page["total_count"]
    need(0<=total<=100 and len(a)<=100,"artifact page exceeds bounded inventory")
    need(all(isinstance(x,dict) and isinstance(x.get("name"),str) for x in a),"malformed artifact entry")
    selected=[metadata(x,ident,repo_id) for x in a if x["name"] in expected]
    need(len({x["name"] for x in selected})==len(selected),"duplicate barrier artifact name")
    need(len({x["id"] for x in selected})==len(selected),"duplicate barrier artifact ID")
    return total==len(a),sorted(selected,key=lambda x:x["name"])
def poll(phase,ident,repo_id,fetch,*,slot,timeout=MAX_SECONDS,max_polls=MAX_POLLS,
         monotonic=time.monotonic,sleep=time.sleep,clock_ns=time.time_ns,log=lambda msg:None):
    expected=names(phase,ident)
    need(type(slot) is int and slot in SLOTS,"barrier slot")
    need(type(max_polls) is int and 1<=max_polls<=MAX_POLLS and 0<timeout<=MAX_SECONDS,"barrier bounds")
    start=monotonic();previous=None;seen={};inconsistent=0;missing=0;transport=0
    for attempt in range(1,max_polls+1):
        if monotonic()-start>=timeout:break
        try:
            page=fetch()
        except urllib.error.HTTPError as e:
            if e.code not in (408,429) and not 500<=e.code<=599:raise
            transport+=1;previous=None;log("BARRIER_RETRY transport HTTP "+str(e.code))
        except (urllib.error.URLError,TimeoutError):
            transport+=1;previous=None;log("BARRIER_RETRY transport")
        else:
            consistent,selected=page_state(page,expected,ident,repo_id)
            # Even an inconsistent snapshot may not introduce an invalid or substituted
            # expected artifact. Temporary disappearance is allowed, but never admission.
            for x in selected:
                old=seen.get(x["name"])
                need(old is None or old==x,"barrier artifact substitution")
                need(not any(y["id"]==x["id"] and y["name"]!=x["name"] for y in seen.values()),"barrier ID substitution")
                seen[x["name"]]=x
            if not consistent:
                inconsistent+=1;previous=None;log("BARRIER_RETRY artifact page incomplete")
            elif {x["name"] for x in selected}!=expected:
                missing+=1;previous=None;log("BARRIER_RETRY roster incomplete")
            elif selected!=previous:
                previous=selected;log("BARRIER_CONFIRMATION_PENDING "+phase)
            else:
                if monotonic()-start>=timeout:break
                return dict(**ident,phase=phase,slot=slot,artifacts=selected,stable_snapshots=2,
                            polls=attempt,inconsistent_pages=inconsistent,incomplete_rosters=missing,
                            transport_retries=transport,elapsed_s=monotonic()-start,released_ns=clock_ns())
        remaining=timeout-(monotonic()-start)
        if attempt<max_polls and remaining>0:sleep(min(POLL_SECONDS,remaining))
    raise RuntimeError("HOLD_BARRIER_TIMEOUT")
def validate_receipt(r,phase,slot,ident):
    need(all(r[k]==v for k,v in ident.items()) and r["phase"]==phase and r["slot"]==slot,
         "barrier receipt identity")
    need(r["stable_snapshots"]==2 and type(r["polls"]) is int and 2<=r["polls"]<=MAX_POLLS,
         "barrier receipt poll count")
    counters=[r[k] for k in ("inconsistent_pages","incomplete_rosters","transport_retries")]
    need(all(type(v) is int and v>=0 for v in counters) and sum(counters)<=r["polls"]-2,"barrier receipt counters")
    need(type(r["elapsed_s"]) in (int,float) and 0<=r["elapsed_s"]<=MAX_SECONDS
         and type(r["released_ns"]) is int and r["released_ns"]>0,"barrier receipt timing")
    a=r["artifacts"]
    need(isinstance(a,list) and len(a)==8 and {x["name"] for x in a}==names(phase,ident)
         and a==sorted(a,key=lambda x:x["name"]),"barrier receipt roster")
    need(len({x["id"] for x in a})==8 and all(set(x)=={"name","id","digest","size_in_bytes"}
         and type(x["id"]) is int and x["id"]>0 and type(x["size_in_bytes"]) is int and x["size_in_bytes"]>0
         and re.fullmatch(r"sha256:[0-9a-f]{64}",x["digest"]) for x in a),"barrier receipt metadata")
    return a
