# OPS-09A: read-only collection via `gh api` (GET only)
import json, subprocess, pathlib
OUT = pathlib.Path(r"C:\Users\hamid\vorneq-evidence\ops09a-20261204\raw")
OUT.mkdir(parents=True, exist_ok=True)
R = "repos/13640226/VORNEQ"

def get(path, paginate=False):
    cmd = ["gh", "api", "-X", "GET", path]
    if paginate:
        cmd = ["gh", "api", "--paginate", "--slurp", "-X", "GET", path]
    p = subprocess.run(cmd, capture_output=True)
    if p.returncode != 0:
        return {"_error": p.stderr.decode("utf-8", "replace"), "_path": path}
    data = json.loads(p.stdout.decode("utf-8"))
    if paginate:
        flat = []
        for page in data:
            if isinstance(page, list):
                flat.extend(page)
            elif isinstance(page, dict):
                for k, v in page.items():
                    if isinstance(v, list):
                        flat.extend(v)
        return flat
    return data

def save(name, obj):
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1), encoding="utf-8")
    n = len(obj) if isinstance(obj, list) else ("ERR" if isinstance(obj, dict) and "_error" in obj else 1)
    print(name, n, flush=True)

save("repo.json", get(R))
save("branch_main.json", get(f"{R}/branches/main"))
save("issue_544.json", get(f"{R}/issues/544"))
save("issue_448.json", get(f"{R}/issues/448"))
save("issue_544_comments.json", get(f"{R}/issues/544/comments?per_page=100", True))
save("issue_448_comments.json", get(f"{R}/issues/448/comments?per_page=100", True))
deps = get(f"{R}/deployments?per_page=100", True)
save("deployments.json", deps)
statuses = {}
if isinstance(deps, list):
    for d in deps:
        statuses[str(d["id"])] = get(f"{R}/deployments/{d['id']}/statuses?per_page=100", True)
save("deployment_statuses.json", statuses)
save("workflows.json", get(f"{R}/actions/workflows?per_page=100", True))
save("workflow_runs.json", get(f"{R}/actions/runs?per_page=100&created=>=2026-10-25", True))
save("rulesets.json", get(f"{R}/rulesets"))
save("environments.json", get(f"{R}/environments"))
save("tree_main.json", get(f"{R}/git/trees/main?recursive=1"))
print("DONE", flush=True)
