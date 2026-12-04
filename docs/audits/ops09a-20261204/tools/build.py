# OPS-09A: build HISTORICAL_DRIFT_TIMELINE.json, AUTHORIZATION_CORRELATION.json, ROOT_CAUSE_MATRIX.csv (local only)
import json, pathlib, csv, sys, collections
BASE = pathlib.Path(r"C:\Users\hamid\vorneq-evidence\ops09a-20261204")
A = BASE / "analysis"
sys.stdout.reconfigure(encoding="utf-8")
T = json.loads((A / "timeline.json").read_text(encoding="utf-8"))
AU = json.loads((A / "auths.json").read_text(encoding="utf-8"))
DEP = json.loads((A / "deployments_flat.json").read_text(encoding="utf-8"))
REPO = "https://github.com/13640226/VORNEQ"
PROD_TABLE = 6795577943  # #448 V1.3: production-only table, 24/24 trigger=manual

rows = []
for r in T:
    env = r["environment"]
    ev = [e for e in r["render_trigger_evidence_in_448"]
          if e["triggers"] and not (e["comment_id"] == PROD_TABLE and env != "production")]
    # temporal sanity: #448 comment 6933988775 documents a service_updated redeploy finished
    # 2026-11-17T00:36:54Z, i.e. AFTER drift #25 (2026-11-16T21:59:53Z) -> not causal for that observation
    ev = [e for e in ev if not (e["comment_id"] == 6933988775 and r["observed_utc"] < "2026-11-17T00:36:54Z")]
    trig = sorted({t for e in ev for t in e["triggers"]})
    ctrl = [d for d in r["github_deployments_for_live_env"] if d["success_utc"]]
    own_before = r["owner_auth_for_live_env_before_observation"]
    own_after = r["owner_auth_for_live_env_after_observation"]
    verified = bool(trig)
    rows.append({
        "drift_index": r["drift_index"],
        "timestamp_utc": r["observed_utc"],
        "alert_comment_utc": r["comment_created_utc"],
        "environment": env,
        "observed_live_sha_short": r["observed_live_short"],
        "observed_live_sha_full": r["observed_live_full"],
        "live_commit_in_main_ancestry": (r["live_commit"] or {}).get("in_main"),
        "live_commit_committed_utc": (r["live_commit"] or {}).get("committed_utc"),
        "authorized_sha_reported_by_watch_short": r["reported_authorized_short"],
        "authorized_sha_reported_by_watch_full": r["reported_authorized_full"],
        "latest_owner_authorization_for_env_at_observation": r["latest_owner_auth_for_env_at_observation"],
        "authorization_timestamp_for_live_sha": (own_before[0]["created_utc"] if own_before else (own_after[0]["created_utc"] if own_after else None)),
        "authorization_for_live_sha": (own_before or own_after or None),
        "authorization_for_live_sha_other_environment_only": r["owner_auth_for_live_other_env"] or None,
        "deployment_timestamp": (ctrl[0]["success_utc"] if ctrl else None),
        "deployment_timestamp_note": ("controlled GitHub deployment success time" if ctrl else
                                      "no controlled GitHub deployment for this env/SHA; Render deploy time not available in GitHub evidence"),
        "deployment_trigger": (",".join(trig) if trig else "UNKNOWN"),
        "deployment_trigger_source": ([{"issue448_comment": f"{REPO}/issues/448#issuecomment-{e['comment_id']}",
                                        "render_deploy_ids": e["render_deploy_ids"], "excerpt": e["line"][:200]} for e in ev] or None),
        "github_actions_run": r["deploy_watch_run"],
        "controlled_deploy_records": [{"deployment_id": d["deployment_id"], "state": d["latest_state"], "description": d["description"]} for d in r["github_deployments_for_live_env"]] or None,
        "health_response": ("release=unknown (endpoint returned no usable release)" if r["observed_live_short"] == "unknown"
                            else f"release prefix {r['observed_live_short']} (as recorded by Deploy Watch; raw body not archived)"),
        "evidence_source": (f"{REPO}/issues/544" if r["observation_ref"] == "issue544_body"
                            else f"{REPO}/issues/544#{r['observation_ref']}"),
        "classification": r["classification"],
        "classification_detail": r["classification_detail"],
        "root_cause_status": "ROOT_CAUSE_VERIFIED" if verified else "ROOT_CAUSE_UNRESOLVED",
        "root_cause": ((f"live SHA put live outside deploy.yml; Render trigger documented as {','.join(trig)} "
                        "(prior read-only Render record in #448; not re-read in OPS-09A)") if verified else
                       ("unknown release identity at health endpoint; cause not determinable from GitHub evidence" if r["observed_live_short"] == "unknown" else
                        "live SHA has no successful controlled deploy.yml deployment; trigger/actor not determinable without Render audit")),
    })

meta = {
    "document": "OPS-09A HISTORICAL_DRIFT_TIMELINE",
    "generated_utc": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    "scope": "Issue #544 body + 48 github-actions[bot] drift comments (2026-11-06..2026-11-28); owner comment 7397596623 is not a drift",
    "unit": "one row per environment line in an alert (an alert can contain staging and production)",
    "classification_definitions": {
        "VERIFIED_UNAUTHORIZED_DEPLOY": "observed live SHA had no successful controlled deploy.yml deployment in that environment at observation time; subtype says whether a valid OWNER-AUTH-DEPLOY for env+SHA existed before. Verified = live state + absence of controlled deploy; NOT verification of who triggered it.",
        "AUTHORIZATION_TIMING_MISMATCH": "OWNER-AUTH-DEPLOY for env+SHA exists but was posted only after the observation",
        "MONITORING_FALSE_POSITIVE": "a successful controlled deployment of the live SHA existed before the observation",
        "RELEASE_IDENTITY_UNKNOWN": "health endpoint gave no usable release",
    },
    "totals": {
        "env_drift_rows": len(rows),
        "alert_entries": len({x["evidence_source"] for x in rows}),
        "distinct_env_sha_episodes": len({(x["environment"], x["observed_live_sha_short"]) for x in rows}),
        "by_classification": dict(collections.Counter(x["classification"] for x in rows)),
        "by_detail": dict(collections.Counter(x["classification_detail"].split(" ")[0] for x in rows)),
        "by_root_cause_status": dict(collections.Counter(x["root_cause_status"] for x in rows)),
    },
}
ep = collections.OrderedDict()
for x in rows:
    ep.setdefault((x["environment"], x["observed_live_sha_short"]), x)
meta["totals"]["episodes_by_classification"] = dict(collections.Counter(x["classification"] for x in ep.values()))
meta["totals"]["episodes_by_detail"] = dict(collections.Counter(x["classification_detail"].split(" ")[0] for x in ep.values()))
meta["totals"]["episodes_by_root_cause_status"] = dict(collections.Counter(x["root_cause_status"] for x in ep.values()))
(BASE / "HISTORICAL_DRIFT_TIMELINE.json").write_text(json.dumps({"meta": meta, "drifts": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(meta["totals"], indent=1))

# ---------- AUTHORIZATION_CORRELATION ----------
drift_live = collections.defaultdict(list)
for x in rows:
    if x["observed_live_sha_full"]:
        drift_live[(x["environment"], x["observed_live_sha_full"])].append(x["drift_index"])
corr = []
for a in AU["authorizations"]:
    if not a.get("sha"):
        corr.append({"comment_id": a["comment_id"], "created_utc": a["created_utc"], "valid_format": False,
                     "note": "not a valid OWNER-AUTH-DEPLOY line (placeholder/other text)", "text": a.get("malformed_text")})
        continue
    used = [d for d in DEP if d["environment"] == a["environment"] and d["sha"] == a["sha"]
            and (d["description"] or "") == f"authorized by {a['auth_id']}"]
    corr.append({
        "auth_id": a["auth_id"], "environment": a["environment"], "sha": a["sha"],
        "created_utc": a["created_utc"], "comment": f"{REPO}/issues/448#issuecomment-{a['comment_id']}",
        "edited": a.get("edited"), "revoked_utc": a.get("revoked_utc"), "usable_by_workflow": a["usable_by_workflow"],
        "controlled_deployments": [{"deployment_id": d["deployment_id"], "state": d["latest_state"], "success_utc": d["success_utc"], "created_utc": d["created_utc"]} for d in used],
        "outcome": ("CONTROLLED_DEPLOY_SUCCESS" if any(d["latest_state"] == "success" for d in used)
                    else "CONTROLLED_DEPLOY_FAILED" if used else "NO_CONTROLLED_DEPLOY"),
        "same_sha_observed_as_drift_in_env": drift_live.get((a["environment"], a["sha"])) or None,
    })
dup = collections.Counter((c.get("auth_id"), c.get("environment")) for c in corr if c.get("auth_id"))
for c in corr:
    if c.get("auth_id") and dup[(c["auth_id"], c["environment"])] > 1:
        c["duplicate_auth_id_comment"] = True
ctrl_unbound = [{"deployment_id": d["deployment_id"], "environment": d["environment"], "sha": d["sha"], "state": d["latest_state"],
                 "created_utc": d["created_utc"], "creator": d["creator"]}
                for d in DEP if d["environment"] in ("staging", "production") and not (d["description"] or "").startswith("authorized by ")]
summary = {
    "authorization_lines_total": len(AU["authorizations"]),
    "valid_format": sum(1 for c in corr if c.get("auth_id")),
    "revocations": len(AU["revocations"]),
    "outcomes": dict(collections.Counter(c["outcome"] for c in corr if c.get("auth_id"))),
    "authorized_sha_observed_as_drift": sum(1 for c in corr if c.get("same_sha_observed_as_drift_in_env")),
    "controlled_env_records_without_authorization_marker": ctrl_unbound,
}
(BASE / "AUTHORIZATION_CORRELATION.json").write_text(json.dumps({"summary": summary, "revocations": AU["revocations"], "authorizations": corr}, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps({k: v for k, v in summary.items() if k != "controlled_env_records_without_authorization_marker"}, indent=1))
print("UNBOUND_RECORDS", len(ctrl_unbound))
for c in corr:
    if c.get("same_sha_observed_as_drift_in_env"):
        print("AUTH_SHA_DRIFT", c["auth_id"], c["environment"], c["outcome"], c["same_sha_observed_as_drift_in_env"])
