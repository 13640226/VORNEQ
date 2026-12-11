"""Fresh process paired synthetic 100k actual read -> POST -> streamed GET.
Setup and profiling are separate processes; never include profiling in timed samples."""
import cProfile, hashlib, json, os, pstats, resource, sys, time
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
sys.path.insert(0,"/tmp/app")
os.environ.setdefault("DJANGO_SETTINGS_MODULE","config.settings")
import django
django.setup()
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import Client, override_settings
from apps.ai_core.music_core import serialize
from apps.ai_core.music_core.ownership import OwnerRef, Provenance
from apps.ai_core.music_core.score import ScoreVersion
from apps.music_studio import services as s
from apps.music_studio.models import MusicArtifact
from apps.music_studio.tests.test_music_studio_02a import URLS, url
from scripts.music_studio_benchmark import fixture,HISTORICAL

tree,mode,index=sys.argv[1:]
index=int(index)
assert tree in ("fix05d","fix05e") and mode in ("setup","sample","profile")
assert 1<=index<=21 and (mode!="profile" or index==21) and (mode!="sample" or index<=20)
assert connection.vendor=="postgresql" and settings.DATABASES["default"]["HOST"]=="postgres"
assert django.get_version()=="5.2.19"
settings.VORNEQ_MUSIC_STUDIO_ENABLED=True
settings.DEBUG=False
connection.force_debug_cursor=False
user=get_user_model().objects.get_or_create(username=f"fix05e-bench-{index}")[0]
path=Path("/out")/f"bench-{tree}-{index}-identity.json"
def rss():return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
def cgroup_peak():
    for name in ("/sys/fs/cgroup/memory.peak","/sys/fs/cgroup/memory/memory.max_usage_in_bytes"):
        if Path(name).exists():return int(Path(name).read_text().strip())
    raise RuntimeError("cgroup peak memory unavailable")
def emit(**data):
    print(json.dumps({"tree":tree,"mode":mode,"sample":index,**data},sort_keys=True),flush=True)
def timed(fn):
    t,c=time.perf_counter(),time.process_time()
    result=fn()
    return result,{"wall_s":time.perf_counter()-t,"cpu_s":time.process_time()-c,
                   "rss_highwater_bytes":rss(),"cgroup_highwater_bytes":cgroup_peak()}

if mode=="setup":
    def build():
        base=fixture()
        return base
    base,build_metrics=timed(build)
    raw,codec_metrics=timed(lambda:serialize.dumps(base))
    assert len(raw)==16682116 and hashlib.sha256(raw).hexdigest()==HISTORICAL
    del raw
    score=replace(base,provenance=Provenance("USER_AUTHORED",OwnerRef("user",f"user-{user.pk}")))
    del base
    project=s.create_project(user,"Performance synthetic")
    row,save_metrics=timed(lambda:s.save_score_version(user,project.pk,score))
    core=ScoreVersion(row.core_version_id,row.parent_version_id,score)
    raw=serialize.dumps(core)
    ident=dict(version_id=str(row.pk),project_id=str(project.pk),expected_sha256=hashlib.sha256(raw).hexdigest(),
               expected_bytes=len(raw),historical_sha256=HISTORICAL,historical_bytes=16682116,notes=100000,
               score_digest=row.digest,owner=user.pk,core_version_id=row.core_version_id)
    with path.open("x",encoding="utf-8") as f:json.dump(ident,f,sort_keys=True)
    emit(**ident,build=build_metrics,canonical=codec_metrics,save=save_metrics)
else:
    ident=json.loads(path.read_text(encoding="utf-8"))
    vid=ident["version_id"]
    assert ident["owner"]==user.pk and not MusicArtifact.objects.filter(version_id=vid).exists()
    def chain(client):
        def read():
            ver=s.read_score_version(user,vid)
            assert ver.version_id==ident["core_version_id"] and ver.parent_id is None
            assert len(ver.score.tracks)==16 and sum(len(x.events) for x in ver.score.tracks)==100000
        def export():
            r=client.post(url("export",version_id=vid,kind="v2json"))
            try:
                assert r.status_code==302 and r["Location"]==url("download",version_id=vid,kind="v2json")
            finally:
                if not r.closed:r.close()
        def download():
            response=client.get(url("download",version_id=vid,kind="v2json"))
            h=hashlib.sha256();size=0;chunks=0;largest=0
            try:
                assert response.status_code==200 and response.streaming
                for chunk in response.streaming_content:
                    assert type(chunk) is bytes
                    size+=len(chunk);chunks+=1;largest=max(largest,len(chunk));h.update(chunk)
                assert int(response["Content-Length"])==size==ident["expected_bytes"]
                assert response["X-VORNEQ-Export-SHA256"]==h.hexdigest()==ident["expected_sha256"]
                assert "no-store" in response["Cache-Control"]
                assert 1<chunks and largest<=65536
            finally:
                if not response.closed:response.close()
            assert response.closed
            return dict(digest=h.hexdigest(),size=size,chunks=chunks,largest_chunk=largest)
        start=time.perf_counter();cpu_start=time.process_time()
        _,r=timed(read)
        _,e=timed(export)
        payload,d=timed(download)
        total=dict(wall_s=time.perf_counter()-start,cpu_s=time.process_time()-cpu_start,
                   rss_highwater_bytes=rss(),cgroup_highwater_bytes=cgroup_peak())
        row=MusicArtifact.objects.filter(version_id=vid,kind="v2json").defer("content").get()
        assert row.sha256==ident["expected_sha256"] and row.size==ident["expected_bytes"]
        return dict(**payload,notes=100000,metrics=dict(read=r,export=e,download=d,end_to_end=total))
    with override_settings(ROOT_URLCONF=URLS):
        client=Client()
        client.force_login(user)
        if mode=="sample":
            emit(**chain(client))
        else:
            db=defaultdict(lambda:{"calls":0,"wall_s":0.0})
            def execute(execute,sql,params,many,context):
                verb=sql.split(None,1)[0].upper() if isinstance(sql,str) and sql.strip() else "OTHER"
                if verb not in ("SELECT","INSERT","UPDATE","DELETE","SET","SAVEPOINT","RELEASE","ROLLBACK","BEGIN"):verb="OTHER"
                start=time.perf_counter()
                try:return execute(sql,params,many,context)
                finally:
                    db[verb]["calls"]+=1
                    db[verb]["wall_s"]+=time.perf_counter()-start
            pr=cProfile.Profile()
            with connection.execute_wrapper(execute):
                data=pr.runcall(chain,client)
            prof=[]
            for (file,line,func),(cc,nc,tt,ct,_) in pstats.Stats(pr).stats.items():
                file=file.split("/apps/")[-1] if "/apps/" in file else file
                prof.append(dict(function=f"{file}:{line}({func})",calls=nc,tottime=tt,cumtime=ct))
            emit(**data,db=dict(db),profile=sorted(prof,key=lambda r:r["tottime"],reverse=True),
                 total_tottime=sum(x["tottime"] for x in prof),instrumented=True)
