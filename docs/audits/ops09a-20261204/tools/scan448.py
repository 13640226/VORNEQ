# OPS-09A: classify issue #448 comments (read-only, local files)
import json, pathlib, re, sys, collections
RAW = pathlib.Path(r"C:\Users\hamid\vorneq-evidence\ops09a-20261204\raw")
sys.stdout.reconfigure(encoding="utf-8")
cs = json.loads((RAW / "issue_448_comments.json").read_text(encoding="utf-8"))
iss = json.loads((RAW / "issue_448.json").read_text(encoding="utf-8"))
print("ISSUE", iss["number"], iss["title"], iss["created_at"], iss["user"]["login"])
print((iss.get("body") or "")[:1500].replace("\n", " | "))
by = collections.Counter(c["user"]["login"] for c in cs)
print("AUTHORS", dict(by))
kinds = collections.Counter()
for c in cs:
    b = c.get("body") or ""
    m = re.match(r"\s*([A-Z0-9][A-Z0-9_\-]{3,40})", b)
    first = (m.group(1) if m else b.strip()[:30]).strip()
    kinds[(c["user"]["login"], first[:40])] += 1
print("FIRST-TOKEN KINDS:")
for k, v in kinds.most_common(60):
    print(v, k)
mode = sys.argv[1] if len(sys.argv) > 1 else ""
if mode == "auth":
    for i, c in enumerate(cs):
        b = c.get("body") or ""
        if "OWNER-AUTH" in b or c["user"]["login"] != "github-actions[bot]":
            print(f"#{i} {c['id']} {c['created_at']} {c['user']['login']} :: {re.sub(r'\s+',' ',b)[:260]}")
