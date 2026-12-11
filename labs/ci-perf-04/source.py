"""Materialize and verify every tracked product-snapshot byte without checkout/EOL conversion."""
import hashlib,json,os,subprocess,sys
from pathlib import Path,PurePosixPath
BASE="923addbd876516a6a224545601aa03d350896477"
def sha(b):return hashlib.sha256(b).hexdigest()
def listing(repo):
    raw=subprocess.check_output(["git","-C",str(repo),"ls-tree","-r","-z",BASE])
    records=[]
    for row in raw.split(b"\0"):
        if not row:continue
        meta,n=row.split(b"\t",1);mode,kind,h=meta.decode().split();name=n.decode("utf-8")
        q=PurePosixPath(name)
        if mode not in ("100644","100755") or kind!="blob" or q.is_absolute() or any(x in (".","..") for x in q.parts) or "\\" in name or q.as_posix()!=name or ".git" in q.parts:
            raise ValueError("source entry "+name)
        records.append((name,mode,h))
    if len(records)!=1634 or len({x[0] for x in records})!=len(records):raise ValueError("source inventory")
    return records
def check(repo,root):
    records=[]
    for name,mode,h in listing(repo):
        p=root/name
        if not p.is_file() or p.is_symlink():raise ValueError("source entry "+name)
        b=p.read_bytes()
        if hashlib.sha1(f"blob {len(b)}\0".encode()+b).hexdigest()!=h:raise ValueError("source digest "+name)
        records.append([name,mode,sha(b)])
    actual={p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file() or p.is_symlink()}
    if actual!={r[0] for r in records}:raise ValueError("source inventory")
    return dict(commit=BASE,files=len(records),sha256=sha(json.dumps(records,separators=(",",":"),ensure_ascii=True).encode("ascii")))
def materialize(repo,root):
    if not root.is_dir() or root.is_symlink() or any(root.iterdir()):raise ValueError("source destination must be empty")
    entries=listing(repo)
    # Git cat-file returns raw object bytes; no working-tree attributes, filters or EOL conversion.
    raw=subprocess.check_output(["git","-C",str(repo),"cat-file","--batch"],input="".join(h+"\n" for _,_,h in entries).encode("ascii"))
    pos=0
    for name,mode,h in entries:
        end=raw.index(b"\n",pos);hdr=raw[pos:end].decode("ascii").split();pos=end+1
        if len(hdr)!=3 or hdr[:2]!=[h,"blob"]:raise ValueError("blob identity "+name)
        size=int(hdr[2]);b=raw[pos:pos+size];pos+=size
        if raw[pos:pos+1]!=b"\n" or hashlib.sha1(f"blob {size}\0".encode()+b).hexdigest()!=h:raise ValueError("blob bytes "+name)
        pos+=1
        p=root/name;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open("xb") as f:f.write(b)
        os.chmod(p,0o755 if mode=="100755" else 0o644)
    if pos!=len(raw):raise ValueError("trailing blob data")
    return check(repo,root)
if __name__=="__main__":
    mode,repo,root=sys.argv[1:]
    if mode=="materialize":r=materialize(Path(repo),Path(root))
    elif mode=="check":r=check(Path(repo),Path(root))
    else:raise ValueError("source mode")
    print(json.dumps(r,sort_keys=True))
