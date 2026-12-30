"""Non-executable model for conditional owner authorization lifecycle.

This module is deliberately NOT imported by scripts/merge_authorization.py and
never writes GitHub statuses. It models policy and is safe for unit testing.
A future integration requires a separate owner-approved change.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone

DEFAULT_OWNER_LOGIN = "13640226"
# Immutable account ID, as in scripts/merge_authorization.py. A login can be
# renamed and taken over; it is checked in addition, never instead.
OWNER_USER_ID = 199411505
_SHA = r"[0-9a-f]{40}"
_ID = r"[A-Za-z0-9][A-Za-z0-9._-]{2,79}"
_PATTERNS = {
    "conditional": re.compile(
        rf"OWNER-AUTH-CONDITIONAL (?P<auth_id>{_ID}) PR #(?P<pr>[1-9][0-9]*) @ (?P<head>{_SHA}) BASE @ (?P<base>{_SHA})"
    ),
    "activate": re.compile(
        rf"OWNER-AUTH-ACTIVATE (?P<auth_id>{_ID}) PR #(?P<pr>[1-9][0-9]*) @ (?P<head>{_SHA}) BASE @ (?P<base>{_SHA})"
    ),
    "revoke": re.compile(
        rf"OWNER-AUTH-REVOKE (?P<auth_id>{_ID}) PR #(?P<pr>[1-9][0-9]*) @ (?P<head>{_SHA}) BASE @ (?P<base>{_SHA})"
    ),
}

REQUIRED_CONTEXTS = frozenset({
    "test (3.11)", "test (3.12)", "test (3.14)",
    "test-postgres (3.11)", "test-postgres (3.12)", "test-postgres (3.14)",
    "test-postgres-18 (3.11)", "test-postgres-18 (3.12)", "test-postgres-18 (3.14)",
    "dependencies", "merge-authorization",
    "worker-dependencies (3.14)", "worker-hosted-integration (3.14)",
})
# A denial must be easier than a grant: any owner comment that starts like a
# revocation counts, also when edited, imprecise or written for another base.
_REVOKE_INTENT = re.compile(r"\s*OWNER-AUTH-REVOKE\b(?P<rest>.*)", re.DOTALL)
# merge-authorization is emitted by the evaluator after explicit ACTIVATE;
# requiring it before ACTIVATE would create a circular gate.
PRE_ACTIVATION_REQUIRED_CONTEXTS = REQUIRED_CONTEXTS - {"merge-authorization"}


@dataclass(frozen=True)
class Decision:
    state: str
    executable: bool
    reason: str
    auth_id: str | None = None
    comment_id: int | None = None


def _timestamp(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            return None
        return parsed.astimezone(timezone.utc)
    except ValueError:
        return None


def _owner(comment: dict, owner_login: str) -> bool:
    user = comment.get("user") or {}
    if not isinstance(user, dict):
        return False
    return (
        type(user.get("id")) is int
        and user.get("id") == OWNER_USER_ID
        and user.get("login") == owner_login
        and user.get("type") == "User"
        and comment.get("author_association") == "OWNER"
    )


def _claims_owner(comment: dict, owner_login: str) -> bool:
    """Incomplete or contradictory owner records grant nothing but may revoke."""
    user = comment.get("user")
    return comment.get("author_association") == "OWNER" or (isinstance(user, dict) and (
        user.get("id") == OWNER_USER_ID or user.get("login") == owner_login))


def _revoked_ids(body: str, pr_number: int) -> set[str] | None:
    """IDs this comment withdraws; an empty set means every ID of this PR."""
    intent = _REVOKE_INTENT.match(body)
    if intent is None:
        return None
    numbers = {int(n) for n in re.findall(r"PR\s*#(\d{1,9})", intent.group("rest"))}
    if numbers and pr_number not in numbers:
        return None  # clearly another pull request
    exact = re.match(rf"\s+(?P<auth_id>{_ID})\s+PR\s*#", intent.group("rest"))
    return {exact.group("auth_id")} if exact else set()


def _gate_evidence_valid(
    evidence: dict | None, *, pr_number: int, head_sha: str, base_sha: str,
    activation_time: datetime,
) -> tuple[bool, str]:
    if not isinstance(evidence, dict):
        return False, "gate evidence unavailable"
    if evidence.get("pr_number") != pr_number or evidence.get("head_sha") != head_sha or evidence.get("base_sha") != base_sha:
        return False, "gate evidence is not bound to exact PR/head/base"
    verified_at = _timestamp(evidence.get("verified_at"))
    if verified_at is None or verified_at > activation_time:
        return False, "activation predates current gate evidence; fresh owner activation required"
    successful = evidence.get("successful_contexts")
    if (not isinstance(successful, (list, tuple, set, frozenset))
            or any(not isinstance(item, str) for item in successful)
            or not PRE_ACTIVATION_REQUIRED_CONTEXTS.issubset(set(successful))):
        return False, "not all 12 pre-activation required contexts are successful"
    for field in ("findings_resolved", "readiness_approved", "pre_activation_readback", "ruleset_verified"):
        if evidence.get(field) is not True:
            return False, f"required gate evidence missing: {field}"
    return True, "all activation prerequisites verified"


def evaluate(
    pr_number: int,
    head_sha: str,
    base_sha: str,
    comments: list[dict],
    gate_evidence: dict | None = None,
    comments_complete: bool = False,
    owner_login: str = DEFAULT_OWNER_LOGIN,
) -> Decision:
    """Evaluate the model; this function cannot grant live GitHub merge access.

    An ACTIVATE event is effective only if all gate evidence already existed at
    or before that immutable comment timestamp. Evidence arriving later never
    retroactively activates the earlier event.
    """
    if isinstance(pr_number, bool) or not isinstance(pr_number, int) or pr_number <= 0:
        return Decision("INVALID", False, "invalid pull request number")
    if not isinstance(head_sha, str) or not re.fullmatch(_SHA, head_sha):
        return Decision("INVALID", False, "invalid head sha")
    if not isinstance(base_sha, str) or not re.fullmatch(_SHA, base_sha):
        return Decision("INVALID", False, "invalid base sha")
    if not isinstance(comments, list):
        return Decision("INDETERMINATE", False, "comment list unavailable")
    if comments_complete is not True:
        return Decision("INDETERMINATE", False, "comment inventory completeness not established")

    ordered = []
    seen_comment_ids = set()
    for comment in comments:
        if not isinstance(comment, dict):
            return Decision("INDETERMINATE", False, "malformed comment data")
        created = _timestamp(comment.get("created_at"))
        updated = _timestamp(comment.get("updated_at"))
        comment_id = comment.get("id")
        if (created is None or updated is None or isinstance(comment_id, bool)
                or not isinstance(comment_id, int) or comment_id <= 0):
            return Decision("INDETERMINATE", False, "comment timestamps or id malformed")
        if comment_id in seen_comment_ids:
            return Decision("INDETERMINATE", False, "duplicate comment id in inventory")
        seen_comment_ids.add(comment_id)
        ordered.append((created, comment_id, comment))
    ordered.sort(key=lambda item: (item[0], item[1]))

    active_auth = None
    revoked_auth_ids = set()
    revoked_all = False
    seen_auth_ids = {}  # ID -> first (head, base); an ID names one decision only
    activation_comment_id = None
    state = "NO_AUTHORIZATION"
    for created, comment_id, comment in ordered:
        if not _claims_owner(comment, owner_login):
            continue
        body = comment.get("body")
        if not isinstance(body, str):
            continue
        withdrawn = _revoked_ids(body, pr_number)
        if withdrawn is not None:
            revoked_auth_ids |= withdrawn
            revoked_all = revoked_all or not withdrawn
            if active_auth is not None and (not withdrawn or active_auth in withdrawn):
                active_auth = None
                activation_comment_id = None
                state = "REVOKED"
            continue
        if not _owner(comment, owner_login):
            continue
        if comment.get("created_at") != comment.get("updated_at"):
            continue  # an edited grant proves nothing
        for action, pattern in _PATTERNS.items():
            match = pattern.fullmatch(body)
            if not match:
                continue
            fields = match.groupdict()
            auth_id, target = fields["auth_id"], (int(fields["pr"]), fields["head"], fields["base"])
            known = auth_id in seen_auth_ids
            reused = action == "conditional" and seen_auth_ids.setdefault(auth_id, target) != target
            if target != (pr_number, head_sha, base_sha) or reused:
                break
            if action == "conditional":
                if auth_id not in revoked_auth_ids and not (revoked_all and known):
                    if active_auth != auth_id:
                        state = "CONDITIONAL_RECORDED"
                    active_auth = auth_id
            elif action == "activate" and active_auth == auth_id and auth_id not in revoked_auth_ids:
                valid, reason = _gate_evidence_valid(
                    gate_evidence, pr_number=pr_number, head_sha=head_sha,
                    base_sha=base_sha, activation_time=created,
                )
                if valid:
                    state = "ACTIVATION_ACCEPTED_MODEL_ONLY"
                    activation_comment_id = comment_id
                else:
                    state = "CONDITIONAL_RECORDED"
            break

    if state == "REVOKED":
        return Decision(state, False, "authorization revoked")
    if state == "ACTIVATION_ACCEPTED_MODEL_ONLY":
        return Decision(state, False, "accepted by isolated model only; live evaluator is not integrated", active_auth, activation_comment_id)
    if state == "CONDITIONAL_RECORDED":
        return Decision(state, False, "conditional authorization is recorded but not executable", active_auth)
    return Decision("NO_AUTHORIZATION", False, "no valid conditional authorization")


def command(action: str, auth_id: str, pr_number: int, head_sha: str, base_sha: str) -> str:
    """Format one strict machine command; no free-form suffix is permitted."""
    if not isinstance(action, str) or action not in _PATTERNS or not isinstance(auth_id, str) or not re.fullmatch(_ID, auth_id):
        raise ValueError("invalid action or authorization id")
    if isinstance(pr_number, bool) or not isinstance(pr_number, int) or pr_number <= 0:
        raise ValueError("invalid pull request number")
    if not isinstance(head_sha, str) or not re.fullmatch(_SHA, head_sha):
        raise ValueError("invalid head sha")
    if not isinstance(base_sha, str) or not re.fullmatch(_SHA, base_sha):
        raise ValueError("invalid base sha")
    label = {"conditional": "CONDITIONAL", "activate": "ACTIVATE", "revoke": "REVOKE"}[action]
    return f"OWNER-AUTH-{label} {auth_id} PR #{pr_number} @ {head_sha} BASE @ {base_sha}"
