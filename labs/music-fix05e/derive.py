"""Reconstruct FIX05E from exact R1 bytes; preserve both parent trees."""
import hashlib, json, shutil, sys
from pathlib import Path, PurePosixPath
LAB=Path(__file__).resolve().parent
PARENT=LAB.parent/"music-fix05d"
mode,root,out=sys.argv[1:]
assert mode in ("prepare","post")
root,out=Path(root),Path(out)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def inv(p):
    assert not any(x.is_symlink() for x in p.rglob("*")), "symlink refused"
    return {x.relative_to(p).as_posix() for x in p.rglob("*") if x.is_file()}
parent=PARENT/"fix05d.sha256"
assert sha(parent)=="e432dfe8b78d2b7fa5b5fc177dd1e1e36e83915ff4db6079e9621549b104eb78"
pm={}
for line in parent.read_text("ascii").splitlines():
    h,n=line.split("  ",1);q=PurePosixPath(n)
    assert len(h)==64 and n not in pm and not q.is_absolute() and ".." not in q.parts
    pm[n]=h
assert len(pm)==1666
changes={"apps/ai_core/music_core/serialize.py","apps/music_studio/services.py"}
overlay=LAB/"overlay"
assert inv(overlay)==changes
expected=dict(pm)
for n in changes:expected[n]=sha(overlay/n)
assert {n for n in pm if pm[n]!=expected[n]}==changes
raw="".join(f"{h}  {n}\n" for n,h in sorted(expected.items())).encode("ascii")
assert hashlib.sha256(raw).hexdigest()=="91e489db8ced12ced9d76ed8c7a24e09516c255cbc419bf40d2c576ca62c99a4"
src,dst=root/"fix05d",root/"fix05e"
assert inv(src)==set(pm) and all(sha(src/n)==h for n,h in pm.items())
mf=out/"candidate-manifest.sha256"
if mode=="prepare":
    shutil.copytree(src,dst)
    for n in changes:shutil.copyfile(overlay/n,dst/n)
    with mf.open("xb") as f:f.write(raw)
assert mf.read_bytes()==raw
assert inv(dst)==set(expected) and all(sha(dst/n)==h for n,h in expected.items())
print(json.dumps({"phase":mode,"parent_files":1666,"candidate_files":1666,
                  "parent_manifest_sha256":sha(parent),"candidate_manifest_sha256":sha(mf),
                  "changed":sorted(changes)},sort_keys=True))
