# OPS-09A: summary statistics over analysis/timeline.json (local, read-only)
import json, pathlib, sys, collections, datetime as dt
B = pathlib.Path(r"C:\Users\hamid\vorneq-evidence\ops09a-20261204\analysis")
sys.stdout.reconfigure(encoding="utf-8")
T = json.loads((B / "timeline.json").read_text(encoding="utf-8"))
iso = lambda s: dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
eps = collections.OrderedDict()
for r in T:
    eps.setdefault((r["environment"], r["observed_live_short"]), r)
print("EPISODES_BY_ENV", collections.Counter(k[0] for k in eps))
same = collections.Counter()
for r in T:
    pass
# same live SHA in both envs at same observation
byref = collections.defaultdict(dict)
for r in T:
    byref[r["observed_utc"]][r["environment"]] = r["observed_live_short"]
both = [k for k, v in byref.items() if len(v) == 2 and v["staging"] == v["production"] and v["staging"] != "unknown"]
print("OBS_WITH_IDENTICAL_LIVE_IN_BOTH_ENVS", len(both), "OF_DUAL", sum(1 for v in byref.values() if len(v) == 2))
deltas = []
other_env_auth = 0
for k, r in eps.items():
    lc = r.get("live_commit") or {}
    if lc.get("committed_utc"):
        deltas.append((iso(r["observed_utc"]) - iso(lc["committed_utc"])).total_seconds() / 3600)
    if r["owner_auth_for_live_other_env"]:
        other_env_auth += 1
deltas.sort()
print("COMMIT_TO_FIRST_OBS_HOURS min/median/max", round(deltas[0], 2), round(deltas[len(deltas)//2], 2), round(deltas[-1], 2), "n", len(deltas))
print("EPISODES_WITH_AUTH_ONLY_IN_OTHER_ENV", other_env_auth)
for k, r in eps.items():
    if r["classification_detail"].startswith("AUTHORIZED_SHA"):
        a = r["owner_auth_for_live_env_before_observation"][0]
        gd = r["github_deployments_for_live_env"]
        print("AUTH_OUTSIDE", r["drift_index"], k, "auth", a["auth_id"], a["created_utc"], "obs", r["observed_utc"],
              "gh_deploys", [(d["deployment_id"], d["latest_state"], d["created_utc"]) for d in gd], "trig", r["documented_render_triggers"])
    if r["classification"] == "AUTHORIZATION_TIMING_MISMATCH":
        print("TIMING", r["drift_index"], k, r["owner_auth_for_live_env_after_observation"], "gh", [(d["deployment_id"], d["latest_state"], d["created_utc"], d["success_utc"]) for d in r["github_deployments_for_live_env"]])
# reported authorized vs latest owner auth at observation
lag = [r for r in T if r["reported_authorized_short"] and r["latest_owner_auth_for_env_at_observation"]
       and not r["latest_owner_auth_for_env_at_observation"]["sha"].startswith(r["reported_authorized_short"])]
print("OBS_WHERE_WATCH_REFERENCE != LATEST_OWNER_AUTH", len(lag), [(r["drift_index"], r["environment"], r["reported_authorized_short"], r["latest_owner_auth_for_env_at_observation"]["sha"][:12]) for r in lag][:20])
# controlled deployments that ended in failure/error
dep = json.loads((B / "deployments_flat.json").read_text(encoding="utf-8"))
bad = [(d["deployment_id"], d["environment"], d["sha"][:12], d["latest_state"], d["created_utc"], d["description"]) for d in dep if d["environment"] in ("staging", "production") and d["latest_state"] != "success"]
print("CONTROLLED_NON_SUCCESS", bad)
ok = [d for d in dep if d["environment"] in ("staging", "production") and d["latest_state"] == "success"]
print("CONTROLLED_SUCCESS", len(ok), "first", min(d["created_utc"] for d in ok), "last", max(d["created_utc"] for d in ok))
print("CONTROLLED_DESC_NOT_AUTH", [(d["deployment_id"], d["description"]) for d in dep if d["environment"] in ("staging", "production") and not (d["description"] or "").startswith("authorized by ")])
