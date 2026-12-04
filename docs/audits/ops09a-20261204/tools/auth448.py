# OPS-09A: extract owner deploy authorizations / revocations from #448 (read-only)
import json, pathlib, re, sys
RAW = pathlib.Path(r"C:\Users\hamid\vorneq-evidence\ops09a-20261204\raw")
sys.stdout.reconfigure(encoding="utf-8")
cs = json.loads((RAW / "issue_448_comments.json").read_text(encoding="utf-8"))
mode = sys.argv[1]
if mode == "auth":
    rx = re.compile(r"OWNER-AUTH-DEPLOY(?:-REVOKE)?\s+(\S+)\s+(staging|production)\s+@\s+([0-9a-f]{7,40})", re.I)
    rows = []
    for i, c in enumerate(cs):
        b = c.get("body") or ""
        if not b.lstrip().startswith("OWNER-AUTH-DEPLOY"):
            continue
        m = rx.search(b)
        kind = "REVOKE" if b.lstrip().startswith("OWNER-AUTH-DEPLOY-REVOKE") else "AUTH"
        if m:
            rows.append((c["created_at"], kind, m.group(2), m.group(3), m.group(1), c["id"], c["user"]["login"], len(b)))
        else:
            rows.append((c["created_at"], kind, "?", "?", re.sub(r"\s+", " ", b)[:120], c["id"], c["user"]["login"], len(b)))
    for r in rows:
        print(" ".join(str(x) for x in r))
    print("TOTAL", len(rows))
elif mode == "docs":
    pat = re.compile(sys.argv[2])
    maxlen = int(sys.argv[3])
    for i, c in enumerate(cs):
        b = c.get("body") or ""
        if pat.search(b[:80]):
            print(f"===== #{i} {c['id']} {c['created_at']} {c['user']['login']} len={len(b)}")
            print(b[:maxlen])
