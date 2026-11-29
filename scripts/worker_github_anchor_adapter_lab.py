"""Offline GitHub CAS contract rehearsal; no network client or real credentials.

Policy and token observations are normalized SYNTHETIC fixtures, not GitHub
API attestations. No successful outcome authorizes a live release.
"""
from __future__ import annotations

import base64
from dataclasses import dataclass, replace
import hashlib
import os
from threading import Lock

from scripts import worker_external_anchor_lab as cp
from scripts import worker_operational_anchor_lab as gitlab
from scripts.worker_release_governance import Hold
from scripts.worker_hosted_policy import validate_witness_binding

MODE = "C3_GITHUB_ANCHOR_ADAPTER_DISPOSABLE_ONLY"
REPOSITORY = "lab-only/anchor-fixture"
REF = "refs/heads/anchor"
REPO_ID = 900001
APP_ID = 900002
INSTALLATION_ID = 900003
OBSERVER_ID = 900004
RULESET_ID = 900005
MESSAGE = "Disposable signed release reservation"
RULES = ("deletion", "non_fast_forward", "required_linear_history", "required_signatures")


def guard():
    gitlab.guard()
    if os.getenv("VORNEQ_C3_GITHUB_ADAPTER_LAB") != MODE:
        raise Hold("GITHUB_ANCHOR_ADAPTER_LAB_ONLY")


def policy_fixture():
    return {
        "repository_id": REPO_ID, "repository": REPOSITORY, "ref": REF,
        "rulesets_complete": True, "ruleset_id": RULESET_ID,
        "enforcement": "active", "target": "branch",
        "include": [REF], "exclude": [], "rules": list(RULES),
        "bypass_actors": [], "unknown_effective_rules": [],
        "writer": {"app_id": APP_ID, "installation_id": INSTALLATION_ID,
                   "repository_ids": [REPO_ID], "token_kind": "installation",
                   "permissions": {"contents": "write", "metadata": "read"},
                   "suspended": False, "expired": False},
        "observer": {"installation_id": OBSERVER_ID,
                     "repository_ids": [REPO_ID],
                     "permissions": {"administration": "read",
                                     "contents": "read", "metadata": "read"}},
    }


def verify_policy(observed):
    guard()
    # Canonical equality rejects extra fields, bool/int substitutions,
    # missing observations and any unreviewed effective-policy drift.
    try:
        if cp.canonical(observed) != cp.canonical(policy_fixture()):
            raise Hold("GITHUB_ANCHOR_POLICY_DRIFT")
    except (TypeError, ValueError) as exc:
        raise Hold("GITHUB_ANCHOR_POLICY_INVALID") from exc


@dataclass(frozen=True)
class Commit:
    oid: str
    parents: tuple[str, ...]
    files: tuple[tuple[str, bytes], ...]
    verified: bool


@dataclass(frozen=True)
class Observation:
    policy: dict
    head: str
    commits: tuple[Commit, ...]


def fixture_commit(parent, signed):
    # Synthetic object identifier only; not the Git object hash algorithm.
    files = (("checkpoint.json", signed[0]), ("checkpoint.sig", signed[1]))
    parents = () if parent is None else (parent,)
    content = cp.canonical([list(parents), [(n, v.hex()) for n, v in files]])
    return Commit(hashlib.sha256(content).hexdigest()[:40], parents, files, True)


def checked_history(snapshot, pub, pin, genesis_oid):
    guard()
    if type(snapshot) is not Observation:
        raise Hold("GITHUB_ANCHOR_OBSERVATION_INVALID")
    verify_policy(snapshot.policy)
    gitlab.check_pin(pub, pin)
    if type(snapshot.commits) is not tuple or not 1 <= len(snapshot.commits) <= 3:
        raise Hold("GITHUB_ANCHOR_HISTORY_INVALID")
    previous, seen, rows = None, set(), []
    for i, commit in enumerate(snapshot.commits):
        if type(commit) is not Commit:
            raise Hold("GITHUB_ANCHOR_COMMIT_INVALID")
        gitlab.oid(commit.oid)
        if (commit.oid in seen or commit.verified is not True
                or commit.parents != (() if previous is None else (previous,))
                or (i == 0 and commit.oid != genesis_oid)
                or type(commit.files) is not tuple
                or len(commit.files) != 2
                or any(type(entry) is not tuple or len(entry) != 2
                       or type(entry[0]) is not str or type(entry[1]) is not bytes
                       for entry in commit.files)
                or tuple(name for name, _ in commit.files) != ("checkpoint.json", "checkpoint.sig")):
            raise Hold("GITHUB_ANCHOR_COMMIT_INVALID")
        seen.add(commit.oid)
        previous = commit.oid
        rows.append((i, commit.files[0][1], commit.files[1][1]))
    if snapshot.head != previous:
        raise Hold("GITHUB_ANCHOR_HEAD_MISMATCH")
    cp.validate(rows, pub)
    return rows


def cas_input(expected, signed):
    guard()
    gitlab.oid(expected)
    if (type(signed) is not tuple or len(signed) != 2
            or type(signed[0]) is not bytes or not 1 <= len(signed[0]) <= cp.MAX_RECORD
            or type(signed[1]) is not bytes or len(signed[1]) != 64):
        raise Hold("GITHUB_ANCHOR_PAYLOAD_INVALID")
    return {"branch": {"repositoryNameWithOwner": REPOSITORY,
                       "branchName": "anchor"},
            "expectedHeadOid": expected,
            "message": {"headline": MESSAGE},
            "fileChanges": {"additions": [
                {"path": "checkpoint.json", "contents": base64.b64encode(signed[0]).decode("ascii")},
                {"path": "checkpoint.sig", "contents": base64.b64encode(signed[1]).decode("ascii")},
            ]}}


class FixtureGitHub:
    """Atomic fixture only. It has no HTTP, subprocess or token interface."""
    def __init__(self, genesis):
        guard()
        self.lock = Lock()
        self.commits = (genesis,)
        self.policy = policy_fixture()
        self.writes = 0
        self.reads = 0
        self.fault = None
        self.read_fault_at = None
        self.write_inputs = []

    def observe(self):
        guard()
        with self.lock:
            self.reads += 1
            if self.reads == self.read_fault_at:
                raise Hold("LAB_OBSERVER_UNAVAILABLE")
            from copy import deepcopy
            return Observation(deepcopy(self.policy), self.commits[-1].oid, self.commits)

    def create_commit_on_branch(self, payload):
        guard()
        with self.lock:
            self.writes += 1
            self.write_inputs.append(payload)
            verify_policy(self.policy)
            expected = payload["expectedHeadOid"]
            if self.commits[-1].oid != expected:
                raise Hold("EXPECTED_HEAD_CAS_CONFLICT")
            try:
                additions = payload["fileChanges"]["additions"]
                if type(additions) is not list or len(additions) != 2:
                    raise Hold("GITHUB_ANCHOR_MUTATION_SCOPE_INVALID")
                signed = tuple(base64.b64decode(a["contents"], validate=True) for a in additions)
                if cp.canonical(payload) != cp.canonical(cas_input(expected, signed)):
                    raise Hold("GITHUB_ANCHOR_MUTATION_SCOPE_INVALID")
            except (KeyError, ValueError, TypeError) as exc:
                raise Hold("GITHUB_ANCHOR_MUTATION_SCOPE_INVALID") from exc
            if self.fault == "before_commit":
                raise TimeoutError("synthetic transport timeout before commit")
            commit = fixture_commit(expected, signed)
            self.commits += (commit,)
            if self.fault == "after_commit":
                raise TimeoutError("synthetic transport timeout after commit")
            if self.fault == "wrong_response":
                return replace(commit, oid="f" * 40)
            if self.fault == "policy_drift":
                self.policy["enforcement"] = "disabled"
            if self.fault == "readback_unverified":
                self.commits = self.commits[:-1] + (replace(commit, verified=False),)
            return commit


def reserve(api, offline, pub, pin, genesis_oid, expected, binding):
    """Burn the offline reservation, then attempt exactly one CAS and readback.

    No completion or live trigger. An ambiguous write remains burned and HOLD.
    """
    guard()
    if type(api) is not FixtureGitHub:
        raise Hold("REAL_GITHUB_TRANSPORT_NOT_IMPLEMENTED")
    binding = validate_witness_binding(*binding)
    try:
        first = api.observe()
        rows = checked_history(first, pub, pin, genesis_oid)
        if first.head != gitlab.oid(expected):
            raise Hold("EXPECTED_HEAD_CAS_CONFLICT")
        if gitlab.compare_offline(offline, rows, pin)[0] != 0:
            raise Hold("AUTHORIZATION_ALREADY_BURNED_OR_INVALID")
        signed = gitlab.offline_advance(offline, pin, rows, 1, binding)
        # Re-read policy, ref and entire signed history after consuming locally.
        second = api.observe()
        if second != first or checked_history(second, pub, pin, genesis_oid) != rows:
            raise Hold("GITHUB_ANCHOR_PREWRITE_DRIFT")
        new_rows = rows + [(1, *signed)]
        cp.validate(new_rows, pub)
        response = api.create_commit_on_branch(cas_input(expected, signed))
        third = api.observe()
        confirmed = checked_history(third, pub, pin, genesis_oid)
        if (type(response) is not Commit or response != third.commits[-1]
                or third.commits[:-1] != first.commits
                or confirmed != new_rows or response.parents != (expected,)
                or response.oid == expected
                or gitlab.compare_offline(offline, confirmed, pin)[0] != 1):
            raise Hold("GITHUB_ANCHOR_READBACK_MISMATCH")
    except Hold:
        raise
    except Exception as exc:
        raise Hold("GITHUB_ANCHOR_UNKNOWN_OUTCOME_NO_RETRY") from exc
    return "LAB_GITHUB_ANCHOR_RESERVED_LIVE_HOLD"
