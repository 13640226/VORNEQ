"""Pinned cross-run artifact admission. No mutable branch caches or live credentials."""
import json,os,re,subprocess,sys,urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"ci-perf-01"))
import evidence
from evidence import need
REPO="13640226/VORNEQ"; REPO_ID=1353191076
ORIGIN_RUN=48715697692; ORIGIN_ATTEMPT=1; ORIGIN_ARTIFACT=16487642038
ORIGIN_COMMIT="28bae6e07deed51312b335b20637b3fa3199bfcf"
ORIGIN_BRANCH="test/ci-perf-01"
ORIGIN_NAME="ci-perf-deps-48715697692-1"
ZIP_SHA="a35c0f4cb08ecea798beac5219756edd28450045f6008284aed717b14677226f"
ANCHOR="345910fc6cf40ae7f780c80e74574f5d20ea97ca88cea11f8c5fae499ea0a599"
BASE="python:3.14.3-bookworm@sha256:084a6aca614be8c886f856f671010adeb3658b1bf64b76bbcb81eeca28bf46e0"
def api_url(path):
    # The caller supplies only the allowlisted resource path; prefix Actions once.
    need(type(path) is str and re.fullmatch(r"/(?:runs/[1-9][0-9]*(?:/attempts/[1-9][0-9]*/jobs\?per_page=100)?|artifacts/[1-9][0-9]*)",path),"API path refused")
    return "https://api.github.com/repos/"+REPO+"/actions"+path
def api(path):
    req=urllib.request.Request(api_url(path),headers={
        "Authorization":"Bearer "+os.environ["GH_TOKEN"],"Accept":"application/vnd.github+json",
        "X-GitHub-Api-Version":"2022-11-28","User-Agent":"VORNEQ-CI-PERF-02"})
    # Do not forward the read-only token to redirected locations.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=30) as f:return json.load(f)
def admit_metadata(run,a):
    need(run["id"]==ORIGIN_RUN and run["run_attempt"]==ORIGIN_ATTEMPT and run["head_sha"]==ORIGIN_COMMIT
         and run["head_branch"]==ORIGIN_BRANCH and run["status"]=="completed" and run["conclusion"]=="success"
         and run["event"]=="push" and run["head_repository"]["full_name"]==REPO
         and run["repository"]["id"]==REPO_ID,"origin run identity")
    w=a["workflow_run"]
    need(a["id"]==ORIGIN_ARTIFACT and a["name"]==ORIGIN_NAME and a["expired"] is False
         and a["digest"]=="sha256:"+ZIP_SHA and a["size_in_bytes"]==72988487
         and w["id"]==ORIGIN_RUN and w["repository_id"]==REPO_ID and w["head_repository_id"]==REPO_ID
         and w["head_sha"]==ORIGIN_COMMIT and w["head_branch"]==ORIGIN_BRANCH,"origin artifact identity")
    return dict(origin_run=ORIGIN_RUN,origin_attempt=ORIGIN_ATTEMPT,origin_commit=ORIGIN_COMMIT,
                origin_artifact=ORIGIN_ARTIFACT,origin_zip_sha256=ZIP_SHA,origin_status="SUCCESS",
                artifact_size=a["size_in_bytes"],origin_created_at=a["created_at"])
def verified_bundle(root,anchor=ANCHOR):
    need(anchor==ANCHOR,"unapproved cache anchor")
    b=evidence.bundle(root,ANCHOR,ORIGIN_COMMIT,str(ORIGIN_RUN),str(ORIGIN_ATTEMPT),BASE)
    return {**b,"origin_commit":ORIGIN_COMMIT,"origin_run":ORIGIN_RUN,"origin_attempt":ORIGIN_ATTEMPT,
            "origin_artifact":ORIGIN_ARTIFACT,"origin_zip_sha256":ZIP_SHA,"reuse":"PINNED_CROSS_RUN"}
def check_current_locks(root,workspace):
    for name,digest in evidence.manifest(root/"LOCKS.sha256").items():
        need(evidence.sha(workspace/name)==digest,"current lock drift: "+name)
        raw=subprocess.check_output(["git","-C",str(workspace),"show",ORIGIN_COMMIT+":"+name])
        import hashlib
        need(hashlib.sha256(raw).hexdigest()==digest,"origin lock drift: "+name)
if __name__=="__main__":
    mode,*args=sys.argv[1:]
    if mode=="metadata":
        need(not args,"unexpected args")
        r=admit_metadata(api(f"/runs/{ORIGIN_RUN}"),api(f"/artifacts/{ORIGIN_ARTIFACT}"))
    elif mode=="worker":
        root,anchor=args;r=verified_bundle(Path(root),anchor)
    elif mode=="admit":
        root,workspace,metadata=args
        r=verified_bundle(Path(root))
        check_current_locks(Path(root),Path(workspace))
        meta=json.loads(Path(metadata).read_text())
        need(meta["origin_run"]==ORIGIN_RUN and meta["origin_artifact"]==ORIGIN_ARTIFACT and meta["origin_zip_sha256"]==ZIP_SHA and meta["origin_status"]=="SUCCESS","metadata receipt")
        r={**r,**meta,"current_commit":os.environ["GITHUB_SHA"],"current_run":os.environ["GITHUB_RUN_ID"],
            "current_attempt":os.environ["GITHUB_RUN_ATTEMPT"],"current_locks":"MATCH","dependency_reinstall":False}
    else:raise ValueError("unknown admission mode")
    print(json.dumps(r,indent=2,sort_keys=True))
