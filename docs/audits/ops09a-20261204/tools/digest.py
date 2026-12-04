# OPS-09A: print a compact digest of issue comments (read-only, local files)
import json, sys, pathlib, re
RAW = pathlib.Path(r"C:\Users\hamid\vorneq-evidence\ops09a-20261204\raw")
name = sys.argv[1]
maxlen = int(sys.argv[2]) if len(sys.argv) > 2 else 700
start = int(sys.argv[3]) if len(sys.argv) > 3 else 0
end = int(sys.argv[4]) if len(sys.argv) > 4 else 10**9
data = json.loads((RAW / name).read_text(encoding="utf-8"))
sys.stdout.reconfigure(encoding="utf-8")
if name.startswith("issue_") and not name.endswith("comments.json"):
    print(data["number"], data["state"], data["created_at"], data["user"]["login"], data["title"])
    print((data.get("body") or "")[:maxlen])
    sys.exit()
for i, c in enumerate(data):
    if i < start or i >= end:
        continue
    b = re.sub(r"\s+", " ", c.get("body") or "")
    print(f"--- #{i} id={c['id']} {c['created_at']} upd={c['updated_at']} by={c['user']['login']} len={len(c.get('body') or '')}")
    print(b[:maxlen])
