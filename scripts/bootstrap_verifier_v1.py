#!/usr/bin/env python3
"""Read-only, data-only GitHub PR static verifier. Never executes PR content."""
from __future__ import annotations
import argparse, ast, base64, hashlib, json, os, re, sys, urllib.request
from datetime import datetime, timezone

API="https://api.github.com"
MAX_FILE_BYTES=1_000_000
MAX_FILES=300
SHA_RE=re.compile(r"^[0-9a-f]{40}$")

def git_blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob "+str(len(data)).encode("ascii")+b"\0"+data).hexdigest()

def safe_repo(value: str) -> str:
    parts = value.split("/") if isinstance(value, str) else []
    if (len(parts) != 2 or any(part in ("", ".", "..") for part in parts)
            or not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", value)):
        raise ValueError("repository must be a safe owner/name")
    return value

def is_regular_blob_entry(entry: dict) -> bool:
    """Accept only ordinary Git files; reject links, submodules and unknown modes."""
    return (isinstance(entry, dict) and entry.get("type") == "blob"
            and entry.get("mode") in ("100644", "100755"))

class GitHubReadOnly:
    def __init__(self, repo: str, token: str|None=None):
        self.repo=safe_repo(repo); self.token=token
    def get(self, path: str):
        if not path.startswith("/"): raise ValueError("API path must be absolute")
        headers={"Accept":"application/vnd.github+json","X-GitHub-Api-Version":"2022-11-28","User-Agent":"VORNEQ-Bootstrap-Verifier/1.0"}
        if self.token: headers["Authorization"]="Bearer "+self.token
        req=urllib.request.Request(API+"/repos/"+self.repo+path,headers=headers,method="GET")
        with urllib.request.urlopen(req,timeout=25) as response:
            raw=response.read(8_000_001)
        if len(raw)>8_000_000: raise ValueError("API response exceeds 8 MB")
        return json.loads(raw.decode("utf-8"))
    def pr(self,n): return self.get(f"/pulls/{n}")
    def files(self,n):
        out=[]
        for page in range(1,5):
            batch=self.get(f"/pulls/{n}/files?per_page=100&page={page}")
            if not isinstance(batch,list): raise ValueError("invalid changed-files response")
            out.extend(batch)
            if len(batch)<100: return out
        raise ValueError("changed-file pagination exceeds 300")
    def tree(self,sha):
        if not SHA_RE.fullmatch(str(sha)): raise ValueError("invalid tree SHA")
        result=self.get(f"/git/trees/{sha}?recursive=1")
        if result.get("truncated"): raise ValueError("truncated Git tree")
        if not isinstance(result.get("tree"),list): raise ValueError("incomplete Git tree")
        return {x.get("path"):x for x in result["tree"] if isinstance(x,dict)}
    def blob(self,sha):
        if not SHA_RE.fullmatch(str(sha)): raise ValueError("invalid blob SHA")
        return self.get(f"/git/blobs/{sha}")

def analyze(path,data):
    if len(data)>MAX_FILE_BYTES:
        return [{"rule":"SIZE_LIMIT","status":"INDETERMINATE","detail":"over 1 MB"}]
    if data.startswith(b"version https://git-lfs.github.com/spec/v1"):
        return [{"rule":"LFS","status":"INDETERMINATE","detail":"LFS object not fetched"}]
    try: source=data.decode("utf-8")
    except UnicodeDecodeError:
        return [{"rule":"UTF8","status":"INDETERMINATE","detail":"binary/non-UTF8"}]
    ext=path.rsplit(".",1)[-1].lower() if "." in path else ""
    if ext=="py":
        try: ast.parse(source,filename=path,mode="exec")
        except (SyntaxError,ValueError) as e:
            return [{"rule":"PYTHON_AST_PARSE","status":"FAIL","detail":f"{type(e).__name__}: {e}"}]
        return [{"rule":"PYTHON_AST_PARSE","status":"PASS","detail":"parse only; no import/exec"}]
    if ext in ("yml","yaml"):
        try:
            import yaml
            yaml.safe_load(source)
            return [{"rule":"YAML_SAFE_PARSE","status":"PASS","detail":"SafeLoader parse only"}]
        except ImportError:
            return [{"rule":"YAML_SAFE_PARSE","status":"INDETERMINATE","detail":"PyYAML unavailable"}]
        except Exception as e:
            return [{"rule":"YAML_SAFE_PARSE","status":"FAIL","detail":f"{type(e).__name__}: {e}"}]
    return [{"rule":"UTF8_TEXT","status":"PASS","detail":"encoding only; semantic checks not defined"}]

def verify(repo,pr_number,token=None):
    gh=GitHubReadOnly(repo,token); started=datetime.now(timezone.utc).isoformat()
    before=gh.pr(pr_number); head=(before.get("head") or {}).get("sha"); base=(before.get("base") or {}).get("sha")
    if before.get("state")!="open" or not SHA_RE.fullmatch(str(head)) or not SHA_RE.fullmatch(str(base)):
        raise ValueError("PR identity/state rejected")
    if (before.get("head",{}).get("repo") or {}).get("full_name")!=repo or (before.get("base",{}).get("repo") or {}).get("full_name")!=repo:
        raise ValueError("fork PRs rejected in V1")
    commit=gh.get(f"/git/commits/{head}"); tree_sha=(commit.get("tree") or {}).get("sha"); tree=gh.tree(tree_sha)
    changed=gh.files(pr_number)
    if len(changed)>MAX_FILES: raise ValueError("too many changed files")
    results=[]
    for item in changed:
        path=item.get("filename"); sha=item.get("sha")
        if not isinstance(path,str) or path.startswith("/") or ".." in path.split("/"):
            raise ValueError("unsafe path")
        entry=tree.get(path)
        if not entry or entry.get("sha")!=sha: raise ValueError("tree/PR identity mismatch: "+path)
        if not is_regular_blob_entry(entry):
            results.append({"path":path,"status":"INDETERMINATE","reason":"non-regular, symlink, submodule or unknown Git mode"})
            continue
        blob=gh.blob(sha)
        if blob.get("encoding")!="base64" or not isinstance(blob.get("content"),str):
            raise ValueError("blob content unavailable: "+path)
        raw=base64.b64decode(blob["content"])
        actual=git_blob_sha(raw)
        if actual!=sha: raise ValueError("Git blob SHA mismatch: "+path)
        checks=analyze(path,raw); states={c["status"] for c in checks}
        status="FAIL" if "FAIL" in states else ("INDETERMINATE" if "INDETERMINATE" in states else "STATIC_ONLY")
        results.append({"path":path,"status":status,"mode":entry.get("mode"),"blob_sha":sha,"verified_git_blob_sha":actual,"sha256":hashlib.sha256(raw).hexdigest(),"size_bytes":len(raw),"checks":checks})
    after=gh.pr(pr_number)
    stale=(head!=(after.get("head") or {}).get("sha") or base!=(after.get("base") or {}).get("sha"))
    classification="STALE_INPUT" if stale else ("STATIC_CHECK_FAILED" if any(x["status"]=="FAIL" for x in results) else ("STATIC_CHECK_INDETERMINATE" if any(x["status"]=="INDETERMINATE" for x in results) else "BOOTSTRAP_STATIC_ONLY_NOT_VERIFIED"))
    return {"manifest_version":"1.0","verifier":{"name":"VORNEQ Bootstrap Verifier","version":"1.0","execution_model":"trusted_external_read_only_data_only"},"repository":repo,"pull_request":pr_number,"source":{"head_sha":head,"base_sha":base,"tree_sha":tree_sha},"timing":{"started_at":started,"finished_at":datetime.now(timezone.utc).isoformat()},"execution":{"github_method":"GET_ONLY","candidate_code_executed":False,"candidate_actions_executed":False,"candidate_tests_executed":False,"candidate_files_checked_out":False},"files":results,"limitations":["Static parsing does not prove runtime behavior.","Ruleset/App identity, stale-success, DB ACL, durability and restore are not proven.","No PR-controlled code, workflow, action, test, package or build was executed.","No GitHub status or repository write is performed."],"final_classification":classification}

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__); p.add_argument("--repo",required=True); p.add_argument("--pr",required=True,type=int); p.add_argument("--output",required=True); a=p.parse_args(argv)
    if a.pr<=0: p.error("--pr must be positive")
    try:
        m=verify(a.repo,a.pr,os.environ.get("GITHUB_TOKEN"))
        canonical=json.dumps(m,sort_keys=True,separators=(",",":")).encode()
        m["manifest_sha256"]=hashlib.sha256(canonical).hexdigest()
        with open(a.output,"x",encoding="utf-8") as f: json.dump(m,f,indent=2,sort_keys=True); f.write("\n")
        print(json.dumps({"classification":m["final_classification"],"manifest":a.output,"files":len(m["files"]),"manifest_sha256":m["manifest_sha256"]}))
        return 0 if m["final_classification"]=="BOOTSTRAP_STATIC_ONLY_NOT_VERIFIED" else 2
    except Exception as e:
        print(f"FAIL_CLOSED: {type(e).__name__}: {e}",file=sys.stderr); return 2
if __name__=="__main__": raise SystemExit(main())
