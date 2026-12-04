# OPS-09A: correlate #544 drift observations with #448 authorizations and GitHub deployments.
# Read-only: local raw files + GET-only `gh api` lookups for commit identity.
import json, pathlib, re, subprocess, sys, collections, datetime as dt
BASE = pathlib.Path(r"C:\Users\hamid\vorneq-evidence\ops09a-20261204")
RAW, OUT = BASE / "raw", BASE / "analysis"
OUT.mkdir(exist_ok=True)
sys.stdout.reconfigure(encoding="utf-8")
R = "repos/13640226/VORNEQ"
OWNER = "13640226"
load = lambda n: json.loads((RAW / n).read_text(encoding="utf-8"))

def gh(path):
    p = subprocess.run(["gh", "api", "-X", "GET", path], capture_output=True)
    return json.loads(p.stdout.decode("utf-8")) if p.returncode == 0 else None

# ---------- 1. drift observations (#544 body + bot comments) ----------
iss = load("issue_544.json"); c544 = load("issue_544_comments.json")
LINE = re.compile(r"(staging|production): (?:live ([0-9a-f]{7,40}) differs from authorized ([0-9a-f]{7,40})|live release is unknown|no successful controlled deploy recorded)")
RUN = re.compile(r"actions/runs/(\d+)")
TS = re.compile(r"\((20\d\d-\d\d-\d\dT\d\d:\d\d(?::\d\d)?Z)\)")
src = [{"id": None, "created_at": iss["created_at"], "user": iss["user"], "body": iss["body"], "kind": "issue_body"}]
src += [dict(c, kind="comment") for c in c544]
obs = []
for s in src:
    if (s["user"] or {}).get("login") != "github-actions[bot]":
        continue
    b = s["body"] or ""
    m_ts = TS.search(b); m_run = RUN.search(b)
    for m in LINE.finditer(b):
        txt = m.group(0)
        obs.append({
            "observation_ref": f"issue544_body" if s["id"] is None else f"issuecomment-{s['id']}",
            "comment_created_utc": s["created_at"],
            "observed_utc": (m_ts.group(1) if m_ts else s["created_at"]),
            "environment": m.group(1),
            "observed_live_short": m.group(2) or "unknown",
            "reported_authorized_short": m.group(3),
            "drift_text": txt,
            "deploy_watch_run": f"https://github.com/13640226/VORNEQ/actions/runs/{m_run.group(1)}" if m_run else None,
        })

# ---------- 2. owner authorizations (#448), same rules as deploy_control.decide_deploy ----------
c448 = load("issue_448_comments.json")
AUTH = re.compile(r"OWNER-AUTH-DEPLOY\s+(?P<auth_id>[A-Za-z0-9][A-Za-z0-9._-]{2,79})\s+(?P<env>staging|production)\s+@\s+(?P<sha>[0-9a-f]{40})")
REV = re.compile(r"OWNER-AUTH-DEPLOY-REVOKE\s+(?P<auth_id>[A-Za-z0-9][A-Za-z0-9._-]{2,79})")
auths, revokes = [], []
for c in sorted(c448, key=lambda c: (c["created_at"], c["id"])):
    u = c["user"] or {}
    owner_ok = u.get("login") == OWNER and u.get("type", "User") == "User" and c.get("author_association") == "OWNER"
    body = (c.get("body") or "").strip()
    rv = REV.fullmatch(body)
    if rv:
        revokes.append({"auth_id": rv.group("auth_id"), "created_utc": c["created_at"], "comment_id": c["id"], "owner_valid": owner_ok})
        continue
    m = AUTH.fullmatch(body)
    if m:
        auths.append({"auth_id": m.group("auth_id"), "environment": m.group("env"), "sha": m.group("sha"),
                      "created_utc": c["created_at"], "updated_utc": c["updated_at"], "comment_id": c["id"],
                      "edited": c["updated_at"] != c["created_at"], "author": u.get("login"),
                      "author_association": c.get("author_association"), "owner_valid": owner_ok})
    elif body.startswith("OWNER-AUTH-DEPLOY ") and not body.startswith("OWNER-AUTH-DEPLOY-"):
        auths.append({"auth_id": None, "environment": None, "sha": None, "created_utc": c["created_at"],
                      "comment_id": c["id"], "owner_valid": False, "malformed_text": body[:120]})
revoked_ids = {r["auth_id"]: r["created_utc"] for r in revokes if r["owner_valid"]}
for a in auths:
    a["revoked_utc"] = revoked_ids.get(a["auth_id"])
    a["usable_by_workflow"] = bool(a.get("sha")) and a["owner_valid"] and not a.get("edited") and a["auth_id"] not in revoked_ids

# ---------- 3. GitHub deployments + final statuses ----------
deps = load("deployments.json"); sts = load("deployment_statuses.json")
dep_rows = []
for d in deps:
    st = sts.get(str(d["id"])) or []
    st = st if isinstance(st, list) else []
    final = st[0] if st else {}
    succ = [s for s in st if s.get("state") == "success"]
    dep_rows.append({"deployment_id": d["id"], "environment": d["environment"], "sha": d["sha"], "created_utc": d["created_at"],
                     "creator": (d.get("creator") or {}).get("login"), "description": d.get("description"),
                     "latest_state": final.get("state"), "latest_state_utc": final.get("created_at"),
                     "success_utc": succ[0]["created_at"] if succ else None,
                     "workflow_run": (final.get("log_url") or final.get("target_url") or "")})

# ---------- 4. commit identity for every short SHA ----------
shorts = sorted({o["observed_live_short"] for o in obs if o["observed_live_short"] != "unknown"} |
                {o["reported_authorized_short"] for o in obs if o["reported_authorized_short"]})
cache_f = OUT / "commits.json"
commits = json.loads(cache_f.read_text(encoding="utf-8")) if cache_f.exists() else {}
def gh_retry(path, tries=4):
    import time
    for k in range(tries):
        r = gh(path)
        if r is not None:
            return r
        time.sleep(2 + 2 * k)
    return None
for s in shorts:
    c0 = commits.get(s) or {}
    if c0.get("full_sha") and c0.get("in_main") is True:
        continue  # cached, fully resolved
    cm = gh_retry(f"{R}/commits/{s}")
    if cm and isinstance(cm, dict) and cm.get("sha"):
        cmp_ = gh_retry(f"{R}/compare/{cm['sha']}...main") or {}
        commits[s] = {"full_sha": cm["sha"], "committed_utc": cm["commit"]["committer"]["date"],
                      "message_first_line": cm["commit"]["message"].splitlines()[0][:120],
                      "in_main": cmp_.get("status") in ("identical", "ahead"), "compare_status": cmp_.get("status")}
    else:
        commits[s] = {"full_sha": None, "in_main": None}

# ---------- 5. documented Render trigger evidence inside #448 ----------
TRIG = re.compile(r"trigger[`*\s:=]*`?(manual|api|deploy_hook|service_updated|new_commit|blueprint_sync|rollback|other)`?", re.I)
DEP = re.compile(r"dep-[a-z0-9]{16,24}")
def render_evidence(full_sha):
    ev = []
    if not full_sha:
        return ev
    for c in c448:
        b = c.get("body") or ""
        if full_sha not in b and full_sha[:12] not in b:
            continue
        if b.strip().startswith("OWNER-AUTH-DEPLOY"):
            continue
        # look at lines mentioning the SHA
        for line in b.splitlines():
            if (full_sha in line or full_sha[:12] in line):
                t = TRIG.findall(line); dpl = DEP.findall(line)
                # #448 comment 6795577943 (V1.3) states for its table: 24/24 production deploys trigger=manual
                if c["id"] == 6795577943 and dpl and not t and line.lstrip().startswith("|"):
                    t = ["manual(production table, 24/24 per document)"]
                if t or dpl:
                    ev.append({"comment_id": c["id"], "comment_utc": c["created_at"], "triggers": sorted(set(x.lower() for x in t)),
                               "render_deploy_ids": sorted(set(dpl)), "line": line.strip()[:300]})
    return ev

# ---------- 6. per-observation correlation ----------
def iso(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
timeline = []
for i, o in enumerate(obs):
    env, t = o["environment"], iso(o["observed_utc"])
    live = o["observed_live_short"]
    full = commits.get(live, {}).get("full_sha") if live != "unknown" else None
    rec = dict(o)
    rec["drift_index"] = i + 1
    rec["observed_live_full"] = full
    rec["live_commit"] = commits.get(live) if live != "unknown" else None
    rec["reported_authorized_full"] = commits.get(o["reported_authorized_short"] or "", {}).get("full_sha")
    env_auth = [a for a in auths if a.get("sha") and full and a["sha"] == full and a["environment"] == env]
    other_auth = [a for a in auths if a.get("sha") and full and a["sha"] == full and a["environment"] != env]
    before = [a for a in env_auth if a["usable_by_workflow"] and iso(a["created_utc"]) <= t]
    after = [a for a in env_auth if iso(a["created_utc"]) > t]
    rec["owner_auth_for_live_env_before_observation"] = [{k: a[k] for k in ("auth_id", "created_utc", "comment_id")} for a in before]
    rec["owner_auth_for_live_env_after_observation"] = [{k: a[k] for k in ("auth_id", "created_utc", "comment_id")} for a in after]
    rec["owner_auth_for_live_other_env"] = [{k: a[k] for k in ("auth_id", "environment", "created_utc")} for a in other_auth]
    latest = [a for a in auths if a.get("usable_by_workflow") and a["environment"] == env and iso(a["created_utc"]) <= t]
    rec["latest_owner_auth_for_env_at_observation"] = ({k: latest[-1][k] for k in ("auth_id", "sha", "created_utc")} if latest else None)
    gd = [d for d in dep_rows if d["environment"] == env and full and d["sha"] == full]
    rec["github_deployments_for_live_env"] = gd
    succ_before = [d for d in gd if d["success_utc"] and iso(d["success_utc"]) <= t]
    succ_after = [d for d in gd if d["success_utc"] and iso(d["success_utc"]) > t]
    rec["render_trigger_evidence_in_448"] = render_evidence(full)
    # classification
    if live == "unknown":
        cls, sub = "RELEASE_IDENTITY_UNKNOWN", "health endpoint returned no usable release"
    elif not full:
        cls, sub = "RELEASE_IDENTITY_UNKNOWN", "short SHA not resolvable to a repository commit"
    elif succ_before:
        cls, sub = "MONITORING_FALSE_POSITIVE", "successful controlled deployment of the live SHA existed before the observation"
    elif before:
        cls, sub = "VERIFIED_UNAUTHORIZED_DEPLOY", "AUTHORIZED_SHA_OUTSIDE_CONTROLLED_PATH (owner auth existed, no successful workflow deployment)"
    elif after:
        cls, sub = "AUTHORIZATION_TIMING_MISMATCH", "owner auth for this env/SHA was posted only after the observation"
    else:
        cls, sub = "VERIFIED_UNAUTHORIZED_DEPLOY", "NO_OWNER_AUTH_FOR_ENV_AND_SHA (no matching OWNER-AUTH-DEPLOY at any time)"
    triggers = sorted({x for e in rec["render_trigger_evidence_in_448"] for x in e["triggers"]})
    rec["classification"] = cls
    rec["classification_detail"] = sub
    rec["documented_render_triggers"] = triggers
    rec["root_cause_status"] = ("ROOT_CAUSE_VERIFIED" if (cls == "MONITORING_FALSE_POSITIVE")
                                else "ROOT_CAUSE_UNRESOLVED")
    rec["root_cause_note"] = ("documented Render trigger(s) in #448 for this SHA: " + ",".join(triggers) +
                              " (prior read-only Render record, not re-verified in OPS-09A)" if triggers else
                              "no Render deploy record available in GitHub evidence; direct Render audit requires separate authorization")
    timeline.append(rec)

(OUT / "timeline.json").write_text(json.dumps(timeline, ensure_ascii=False, indent=1), encoding="utf-8")
(OUT / "auths.json").write_text(json.dumps({"authorizations": auths, "revocations": revokes}, ensure_ascii=False, indent=1), encoding="utf-8")
(OUT / "deployments_flat.json").write_text(json.dumps(dep_rows, ensure_ascii=False, indent=1), encoding="utf-8")
(OUT / "commits.json").write_text(json.dumps(commits, ensure_ascii=False, indent=1), encoding="utf-8")

# ---------- summary ----------
print("OBSERVATION_SOURCES", len({o["observation_ref"] for o in obs}), "ENV_DRIFT_LINES", len(obs))
print("AUTHS", len(auths), "USABLE", sum(a["usable_by_workflow"] for a in auths), "REVOKES", len(revokes))
print("DEPLOYMENTS", len(dep_rows), collections.Counter((d["environment"], d["latest_state"]) for d in dep_rows))
print("DEPLOY_CREATORS", collections.Counter(d["creator"] for d in dep_rows))
print("DEPLOY_DESCRIPTIONS_NOT_AUTH", sum(1 for d in dep_rows if not (d["description"] or "").startswith("authorized by ")))
print("CLASS", collections.Counter(r["classification"] for r in timeline))
print("DETAIL", collections.Counter(r["classification_detail"][:60] for r in timeline))
print("ROOT", collections.Counter(r["root_cause_status"] for r in timeline))
print("TRIGGERS", collections.Counter(",".join(r["documented_render_triggers"]) or "-" for r in timeline))
print("NOT_IN_MAIN", [s for s, c in commits.items() if c.get("in_main") is False], "UNRESOLVED", [s for s, c in commits.items() if not c.get("full_sha")])
episodes = collections.OrderedDict()
for r in timeline:
    episodes.setdefault((r["environment"], r["observed_live_short"]), r)
print("DISTINCT_EPISODES", len(episodes), collections.Counter(r["classification"] for r in episodes.values()))
for r in timeline:
    print(r["drift_index"], r["observed_utc"], r["environment"], r["observed_live_short"], "auth:", r["reported_authorized_short"],
          "|", r["classification"][:22], r["classification_detail"][:26], "|", (r["latest_owner_auth_for_env_at_observation"] or {}).get("sha", "")[:12],
          "| after:", ",".join(a["created_utc"] for a in r["owner_auth_for_live_env_after_observation"])[:40],
          "| trig:", ",".join(r["documented_render_triggers"]))
