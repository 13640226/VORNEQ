# OPS-09A: write and verify SHA256SUMS.txt; validate JSON/CSV parse; check issues unchanged (GET only)
import hashlib, pathlib, json, csv, subprocess, sys
B = pathlib.Path(r"C:\Users\hamid\vorneq-evidence\ops09a-20261204")
sys.stdout.reconfigure(encoding="utf-8")
mode = sys.argv[1]
files = sorted(p for p in B.rglob("*") if p.is_file() and p.name != "SHA256SUMS.txt")
def h(p): return hashlib.sha256(p.read_bytes()).hexdigest()
if mode == "write":
    lines = [f"{h(p)}  {p.relative_to(B).as_posix()}" for p in files]
    (B / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("WROTE", len(lines))
else:
    bad = 0; n = 0
    for line in (B / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        d, rel = line.split("  ", 1); n += 1
        if h(B / rel) != d: bad += 1; print("MISMATCH", rel)
    listed = {l.split("  ", 1)[1] for l in (B / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()}
    unlisted = [p.relative_to(B).as_posix() for p in files if p.relative_to(B).as_posix() not in listed]
    print("VERIFIED", n, "MISMATCH", bad, "UNLISTED", unlisted)
    for f in ["HISTORICAL_DRIFT_TIMELINE.json", "AUTHORIZATION_CORRELATION.json"]:
        j = json.loads((B / f).read_text(encoding="utf-8")); print("JSON_OK", f)
    rows = list(csv.reader((B / "ROOT_CAUSE_MATRIX.csv").open(encoding="utf-8")))
    print("CSV_OK rows", len(rows) - 1, "cols", {len(r) for r in rows})
    for f in ["OPS09A_MASTER_REPORT.md","HISTORICAL_DRIFT_TIMELINE.json","AUTHORIZATION_CORRELATION.json","DEPLOY_WATCH_CODE_AUDIT.md","ROOT_CAUSE_MATRIX.csv","SECURITY_GAP_ANALYSIS.md","PREVENTION_PLAN.md","SHA256SUMS.txt"]:
        p = B / f; print("PKG", f, p.stat().st_size, h(p) if f != "SHA256SUMS.txt" else h(p))
    for n_ in (544, 448):
        r = subprocess.run(["gh", "api", "-X", "GET", f"repos/13640226/VORNEQ/issues/{n_}", "--jq", "[.number,.state,.comments,.updated_at]"], capture_output=True)
        print("ISSUE", r.stdout.decode().strip() or r.stderr.decode()[:120])
    r = subprocess.run(["gh", "api", "-X", "GET", "repos/13640226/VORNEQ/issues/comments/7397596623", "--jq", ".updated_at"], capture_output=True)
    print("COMMENT_7397596623_UPDATED", r.stdout.decode().strip())
