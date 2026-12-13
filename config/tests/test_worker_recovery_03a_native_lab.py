"""03A: test-only composition of existing authenticated observer and receipt/anchor contracts.

All identities and keys below are synthetic. No API client, Render access, live DB,
provider call, migration, deploy/trigger, or product-code modification is introduced.
The local SQLite/Ed25519 stores are separate files, not independent operational hosts.
"""
import hashlib
import os
import shutil
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import asdict, replace
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

from config.tests import test_worker_release_governance as fixtures
from scripts import worker_cutover_attestation as attest
from scripts import worker_external_anchor_lab as anchor
from scripts import worker_hosted_policy as hosted
from scripts import worker_release_governance as gov

KEY_SUP = b"03A SYNTHETIC SUPERVISOR ONLY" * 2
KEY_GH = b"03A SYNTHETIC GITHUB ONLY" * 2
SHA, AUTH, NOW = fixtures.SHA, fixtures.AUTH, fixtures.NOW
CHECKS = gov.REQUIRED_CHECKS | {"worker-hosted-integration (3.14)", "merge-authorization"}
SUCCESS = "03A_SYNTHETIC_COMMITTED_LIVE_HOLD"


def digest(value):
    return hashlib.sha256(attest.canonical(value)).hexdigest()


def read_receipt(journal):
    if not journal.path.is_file():
        raise gov.Hold("03A_RECEIPT_MISSING")
    try:
        with closing(sqlite3.connect(journal.path.resolve().as_uri() + "?mode=ro",
                                     uri=True, timeout=5)) as db:
            return db.execute(
                "SELECT auth,service,sha,evidence,comment_id FROM receipt LIMIT 2"
            ).fetchall()
    except (sqlite3.Error, OSError):
        raise gov.Hold("03A_RECEIPT_UNAVAILABLE") from None


def inspect_complete(external, journal, binding, comment_id):
    """Observation only. Never repairs a missing/rolled-back receipt."""
    seq, _, actual = external.current()
    auth, sha, _, proof = binding
    if seq != 2 or actual != binding or read_receipt(journal) != [
        (auth, gov.SERVICE, sha, proof, comment_id)
    ]:
        raise gov.Hold("03A_COMPLETION_DIVERGENCE")


def qualify_observers(trust, supervisor, github, now, auth=AUTH):
    """Reusable synthetic validation only; no storage or live trigger."""
    anchor.guard()
    s = trust.open(supervisor, attest.SUPERVISOR, "cutover")
    x = trust.open(github, attest.GITHUB, "github")
    if set(s) != {"epoch", "nonce", "evidence", "runtime"} or set(x) != {
        "epoch", "nonce", "observed_at", "evidence_digest", "runtime_digest",
        "auth_id", "actor", "triggering_actor", "main_sha", "sha", "checks", "comments"
    }:
        raise gov.Hold("03A_OBSERVATION_FIELDS")
    if any(type(y["epoch"]) is not int or y["epoch"] != 1
           or not isinstance(y["nonce"], str) or not gov.ID.fullmatch(y["nonce"])
           for y in (s, x)):
        raise gov.Hold("03A_EPOCH_NONCE")
    try:
        e = gov.Evidence(**s["evidence"])
        r = hosted.RuntimeObservation(**s["runtime"])
    except (TypeError, ValueError):
        raise gov.Hold("03A_OBSERVATION_TYPE") from None
    hosted.validate_runtime_candidate(r, now)
    if (r.worker_service, r.web_service, r.old_deployment, r.old_sha,
        r.target_sha, r.web_sha, r.barrier_id, r.epoch) != (
        e.service, e.web_service, e.old_deployment, e.old_sha,
        e.sha, e.web_sha, e.barrier_id, s["epoch"]
    ):
        raise gov.Hold("03A_RUNTIME_EVIDENCE_DRIFT")
    for ts in (x["observed_at"], e.observed_at):
        if not timedelta(0) <= gov.utc(now) - gov.timestamp(ts) <= timedelta(seconds=60):
            raise gov.Hold("03A_OBSERVATION_STALE")
    if (x["evidence_digest"] != e.digest()
            or x["runtime_digest"] != digest(s["runtime"]) or x["auth_id"] != auth):
        raise gov.Hold("03A_OBSERVER_BINDING")
    # Require all current protected-check names, including the two not in
    # the older synthetic governance REQUIRED_CHECKS set.
    if not isinstance(x["checks"], list):
        raise gov.Hold("03A_CHECKS")
    for n in CHECKS:
        rows = [v for v in x["checks"] if isinstance(v, dict) and v.get("name") == n]
        if len(rows) != 1 or any(rows[0].get(k) != v for k, v in {
            "head_sha": x["sha"], "status": "completed", "conclusion": "success"
        }.items()):
            raise gov.Hold("03A_CHECKS")
    cid = gov.validate_release(
        actor=x["actor"], triggering_actor=x["triggering_actor"],
        main_sha=x["main_sha"], sha=x["sha"], checks=x["checks"],
        evidence=e, comments=x["comments"], auth_id=auth, now=now,
    )
    if type(cid) is not int or cid <= 0:
        raise gov.Hold("03A_COMMENT_ID")
    # Owner comment remains bound to native Evidence.digest(); the two
    # authenticated envelopes and comment ID are additionally bound in the slot.
    proof = digest({"supervisor": hashlib.sha256(supervisor.body).hexdigest(),
                    "github": hashlib.sha256(github.body).hexdigest(),
                    "comment_id": cid})
    binding = (auth, x["sha"], 1, proof)
    return binding, cid


def qualify(trust, external, journal, supervisor, github, now, auth=AUTH):
    """Validate, reserve anchor, commit receipt, verify; synthetic only."""
    binding, cid = qualify_observers(trust, supervisor, github, now, auth)
    auth, sha, _, proof = binding
    if external.current()[0] != 0 or read_receipt(journal) != []:
        raise gov.Hold("03A_SLOT_NOT_FRESH")
    external.reserve(binding)
    journal.consume(auth_id=auth, sha=sha, digest=proof, comment_id=cid)
    if read_receipt(journal) != [(auth, gov.SERVICE, sha, proof, cid)]:
        raise gov.Hold("03A_RECEIPT_MISMATCH")
    external.complete(binding)
    inspect_complete(external, journal, binding, cid)
    return SUCCESS


class WorkerRecovery03ANativeLabTests(unittest.TestCase):
    def setUp(self):
        # The existing CI explicitly sets this mode inside an offline/internal
        # network container. Refuse hosted identity before sanitizing env.
        if any(os.getenv(k) for k in ("RENDER", "RENDER_SERVICE_ID", "RENDER_GIT_COMMIT")):
            self.fail("03A must never execute in a hosted runtime")
        if os.getenv("VORNEQ_QUARANTINE_CI_DB_TEST_MODE") != "DISPOSABLE_DJANGO_TEST_ONLY":
            self.skipTest("03A requires existing isolated CI test mode")
        if os.getenv("VORNEQ_ENV") != "development":
            self.fail("03A requires disposable development settings")
        if os.getenv("DATABASE_URL", "") not in (
            "", "postgres://vorneq:vorneq@postgres:5432/vorneq"
        ):
            self.fail("03A refuses any non-CI database identity")
        keep = {"PATH": os.environ.get("PATH", os.defpath),
                "VORNEQ_C3_ANCHOR_LAB": anchor.MODE}
        env = patch.dict(os.environ, keep, clear=True)
        env.start()
        self.addCleanup(env.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.external = anchor.LabAnchor.bootstrap(self.root)
        self.journal = gov.LabJournal(self.root / "receipt.sqlite3")
        self.trust = attest.LabTrust(KEY_SUP, KEY_GH)

    def pair(self, e=None, r_changes=None, x_changes=None, s_changes=None):
        e = e or fixtures.evidence()
        r = hosted.RuntimeObservation(
            workspace=hosted.WORKSPACE, worker_service=e.service, web_service=e.web_service,
            old_deployment=e.old_deployment, old_sha=e.old_sha, target_sha=e.sha,
            web_sha=e.web_sha, barrier_id=e.barrier_id, epoch=1,
            observed_at=fixtures.iso(NOW-timedelta(seconds=10)),
            auto_deploy_off=True, platform_restart_barrier=True,
            inventory_complete=True, old_processes=0, legacy_consumers=0,
            active_jobs=0, unresolved_reservations=0, gates_closed=True,
            backup_verified=True, schema_verified=True,
            receipt_resource=hosted.RECEIPT_SERVICE, receipt_database=hosted.RECEIPT_DB,
            receipt_acl_verified=True, independent_witness_verified=True,
        )
        r = replace(r, **(r_changes or {}))
        s = dict(epoch=1, nonce="supervisor-03a", evidence=asdict(e), runtime=asdict(r))
        s.update(s_changes or {})
        x = dict(epoch=1, nonce="github-03a", observed_at=fixtures.iso(NOW),
                 evidence_digest=e.digest(), runtime_digest=digest(s["runtime"]),
                 auth_id=AUTH, actor=gov.OWNER, triggering_actor=gov.OWNER,
                 main_sha=SHA, sha=SHA, comments=[fixtures.comment(e)],
                 checks=[dict(name=n, head_sha=SHA, status="completed", conclusion="success")
                         for n in sorted(CHECKS)])
        x.update(x_changes or {})
        return (attest.seal_lab(KEY_SUP, attest.SUPERVISOR, "cutover", s),
                attest.seal_lab(KEY_GH, attest.GITHUB, "github", x))

    def run_pair(self, pair=None):
        return qualify(self.trust, self.external, self.journal, *(pair or self.pair()), NOW)

    def pre_hold(self, pair):
        with self.assertRaises(gov.Hold):
            self.run_pair(pair)
        self.assertEqual(self.external.current()[0], 0)
        self.assertEqual(read_receipt(self.journal), [])

    def test_native_success_restart_replay(self):
        self.assertEqual(self.run_pair(), SUCCESS)
        self.external = anchor.LabAnchor.open(self.root)
        self.journal = gov.LabJournal(self.journal.path)
        self.assertEqual(self.external.current()[0], 2)
        inspect_complete(self.external, self.journal, self.external.current()[2], 1)
        with self.assertRaises(gov.Hold):
            self.run_pair()

    def test_signature_tamper(self):
        s, x = self.pair()
        self.pre_hold((replace(s, body=s.body.replace(b'"epoch":1', b'"epoch":2')), x))

    def test_wrong_issuer(self):
        s, x = self.pair()
        self.pre_hold((x, s))

    def test_cross_observer_digest(self):
        for field in ("runtime_digest", "evidence_digest"):
            with self.subTest(field=field):
                self.pre_hold(self.pair(x_changes={field: "a"*64}))

    def test_stale_runtime(self):
        self.pre_hold(self.pair(r_changes={"observed_at": fixtures.iso(NOW-timedelta(seconds=61))}))

    def test_stale_evidence(self):
        self.pre_hold(self.pair(e=replace(fixtures.evidence(),
            observed_at=fixtures.iso(NOW-timedelta(seconds=61)))))

    def test_stale_or_future_github(self):
        for delta in (-61, 1):
            self.pre_hold(self.pair(x_changes={"observed_at": fixtures.iso(NOW+timedelta(seconds=delta))}))

    def test_sha_mismatch(self):
        self.pre_hold(self.pair(r_changes={"web_sha": "c"*40}))
        self.pre_hold(self.pair(x_changes={"main_sha": "c"*40}))

    def test_barrier_mismatch(self):
        self.pre_hold(self.pair(r_changes={"barrier_id": "barrier-002"}))

    def test_bad_epoch_or_nonce(self):
        self.pre_hold(self.pair(s_changes={"epoch": True}))
        self.pre_hold(self.pair(x_changes={"nonce": ""}))

    def test_missing_inventory(self):
        self.pre_hold(self.pair(r_changes={"inventory_complete": False}))

    def test_active_or_unknown_work(self):
        for k in ("active_jobs", "legacy_consumers", "old_processes", "unresolved_reservations"):
            with self.subTest(field=k):
                self.pre_hold(self.pair(r_changes={k: 1}))
        self.pre_hold(self.pair(e=replace(fixtures.evidence(), unknown_paid_jobs=1)))

    def test_open_processing_gate(self):
        self.pre_hold(self.pair(r_changes={"gates_closed": False}))
        self.pre_hold(self.pair(e=replace(fixtures.evidence(), worker_gates_closed=False)))

    def test_unverified_schema_witness_or_barrier(self):
        for k in ("schema_verified", "independent_witness_verified", "platform_restart_barrier",
                  "backup_verified", "receipt_acl_verified"):
            with self.subTest(field=k):
                self.pre_hold(self.pair(r_changes={k: False}))

    def test_revocation(self):
        e = fixtures.evidence()
        revoke = dict(fixtures.comment(e, id=2), body=f"OWNER-AUTH-WORKER-REVOKE {AUTH}")
        self.pre_hold(self.pair(e=e, x_changes={"comments": [fixtures.comment(e), revoke]}))

    def test_expired_owner_grant(self):
        e = fixtures.evidence()
        old = fixtures.iso(NOW-timedelta(minutes=31))
        c = dict(fixtures.comment(e), created_at=old, updated_at=old)
        self.pre_hold(self.pair(e=e, x_changes={"comments": [c]}))

    def test_wrong_owner(self):
        self.pre_hold(self.pair(x_changes={"actor": "non-owner"}))

    def test_missing_or_duplicate_required_check(self):
        checks = [dict(name=n, head_sha=SHA, status="completed", conclusion="success")
                  for n in sorted(CHECKS)]
        self.pre_hold(self.pair(x_changes={"checks": checks[:-1]}))
        self.pre_hold(self.pair(x_changes={"checks": checks+[checks[0]]}))

    def test_receipt_write_failure_burns(self):
        with patch.object(self.journal, "consume", side_effect=gov.Hold("SIMULATED_CRASH")):
            with self.assertRaises(gov.Hold):
                self.run_pair()
        self.assertEqual(self.external.current()[0], 1)
        self.assertEqual(read_receipt(self.journal), [])
        with self.assertRaises(gov.Hold):
            self.run_pair()

    def test_crash_after_witness_commit(self):
        reserve = self.external.reserve
        def fail(binding):
            def crash():
                raise gov.Hold("SIMULATED_CRASH")
            reserve(binding, after_witness=crash)
        with patch.object(self.external, "reserve", side_effect=fail):
            with self.assertRaises(gov.Hold):
                self.run_pair()
        with self.assertRaises(gov.Hold):
            self.external.current()
        with self.assertRaises(gov.Hold):
            self.run_pair()

    def test_crash_after_receipt_commit(self):
        with patch.object(self.external, "complete", side_effect=gov.Hold("SIMULATED_CRASH")):
            with self.assertRaises(gov.Hold):
                self.run_pair()
        self.assertEqual(self.external.current()[0], 1)
        self.assertEqual(len(read_receipt(self.journal)), 1)
        with self.assertRaises(gov.Hold):
            self.run_pair()

    def test_receipt_rollback_denied(self):
        stale = self.root / "stale.sqlite3"
        shutil.copyfile(self.journal.path, stale)
        self.run_pair()
        binding = self.external.current()[2]
        shutil.copyfile(stale, self.journal.path)
        with self.assertRaises(gov.Hold):
            inspect_complete(self.external, self.journal, binding, 1)
        with self.assertRaises(gov.Hold):
            self.run_pair()

    def test_anchor_rollback_denied(self):
        stale = self.root / "stale-anchor.sqlite3"
        shutil.copyfile(self.external.anchor, stale)
        self.run_pair()
        shutil.copyfile(stale, self.external.anchor)
        with self.assertRaises(gov.Hold):
            self.run_pair()

    def test_missing_receipt_not_recreated(self):
        self.journal.path.unlink()
        with self.assertRaises(gov.Hold):
            self.run_pair()
        self.assertFalse(self.journal.path.exists())
        self.assertEqual(self.external.current()[0], 0)

    def test_hosted_environment_denied(self):
        with patch.dict(os.environ, {"RENDER": "true"}):
            with self.assertRaises(gov.Hold):
                self.run_pair()
        self.assertEqual(self.external.current()[0], 0)

    def test_concurrent_one_receipt(self):
        pair = self.pair()
        def attempt(_):
            try:
                return self.run_pair(pair)
            except gov.Hold:
                return "HOLD"
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertCountEqual(list(pool.map(attempt, range(2))), [SUCCESS, "HOLD"])
        self.assertEqual(self.external.current()[0], 2)
        self.assertEqual(len(read_receipt(self.journal)), 1)
