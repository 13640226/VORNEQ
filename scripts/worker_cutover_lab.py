"""PostgreSQL 18 disposable-only C3 integration; no hosted adapter or trigger.

All state changes serialize on one service row. The barrier is permanent in
this lab; neither a timeout nor a crash permits a new old-worker registration.
The registry represents supervised synthetic processes, not Render inventory.
"""
from __future__ import annotations

import hashlib
import os
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import timedelta

from django.conf import settings
from django.db import DatabaseError, connections, transaction

from scripts.worker_cutover_attestation import GITHUB, SUPERVISOR, LabTrust
from scripts.worker_release_governance import (
    Evidence, Hold, ID, SHA, SERVICE, MAX_AGE, timestamp, validate_release,
)

SCHEMA = "worker_cutover_lab"
MODE = "DISPOSABLE_DJANGO_TEST_ONLY"


def _id(value):
    return isinstance(value, str) and bool(ID.fullmatch(value))


def _sha(value):
    return isinstance(value, str) and bool(SHA.fullmatch(value))


def _fresh(value, now):
    if not timedelta(0) <= now - timestamp(value) <= MAX_AGE:
        raise Hold("LAB_OBSERVATION_STALE")


@contextmanager
def _tx():
    conn = connections["default"]
    if (getattr(settings, "VORNEQ_ENV", None) != "development"
            or os.getenv("VORNEQ_QUARANTINE_CI_DB_TEST_MODE") != MODE
            or any(os.getenv(k) for k in ("RENDER", "RENDER_SERVICE_ID", "RENDER_GIT_COMMIT"))
            or conn.vendor != "postgresql" or conn.settings_dict.get("NAME") != "test_vorneq"
            or conn.settings_dict.get("HOST") != "postgres"
            or conn.settings_dict.get("USER") != "vorneq"
            or conn.in_atomic_block or not conn.get_autocommit()):
        raise Hold("LAB_DATABASE_IDENTITY_REFUSED")
    try:
        with transaction.atomic(using="default", durable=True):
            with conn.cursor() as cur:
                cur.execute("SELECT current_database(), current_user, "
                            "current_setting('server_version_num')::integer / 10000, "
                            "current_setting('fsync'), current_setting('full_page_writes')")
                if cur.fetchone() != ("test_vorneq", "vorneq", 18, "on", "on"):
                    raise Hold("LAB_DATABASE_IDENTITY_REFUSED")
                cur.execute("SET LOCAL synchronous_commit = on")
                cur.execute("SET LOCAL lock_timeout = '5s'")
                cur.execute("SET LOCAL statement_timeout = '10s'")
                yield cur
    except DatabaseError:
        # Commit outcome may be unknown. Never trigger, retry, or clear a slot.
        raise Hold("LAB_DATABASE_OR_COMMIT_HOLD") from None


def install_lab(old_deployment, old_sha):
    """Test fixture only. Refuses an existing schema; never modifies Django models."""
    if not _id(old_deployment) or not _sha(old_sha):
        raise Hold("LAB_OLD_IDENTITY_REFUSED")
    with _tx() as cur:
        cur.execute("CREATE SCHEMA worker_cutover_lab")
        cur.execute("""CREATE TABLE worker_cutover_lab.barrier (
            service text PRIMARY KEY, old_deployment text NOT NULL, old_sha text NOT NULL,
            phase text NOT NULL CHECK (phase IN ('open','frozen','consumed')),
            epoch bigint NOT NULL CHECK (epoch >= 0), barrier_id text,
            CHECK ((phase = 'open' AND epoch = 0 AND barrier_id IS NULL)
                OR (phase IN ('frozen','consumed') AND epoch = 1 AND barrier_id IS NOT NULL))
        )""")
        cur.execute("""CREATE TABLE worker_cutover_lab.process (
            process_id text PRIMARY KEY, exited_at timestamptz,
            exit_digest text UNIQUE,
            CHECK ((exited_at IS NULL) = (exit_digest IS NULL))
        )""")
        cur.execute("""CREATE TABLE worker_cutover_lab.receipt (
            service text PRIMARY KEY REFERENCES worker_cutover_lab.barrier(service),
            auth_id text NOT NULL UNIQUE, comment_id bigint NOT NULL UNIQUE CHECK(comment_id > 0),
            sha text NOT NULL, epoch bigint NOT NULL CHECK(epoch = 1), barrier_id text NOT NULL,
            evidence_digest text NOT NULL, supervisor_digest text NOT NULL UNIQUE,
            github_digest text NOT NULL UNIQUE, supervisor_nonce text NOT NULL UNIQUE,
            github_nonce text NOT NULL UNIQUE, committed_at timestamptz NOT NULL
        )""")
        cur.execute("""CREATE FUNCTION worker_cutover_lab.no_receipt_mutation()
            RETURNS trigger LANGUAGE plpgsql AS $$
            BEGIN RAISE EXCEPTION 'immutable lab receipt'; END; $$""")
        cur.execute("""CREATE TRIGGER immutable_receipt
            BEFORE UPDATE OR DELETE OR TRUNCATE ON worker_cutover_lab.receipt
            FOR EACH STATEMENT EXECUTE FUNCTION worker_cutover_lab.no_receipt_mutation()""")
        cur.execute("INSERT INTO worker_cutover_lab.barrier VALUES (%s,%s,%s,'open',0,NULL)",
                    [SERVICE, old_deployment, old_sha])


def remove_lab_fixture():
    """Only test teardown; not a recovery/unlock API."""
    with _tx() as cur:
        cur.execute("DROP SCHEMA worker_cutover_lab CASCADE")


def _locked(cur):
    cur.execute("SELECT old_deployment,old_sha,phase,epoch,barrier_id "
                "FROM worker_cutover_lab.barrier WHERE service=%s FOR UPDATE", [SERVICE])
    row = cur.fetchone()
    if row is None:
        raise Hold("LAB_BARRIER_MISSING")
    return row


def _clock(cur):
    cur.execute("SELECT clock_timestamp()")
    return cur.fetchone()[0]


def _active(cur):
    cur.execute("SELECT process_id FROM worker_cutover_lab.process "
                "WHERE exited_at IS NULL ORDER BY process_id")
    return tuple(row[0] for row in cur.fetchall())


def _exact(payload, fields):
    if set(payload) != set(fields):
        raise Hold("LAB_ATTESTATION_FIELDS_REFUSED")


@dataclass(frozen=True)
class Receipt:
    auth_id: str
    comment_id: int
    sha: str
    epoch: int
    barrier_id: str
    evidence_digest: str


class CutoverLab:
    def __init__(self, trust):
        if not isinstance(trust, LabTrust):
            raise Hold("LAB_TRUST_REQUIRED")
        self.trust = trust

    def register_old(self, process_id, deployment, sha):
        if not _id(process_id):
            raise Hold("LAB_PROCESS_ID_REFUSED")
        with _tx() as cur:
            old_dep, old_sha, phase, _, _ = _locked(cur)
            if phase != "open" or (deployment, sha) != (old_dep, old_sha):
                raise Hold("LAB_OLD_ADMISSION_CLOSED")
            cur.execute("INSERT INTO worker_cutover_lab.process(process_id) VALUES (%s)", [process_id])

    def freeze(self, barrier_id):
        if not _id(barrier_id):
            raise Hold("LAB_BARRIER_ID_REFUSED")
        with _tx() as cur:
            _, _, phase, _, _ = _locked(cur)
            if phase != "open":
                raise Hold("LAB_BARRIER_ALREADY_CLOSED")
            cur.execute("UPDATE worker_cutover_lab.barrier SET phase='frozen',epoch=1,barrier_id=%s "
                        "WHERE service=%s", [barrier_id, SERVICE])

    def record_supervised_exit(self, envelope):
        with _tx() as cur:
            old_dep, old_sha, phase, epoch, barrier_id = _locked(cur)
            if phase != "frozen":
                raise Hold("LAB_BARRIER_NOT_FROZEN")
            obs = self.trust.open(envelope, SUPERVISOR, "exit")
            _exact(obs, ("service", "old_deployment", "old_sha", "barrier_id", "epoch",
                         "process_id", "observed_at", "exit_observed"))
            if (obs["service"], obs["old_deployment"], obs["old_sha"], obs["barrier_id"], obs["epoch"]) != (
                    SERVICE, old_dep, old_sha, barrier_id, epoch) or type(obs["epoch"]) is not int:
                raise Hold("LAB_EXIT_BINDING_REFUSED")
            if obs["exit_observed"] is not True or not _id(obs["process_id"]):
                raise Hold("LAB_EXIT_UNVERIFIED")
            _fresh(obs["observed_at"], _clock(cur))
            cur.execute("UPDATE worker_cutover_lab.process SET exited_at=clock_timestamp(),exit_digest=%s "
                        "WHERE process_id=%s AND exited_at IS NULL",
                        [hashlib.sha256(envelope.body).hexdigest(), obs["process_id"]])
            if cur.rowcount != 1:
                raise Hold("LAB_EXIT_UNKNOWN_OR_REPLAY")

    def consume(self, *, auth_id, sha, read_supervisor, read_github):
        """Read independent observations under the barrier lock; consume once.

        No trigger exists, even after commit. Readers must be synthetic in the
        lab. A live adapter needs independent inventory and revocation semantics.
        """
        with _tx() as cur:
            old_dep, old_sha, phase, epoch, barrier_id = _locked(cur)
            if phase != "frozen" or _active(cur):
                raise Hold("LAB_BARRIER_OR_ACTIVE_PROCESS_HOLD")
            try:
                supervisor_envelope = read_supervisor()
                github_envelope = read_github()
            except Exception:
                raise Hold("LAB_OBSERVER_UNAVAILABLE") from None
            supervisor = self.trust.open(supervisor_envelope, SUPERVISOR, "cutover")
            github = self.trust.open(github_envelope, GITHUB, "github")
            _exact(supervisor, ("epoch", "nonce", "evidence"))
            _exact(github, ("epoch", "nonce", "observed_at", "evidence_digest", "auth_id",
                            "actor", "triggering_actor", "main_sha", "sha", "checks", "comments"))
            if (type(supervisor["epoch"]) is not int or type(github["epoch"]) is not int
                    or supervisor["epoch"] != epoch or github["epoch"] != epoch
                    or not _id(supervisor["nonce"]) or not _id(github["nonce"])):
                raise Hold("LAB_OBSERVATION_EPOCH_REFUSED")
            try:
                evidence = Evidence(**supervisor["evidence"])
            except (TypeError, ValueError):
                raise Hold("LAB_EVIDENCE_MALFORMED") from None
            if (evidence.old_deployment, evidence.old_sha, evidence.barrier_id) != (
                    old_dep, old_sha, barrier_id):
                raise Hold("LAB_EVIDENCE_BARRIER_DRIFT")
            now = _clock(cur)
            _fresh(github["observed_at"], now)
            if (github["evidence_digest"] != evidence.digest() or github["auth_id"] != auth_id
                    or github["sha"] != sha):
                raise Hold("LAB_OBSERVATION_BINDING_REFUSED")
            comment_id = validate_release(actor=github["actor"], triggering_actor=github["triggering_actor"],
                                          main_sha=github["main_sha"], sha=sha, checks=github["checks"],
                                          evidence=evidence, comments=github["comments"], auth_id=auth_id, now=now)
            if type(comment_id) is not int or comment_id <= 0:
                raise Hold("LAB_COMMENT_ID_REFUSED")
            cur.execute("""INSERT INTO worker_cutover_lab.receipt VALUES
                (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,clock_timestamp())""",
                [SERVICE, auth_id, comment_id, sha, epoch, barrier_id, evidence.digest(),
                 hashlib.sha256(supervisor_envelope.body).hexdigest(),
                 hashlib.sha256(github_envelope.body).hexdigest(), supervisor["nonce"], github["nonce"]])
            cur.execute("UPDATE worker_cutover_lab.barrier SET phase='consumed' WHERE service=%s", [SERVICE])
            receipt = Receipt(auth_id, comment_id, sha, epoch, barrier_id, evidence.digest())
        return receipt  # Only after successful commit.

    def inspect(self):
        with _tx() as cur:
            _, _, phase, epoch, barrier_id = _locked(cur)
            active = _active(cur)
            cur.execute("SELECT auth_id,comment_id,sha,epoch,barrier_id,evidence_digest "
                        "FROM worker_cutover_lab.receipt WHERE service=%s", [SERVICE])
            row = cur.fetchone()
            return phase, epoch, barrier_id, active, Receipt(*row) if row else None
