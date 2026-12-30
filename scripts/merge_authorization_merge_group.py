"""Fail-closed evaluator for GitHub merge_group checks.

This file is loaded only from the trusted default branch by the workflow.
It never checks out or executes pull-request code. The merge-group status is
published on the synthetic merge-group head SHA, not on a member PR head.
"""
from __future__ import annotations

import os
import re
import sys
import urllib.error

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from merge_authorization import (
    DEFAULT_OWNER_LOGIN,
    GitHubClient,
    WorkflowIdentity,
    read_event,
    MERGE_QUEUE_ENTRY_ALLOWED_STATES,
    decide,
    require_unique_open_head,
)

_SHA_RE = re.compile(r"[0-9a-f]{40}")
_QUEUE_REF_RE = re.compile(r"(?:refs/heads/)?gh-readonly-queue/main/pr-([1-9][0-9]*)(?:-([0-9a-f]{7,40}))?")


def _valid_sha(value: object) -> bool:
    return isinstance(value, str) and _SHA_RE.fullmatch(value) is not None


def evaluate(event: dict, client: GitHubClient, owner_login: str = DEFAULT_OWNER_LOGIN,
             identity: WorkflowIdentity | None = None) -> tuple[str, str, tuple[str, ...]]:
    if not isinstance(event, dict) or event.get("action") != "checks_requested":
        raise RuntimeError("unexpected merge_group event")
    group = event.get("merge_group")
    if not isinstance(group, dict):
        raise RuntimeError("merge_group payload missing")

    group_sha = group.get("head_sha")
    base_sha = group.get("base_sha")
    if not _valid_sha(group_sha) or not _valid_sha(base_sha):
        raise RuntimeError("invalid merge-group head/base SHA")
    if group.get("base_ref") not in ("refs/heads/main", "main"):
        raise RuntimeError("merge group does not target main")

    head_ref = group.get("head_ref")
    queue_ref = _QUEUE_REF_RE.fullmatch(head_ref) if isinstance(head_ref, str) else None
    if queue_ref is None:
        raise RuntimeError("merge-group head_ref is missing or not a main queue ref")
    target_number = int(queue_ref.group(1))
    target_head_prefix = queue_ref.group(2)

    # The webhook payload does not enumerate member PRs. Resolve the queue
    # entries through the target PR's GraphQL MergeQueueEntry and include every
    # preceding entry represented in this merge group.
    client.require_sha_not_revoked(group_sha)
    members = client.merge_queue_members(target_number)
    if not isinstance(members, list) or not members:
        raise RuntimeError("merge-queue member inventory unavailable or empty")

    snapshots: list[tuple[int, str, str, str]] = []
    authorizations = {}
    seen: set[int] = set()
    for member in members:
        number = member.get("number") if isinstance(member, dict) else None
        payload_head = member.get("head_sha") if isinstance(member, dict) else None
        member_base = member.get("base_sha") if isinstance(member, dict) else None
        queue_state = member.get("queue_state") if isinstance(member, dict) else None
        if not isinstance(number, int) or number <= 0 or number in seen:
            raise RuntimeError("invalid or duplicate PR in merge-queue inventory")
        seen.add(number)
        if (member.get("state") != "OPEN" or member.get("draft") is not False
                or queue_state not in MERGE_QUEUE_ENTRY_ALLOWED_STATES
                or member.get("base_ref") != "main"
                or not _valid_sha(payload_head) or member_base != base_sha):
            raise RuntimeError(f"PR #{number} queue entry is stale or ineligible")

        pr = client.pull_request(number)
        if identity is not None:
            identity.require_pr(pr, number, payload_head)
            identity.record(number, payload_head)
        head = (pr.get("head") or {}).get("sha")
        base = pr.get("base") or {}
        pr_base_sha = base.get("sha")
        if (pr.get("state") != "open" or pr.get("draft") is not False
                or base.get("ref") != "main"
                or not _valid_sha(head) or head != payload_head
                or not _valid_sha(pr_base_sha) or pr_base_sha != base_sha):
            raise RuntimeError(f"PR #{number} changed or is not eligible")

        client.require_sha_not_revoked(head)
        decision = decide(number, head, pr_base_sha,
                          client.issue_comments(number), owner_login)
        if not decision.allowed:
            raise RuntimeError(f"PR #{number} authorization denied: {decision.reason}")
        snapshots.append((number, head, pr_base_sha, queue_state))
        authorizations[number] = decision

    if snapshots[-1][0] != target_number:
        raise RuntimeError("queue-ref target PR does not match final queue entry")
    if target_head_prefix and not snapshots[-1][1].startswith(target_head_prefix):
        raise RuntimeError("queue-ref target head prefix does not match live PR head SHA")

    # Final PR readback: refresh state, head, base and owner authorization.
    for number, expected_head, expected_base, _ in snapshots:
        latest = client.pull_request(number)
        if identity is not None:
            identity.require_pr(latest, number, expected_head)
        base = latest.get("base") or {}
        if (latest.get("state") != "open" or latest.get("draft") is not False
                or (latest.get("head") or {}).get("sha") != expected_head
                or base.get("ref") != "main" or base.get("sha") != expected_base):
            raise RuntimeError(f"PR #{number} changed during final readback")
        decision = decide(number, expected_head, expected_base,
                          client.issue_comments(number), owner_login)
        if not decision.allowed or decision != authorizations[number]:
            raise RuntimeError(f"PR #{number} authorization changed during evaluation")

    # Re-fetch the complete open-PR inventory at the final gate, then check
    # every member again. Any API or pagination error raises and fails closed.
    final_members = client.merge_queue_members(target_number)
    final_signature = [
        (item.get("number"), item.get("head_sha"), item.get("base_sha"), item.get("queue_state"))
        for item in final_members
    ]
    expected_signature = list(snapshots)
    if final_signature != expected_signature:
        raise RuntimeError("merge-queue membership changed during final readback")

    final_inventory = client.open_pulls()
    for number, expected_head, _, _ in snapshots:
        unique = require_unique_open_head(number, expected_head, final_inventory)
        if not unique.allowed:
            raise RuntimeError(f"PR #{number} final uniqueness denied: {unique.reason}")

    # One last per-PR readback after inventory validation, immediately before
    # the caller publishes the synthetic merge-group status.
    for number, expected_head, expected_base, _ in snapshots:
        latest = client.pull_request(number)
        if identity is not None:
            identity.require_pr(latest, number, expected_head)
        base = latest.get("base") or {}
        if (latest.get("state") != "open" or latest.get("draft") is not False
                or (latest.get("head") or {}).get("sha") != expected_head
                or base.get("ref") != "main" or base.get("sha") != expected_base):
            raise RuntimeError(f"PR #{number} changed after final inventory readback")
        final_decision = decide(number, expected_head, expected_base,
                                client.issue_comments(number), owner_login)
        if not final_decision.allowed or final_decision != authorizations[number]:
            raise RuntimeError(f"PR #{number} authorization changed at final gate: {final_decision.reason}")
    return group_sha, f"authorized merge group with {len(snapshots)} PR(s)", tuple(head for _, head, _, _ in snapshots)


def main() -> int:
    client = None
    group_sha = None
    try:
        token = os.environ.get("GITHUB_TOKEN", "")
        repository = os.environ.get("GITHUB_REPOSITORY", "")
        owner = os.environ.get("MERGE_AUTH_OWNER_LOGIN", DEFAULT_OWNER_LOGIN)
        event = read_event()
        identity = WorkflowIdentity.from_environment(frozenset({"merge_group"}), event)
        client = GitHubClient(token, repository)
        identity.verify_run(client)
        group_sha = identity.head_sha
        client.begin_evaluation(group_sha)
        sha, reason, member_heads = evaluate(event, client, owner, identity)
        if sha != identity.head_sha:
            raise RuntimeError("decision target differs from workflow group identity")
        identity.verify_run(client)
        for head in (*member_heads, sha):
            client.require_sha_not_revoked(head)
        client.set_status(sha, "success", reason)
        # Re-read all exact member SHA markers and the synthetic target.
        # This is not an atomic merge lock; any error attempts group failure.
        for head in (*member_heads, sha):
            client.require_sha_not_revoked(head)
        print(f"ALLOW merge group @ {sha}: {reason}")
        return 0
    except (OSError, ValueError, KeyError, TypeError, urllib.error.URLError, RuntimeError) as exc:
        print(f"DENY merge group (fail-closed): {type(exc).__name__}: {exc}", file=sys.stderr)
        if client is not None and _valid_sha(group_sha):
            try:
                client.set_status(group_sha, "failure", "merge-group authorization denied (fail-closed)")
            except Exception:
                print("M03_FAILURE_STATUS_UNCONFIRMED", file=sys.stderr)
        else:
            print("M03_NO_VERIFIED_TARGET_NO_STATUS", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
