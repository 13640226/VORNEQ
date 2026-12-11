"""Fail-closed evidence and cache integrity, independent of application code."""
import hashlib,json,re,sys
from pathlib import Path,PurePosixPath
HEX=re.compile(r"[0-9a-f]{64}")
BUNDLE_FILES={"LOCKS.sha256","python-pull.log","wheel-download.log","image-build.log","venv.tar.gz","packages.txt","identity.txt"}
LOCK_FILES={"requirements-ci.lock","requirements-file-intake.lock","requirements-worker.lock"}
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def inventory(root):
    need(root.is_dir() and not root.is_symlink(),"invalid evidence root")
    out=set()
    for p in root.rglob("*"):
        need(not p.is_symlink(),"symlink refused")
        if p.is_file():out.add(p.relative_to(root).as_posix())
        else:need(p.is_dir(),"special file refused")
    return out
def manifest(path):
    need(path.is_file() and not path.is_symlink(),"missing manifest")
    data={}
    for line in path.read_text("ascii").splitlines():
        h,n=line.split("  ",1);q=PurePosixPath(n)
        need(HEX.fullmatch(h) and n and n not in data and not q.is_absolute()
             and not any(x in (".","..") for x in q.parts)
             and "\\" not in n and q.as_posix()==n,"invalid manifest entry")
        data[n]=h
    need(bool(data),"empty manifest")
    return data
def verify(root,name,extras,expected=None):
    data=manifest(root/name)
    need(not(set(data)&set(extras)),"manifest self-reference")
    if expected is not None:need(set(data)==expected,"manifest scope")
    need(inventory(root)==set(data)|set(extras),"file inventory mismatch")
    for n,h in data.items():need(sha(root/n)==h,"digest mismatch "+n)
    return dict(files=len(data),manifest_sha256=sha(root/name))
def final(root):
    name="FINAL_SHA256SUMS.txt";v="FINAL_MANIFEST_VERIFICATION.txt"
    result=verify(root,name,{name,v})
    need((root/v).read_text("ascii").splitlines()==[
        f"VERIFIED {result['files']}/{result['files']}",
        f"MANIFEST_SHA256 {result['manifest_sha256']}"],"verification receipt mismatch")
    return result
def bundle(root,expected,commit,run,attempt,base):
    need(HEX.fullmatch(expected),"bundle digest missing")
    result=verify(root,"SHA256SUMS",{"SHA256SUMS"},BUNDLE_FILES)
    need(result["manifest_sha256"]==expected,"bundle anchor mismatch")
    ident=(root/"identity.txt").read_text("ascii").splitlines()
    need(len(ident)==5 and ident[:4]==[commit,run,attempt,base] and re.fullmatch(r"sha256:[0-9a-f]{64}",ident[4]),"bundle run identity")
    need(set(manifest(root/"LOCKS.sha256"))==LOCK_FILES,"lock scope")
    need(0<(root/"venv.tar.gz").stat().st_size<=268435456,"bundle size")
    return {**result,"source_image_id":ident[4],"dependency_sha256":sha(root/"venv.tar.gz"),
            "package_inventory_sha256":sha(root/"packages.txt"),"lock_manifest_sha256":sha(root/"LOCKS.sha256")}
if __name__=="__main__":
    mode,root,*args=sys.argv[1:]
    need(mode=="bundle","unknown command")
    print(json.dumps(bundle(Path(root),*args),sort_keys=True))
