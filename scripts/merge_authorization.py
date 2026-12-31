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
import time
import urllib.error
import urllib.request
import urllib.parse
from dataclasses import dataclass

STATUS_CONTEXT = "merge-authorization"
REVOKE_STATUS_CONTEXT = "merge-authorization/revoke"
_REVOCATION_PAGE_SIZE = 100
_REVOCATION_MAX_PAGES = 50
DEFAULT_OWNER_LOGIN = "13640226"
# Immutable GitHub account ID observed from the repository owner readback.
# Login is an additional consistency check, never a substitute for this ID.
OWNER_USER_ID = 199411505

_AUTH_RE = re.compile(
    r"OWNER-AUTH-MERGE\s+(?P<auth_id>[A-Za-z0-9][A-Za-z0-9._-]{2,79})"
    r"\s+PR\s+#(?P<pr>\d+)\s+@\s+(?P<sha>[0-9a-f]{40})"
    r"\s+BASE\s+@\s+(?P<base_sha>[0-9a-f]{40})"
)
_REVOKE_RE = re.compile(r"OWNER-AUTH-REVOKE\s+PR\s+#(?P<pr>\d+)(?:\s+--\s+[^\r\n]*)?")
_SHA_RE = re.compile(r"[0-9a-f]{40}")
MERGE_QUEUE_ENTRY_ALLOWED_STATES = frozenset({"AWAITING_CHECKS", "QUEUED", "MERGEABLE"})


REPOSITORY_ID = 1353191076
REPOSITORY_NAME = "13640226/VORNEQ"
WORKFLOW_ID = 407941205
WORKFLOW_PATH = ".github/workflows/merge-authorization.yml"
WORKFLOW_REF = f"{REPOSITORY_NAME}/{WORKFLOW_PATH}@refs/heads/main"
_GROUP_REF_RE = re.compile(r"(?:refs/heads/)?gh-readonly-queue/main/pr-([1-9][0-9]*)(?:-[0-9a-f]{7,40})?")
_PR_EVENTS = frozenset({"pull_request_target", "issue_comment"})


def _positive_id(value: str) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"[1-9][0-9]{0,19}", value):
        raise RuntimeError("invalid workflow identity number")
    return int(value)


def _same_repository(value: object) -> bool:
    return isinstance(value, dict) and type(value.get("id")) is int and value["id"] == REPOSITORY_ID


@dataclass(frozen=True)
class WorkflowIdentity:
    repository_id: int
    pr_number: int
    head_sha: str
    base_sha: str
    evaluator_sha: str
    run_id: int
    run_attempt: int
    event_name: str
    workflow_sha: str
    workflow_ref: str

    @classmethod
    def from_environment(cls, allowed_events: frozenset[str], event: dict) -> WorkflowIdentity:
        # Runner default vars are compared to independently wired context values.
        for runner, wired in (
            ("GITHUB_REPOSITORY_ID", "MERGE_AUTH_REPOSITORY_ID"),
            ("GITHUB_RUN_ID", "MERGE_AUTH_RUN_ID"),
            ("GITHUB_RUN_ATTEMPT", "MERGE_AUTH_RUN_ATTEMPT"),
            ("GITHUB_EVENT_NAME", "MERGE_AUTH_EVENT_NAME"),
            ("GITHUB_WORKFLOW_SHA", "MERGE_AUTH_WORKFLOW_SHA"),
            ("GITHUB_WORKFLOW_REF", "MERGE_AUTH_WORKFLOW_REF"),
        ):
            if not os.environ.get(runner) or os.environ.get(runner) != os.environ.get(wired):
                raise RuntimeError("missing or mismatched workflow context")
        repository_id = _positive_id(os.environ["GITHUB_REPOSITORY_ID"])
        event_name = os.environ["GITHUB_EVENT_NAME"]
        if (repository_id != REPOSITORY_ID or os.environ.get("GITHUB_REPOSITORY") != REPOSITORY_NAME
                or event_name not in allowed_events or not isinstance(event, dict)
                or not _same_repository(event.get("repository"))
                or event["repository"].get("full_name") != REPOSITORY_NAME):
            raise RuntimeError("repository or event identity mismatch")
        identity = cls(
            repository_id, _positive_id(os.environ.get("MERGE_AUTH_TARGET_PR", "")),
            os.environ.get("MERGE_AUTH_TARGET_HEAD_SHA", ""),
            os.environ.get("MERGE_AUTH_TARGET_BASE_SHA", ""),
            os.environ.get("MERGE_AUTH_EVALUATOR_SHA", ""),
            _positive_id(os.environ["GITHUB_RUN_ID"]), _positive_id(os.environ["GITHUB_RUN_ATTEMPT"]),
            event_name, os.environ["GITHUB_WORKFLOW_SHA"], os.environ["GITHUB_WORKFLOW_REF"],
        )
        if (not all(_SHA_RE.fullmatch(s) for s in (
                identity.head_sha, identity.base_sha, identity.evaluator_sha, identity.workflow_sha))
                or identity.base_sha != identity.evaluator_sha
                or identity.workflow_sha != identity.evaluator_sha
                or identity.workflow_ref != WORKFLOW_REF):
            raise RuntimeError("trusted workflow, evaluator or target SHA mismatch")
        if event_name == "pull_request_target":
            if event.get("action") not in {"opened", "synchronize", "reopened", "ready_for_review", "edited", "converted_to_draft"}:
                raise RuntimeError("unexpected PR event action")
            identity.require_pr(event.get("pull_request"), identity.pr_number, identity.head_sha)
            if os.environ.get("GITHUB_SHA") != identity.base_sha:
                raise RuntimeError("PR event base SHA differs from runner SHA")
        elif event_name == "issue_comment":
            issue = event.get("issue")
            if (event.get("action") not in {"created", "edited", "deleted"} or not isinstance(issue, dict)
                    or type(issue.get("number")) is not int or issue["number"] != identity.pr_number
                    or not isinstance(issue.get("pull_request"), dict)
                    or os.environ.get("GITHUB_SHA") != identity.workflow_sha):
                raise RuntimeError("issue-comment target or runner SHA mismatch")
        else:
            group = event.get("merge_group")
            if not isinstance(group, dict):
                raise RuntimeError("merge group payload missing")
            ref = group.get("head_ref")
            match = _GROUP_REF_RE.fullmatch(ref) if isinstance(ref, str) else None
            if (event.get("action") != "checks_requested" or not match
                    or int(match.group(1)) != identity.pr_number
                    or group.get("head_sha") != identity.head_sha or group.get("base_sha") != identity.base_sha
                    or group.get("base_ref") not in ("main", "refs/heads/main")
                    or os.environ.get("GITHUB_SHA") != identity.head_sha):
                raise RuntimeError("merge-group target or runner SHA mismatch")
        return identity

    def require_pr(self, pr: object, number: int, expected_head: str) -> None:
        if not isinstance(pr, dict) or type(pr.get("number")) is not int or pr["number"] != number:
            raise RuntimeError("PR number mismatch")
        head, base = pr.get("head"), pr.get("base")
        if (not isinstance(head, dict) or not isinstance(base, dict)
                or not _same_repository(head.get("repo")) or not _same_repository(base.get("repo"))
                or not _SHA_RE.fullmatch(expected_head) or head.get("sha") != expected_head
                or base.get("sha") != self.base_sha or base.get("ref") != "main"):
            raise RuntimeError("PR repository, head or base identity mismatch")

    @property
    def target_url(self) -> str:
        return f"https://github.com/{REPOSITORY_NAME}/actions/runs/{self.run_id}/attempts/{self.run_attempt}"

    def verify_run(self, client: GitHubClient) -> None:
        # Authenticated GET of this exact attempt, never just latest run metadata.
        run = client.workflow_run_attempt(self.run_id, self.run_attempt)
        expected_run_head = self.workflow_sha if self.event_name == "issue_comment" else self.head_sha
        if (not isinstance(run, dict) or type(run.get("id")) is not int or run["id"] != self.run_id
                or type(run.get("run_attempt")) is not int or run["run_attempt"] != self.run_attempt
                or run.get("event") != self.event_name or not _same_repository(run.get("repository"))
                or run.get("workflow_id") != WORKFLOW_ID or run.get("path") != WORKFLOW_PATH
                or run.get("head_sha") != expected_run_head):
            raise RuntimeError("workflow attempt identity mismatch")
        if self.event_name == "pull_request_target":
            prs = run.get("pull_requests")
            if not isinstance(prs, list) or len(prs) != 1:
                raise RuntimeError("workflow attempt PR association missing or ambiguous")
            self.require_pr(prs[0], self.pr_number, self.head_sha)
        client.status_target_url = self.target_url

    def record(self, number: int, member_head: str) -> None:
        print("B03_WORKFLOW_IDENTITY=" + json.dumps({
            "repository": REPOSITORY_NAME, "repository_id": self.repository_id,
            "pr_number": number, "head_sha": member_head, "base_sha": self.base_sha,
            "evaluator_sha": self.evaluator_sha, "run_id": self.run_id, "run_attempt": self.run_attempt,
            "event": self.event_name, "workflow_sha": self.workflow_sha, "workflow_ref": self.workflow_ref,
            "target_pr": self.pr_number, "target_head_sha": self.head_sha,
        }, sort_keys=True))


def read_event() -> dict:
    path = os.environ.get("GITHUB_EVENT_PATH")
    if not path:
        raise RuntimeError("GITHUB_EVENT_PATH missing")
    with open(path, encoding="utf-8") as stream:
        return json.load(stream)


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str
    auth_id: str | None = None
    comment_id: int | None = None


def _is_owner(comment: dict, owner_login: str) -> bool:
    user = comment.get("user")
    return (
        isinstance(user, dict)
        and type(user.get("id")) is int
        and user["id"] == OWNER_USER_ID
        and isinstance(owner_login, str)
        and bool(owner_login)
        and user.get("login") == owner_login
        and user.get("type") == "User"
        and comment.get("author_association") == "OWNER"
    )


def _claims_owner(comment: dict, owner_login: str) -> bool:
    """Contradictory or incomplete owner-looking records must not hide a revoke."""
    user = comment.get("user")
    return (
        comment.get("author_association") == "OWNER"
        or (isinstance(user, dict) and (
            user.get("id") == OWNER_USER_ID or user.get("login") == owner_login
        ))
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
      1. author matches the immutable owner ID, configured login, User type and OWNER association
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
            if _claims_owner(comment, owner_login):
                return Decision(False, "owner identity missing or inconsistent")
            continue
        raw_body = comment.get("body")
        if not isinstance(raw_body, str):
            return Decision(False, "owner comment body missing or malformed")
        body = raw_body.strip()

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


@dataclass(frozen=True)
class SHARevocationEvidence:
    sha: str
    status_id: int
    recorder: str


class SHARevoked(RuntimeError):
    def __init__(self, evidence: SHARevocationEvidence):
        super().__init__("SHA permanently revoked")
        self.evidence = evidence


class GitHubClient:
    def __init__(self, token: str, repository: str, api_url: str = "https://api.github.com"):
        if not token or not repository:
            raise RuntimeError("missing token or repository")
        self.token = token
        self.repository = repository
        self.api_url = api_url.rstrip("/")
        self.status_target_url: str | None = None

    def _request(self, method: str, path: str, payload: dict | None = None,
                 *, include_link: bool = False):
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
            result = json.loads(body) if body else None
            if include_link:
                return result, resp.headers.get("Link")
            return result

    def workflow_run_attempt(self, run_id: int, attempt: int) -> dict:
        return self._request("GET", f"/repos/{self.repository}/actions/runs/{run_id}/attempts/{attempt}")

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

    def _revocation_next_link(self, link: str | None, sha: str, page: int) -> bool:
        """Validate pagination metadata; never follow a URL supplied by the API."""
        if link is None:
            return False
        if not isinstance(link, str) or not link.strip():
            raise RuntimeError("malformed status pagination link")
        relations: dict[str, int] = {}
        for part in link.split(","):
            match = re.fullmatch(r'<([^<>]+)>;\s*rel="([^"]+)"', part.strip())
            if not match:
                raise RuntimeError("malformed status pagination link")
            url, relation = match.groups()
            parsed = urllib.parse.urlsplit(url)
            allowed_paths = {
                f"/repos/{self.repository}/commits/{sha}/statuses",
                f"/repositories/{REPOSITORY_ID}/commits/{sha}/statuses",
            }
            query = urllib.parse.parse_qs(parsed.query, keep_blank_values=True, strict_parsing=True)
            page_values = query.get("page", [])
            if (parsed.scheme != "https" or parsed.netloc != "api.github.com"
                    or parsed.path not in allowed_paths or parsed.fragment
                    or set(query) != {"per_page", "page"}
                    or query["per_page"] != [str(_REVOCATION_PAGE_SIZE)]
                    or len(page_values) != 1
                    or not re.fullmatch(r"[1-9][0-9]{0,8}", page_values[0])
                    or relation not in {"next", "prev", "first", "last"}
                    or relation in relations):
                raise RuntimeError("inconsistent status pagination link")
            relations[relation] = int(page_values[0])
        if "next" in relations and relations["next"] != page + 1:
            raise RuntimeError("invalid next status page")
        if "prev" in relations and relations["prev"] != page - 1:
            raise RuntimeError("invalid previous status page")
        if "first" in relations and relations["first"] != 1:
            raise RuntimeError("invalid first status page")
        if "last" in relations and (relations["last"] < page
                                    or (relations["last"] > page) != ("next" in relations)):
            raise RuntimeError("inconsistent last status page")
        return "next" in relations

    def require_sha_not_revoked(self, sha: str) -> None:
        """S-06 read-only deny layer: any case-insensitive marker denies.

        This does not create markers, establish retention or provide an atomic
        gate. API errors, malformed evidence and ambiguous pagination deny.
        """
        if self.repository != REPOSITORY_NAME or not isinstance(sha, str) or not _SHA_RE.fullmatch(sha):
            raise RuntimeError("invalid revocation target")
        seen: set[int] = set()
        for page in range(1, _REVOCATION_MAX_PAGES + 1):
            batch, link = self._request(
                "GET",
                f"/repos/{self.repository}/commits/{sha}/statuses?per_page={_REVOCATION_PAGE_SIZE}&page={page}",
                include_link=True,
            )
            if not isinstance(batch, list) or len(batch) > _REVOCATION_PAGE_SIZE:
                raise RuntimeError("malformed revocation status page")
            for item in batch:
                if not isinstance(item, dict):
                    raise RuntimeError("malformed revocation status")
                status_id = item.get("id")
                context = item.get("context")
                if (type(status_id) is not int or status_id <= 0 or status_id in seen
                        or not isinstance(context, str) or not context):
                    raise RuntimeError("inconsistent revocation status inventory")
                seen.add(status_id)
                if context.casefold() == REVOKE_STATUS_CONTEXT:
                    creator = item.get("creator")
                    actor_id = creator.get("id") if isinstance(creator, dict) else None
                    if type(actor_id) is not int or actor_id <= 0:
                        recorder = "UNKNOWN_RECORDER"
                    else:
                        recorder = "OWNER" if actor_id == OWNER_USER_ID else "UNAUTHORIZED_RECORDER"
                    print(f"S06_SHA_REVOKED sha={sha} status_id={status_id} recorder={recorder}", file=sys.stderr)
                    raise SHARevoked(SHARevocationEvidence(sha, status_id, recorder))
            has_next = self._revocation_next_link(link, sha, page)
            if len(batch) < _REVOCATION_PAGE_SIZE:
                if has_next:
                    raise RuntimeError("short nonterminal revocation page")
                return
            # A full page without a Link still requires a terminal read.
        raise RuntimeError("revocation status pagination limit exceeded")

    def record_sha_revocation(self, sha: str) -> SHARevocationEvidence:
        """Candidate owner-only S-06 writer; NOT called by any workflow.

        Requires the independently authenticated owner account, exact repository
        and existing full commit SHA. A previously observed marker is terminal:
        return its evidence without POST, even if its recorder is not the owner.
        A non-owner marker never counts as an owner write receipt. No automatic
        retry on ambiguous POST, no status deletion, no grant or merge action.
        """
        if (self.repository != REPOSITORY_NAME or self.api_url != "https://api.github.com"
                or not isinstance(sha, str) or not _SHA_RE.fullmatch(sha)):
            raise RuntimeError("invalid permanent revocation target")
        actor = self._request("GET", "/user")
        if (not isinstance(actor, dict) or type(actor.get("id")) is not int
                or actor["id"] != OWNER_USER_ID or actor.get("login") != DEFAULT_OWNER_LOGIN
                or actor.get("type") != "User"):
            raise RuntimeError("permanent revocation writer is not verified owner")
        repository = self._request("GET", f"/repos/{self.repository}")
        if (not _same_repository(repository) or repository.get("full_name") != REPOSITORY_NAME
                or not isinstance(repository.get("owner"), dict)
                or type(repository["owner"].get("id")) is not int
                or repository["owner"]["id"] != OWNER_USER_ID):
            raise RuntimeError("permanent revocation repository identity mismatch")
        commit = self._request("GET", f"/repos/{self.repository}/commits/{sha}")
        if not isinstance(commit, dict) or commit.get("sha") != sha:
            raise RuntimeError("permanent revocation commit identity mismatch")
        try:
            self.require_sha_not_revoked(sha)
        except SHARevoked as revoked:
            return revoked.evidence
        payload = {"state": "failure", "context": REVOKE_STATUS_CONTEXT,
                   "description": "Owner permanent SHA revocation"}
        created = self._request("POST", f"/repos/{self.repository}/statuses/{sha}", payload)
        if (not isinstance(created, dict) or type(created.get("id")) is not int
                or created["id"] <= 0 or any(created.get(k) != payload[k] for k in payload)
                or not isinstance(created.get("creator"), dict)
                or type(created["creator"].get("id")) is not int
                or created["creator"]["id"] != OWNER_USER_ID):
            raise RuntimeError("permanent revocation write unconfirmed")
        try:
            self.require_sha_not_revoked(sha)
        except SHARevoked as revoked:
            if (revoked.evidence.status_id == created["id"]
                    and revoked.evidence.recorder == "OWNER"):
                return revoked.evidence
            raise RuntimeError("exact owner revocation record not confirmed") from revoked
        raise RuntimeError("permanent revocation readback missing")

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
        """Publish and verify the exact latest legacy status; not a merge lock."""
        if (self.repository != REPOSITORY_NAME or self.api_url != "https://api.github.com"
                or not isinstance(sha, str)
                or not _SHA_RE.fullmatch(sha) or state not in {"pending", "failure", "success"}
                or not isinstance(description, str) or not isinstance(self.status_target_url, str)
                or not re.fullmatch(r"https://github\.com/13640226/VORNEQ/actions/runs/[1-9][0-9]*/attempts/[1-9][0-9]*",
                                    self.status_target_url)):
            raise RuntimeError("unverified commit status target or payload")
        payload = {"state": state, "context": STATUS_CONTEXT, "description": description[:140],
                   "target_url": self.status_target_url}
        created = self._request("POST", f"/repos/{self.repository}/statuses/{sha}", payload)
        if (not isinstance(created, dict) or type(created.get("id")) is not int
                or created["id"] <= 0 or any(created.get(k) != payload[k] for k in payload)):
            raise RuntimeError("commit status write response unconfirmed")
        # The combined endpoint returns the latest status for each context.
        # If our context is absent (including pagination), deny; never infer.
        # GitHub may expose the previous status briefly after a successful POST.
        # Retry GET only, never POST; require the exact record and reject newer
        # or ambiguous records immediately. A bounded delay is not a merge lock.
        for attempt in range(4):
            combined = self._request(
                "GET", f"/repos/{self.repository}/commits/{sha}/status?per_page=100&page=1"
            )
            if (not isinstance(combined, dict) or combined.get("sha") != sha
                    or not isinstance(combined.get("statuses"), list)):
                raise RuntimeError("commit status readback target unconfirmed")
            matching = []
            for record in combined["statuses"]:
                if not isinstance(record, dict) or not isinstance(record.get("context"), str):
                    raise RuntimeError("malformed commit status readback")
                if record["context"].casefold() == STATUS_CONTEXT:
                    matching.append(record)
            if len(matching) != 1 or type(matching[0].get("id")) is not int:
                raise RuntimeError("ambiguous or missing latest status")
            latest = matching[0]
            if latest["id"] == created["id"]:
                if any(latest.get(k) != payload[k] for k in payload):
                    raise RuntimeError("published status payload mismatch")
                break
            if latest["id"] <= 0 or latest["id"] > created["id"] or attempt == 3:
                raise RuntimeError("published status is not the confirmed latest context")
            time.sleep(0.5 * (2 ** attempt))
        print(f"M03_STATUS_CONFIRMED sha={sha} state={state} status_id={created['id']}")

    def begin_evaluation(self, sha: str) -> None:
        # Invalidate an earlier success before potentially lengthy reads, once
        # exact target and runtime provenance are established. Failure to
        # publish/read back pending aborts; no new success is attempted.
        self.set_status(sha, "pending", "authorization re-evaluation in progress")


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN", "")
    repository = os.environ.get("GITHUB_REPOSITORY", "")
    owner_login = os.environ.get("MERGE_AUTH_OWNER_LOGIN", DEFAULT_OWNER_LOGIN)
    head_sha = None
    client = None
    stage = "workflow_identity"
    try:
        identity = WorkflowIdentity.from_environment(_PR_EVENTS, read_event())
        pr_number = _positive_id(os.environ.get("PR_NUMBER", ""))
        if pr_number != identity.pr_number:
            raise RuntimeError("resolver PR number mismatch")
        client = GitHubClient(token, repository)
        stage = "verify_run"
        identity.verify_run(client)
        # pull_request_target has an exact head bound independently to the
        # event AND verified run-attempt PR association. Failure-only signaling
        # on that historical event SHA is safe even if live PR GET fails.
        # issue_comment has no independently bound head until live validation.
        if identity.event_name == "pull_request_target":
            head_sha = identity.head_sha
        stage = "live_pr"
        pr = client.pull_request(pr_number)
        # Never publish pending/success on a stale/foreign/malformed target.
        identity.require_pr(pr, pr_number, identity.head_sha)
        head_sha, base_sha = identity.head_sha, identity.base_sha
        identity.record(pr_number, head_sha)
        if pr.get("state") == "closed":
            print(f"SKIP: PR #{pr_number} is closed")
            return 0
        if pr.get("state") != "open":
            raise RuntimeError("unknown PR state")
        # MA-02: retargeting away from main must invalidate any stale success.
        # The workflow has no base-branch event filter and subscribes to "edited".
        if pr.get("base", {}).get("ref") != "main" or not isinstance(base_sha, str) or not _SHA_RE.fullmatch(base_sha):
            client.set_status(head_sha, "failure", "PR does not target main")
            print("DENY: base branch is not main")
            return 1
        if pr.get("draft") is not False:
            client.set_status(head_sha, "failure", "draft PR is not merge-ready")
            print("DENY: PR is draft")
            return 1

        stage = "pending_status"
        client.begin_evaluation(head_sha)
        stage = "authorization_evaluation"
        client.require_sha_not_revoked(head_sha)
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
                    or latest.get("draft") is not False
                ):
                    decision = Decision(False, "PR head, base, draft or state changed during evaluation")
                else:
                    identity.require_pr(latest, pr_number, head_sha)
                    final_decision = decide(
                        pr_number, head_sha, base_sha,
                        client.issue_comments(pr_number), owner_login
                    )
                    if not final_decision.allowed:
                        decision = final_decision
                    elif final_decision != decision:
                        decision = Decision(False, "authorization identity changed during evaluation")
        if decision.allowed:
            identity.verify_run(client)
            client.require_sha_not_revoked(head_sha)
        state = "success" if decision.allowed else "failure"
        stage = "decision_status"
        client.set_status(head_sha, state, decision.reason)
        stage = "post_publication_verification"
        if decision.allowed:
            # A failed post-publication read reaches the failure handler.
            # The success-to-failure interval is not atomic; M-03 remains open.
            client.require_sha_not_revoked(head_sha)
            after = client.pull_request(pr_number)
            identity.require_pr(after, pr_number, head_sha)
            if after.get("state") != "open" or after.get("draft") is not False:
                raise RuntimeError("PR state changed after status publication")
            if decide(pr_number, head_sha, base_sha, client.issue_comments(pr_number), owner_login) != decision:
                raise RuntimeError("authorization changed after status publication")
        print(f"{'ALLOW' if decision.allowed else 'DENY'} PR #{pr_number} @ {head_sha}: {decision.reason}")
        # The required GitHub Actions check-run is this job itself. DENY must
        # fail the job so the required check cannot turn green merely because
        # the evaluator successfully published a failing legacy commit status.
        # The required check must be configured to require this job from the
        # GitHub Actions App; the commit status remains supplemental telemetry.
        return 0 if decision.allowed else 1
    except (OSError, urllib.error.URLError, RuntimeError, KeyError, ValueError, TypeError) as exc:
        print(f"DENY (fail-closed): {type(exc).__name__}", file=sys.stderr)
        print(f"M03_EVALUATION_STAGE={stage}", file=sys.stderr)
        if client is not None and head_sha:
            try:
                client.set_status(head_sha, "failure", "evaluation error (fail-closed)")
            except Exception:  # noqa: BLE001 - best effort, already failing closed
                print("M03_FAILURE_STATUS_UNCONFIRMED", file=sys.stderr)
        else:
            print("M03_NO_VERIFIED_TARGET_NO_STATUS", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
