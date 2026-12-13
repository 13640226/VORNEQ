"""C3 candidate: pure release policy and disposable journal. No live deploy API.

Trusted observations are supplied by a future authenticated control-plane adapter.
Neither an owner comment nor a user-supplied JSON file is a process attestation.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

OWNER = "13640226"
SERVICE = "srv-dc0gruuk1f9s739482p0"
ENVIRONMENT = "staging-image-worker"
WEB_SERVICE = "srv-dbm7dvc9v7es7393g70g"
SHA = re.compile(r"[0-9a-f]{40}")
DIGEST = re.compile(r"[0-9a-f]{64}")
ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{2,79}")
GRANT = re.compile(
    r"OWNER-AUTH-WORKER-DEPLOY (?P<auth>[A-Za-z0-9][A-Za-z0-9._-]{2,79}) "
    r"staging-image-worker srv-dc0gruuk1f9s739482p0 @ "
    r"(?P<sha>[0-9a-f]{40}) EVIDENCE (?P<digest>[0-9a-f]{64})"
)
REVOKE = re.compile(r"OWNER-AUTH-WORKER-REVOKE (?P<auth>[A-Za-z0-9][A-Za-z0-9._-]{2,79})")
MAX_AGE = timedelta(minutes=5)
GRANT_AGE = timedelta(minutes=30)
REQUIRED_CHECKS = frozenset(
    f"{job} ({version})"
    for job in ("test", "test-postgres", "test-postgres-18")
    for version in ("3.11", "3.12", "3.14")
) | {"dependencies", "worker-dependencies (3.14)"}


class Hold(RuntimeError):
    """Fixed reason codes only; never expose provider/DB exceptions."""


def utc(value):
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise Hold("WORKER_TIME_UNVERIFIED")
    return value.astimezone(timezone.utc)


def timestamp(value):
    try:
        if not isinstance(value, str) or not value.endswith("Z"):
            raise ValueError
        return utc(datetime.fromisoformat(value[:-1] + "+00:00"))
    except (ValueError, TypeError):
        raise Hold("WORKER_COMMENT_TIME_INVALID") from None


@dataclass(frozen=True)
class Evidence:
    service: str
    sha: str
    old_deployment: str
    old_sha: str
    barrier_id: str
    web_service: str
    web_sha: str
    backup_receipt: str
    migration_receipt: str
    observed_at: str
    inventory_complete: bool
    old_process_count: int
    running_jobs: int
    unknown_paid_jobs: int
    unresolved_reservations: int
    web_gates_closed: bool
    worker_gates_closed: bool
    old_restart_blocked: bool
    auto_deploy_disabled: bool
    restore_verified: bool
    schema_verified: bool
    # Must represent a durable external barrier, not a local lock or a log line.
    barrier_verified: bool

    def digest(self):
        return hashlib.sha256(json.dumps(asdict(self), sort_keys=True,
                                         separators=(",", ":")).encode("ascii")).hexdigest()


def validate_evidence(e, sha, now):
    if not isinstance(e, Evidence) or not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise Hold("WORKER_EVIDENCE_MISSING")
    if (e.service != SERVICE or e.sha != sha or e.web_service != WEB_SERVICE
            or e.web_sha != sha or not isinstance(e.old_sha, str)
            or not SHA.fullmatch(e.old_sha) or e.old_sha == sha):
        raise Hold("WORKER_IDENTITY_DRIFT")
    if any(not isinstance(v, str) or not ID.fullmatch(v)
           for v in (e.old_deployment, e.barrier_id)):
        raise Hold("WORKER_BARRIER_ID_INVALID")
    if any(not isinstance(v, str) or not DIGEST.fullmatch(v)
           for v in (e.backup_receipt, e.migration_receipt)):
        raise Hold("WORKER_RECEIPT_INVALID")
    age = utc(now) - timestamp(e.observed_at)
    if not timedelta(0) <= age <= MAX_AGE:
        raise Hold("WORKER_EVIDENCE_STALE")
    if any(v is not True for v in (
        e.inventory_complete, e.web_gates_closed, e.worker_gates_closed,
        e.old_restart_blocked, e.auto_deploy_disabled, e.restore_verified,
        e.schema_verified, e.barrier_verified
    )):
        raise Hold("WORKER_QUIESCENCE_UNVERIFIED")
    if any(type(v) is not int or v != 0 for v in (
        e.old_process_count, e.running_jobs, e.unknown_paid_jobs, e.unresolved_reservations
    )):
        raise Hold("WORKER_ACTIVE_OR_UNKNOWN_WORK")


def owner_grant(comments, auth_id, sha, digest, now):
    if not isinstance(auth_id, str) or not ID.fullmatch(auth_id):
        raise Hold("WORKER_AUTH_ID_INVALID")
    if not isinstance(comments, list):
        raise Hold("WORKER_COMMENTS_UNVERIFIED")
    matches, revoked, seen_ids = [], False, set()
    for c in comments:
        if not isinstance(c, dict) or type(c.get("id")) is not int or c["id"] in seen_ids:
            raise Hold("WORKER_COMMENTS_UNVERIFIED")
        seen_ids.add(c["id"])
        user = c.get("user")
        if not isinstance(user, dict):
            raise Hold("WORKER_COMMENTS_UNVERIFIED")
        if (user.get("login") != OWNER or user.get("type") != "User"
                or c.get("author_association") != "OWNER"):
            continue
        body = c.get("body")
        if not isinstance(body, str):
            raise Hold("WORKER_COMMENTS_UNVERIFIED")
        revoke = REVOKE.fullmatch(body.strip())
        if revoke and revoke["auth"] == auth_id:
            revoked = True  # Never resurrect an ID after revocation.
        grant = GRANT.fullmatch(body.strip())
        if grant and grant["auth"] == auth_id:
            if c.get("created_at") != c.get("updated_at"):
                raise Hold("WORKER_GRANT_EDITED")
            age = utc(now) - timestamp(c.get("created_at"))
            if not timedelta(0) <= age <= GRANT_AGE:
                raise Hold("WORKER_GRANT_STALE")
            if grant["sha"] != sha or grant["digest"] != digest:
                raise Hold("WORKER_GRANT_BINDING_MISMATCH")
            matches.append(c["id"])
    if revoked or len(matches) != 1:
        raise Hold("WORKER_GRANT_REVOKED_OR_AMBIGUOUS")
    return matches[0]


def validate_release(*, actor, triggering_actor, main_sha, sha, checks, evidence,
                     comments, auth_id, now):
    if actor != OWNER or triggering_actor != OWNER:
        raise Hold("WORKER_OWNER_REQUIRED")
    if main_sha != sha or not isinstance(sha, str) or not SHA.fullmatch(sha):
        raise Hold("WORKER_MAIN_DRIFT")
    if not isinstance(checks, list):
        raise Hold("WORKER_CHECKS_UNVERIFIED")
    seen = set()
    for row in checks:
        if not isinstance(row, dict) or not isinstance(row.get("name"), str):
            raise Hold("WORKER_CHECKS_UNVERIFIED")
        name = row["name"]
        if name not in REQUIRED_CHECKS:
            continue
        if (name in seen or row.get("head_sha") != sha
                or row.get("status") != "completed" or row.get("conclusion") != "success"):
            raise Hold("WORKER_CHECKS_UNVERIFIED")
        seen.add(name)
    if seen != REQUIRED_CHECKS:
        raise Hold("WORKER_CHECKS_MISSING")
    validate_evidence(evidence, sha, now)
    return owner_grant(comments, auth_id, sha, evidence.digest(), now)


class LabJournal:
    """Disposable SQLite model of consume-before-trigger and singleton HOLD.

    Not a hosted store. No TTL, automatic unlock, or trigger retry. This class
    deliberately has no release/clear operation: recovery requires a separate
    reviewed reconciliation protocol. Never use a runner-local file for live
    coordination.
    """
    def __init__(self, path):
        self.path = Path(path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS receipt ("
                       "auth TEXT PRIMARY KEY, service TEXT NOT NULL UNIQUE, "
                       "sha TEXT NOT NULL, evidence TEXT NOT NULL, "
                       "comment_id INTEGER NOT NULL UNIQUE)")

    def consume(self, *, auth_id, sha, digest, comment_id):
        if (not isinstance(auth_id, str) or not ID.fullmatch(auth_id)
                or not isinstance(sha, str) or not SHA.fullmatch(sha)
                or not isinstance(digest, str) or not DIGEST.fullmatch(digest)
                or type(comment_id) is not int or comment_id <= 0):
            raise Hold("WORKER_RECEIPT_INVALID")
        try:
            with closing(sqlite3.connect(self.path, timeout=5)) as db, db:
                db.execute("BEGIN IMMEDIATE")
                db.execute("INSERT INTO receipt VALUES (?, ?, ?, ?, ?)",
                           (auth_id, SERVICE, sha, digest, comment_id))
        except sqlite3.Error:
            raise Hold("WORKER_RECEIPT_OR_SLOT_HOLD") from None

    def authorize_lab(self, *, evidence, **kwargs):
        comment_id = validate_release(evidence=evidence, **kwargs)
        self.consume(auth_id=kwargs["auth_id"], sha=kwargs["sha"],
                     digest=evidence.digest(), comment_id=comment_id)
        return "LAB_RECEIPT_COMMITTED_LIVE_TRIGGER_DISABLED"
