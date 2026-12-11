"""Independent per-operation cold/warm containers; synthetic PG18 only.
Warm = one unmeasured identical operation on a separate equivalent version.
Warm high-water includes that operation's warm-up, never another operation.
Cold = fresh application process/container, not a cold PostgreSQL disk cache.
"""
import cProfile, hashlib, json, os, pstats, resource, sys, time
from collections import defaultdict
from dataclasses import replace
from pathlib import Path
root=os.environ.get("CI_PERF_APP_ROOT")
assert root in ("/src","/tmp/app") and os.getcwd()==root
sys.path.insert(0,root)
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
from apps.music_studio.models import MusicArtifact, MusicProject
from apps.music_studio.tests.test_music_studio_02a import URLS, url
from scripts.music_studio_benchmark import fixture,HISTORICAL

tree,group,idx,mode,temp,op=sys.argv[1:]
idx=int(idx)
TREES=("fix05e","fix05e-r1")
assert tree in TREES and group in ("isolated","chain")
assert 0<=idx<=60 and mode in ("setup","sample","profile","cleanup")
assert temp in ("cold","warm","none") and op in ("read","export","download","chain","none")
assert connection.vendor=="postgresql" and settings.DATABASES["default"]["HOST"]=="postgres"
assert django.get_version()=="5.2.19"
settings.VORNEQ_MUSIC_STUDIO_ENABLED=True
settings.DEBUG=False
connection.force_debug_cursor=False
username=f"fix05e-r1-{group}-{idx}"
path=Path("/out")/f"identity-{group}-{idx}.json"
def rss():return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
def cgroup_peak():
    for name in ("/sys/fs/cgroup/memory.peak","/sys/fs/cgroup/memory/memory.max_usage_in_bytes"):
        if Path(name).exists():return int(Path(name).read_text().strip())
    raise RuntimeError("cgroup peak memory unavailable")
def emit(**data):
    print(json.dumps({"tree":tree,"group":group,"sample":idx,"mode":mode,
                      "temperature":temp,"operation":op,"source_root":root,
                      "resource_profile":os.environ["CI_PERF_PROFILE"],**data},sort_keys=True),flush=True)

if mode=="setup":
    assert tree=="fix05e" and temp==op=="none"
    # Stable synthetic owner identity across separately initialized runners.
    owner_pk=100000+2*idx+int(group=="chain")
    user,created=get_user_model().objects.get_or_create(pk=owner_pk,defaults={"username":username})
    assert created and user.username==username and not MusicProject.objects.filter(owner=user).exists()
    base=fixture()
    raw=serialize.dumps(base)
    assert len(raw)==16682116 and hashlib.sha256(raw).hexdigest()==HISTORICAL
    del raw
    score=replace(base,provenance=Provenance("USER_AUTHORED",OwnerRef("user",f"user-{user.pk}")))
    del base
    versions={};ident=None
    for t in TREES:
        versions[t]={}
        for label in ("cold","warm","prime"):
            project=s.create_project(user,f"{t}-{label}")
            row=s.save_score_version(user,project.pk,score)
            if ident is None:
                core=ScoreVersion(row.core_version_id,row.parent_version_id,score)
                raw=serialize.dumps(core)
                ident=dict(owner=user.pk,core_version_id=row.core_version_id,score_digest=row.digest,
                    expected_sha256=hashlib.sha256(raw).hexdigest(),expected_bytes=len(raw),
                    historical_sha256=HISTORICAL,historical_bytes=16682116,notes=100000)
                del raw,core
            assert row.core_version_id==ident["core_version_id"] and row.digest==ident["score_digest"]
            versions[t][label]=dict(version=str(row.pk),project=str(project.pk))
            del row,project
    assert len({v["version"] for vv in versions.values() for v in vv.values()})==6
    ident["versions"]=versions
    with path.open("x",encoding="utf-8") as f:json.dump(ident,f,sort_keys=True)
    emit(**ident)
else:
    ident=json.loads(path.read_text(encoding="utf-8"))
    user=get_user_model().objects.get(username=username)
    assert user.pk==ident["owner"]
    if mode=="cleanup":
        assert tree=="fix05e" and temp==op=="none"
        projects={v["project"] for vv in ident["versions"].values() for v in vv.values()}
        assert {str(x) for x in MusicProject.objects.filter(owner=user).values_list("pk",flat=True)}==projects
        for pid in sorted(projects):s.delete_project(user,pid)
        assert not MusicProject.objects.filter(owner=user).exists()
        emit(removed_synthetic_projects=len(projects),remaining=0)
        sys.exit(0)
    assert (group=="chain")== (op=="chain")
    assert temp in ("cold","warm")
    assert (mode=="profile")== (idx==0)
    def read(vid):
        ver=s.read_score_version(user,vid)
        assert ver.version_id==ident["core_version_id"] and ver.parent_id is None
        assert len(ver.score.tracks)==16 and sum(len(x.events) for x in ver.score.tracks)==100000
        return dict(core_version_id=ver.version_id,score_digest=ident["score_digest"])
    def export(client,vid):
        assert not MusicArtifact.objects.filter(version_id=vid).exists()
        r=client.post(url("export",version_id=vid,kind="v2json"))
        try:
            assert r.status_code==302 and r["Location"]==url("download",version_id=vid,kind="v2json")
        finally:
            if not r.closed:r.close()
        row=MusicArtifact.objects.filter(version_id=vid,kind="v2json").defer("content").get()
        assert row.sha256==ident["expected_sha256"] and row.size==ident["expected_bytes"]
        return dict(digest=row.sha256,size=row.size)
    def download(client,vid):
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
    def operation(client,vid):
        if op=="read":return read(vid)
        if op=="export":return export(client,vid)
        if op=="download":return download(client,vid)
        r=read(vid);e=export(client,vid);d=download(client,vid)
        assert e["digest"]==d["digest"] and e["size"]==d["size"]
        return {**r,**d}
    with override_settings(ROOT_URLCONF=URLS):
        client=Client()
        client.force_login(user)
        prime=None
        if temp=="warm":
            prime=operation(client,ident["versions"][tree]["prime"]["version"])
        before=dict(rss_bytes=rss(),cgroup_bytes=cgroup_peak())
        vid=ident["versions"][tree][temp]["version"]
        db=defaultdict(lambda:{"calls":0,"wall_s":0.0})
        def execute(execute,sql,params,many,context):
            verb=sql.split(None,1)[0].upper() if isinstance(sql,str) and sql.strip() else "OTHER"
            if verb not in ("SELECT","INSERT","UPDATE","DELETE","SET","SAVEPOINT","RELEASE","ROLLBACK","BEGIN"):verb="OTHER"
            start=time.perf_counter()
            try:return execute(sql,params,many,context)
            finally:
                db[verb]["calls"]+=1
                db[verb]["wall_s"]+=time.perf_counter()-start
        t,c=time.perf_counter(),time.process_time()
        if mode=="profile":
            pr=cProfile.Profile()
            with connection.execute_wrapper(execute):
                data=pr.runcall(operation,client,vid)
        else:
            data=operation(client,vid)
        wall,cpu=time.perf_counter()-t,time.process_time()-c
        result=dict(**data,notes=100000,wall_s=wall,cpu_s=cpu,
                    rss_before_bytes=before["rss_bytes"],cgroup_before_bytes=before["cgroup_bytes"],
                    rss_peak_bytes=rss(),cgroup_peak_bytes=cgroup_peak(),warmup_count=int(temp=="warm"),
                    measured_version_id=vid,
                    warmup_version_id=ident["versions"][tree]["prime"]["version"] if temp=="warm" else None,
                    warmup_result=prime)
        if mode=="profile":
            prof=[]
            for (file,line,func),(cc,nc,tt,ct,_) in pstats.Stats(pr).stats.items():
                file=file.split("/apps/")[-1] if "/apps/" in file else file
                prof.append(dict(function=f"{file}:{line}({func})",calls=nc,tottime=tt,cumtime=ct))
            result.update(db=dict(db),profile=sorted(prof,key=lambda r:r["tottime"],reverse=True),
                          total_tottime=sum(x["tottime"] for x in prof),instrumented=True)
        emit(**result)
