"""Merge-queue authorization evaluator.

Publishes merge-authorization on the synthetic merge-group SHA only after every
PR in the group has a fresh owner authorization bound to its exact head SHA and
current main base SHA. No pull-request code is checked out or executed.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from merge_authorization import DEFAULT_OWNER_LOGIN, GitHubClient, decide, require_unique_open_head

_SHA_RE = re.compile(r"[0-9a-f]{40}")


def evaluate(event: dict, client: GitHubClient, owner_login: str = DEFAULT_OWNER_LOGIN) -> tuple[str, str]:
    if not isinstance(event, dict) or event.get("action") != "checks_requested":
        raise RuntimeError("unexpected merge_group event")
    group = event.get("merge_group")
    if not isinstance(group, dict):
        raise RuntimeError("merge_group payload missing")
    group_sha = group.get("head_sha")
    base_sha = group.get("base_sha")
    if not isinstance(group_sha, str) or not _SHA_RE.fullmatch(group_sha):
        raise RuntimeError("invalid merge-group head SHA")
    if not isinstance(base_sha, str) or not _SHA_RE.fullmatch(base_sha):
        raise RuntimeError("invalid merge-group base SHA")
    if group.get("base_ref") not in ("refs/heads/main", "main"):
        raise RuntimeError("merge group does not target main")
    members = group.get("pull_requests")
    if not isinstance(members, list) or not members:
        raise RuntimeError("merge group contains no pull requests")

    snapshots = []
    seen = set()
    for member in members:
        number = member.get("number") if isinstance(member, dict) else None
        payload_head = (member.get("head") or {}).get("sha") if isinstance(member, dict) else None
        if not isinstance(number, int) or number <= 0 or number in seen:
            raise RuntimeError("invalid or duplicate PR in merge group")
        seen.add(number)
        pr = client.pull_request(number)
        head = (pr.get("head") or {}).get("sha")
        base = pr.get("base") or {}
        pr_base_sha = base.get("sha")
        if (pr.get("state") != "open" or pr.get("draft")
                or base.get("ref") != "main"
                or not isinstance(head, str) or not _SHA_RE.fullmatch(head)
                or head != payload_head
                or not isinstance(pr_base_sha, str) or not _SHA_RE.fullmatch(pr_base_sha)):
            raise RuntimeError(f"PR #{number} changed or is not eligible")
        # Bind every PR to the exact synthetic merge group's base.
        if pr_base_sha != base_sha:
            raise RuntimeError(f"PR #{number} base SHA does not match merge-group base SHA")
        decision = decide(number, head, pr_base_sha, client.issue_comments(number), owner_login)
        if not decision.allowed:
            raise RuntimeError(f"PR #{number} authorization denied: {decision.reason}")
        unique = require_unique_open_head(number, head, client.open_pulls())
        if not unique.allowed:
            raise RuntimeError(f"PR #{number} shared-head denial: {unique.reason}")
        snapshots.append((number, head, pr_base_sha))

    # Final readback immediately before publishing the merge-group status.
    for number, expected_head, expected_base in snapshots:
        latest = client.pull_request(number)
        base = latest.get("base") or {}
        if (latest.get("state") != "open" or latest.get("draft")
                or (latest.get("head") or {}).get("sha") != expected_head
                or base.get("ref") != "main" or base.get("sha") != expected_base):
            raise RuntimeError(f"PR #{number} changed during final readback")
        decision = decide(number, expected_head, expected_base,
                          client.issue_comments(number), owner_login)
        if not decision.allowed:
            raise RuntimeError(f"PR #{number} authorization changed: {decision.reason}")
    return group_sha, f"authorized merge group with {len(snapshots)} PR(s)"


def main() -> int:
    client = None
    group_sha = None
    try:
        token = os.environ.get("GITHUB_TOKEN", "")
        repository = os.environ.get("GITHUB_REPOSITORY", "")
        owner = os.environ.get("MERGE_AUTH_OWNER_LOGIN", DEFAULT_OWNER_LOGIN)
        event_path = os.environ.get("GITHUB_EVENT_PATH", "")
        if not event_path:
            raise RuntimeError("GITHUB_EVENT_PATH missing")
        with open(event_path, "r", encoding="utf-8") as stream:
            event = json.load(stream)
        group = event.get("merge_group", {}) if isinstance(event, dict) else {}
        group_sha = group.get("head_sha") if isinstance(group, dict) else None
        client = GitHubClient(token, repository)
        sha, reason = evaluate(event, client, owner)
        client.set_status(sha, "success", reason)
        print(f"ALLOW merge group @ {sha}: {reason}")
        return 0
    except (OSError, ValueError, KeyError, TypeError, urllib.error.URLError, RuntimeError) as exc:
        print(f"DENY merge group (fail-closed): {type(exc).__name__}: {exc}", file=sys.stderr)
        if client is not None and isinstance(group_sha, str) and _SHA_RE.fullmatch(group_sha):
            try:
                client.set_status(group_sha, "failure", "merge-group authorization denied (fail-closed)")
            except Exception:
                pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
