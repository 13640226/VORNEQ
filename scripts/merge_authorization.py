"""Fail-closed merge authorization gate (GOV_BREACH_01).

A pull request may only be merged into main when the repository owner has
posted a comment that binds an explicit authorization to the exact head SHA:

    OWNER-AUTH-MERGE <AUTH-ID> PR #<number> @ <40-hex head sha> BASE @ <40-hex base sha>

An authorization is withdrawn by a later owner comment:

    OWNER-AUTH-REVOKE PR #<number>

The result is published as the commit status ``merge-authorization`` on the
current head SHA. Every error or unclear state results in ``failure``.

Only the Python standard library is used. The script never executes code
from the pull request; it reads GitHub API data only.
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass

STATUS_CONTEXT = "merge-authorization"
DEFAULT_OWNER_LOGIN = "13640226"

_AUTH_RE = re.compile(
    r"OWNER-AUTH-MERGE\s+(?P<auth_id>[A-Za-z0-9][A-Za-z0-9._-]{2,79})"
    r"\s+PR\s+#(?P<pr>\d+)\s+@\s+(?P<sha>[0-9a-f]{40})"
    r"\s+BASE\s+@\s+(?P<base_sha>[0-9a-f]{40})"
)
_REVOKE_RE = re.compile(r"OWNER-AUTH-REVOKE\s+PR\s+#(?P<pr>\d+)(?:\s+--\s+[^\r\n]*)?")
_SHA_RE = re.compile(r"[0-9a-f]{40}")
MERGE_QUEUE_ENTRY_ALLOWED_STATES = frozenset({"AWAITING_CHECKS", "QUEUED", "MERGEABLE"})


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str
    auth_id: str | None = None
    comment_id: int | None = None


def _is_owner(comment: dict, owner_login: str) -> bool:
    user = comment.get("user") or {}
    return (
        user.get("login") == owner_login
        and user.get("type", "User") == "User"
        and comment.get("author_association") == "OWNER"
    )


def decide(
    pr_number: int,
    head_sha: str,
    base_sha: str,
    comments: list[dict],
    owner_login: str = DEFAULT_OWNER_LOGIN,
) -> Decision:
    """Return the merge decision for one pull request.

    Rules (all must hold, otherwise DENY):
      1. author is the owner account with author_association OWNER
      2. the PR number in the comment equals this PR
      3. head and base SHAs in the comment equal the current PR values
      4. the comment was never edited (created_at == updated_at)
      5. no owner revoke comment for this PR was posted after it
    """
    if not isinstance(pr_number, int) or pr_number <= 0:
        return Decision(False, "invalid pull request number")
    if not isinstance(head_sha, str) or not _SHA_RE.fullmatch(head_sha):
        return Decision(False, "invalid head sha")
    if not isinstance(base_sha, str) or not _SHA_RE.fullmatch(base_sha):
        return Decision(False, "invalid base sha")
    if not isinstance(comments, list):
        return Decision(False, "comment list unavailable")

    try:
        ordered = sorted(comments, key=lambda c: (c["created_at"], c["id"]))
    except (KeyError, TypeError):
        return Decision(False, "malformed comment data")

    valid: Decision | None = None
    for comment in ordered:
        if not _is_owner(comment, owner_login):
            continue
        body = (comment.get("body") or "").strip()

        revoke = _REVOKE_RE.fullmatch(body)
        if revoke and int(revoke.group("pr")) == pr_number:
            valid = None
            continue

        match = _AUTH_RE.fullmatch(body)
        if not match:
            continue
        if int(match.group("pr")) != pr_number:
            continue
        if match.group("sha") != head_sha or match.group("base_sha") != base_sha:
            continue
        if comment.get("updated_at") != comment.get("created_at"):
            continue
        valid = Decision(
            True,
            f"authorized by {match.group('auth_id')}",
            auth_id=match.group("auth_id"),
            comment_id=comment.get("id"),
        )

    if valid is None:
        return Decision(False, f"no valid owner authorization for {head_sha[:12]}")
    return valid



def require_unique_open_head(pr_number: int, head_sha: str, open_pulls: list[dict]) -> Decision:
    """MA-01: DENY unless exactly one open PR in the repository uses this head SHA.

    Scope intentionally includes PRs targeting other branches. This is only a
    mitigation: the final gate repeats this inventory check, but the subsequent
    SHA-scoped status write is not atomic with the inventory read.
    """
    if not isinstance(open_pulls, list) or not open_pulls:
        return Decision(False, "open pull-request inventory unavailable or empty")
    matching_numbers: list[int] = []
    seen_numbers: set[int] = set()
    for item in open_pulls:
        if not isinstance(item, dict):
            return Decision(False, "malformed open pull-request inventory")
        number = item.get("number")
        head = item.get("head")
        if (
            not isinstance(number, int)
            or number <= 0
            or number in seen_numbers
            or item.get("state") != "open"
            or not isinstance(head, dict)
            or not isinstance(head.get("sha"), str)
            or not _SHA_RE.fullmatch(head["sha"])
        ):
            return Decision(False, "malformed or ambiguous open pull-request inventory")
        seen_numbers.add(number)
        if head["sha"] == head_sha:
            matching_numbers.append(number)
    if matching_numbers != [pr_number]:
        return Decision(False, "head SHA is shared, missing, or owned by another open PR")
    return Decision(True, "unique open PR for head SHA")


class GitHubClient:
    def __init__(self, token: str, repository: str, api_url: str = "https://api.github.com"):
        if not token or not repository:
            raise RuntimeError("missing token or repository")
        self.token = token
        self.repository = repository
        self.api_url = api_url.rstrip("/")

    def _request(self, method: str, path: str, payload: dict | None = None):
        data = None if payload is None else json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.api_url}{path}",
            data=data,
            method=method,
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "vorneq-merge-authorization",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 - fixed https host
            body = resp.read().decode("utf-8")
            return json.loads(body) if body else None

    def pull_request(self, number: int) -> dict:
        return self._request("GET", f"/repos/{self.repository}/pulls/{number}")

    def issue_comments(self, number: int) -> list[dict]:
        comments: list[dict] = []
        page = 1
        while True:
            batch = self._request(
                "GET",
                f"/repos/{self.repository}/issues/{number}/comments?per_page=100&page={page}",
            )
            if not isinstance(batch, list):
                raise RuntimeError("unexpected comment response")
            comments.extend(batch)
            if len(batch) < 100:
                return comments
            page += 1
            if page > 50:
                raise RuntimeError("too many comment pages")

    def open_pulls(self) -> list[dict]:
        """List ALL open PRs (all bases), failing closed on API/pagination errors."""
        pulls: list[dict] = []
        for page in range(1, 51):
            batch = self._request(
                "GET",
                f"/repos/{self.repository}/pulls?state=open&per_page=100&page={page}",
            )
            if not isinstance(batch, list):
                raise RuntimeError("unexpected open PR inventory response")
            pulls.extend(batch)
            if len(batch) < 100:
                return pulls
        raise RuntimeError("open PR inventory page limit exceeded")

    def _graphql(self, query: str, variables: dict) -> dict:
        data = json.dumps({"query": query, "variables": variables}).encode("utf-8")
        req = urllib.request.Request(
            "https://api.github.com/graphql",
            data=data,
            method="POST",
            headers={
                "Authorization": f"Bearer {self.token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
                "User-Agent": "vorneq-merge-authorization",
                "Content-Type": "application/json",
            },
        )
        with urllib.request.urlopen(req, timeout=30) as resp:
            result = json.loads(resp.read().decode("utf-8"))
        if not isinstance(result, dict) or result.get("errors"):
            raise RuntimeError("GitHub GraphQL merge-queue query failed")
        payload = result.get("data")
        if not isinstance(payload, dict):
            raise RuntimeError("GitHub GraphQL returned no data")
        return payload

    def merge_queue_members(self, target_number: int) -> list[dict]:
        """Return every queued PR through the target entry, in queue order.

        The merge_group webhook does not enumerate member PRs. Resolve them
        through the target PR's MergeQueueEntry and the queue Entries
        connection; any missing permission, pagination gap or malformed
        response fails closed.
        """
        owner, name = self.repository.split("/", 1)
        query = """
        query($owner: String!, $name: String!, $number: Int!, $after: String) {
          repository(owner: $owner, name: $name) {
            pullRequest(number: $number) {
              mergeQueueEntry {
                position
                solo
                state
                mergeQueue {
                  entries(first: 100, after: $after) {
                    nodes {
                      position
                      solo
                      state
                      pullRequest {
                        number
                        state
                        isDraft
                        headRefOid
                        baseRefName
                        baseRefOid
                      }
                    }
                    pageInfo { hasNextPage endCursor }
                  }
                }
              }
            }
          }
        }
        """
        after = None
        target_position = None
        target_queue_state_snapshot = None
        entries: list[dict] = []
        for _ in range(50):
            data = self._graphql(query, {
                "owner": owner, "name": name, "number": target_number, "after": after,
            })
            repository = data.get("repository") or {}
            target_pr = repository.get("pullRequest") or {}
            target_entry = target_pr.get("mergeQueueEntry")
            if not isinstance(target_entry, dict):
                raise RuntimeError("target PR has no readable merge-queue entry")
            target_solo = target_entry.get("solo")
            if target_solo is not False:
                raise RuntimeError("target merge-queue entry is solo, unknown or invalid")
            position = target_entry.get("position")
            if not isinstance(position, int) or position <= 0:
                raise RuntimeError("invalid merge-queue target position")
            target_queue_state = target_entry.get("state")
            if target_queue_state not in MERGE_QUEUE_ENTRY_ALLOWED_STATES:
                raise RuntimeError("target merge-queue entry state unavailable or ineligible")
            if target_queue_state_snapshot is None:
                target_queue_state_snapshot = target_queue_state
            elif target_queue_state != target_queue_state_snapshot:
                raise RuntimeError("merge-queue target state changed during pagination")
            if target_position is None:
                target_position = position
            elif target_position != position:
                raise RuntimeError("merge-queue target position changed during pagination")
            queue = target_entry.get("mergeQueue") or {}
            connection = queue.get("entries") or {}
            nodes = connection.get("nodes")
            page_info = connection.get("pageInfo") or {}
            if not isinstance(nodes, list) or not isinstance(page_info.get("hasNextPage"), bool):
                raise RuntimeError("malformed merge-queue entries connection")
            for node in nodes:
                if not isinstance(node, dict):
                    raise RuntimeError("malformed merge-queue entry")
                entry_position = node.get("position")
                pull = node.get("pullRequest")
                if not isinstance(entry_position, int) or not isinstance(pull, dict):
                    raise RuntimeError("merge-queue entry missing position or PR")
                if entry_position <= target_position:
                    entries.append({
                        "position": entry_position,
                        "solo": node.get("solo"),
                        "queue_state": node.get("state"),
                        "number": pull.get("number"),
                        "state": pull.get("state"),
                        "draft": pull.get("isDraft"),
                        "head_sha": pull.get("headRefOid"),
                        "base_ref": pull.get("baseRefName"),
                        "base_sha": pull.get("baseRefOid"),
                    })
            if not page_info["hasNextPage"]:
                break
            cursor = page_info.get("endCursor")
            if not isinstance(cursor, str) or not cursor or cursor == after:
                raise RuntimeError("merge-queue pagination cursor invalid")
            after = cursor
        else:
            raise RuntimeError("merge-queue pagination page limit exceeded")

        entries.sort(key=lambda item: item["position"])
        positions = [item["position"] for item in entries]
        if target_position is None or positions != list(range(1, target_position + 1)):
            raise RuntimeError("merge-queue membership is incomplete or ambiguous")
        if any(item.get("solo") is not False for item in entries):
            raise RuntimeError("solo or unknown merge-queue entry cannot be grouped safely")
        if any(item.get("queue_state") not in MERGE_QUEUE_ENTRY_ALLOWED_STATES for item in entries):
            raise RuntimeError("merge-queue entry state unavailable or ineligible")
        if entries[-1].get("queue_state") != target_queue_state:
            raise RuntimeError("target merge-queue entry state changed during readback")
        if entries[-1].get("number") != target_number:
            raise RuntimeError("target PR is not the final entry in its merge group")
        return entries

    def set_status(self, sha: str, state: str, description: str) -> None:
        self._request(
            "POST",
            f"/repos/{self.repository}/statuses/{sha}",
            {"state": state, "context": STATUS_CONTEXT, "description": description[:140]},
        )


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN", "")
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    owner_login = os.environ.get("MERGE_AUTH_OWNER_LOGIN", DEFAULT_OWNER_LOGIN)
    head_sha = None
    client = None
    try:
        pr_number = int(os.environ.get("PR_NUMBER", "0"))
        client = GitHubClient(token, repository)
        pr = client.pull_request(pr_number)
        head_sha = pr["head"]["sha"]
        base_sha = pr.get("base", {}).get("sha")
        evaluator_sha = os.environ.get("MERGE_AUTH_EVALUATOR_SHA", "")
        if not _SHA_RE.fullmatch(evaluator_sha):
            client.set_status(head_sha, "failure", "trusted evaluator SHA missing or invalid")
            print("DENY: trusted evaluator SHA missing or invalid")
            return 1
        if evaluator_sha != base_sha:
            client.set_status(head_sha, "failure", "evaluator SHA does not match PR base")
            print("DENY: evaluator SHA does not match PR base")
            return 1
        print(f"Evaluator provenance: {evaluator_sha}")
        if pr.get("state") != "open":
            # A closed or merged PR can no longer be merged; no status is written.
            print(f"SKIP: PR #{pr_number} is {pr.get('state')}")
            return 0
        # MA-02: retargeting away from main must invalidate any stale success.
        # The workflow has no base-branch event filter and subscribes to "edited".
        if pr.get("base", {}).get("ref") != "main" or not isinstance(base_sha, str) or not _SHA_RE.fullmatch(base_sha):
            client.set_status(head_sha, "failure", "PR does not target main")
            print("DENY: base branch is not main")
            return 1
        if pr.get("draft"):
            client.set_status(head_sha, "failure", "draft PR is not merge-ready")
            print("DENY: PR is draft")
            return 1

        decision = decide(pr_number, head_sha, base_sha, client.issue_comments(pr_number), owner_login)
        if decision.allowed:
            # MA-01: commit status is SHA-scoped; block duplicate open PR heads.
            uniqueness = require_unique_open_head(pr_number, head_sha, client.open_pulls())
            if not uniqueness.allowed:
                decision = uniqueness
            else:
                # MA-02: re-read right before publishing success so a changed
                # head/base/state/draft does not use stale metadata.
                final_inventory = client.open_pulls()
                final_uniqueness = require_unique_open_head(pr_number, head_sha, final_inventory)
                latest = client.pull_request(pr_number)
                if not final_uniqueness.allowed:
                    decision = final_uniqueness
                elif (
                    latest.get("state") != "open"
                    or latest.get("head", {}).get("sha") != head_sha
                    or latest.get("base", {}).get("ref") != "main"
                    or latest.get("base", {}).get("sha") != base_sha
                    or latest.get("draft")
                ):
                    decision = Decision(False, "PR head, base, draft or state changed during evaluation")
                else:
                    final_decision = decide(
                        pr_number, head_sha, base_sha,
                        client.issue_comments(pr_number), owner_login
                    )
                    if not final_decision.allowed:
                        decision = final_decision
        state = "success" if decision.allowed else "failure"
        client.set_status(head_sha, state, decision.reason)
        print(f"{'ALLOW' if decision.allowed else 'DENY'} PR #{pr_number} @ {head_sha}: {decision.reason}")
        # The required GitHub Actions check-run is this job itself. DENY must
        # fail the job so the required check cannot turn green merely because
        # the evaluator successfully published a failing legacy commit status.
        # The required check must be configured to require this job from the
        # GitHub Actions App; the commit status remains supplemental telemetry.
        return 0 if decision.allowed else 1
    except (urllib.error.URLError, RuntimeError, KeyError, ValueError, TypeError) as exc:
        print(f"DENY (fail-closed): {type(exc).__name__}", file=sys.stderr)
        if client is not None and head_sha:
            try:
                client.set_status(head_sha, "failure", "evaluation error (fail-closed)")
            except Exception:  # noqa: BLE001 - best effort, already failing closed
                pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
