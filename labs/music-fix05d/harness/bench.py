"""Fresh-process actual HTTP POST and GET benchmark on the isolated PG18 LAB.

The setup process is separate from timed processes. No raised application quotas.
Baseline FIX05C is compared with FIX05D under the same hosted limits.
"""
import hashlib, json, os, resource, sys, time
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
assert tree in ("fix05c","fix05d") and mode in ("setup","export","download")
assert index in ("1","2","3")
assert connection.vendor=="postgresql" and settings.DATABASES["default"]["HOST"]=="postgres"
settings.VORNEQ_MUSIC_STUDIO_ENABLED=True
settings.DEBUG=False
connection.force_debug_cursor=False
user=get_user_model().objects.get_or_create(username="fix05d-bench")[0]
path=Path("/out")/f"bench-{tree}-{index}-identity.json"
def rss():return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
def cgroup_peak():
    for path in ("/sys/fs/cgroup/memory.peak","/sys/fs/cgroup/memory/memory.max_usage_in_bytes"):
        if Path(path).exists():return int(Path(path).read_text().strip())
    raise RuntimeError("cgroup peak memory unavailable")
def emit(**data):
    print(json.dumps({"tree":tree,"mode":mode,"sample":int(index),**data},sort_keys=True),flush=True)

if mode=="setup":
    base=fixture()
    raw=serialize.dumps(base)
    assert len(raw)==16682116 and hashlib.sha256(raw).hexdigest()==HISTORICAL
    del raw
    score=replace(base,provenance=Provenance("USER_AUTHORED",OwnerRef("user",f"user-{user.pk}")))
    project=s.create_project(user,"Streaming benchmark")
    row=s.save_score_version(user,project.pk,score)
    core=ScoreVersion(row.core_version_id,row.parent_version_id,score)
    # Independent canonical reference; do not generate expected digest by the new staging writer.
    raw=serialize.dumps(core)
    ident=dict(version_id=str(row.pk),project_id=str(project.pk),expected_sha256=hashlib.sha256(raw).hexdigest(),
               expected_bytes=len(raw),historical_sha256=HISTORICAL,historical_bytes=16682116,notes=100000,
               score_digest=row.digest,owner=user.pk,core_version_id=row.core_version_id)
    with path.open("x",encoding="utf-8") as f:json.dump(ident,f,sort_keys=True)
    emit(**ident,rss_bytes=rss(),cgroup_peak_bytes=cgroup_peak())
else:
    ident=json.loads(path.read_text(encoding="utf-8"))
    vid=ident["version_id"]
    assert ident["owner"]==user.pk
    with override_settings(ROOT_URLCONF=URLS):
        client=Client()
        client.force_login(user)
        expected_url=url("download",version_id=vid,kind="v2json")
        before=rss()
        if mode=="export":
            assert not MusicArtifact.objects.filter(version_id=vid).exists()
            t,c=time.perf_counter(),time.process_time()
            response=client.post(url("export",version_id=vid,kind="v2json"))
            wall,cpu=time.perf_counter()-t,time.process_time()-c
            assert response.status_code==302 and response["Location"]==expected_url
            response.close()
            peak=rss()
            row=MusicArtifact.objects.filter(version_id=vid,kind="v2json").defer("content").get()
            assert row.sha256==ident["expected_sha256"] and row.size==ident["expected_bytes"]
            emit(wall_s=wall,cpu_s=cpu,rss_before_bytes=before,rss_bytes=peak,cgroup_peak_bytes=cgroup_peak(),
                 digest=row.sha256,size=row.size,notes=100000)
        else:
            t,c=time.perf_counter(),time.process_time()
            response=client.get(expected_url)
            first=time.perf_counter()-t
            assert response.status_code==200 and response.streaming==(tree=="fix05d")
            h=hashlib.sha256();size=0;chunks=0;largest=0
            try:
                iterator=response.streaming_content if response.streaming else (response.content,)
                for chunk in iterator:
                    assert isinstance(chunk,bytes)
                    size+=len(chunk);chunks+=1;largest=max(largest,len(chunk));h.update(chunk)
                assert int(response["Content-Length"])==size==ident["expected_bytes"]
                assert response["X-VORNEQ-Export-SHA256"]==h.hexdigest()==ident["expected_sha256"]
                assert "no-store" in response["Cache-Control"]
                if tree=="fix05d":assert 1<chunks and largest<=65536
            finally:
                response.close()
            wall,cpu=time.perf_counter()-t,time.process_time()-c
            emit(wall_s=wall,cpu_s=cpu,prepare_s=first,rss_before_bytes=before,rss_bytes=rss(),
                 cgroup_peak_bytes=cgroup_peak(),digest=h.hexdigest(),size=size,notes=100000,
                 chunks=chunks,largest_chunk=largest,streaming=response.streaming)
