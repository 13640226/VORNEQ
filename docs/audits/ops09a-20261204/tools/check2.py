# OPS-09A: (a) re-check SHAs flagged not-in-main/unresolved, (b) inspect Render-integration deployment records. Read-only.
import json, pathlib, subprocess, sys, collections
BASE = pathlib.Path(r"C:\Users\hamid\vorneq-evidence\ops09a-20261204")
sys.stdout.reconfigure(encoding="utf-8")
R = "repos/13640226/VORNEQ"
def gh(path):
    p = subprocess.run(["gh", "api", "-X", "GET", path], capture_output=True)
    return p.returncode, (p.stdout or p.stderr).decode("utf-8", "replace")
commits = json.loads((BASE / "analysis" / "commits.json").read_text(encoding="utf-8"))
out = {}
for s in ["1e2606de3d9a", "500b2c094770", "b135f2663719", "b6473ea5340f", "ca0c65300bab", "f5006784e072", "b761e3012e76"]:
    full = commits.get(s, {}).get("full_sha") or s
    rc, body = gh(f"{R}/compare/{full}...main")
    try:
        j = json.loads(body); st = (j.get("status"), j.get("ahead_by"), j.get("behind_by"), (j.get("merge_base_commit") or {}).get("sha", "")[:12])
    except Exception:
        st = ("ERR", body.strip()[:160])
    rc2, body2 = gh(f"{R}/commits/{s}")
    out[s] = {"full": full, "compare": st, "commit_lookup_rc": rc2, "commit_lookup": (body2.strip()[:160] if rc2 else "ok")}
    print(s, out[s])
deps = json.loads((BASE / "analysis" / "deployments_flat.json").read_text(encoding="utf-8"))
raw = {str(d["id"]): d for d in json.loads((BASE / "raw" / "deployments.json").read_text(encoding="utf-8"))}
rint = [d for d in deps if d["environment"] == "main - saman-kherad-staging"]
print("RENDER_INTEGRATION_RECORDS", len(rint), "creators", collections.Counter(d["creator"] for d in rint))
rint.sort(key=lambda d: d["created_utc"])
print("FIRST", rint[0]["created_utc"], "LAST", rint[-1]["created_utc"])
ex = raw[str(rint[-1]["deployment_id"])]
print("SAMPLE_KEYS", {k: ex.get(k) for k in ("ref", "task", "environment", "description", "original_environment", "transient_environment", "production_environment", "payload")})
print("SAMPLE_PERFORMED_VIA", (ex.get("performed_via_github_app") or {}).get("slug"), "creator", (ex.get("creator") or {}).get("login"))
sts = json.loads((BASE / "raw" / "deployment_statuses.json").read_text(encoding="utf-8"))
s0 = (sts.get(str(rint[-1]["deployment_id"])) or [{}])
print("SAMPLE_STATUS", [{k: x.get(k) for k in ("state", "created_at", "description", "environment_url", "log_url")} for x in s0][:3])
apps = collections.Counter((raw[str(d["deployment_id"])].get("performed_via_github_app") or {}).get("slug") for d in deps)
print("APPS_BY_ENV", collections.Counter((d["environment"], (raw[str(d["deployment_id"])].get("performed_via_github_app") or {}).get("slug")) for d in deps))
(BASE / "analysis" / "check2.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
