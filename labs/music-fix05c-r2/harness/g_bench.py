"""Synthetic paired read benchmark; normal service limits, no instrumentation in timed reads."""
import cProfile, hashlib, json, os, pstats, resource, sys, time
from dataclasses import replace
sys.path.insert(0,"/tmp/app")
os.environ.setdefault("DJANGO_SETTINGS_MODULE","config.settings")
import django
django.setup()
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from apps.ai_core.music_core import serialize
from apps.ai_core.music_core.ownership import OwnerRef, Provenance
from apps.music_studio import services as s
from scripts.music_studio_benchmark import fixture,HISTORICAL
TREE,MODE=sys.argv[1:3]
assert TREE in ("fix05b","fix05c")
assert MODE in ("setup","cold","warm","profile")
settings.VORNEQ_MUSIC_STUDIO_ENABLED=True
# Do not retain large SQL strings in performance measurements.
settings.DEBUG=False
connection.force_debug_cursor=False
assert connection.vendor=="postgresql" and settings.DATABASES["default"]["HOST"]=="postgres"
user=get_user_model().objects.get_or_create(username="r2-bench")[0]
def emit(**k):
    k.update(tree=TREE,mode=MODE)
    with open(f"/out/g-{TREE}.jsonl","a",encoding="utf-8") as f:f.write(json.dumps(k,sort_keys=True)+"\n")
    print(json.dumps(k,sort_keys=True),flush=True)
def rss():
    with open("/proc/self/statm") as f:return int(f.read().split()[1])*os.sysconf("SC_PAGE_SIZE")
def peak():return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
def dbstat():
    with connection.cursor() as c:
        c.execute("select blks_read,blks_hit,tup_returned,tup_fetched from pg_stat_database where datname=current_database()")
        return c.fetchone()
def verify(vid,ver):
    assert len(ver.score.tracks)==16 and sum(len(x.events) for x in ver.score.tracks)==100000
    row=s.MusicScoreVersion.objects.only("score_json","digest","core_version_id","parent_version_id").get(pk=vid)
    raw=serialize.dumps(ver.score)
    assert raw==row.score_json.encode("utf-8")
    assert hashlib.sha256(raw).hexdigest()==row.digest
    assert ver.version_id==row.core_version_id and ver.parent_id==row.parent_version_id
    return row.digest,len(raw)
def one_read(vid):
    connection.queries_log.clear()
    d0=dbstat(); r0=rss(); p0=peak()
    t,c=time.perf_counter(),time.process_time()
    ver=s.read_score_version(user,vid)
    wall,cpu=time.perf_counter()-t,time.process_time()-c
    p1,r1=peak(),rss()
    d1=dbstat()
    digest,n=verify(vid,ver) # separate untimed equality check
    return dict(wall_s=wall,cpu_s=cpu,digest=digest,stored_bytes=n,notes=100000,
                rss_before_bytes=r0,rss_after_bytes=r1,process_peak_before_bytes=p0,
                process_peak_after_read_bytes=p1,process_peak_after_check_bytes=peak(),
                db_delta=dict(zip(("blks_read","blks_hit","tup_returned","tup_fetched"),[b-a for a,b in zip(d0,d1)])))
if MODE=="setup":
    base=fixture()
    raw=serialize.dumps(base)
    assert len(raw)==16682116 and hashlib.sha256(raw).hexdigest()==HISTORICAL
    del raw
    score=replace(base,provenance=Provenance("USER_AUTHORED",OwnerRef("user",f"user-{user.pk}")))
    project=s.create_project(user,f"r2-{TREE}")
    row=s.save_score_version(user,project.pk,score)
    with open(f"/out/g-{TREE}.version","x") as f:f.write(str(row.pk))
    emit(result="SETUP",historical_bytes=16682116,historical_sha256=HISTORICAL,
         stored_bytes=len(row.score_json.encode("utf-8")),digest=row.digest,
         normal_job_budget=s.max_job_memory_bytes())
else:
    vid=open(f"/out/g-{TREE}.version").read().strip()
    if MODE=="cold":
        emit(result="COLD",**one_read(vid))
    elif MODE=="warm":
        one_read(vid)
        for i in range(int(sys.argv[3])):emit(result="WARM",i=i+1,**one_read(vid))
    else:
        db_calls=[]
        def execute(execute,sql,params,many,context):
            start=time.perf_counter()
            try:return execute(sql,params,many,context)
            finally:db_calls.append(time.perf_counter()-start)
        pr=cProfile.Profile()
        with connection.execute_wrapper(execute):
            ver=pr.runcall(s.read_score_version,user,vid)
        digest,n=verify(vid,ver)
        rows=[]
        for (fn,ln,name),(cc,nc,tt,ct,_) in pstats.Stats(pr).stats.items():
            short=fn.split("/apps/")[-1] if "/apps/" in fn else fn.split("/")[-1]
            rows.append(dict(function=f"{short}:{ln}({name})",calls=nc,tottime=tt,cumtime=ct))
        emit(result="PROFILE",digest=digest,stored_bytes=n,db_execute_calls=len(db_calls),
             db_execute_s=sum(db_calls),top=sorted(rows,key=lambda x:x["tottime"],reverse=True)[:30],
             total_tottime=sum(x["tottime"] for x in rows))
