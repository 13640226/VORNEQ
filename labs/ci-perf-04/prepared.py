"""Prepared tree may differ only by generated gettext/static assets."""
import hashlib,json,sys
from pathlib import Path
src,dst=map(Path,sys.argv[1:])
def inventory(root):
    out={}
    for p in root.rglob("*"):
        if p.is_symlink() or not (p.is_dir() or p.is_file()):raise ValueError("unexpected source type")
        if p.is_file():out[p.relative_to(root).as_posix()]=hashlib.sha256(p.read_bytes()).hexdigest()
    return out
a=inventory(src);b=inventory(dst)
if not set(a)<=set(b):raise ValueError("prepared source removed files")
for n,h in b.items():
    if a.get(n)!=h and not (n.endswith(".mo") or n.startswith("staticfiles/")):
        raise ValueError("prepared source changed "+n)
print(json.dumps(dict(files=len(b),generated=sum(a.get(n)!=h for n,h in b.items()),
    sha256=hashlib.sha256(json.dumps(b,sort_keys=True,separators=(",",":")).encode()).hexdigest()),sort_keys=True))
