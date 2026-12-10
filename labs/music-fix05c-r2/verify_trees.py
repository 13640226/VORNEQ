"""Orchestrator only: reconstruct and verify exact candidate file inventories."""
from pathlib import Path, PurePosixPath
import hashlib, json, shutil, subprocess, sys
BASE="923addbd876516a6a224545601aa03d350896477"
EXPECTED={
 "fix05b":(1664,"b7b53ee0bea8e65ba24baab0acc4c5c7219afb86b2881daecc741b219d11fafb"),
 "fix05c":(1665,"cb6fbc0d61f5bf3e9f9fd62046efe5c6dd07d84f549426835dbef783a9e6238b"),
}
lab=Path(__file__).resolve().parent
repo=lab.parents[1]
dst=Path(sys.argv[2]).resolve()
phase=sys.argv[1]
assert phase in ("prepare","post")
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def inv(root):
    assert not any(p.is_symlink() for p in root.rglob("*")), "symlink refused"
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}
def verify(k):
    n,d=EXPECTED[k]
    mf=lab/(k+".sha256")
    assert sha(mf)==d
    data={}
    for line in mf.read_text("ascii").splitlines():
        h,p=line.split("  ",1); q=PurePosixPath(p)
        assert len(h)==64 and p not in data and not q.is_absolute() and ".." not in q.parts
        data[p]=h
    assert len(data)==n
    root=dst/k
    if phase=="prepare":
        root.mkdir(parents=True,exist_ok=False)
        a=subprocess.Popen(["git","-C",str(repo),"archive",BASE],stdout=subprocess.PIPE)
        try:
            subprocess.run(["tar","-xf","-","-C",str(root)],stdin=a.stdout,check=True)
        finally:
            a.stdout.close()
        assert a.wait()==0
        for overlay in (lab/"overlay/common",lab/"overlay"/k):
            for p in overlay.rglob("*"):
                if not p.is_file():continue
                assert not p.is_symlink()
                rel=p.relative_to(overlay)
                target=root/rel
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(p,target)
    actual=inv(root)
    assert actual==set(data),(k,sorted(actual-set(data)),sorted(set(data)-actual))
    for p,h in data.items():assert sha(root/p)==h,(k,p)
    return {"files":n,"manifest_sha256":d}
print(json.dumps({"phase":phase,"base":BASE,**{k:verify(k) for k in EXPECTED}},sort_keys=True))
