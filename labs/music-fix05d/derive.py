"""Copy the verified FIX05C tree and apply exactly the declared FIX05D overlay."""
import hashlib, json, shutil, subprocess, sys
from pathlib import Path, PurePosixPath
LAB=Path(__file__).resolve().parent
PARENT=LAB.parent/"music-fix05c-r2"
root=Path(sys.argv[2]).resolve()
mode=sys.argv[1]
assert mode in ("prepare","post")
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def inv(p):
    assert not any(x.is_symlink() for x in p.rglob("*")), "symlink refused"
    return {x.relative_to(p).as_posix() for x in p.rglob("*") if x.is_file()}
def manifest(p):
    out={}
    for line in p.read_text("ascii").splitlines():
        h,n=line.split("  ",1);q=PurePosixPath(n)
        assert len(h)==64 and n not in out and not q.is_absolute() and ".." not in q.parts
        out[n]=h
    return out
parent=PARENT/"fix05c.sha256"
assert sha(parent)=="cb6fbc0d61f5bf3e9f9fd62046efe5c6dd07d84f549426835dbef783a9e6238b"
pm=manifest(parent)
assert len(pm)==1665
assert sha(LAB/"fix05d.sha256")=="e432dfe8b78d2b7fa5b5fc177dd1e1e36e83915ff4db6079e9621549b104eb78"
expected=manifest(LAB/"fix05d.sha256")
historical=subprocess.check_output(["git","-C",str(LAB.parents[1]),"show",
    "10abf89439e1cd89d58b6d3d8776d8af9eb7d44b:labs/music-fix05d/fix05d.sha256"])
assert hashlib.sha256(historical).hexdigest()=="afa8ab2f7873507bc4ca618e6a77bbcfac19c8e1c8e964ec34ae6ff0f6f6e46a"
prior={n:h for h,n in (line.split("  ",1) for line in historical.decode("ascii").splitlines())}
assert len(prior)==1666 and set(prior)==set(expected)
assert {n for n in prior if prior[n]!=expected[n]}=={"apps/music_studio/tests/test_music_studio_02a.py"}

overlay=LAB/"overlay"
changes={"apps/music_studio/services.py","apps/music_studio/views.py",
         "apps/music_studio/streaming.py","apps/music_studio/tests/test_music_studio_02a.py"}
assert inv(overlay)==changes
assert set(expected)==set(pm)|changes and len(expected)==1666
assert {p for p in expected if pm.get(p)!=expected[p]}==changes
for p in changes:assert sha(overlay/p)==expected[p]
src,dst=root/"fix05c",root/"fix05d"
assert inv(src)==set(pm) and all(sha(src/p)==h for p,h in pm.items())
if mode=="prepare":
    shutil.copytree(src,dst)
    for p in changes:shutil.copyfile(overlay/p,dst/p)
assert inv(dst)==set(expected) and all(sha(dst/p)==h for p,h in expected.items())
print(json.dumps({"phase":mode,"parent_files":len(pm),"candidate_files":len(expected),
                  "parent_manifest_sha256":sha(parent),"candidate_manifest_sha256":sha(LAB/"fix05d.sha256"),
                  "changed":sorted(changes)},sort_keys=True))
