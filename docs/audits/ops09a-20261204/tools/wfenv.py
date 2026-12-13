# OPS-09A: list `environment:` usage in all workflows on the audited main SHA (GET only)
import subprocess, pathlib, re, sys
sys.stdout.reconfigure(encoding="utf-8")
REF = "48c7e36fdac4e90dfa96aa344b3f7c2cf78484cc"
OUT = pathlib.Path(r"C:\Users\hamid\vorneq-evidence\ops09a-20261204\raw\code\workflows")
OUT.mkdir(parents=True, exist_ok=True)
names = subprocess.run(["gh", "api", "-X", "GET", f"repos/13640226/VORNEQ/contents/.github/workflows?ref={REF}", "--jq", ".[].name"],
                       capture_output=True).stdout.decode().split()
for n in names:
    p = subprocess.run(["gh", "api", "-X", "GET", "-H", "Accept: application/vnd.github.raw",
                        f"repos/13640226/VORNEQ/contents/.github/workflows/{n}?ref={REF}"], capture_output=True)
    txt = p.stdout.decode("utf-8", "replace")
    (OUT / n).write_text(txt, encoding="utf-8")
    envs = re.findall(r"^\s*environment:\s*(.+)$", txt, re.M)
    trig = re.findall(r"^on:\s*$|^\s{2}(push|pull_request|workflow_dispatch|schedule|workflow_run|pull_request_target):", txt, re.M)
    if envs:
        print(n, "| environment:", [e.strip() for e in envs], "| triggers:", sorted(set(t for t in trig if t)))
print("FILES", len(names))
