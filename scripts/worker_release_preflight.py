"""Read-only GitHub preflight; intentionally has no live deployment path."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from scripts.deploy_control import GitHub, CI_MAIN_CHECKS, SECURITY_MAIN_CHECKS, deployment_succeeded
from scripts.worker_release_governance import OWNER, SHA, Hold

REPO = "13640226/VORNEQ"


def verify_github(gh, sha, actor, triggering_actor, ref):
    if actor != OWNER or triggering_actor != OWNER or ref != "refs/heads/main":
        raise Hold("WORKER_OWNER_MAIN_REQUIRED")
    if not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise Hold("WORKER_SHA_INVALID")
    branch = gh.request("GET", "/branches/main")
    if branch.get("protected") is not True or branch.get("commit", {}).get("sha") != sha:
        raise Hold("WORKER_MAIN_DRIFT")
    rules = gh.request("GET", "/rules/branches/main")
    if not isinstance(rules, list):
        raise Hold("WORKER_RULES_UNVERIFIED")
    if not any(r.get("type") == "pull_request" for r in rules):
        raise Hold("WORKER_RULES_UNVERIFIED")
    required = CI_MAIN_CHECKS | SECURITY_MAIN_CHECKS | {"merge-authorization"}
    if not any(r.get("type") == "required_status_checks"
               and r.get("parameters", {}).get("strict_required_status_checks_policy") is True
               and required <= {c.get("context") for c in r["parameters"].get("required_status_checks", [])
                                if c.get("integration_id") == 15368}
               for r in rules):
        raise Hold("WORKER_RULES_UNVERIFIED")
    gh._workflow_jobs(sha, "ci.yml", CI_MAIN_CHECKS | {"worker-dependencies (3.14)"}, frozenset({"push"}))
    gh._workflow_jobs(sha, "security.yml", SECURITY_MAIN_CHECKS, frozenset({"push", "schedule"}))
    staged = gh.deployments("staging", sha)
    if (not isinstance(staged, list) or not staged or len(staged) >= 100
            or any(not isinstance(item, dict) or item.get("sha") != sha
                   or item.get("environment") != "staging"
                   or type(item.get("id")) is not int for item in staged)):
        raise Hold("WORKER_WEB_RELEASE_UNVERIFIED")
    if not any(deployment_succeeded(gh.deployment_statuses(item["id"])) for item in staged):
        raise Hold("WORKER_WEB_RELEASE_UNVERIFIED")
    # The controlled staging receipt is not a proof of current Render runtime.
    if gh.request("GET", "/branches/main").get("commit", {}).get("sha") != sha:
        raise Hold("WORKER_MAIN_DRIFT")
    return "WORKER_GITHUB_PREFLIGHT_PASS"


def main():
    try:
        if os.getenv("GITHUB_REPOSITORY") != REPO:
            raise Hold("WORKER_REPOSITORY_REFUSED")
        gh = GitHub(os.getenv("GITHUB_TOKEN", ""), REPO)
        print(verify_github(gh, os.getenv("WORKER_RELEASE_SHA"), os.getenv("GITHUB_ACTOR"),
                            os.getenv("GITHUB_TRIGGERING_ACTOR"), os.getenv("GITHUB_REF")))
    except Exception:
        print("WORKER_GITHUB_PREFLIGHT_HOLD", file=sys.stderr)
        return 1
    # No trusted hosted process inventory, durable barrier, receipt store or
    # trigger adapter has been provisioned. Never report deployment success.
    print("WORKER_LIVE_EVIDENCE_HOLD — LIVE_TRIGGER_DISABLED", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())
