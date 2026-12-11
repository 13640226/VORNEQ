"""Read and independently hash every workflow/LAB blob in the exact parent tree."""
from pathlib import Path
import hashlib,json,re,subprocess,sys
p=Path(__file__).resolve().parent
repo=sys.argv[1]
tree="ba785e9385ea1df276e1d440a6b3225c5e723124"
base="923addbd876516a6a224545601aa03d350896477"
def git(*args,input=None):
    r=subprocess.run(["git","--git-dir="+repo,*args],input=input,stdout=subprocess.PIPE,stderr=subprocess.PIPE,check=True)
    return r.stdout
def listing(ref,paths):
    rows=[]
    for item in git("ls-tree","-r","-z",ref,"--",*paths).split(b"\0"):
        if not item:continue
        info,n=item.split(b"\t",1);mode,kind,h=info.decode("ascii").split()
        assert kind=="blob" and mode in ("100644","100755")
        rows.append((n.decode("utf-8"),h))
    assert len({n for n,h in rows})==len(rows)
    return rows
main=listing(base,[".github/workflows"])
rows=listing(tree,[".github/workflows","labs"])
assert len(main)==25
assert sum(n.startswith(".github/workflows/") for n,h in rows)==29
assert sum(n.startswith("labs/") for n,h in rows)==96
raw=git("cat-file","--batch",input=("".join(h+"\n" for n,h in rows)).encode("ascii"))
pos=0;results=[]
patterns={
 "matrix":rb"(?m)^\s*matrix:",
 "runner":rb"(?m)^\s*runs-on:",
 "pip_download":rb"pip\s+(?:--isolated\s+)?download",
 "pip_install":rb"pip\s+(?:--isolated\s+)?install",
 "source_copy":rb"cp\s+-r\s+/src\s+/tmp/app",
 "cpu_cap":rb"--cpus(?:=|\s)",
 "memory_cap":rb"--memory(?:=|\s)",
 "internal_network":rb"--internal",
 "hash_lock":rb"--require-hashes",
 "sequential_loop":rb"(?m)^\s*for\s+.*\s+in\s+",
 "durability":rb"fsync=on|synchronous_commit=on",
}
for n,h in rows:
    end=raw.index(b"\n",pos);hdr=raw[pos:end].decode("ascii").split()
    assert len(hdr)==3 and hdr[:2]==[h,"blob"],n
    size=int(hdr[2]);pos=end+1
    data=raw[pos:pos+size];pos+=size
    assert raw[pos:pos+1]==b"\n";pos+=1
    assert hashlib.sha1(f"blob {size}\0".encode()+data).hexdigest()==h,n
    entry=dict(path=n,blob_sha1=h,sha256=hashlib.sha256(data).hexdigest(),bytes=size)
    if n.startswith(".github/workflows/") or n.endswith((".sh",".py")):
        entry["static_markers"]={k:len(re.findall(v,data)) for k,v in patterns.items() if re.search(v,data)}
    results.append(entry)
assert pos==len(raw)
doc=dict(main_commit=base,experimental_tree=tree,workflows=29,main_workflows=25,lab_files=96,
    scope="Exact snapshot, not historical branches or local-only LABs; static markers are not security qualification.",
    entries=results)
f=p/"inventory.json";assert not f.exists()
f.write_text(json.dumps(doc,indent=2,sort_keys=True)+"\n",encoding="utf-8",newline="\n")
print("INVENTORY_BLOB_HASHES_PASS",len(rows),"SHA256",hashlib.sha256(f.read_bytes()).hexdigest())
