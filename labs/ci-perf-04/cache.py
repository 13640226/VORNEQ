"""Verify the exact prior successful cache handoff, never execute a downloaded artifact."""
import json,os,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"ci-perf-03"))
import control
from lab import need,write
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"ci-perf-02"))
import cache_admission as previous
SOURCE_RUN=48722915817
SOURCE_COMMIT="1acf4dc603fe462595e61eb4d1e2a23716901c35"
SOURCE_ARTIFACT=16491311617
SOURCE_ZIP="3ef1300486e7166413c4b1bfcecbd4b72b2f126c1922e49151f0513e670c5f3c"
def artifact_root(path):
    # download-artifact's ID selector extracts into the exact artifact-name directory.
    path=Path(path);name="ci-perf02-deps-48722915817-1"
    need(path.is_dir() and not path.is_symlink() and {x.name for x in path.iterdir()}=={name},"download artifact scope")
    child=path/name
    need(child.is_dir() and not child.is_symlink(),"download artifact directory")
    return child
def metadata(r,a):
    need(r["id"]==SOURCE_RUN and r["run_attempt"]==1 and r["head_sha"]==SOURCE_COMMIT and r["head_branch"]=="test/ci-perf-02" and r["status"]=="completed" and r["conclusion"]=="success" and r["event"]=="push" and r["repository"]["id"]==control.REPO_ID and r["head_repository"]["full_name"]==control.REPO,"source run")
    w=a["workflow_run"]
    need(a["id"]==SOURCE_ARTIFACT and a["name"]=="ci-perf02-deps-48722915817-1" and a["expired"] is False and a["digest"]=="sha256:"+SOURCE_ZIP and a["size_in_bytes"]==72988487 and w["id"]==SOURCE_RUN and w["repository_id"]==control.REPO_ID and w["head_repository_id"]==control.REPO_ID and w["head_sha"]==SOURCE_COMMIT and w["head_branch"]=="test/ci-perf-02","source artifact")
    return dict(source_run=SOURCE_RUN,source_commit=SOURCE_COMMIT,source_artifact=SOURCE_ARTIFACT,source_zip_sha256=SOURCE_ZIP,source_status="SUCCESS")
if __name__=="__main__":
    mode,*args=sys.argv[1:]
    if mode=="metadata":
        write(args[0],metadata(control.api(f"/runs/{SOURCE_RUN}"),control.api(f"/artifacts/{SOURCE_ARTIFACT}")))
    elif mode=="verify":
        path,workspace,meta,out=args
        root=artifact_root(path)
        r=previous.verified_bundle(root)
        previous.check_current_locks(root,Path(workspace))
        m=json.loads(Path(meta).read_text())
        need(m==dict(source_run=SOURCE_RUN,source_commit=SOURCE_COMMIT,source_artifact=SOURCE_ARTIFACT,source_zip_sha256=SOURCE_ZIP,source_status="SUCCESS"),"source receipt")
        write(out,{**control.env_id(),**r,**m,"current_locks":"MATCH","dependency_reinstall":False,
            "cache_handoff_for_native_workers":True,"reason":"native workers independently admit this bundle and restore local dependency image offline"})
    else:raise ValueError("mode")
