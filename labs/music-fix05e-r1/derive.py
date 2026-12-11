"""Reconstruct FIX05E-R1 from exactly the verified FIX05E tree."""
import hashlib,json,shutil,sys
from pathlib import Path,PurePosixPath
LAB=Path(__file__).resolve().parent
mode,root,out=sys.argv[1:]
assert mode in ("prepare","post")
root,out=Path(root),Path(out)
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def inv(p):
    assert not any(x.is_symlink() for x in p.rglob("*")), "symlink refused"
    return {x.relative_to(p).as_posix() for x in p.rglob("*") if x.is_file()}
parent=out/"candidate-manifest.sha256"
assert sha(parent)=="91e489db8ced12ced9d76ed8c7a24e09516c255cbc419bf40d2c576ca62c99a4"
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
assert hashlib.sha256(raw).hexdigest()=="6a0676714c5c38e244a8442f41d3299edb01e96a680f85a6543fafec05b03b43"
src,dst=root/"fix05e",root/"fix05e-r1"
assert inv(src)==set(pm) and all(sha(src/n)==h for n,h in pm.items())
mf=out/"r1-candidate-manifest.sha256"
if mode=="prepare":
    shutil.copytree(src,dst)
    for n in changes:shutil.copyfile(overlay/n,dst/n)
    with mf.open("xb") as f:f.write(raw)
assert mf.read_bytes()==raw
assert inv(dst)==set(expected) and all(sha(dst/n)==h for n,h in expected.items())
print(json.dumps({"phase":mode,"parent_files":1666,"candidate_files":1666,
                  "parent_manifest_sha256":sha(parent),"candidate_manifest_sha256":sha(mf),
                  "changed":sorted(changes)},sort_keys=True))
