"""Freeze completed evidence only; never enumerate any other runner paths."""
import hashlib,sys
from pathlib import Path
root=Path(sys.argv[1]).resolve()
root.mkdir(parents=True,exist_ok=True)
m=root/"FINAL_SHA256SUMS.txt"
v=root/"FINAL_MANIFEST_VERIFICATION.txt"
assert not m.exists() and not v.exists()
def sha(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
files=sorted(p for p in root.rglob("*") if p.is_file())
assert files and not any(p.is_symlink() for p in files)
m.write_text("".join(f"{sha(p)}  {p.relative_to(root).as_posix()}\n" for p in files),encoding="ascii")
for line in m.read_text("ascii").splitlines():
    h,p=line.split("  ",1);assert sha(root/p)==h,p
assert set(files)=={p for p in root.rglob("*") if p.is_file() and p!=m}
v.write_text(f"VERIFIED {len(files)}/{len(files)}\nMANIFEST_SHA256 {sha(m)}\n",encoding="ascii")
print(v.read_text())
