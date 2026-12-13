"""C3 integration tests; all observations and keys are synthetic."""
import hashlib
import os
import subprocess
import sys
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from django.db import connection, connections
from django.test import SimpleTestCase, TransactionTestCase

from config.tests.test_worker_release_governance import evidence, comment, iso, SHA, AUTH
from scripts import worker_cutover_attestation as a
from scripts import worker_cutover_lab as lab
from scripts import worker_release_governance as g

KEY1 = b"Synthetic supervisor trust key only!" * 2
KEY2 = b"Synthetic GitHub trust key only!" * 2
OLD = "dep-old-001"
OLD_SHA = "b" * 40
BARRIER = "barrier-001"


class AttestationTests(SimpleTestCase):
    def test_domain_and_tamper(self):
        trust = a.LabTrust(KEY1, KEY2)
        env = a.seal_lab(KEY1, a.SUPERVISOR, "cutover", {"value": True})
        self.assertEqual(trust.open(env, a.SUPERVISOR, "cutover"), {"value": True})
        with self.assertRaises(g.Hold):
            trust.open(replace(env, body=env.body.replace(b"true", b"false")), a.SUPERVISOR, "cutover")
        with self.assertRaises(g.Hold):
            trust.open(env, a.GITHUB, "github")
        with self.assertRaises(g.Hold):
            trust.open(env, a.SUPERVISOR, "exit")
        with self.assertRaises(g.Hold):
            a.LabTrust(KEY1, KEY1)
        with self.assertRaises(g.Hold):
            a.LabTrust(b"short", KEY2)
        with self.assertRaises(g.Hold):
            a.seal_lab(KEY1, a.SUPERVISOR, "github", {})
        with self.assertRaises(g.Hold):
            a.seal_lab(KEY1, a.SUPERVISOR, "cutover", {"x": float("nan")})

    def test_bad_envelope_types(self):
        trust = a.LabTrust(KEY1, KEY2)
        for obj in ({}, None, a.Envelope(b"{}", "x"*64), a.Envelope(b"x"*262145, "a"*64)):
            with self.subTest(obj=type(obj)), self.assertRaises(g.Hold):
                trust.open(obj, a.SUPERVISOR, "cutover")


class CutoverPostgres18Tests(TransactionTestCase):
    def setUp(self):
        if connection.vendor != "postgresql":
            self.skipTest("C3 integration requires disposable PostgreSQL 18")
        with connection.cursor() as cur:
            cur.execute("SHOW server_version_num")
            if int(cur.fetchone()[0]) // 10000 != 18:
                self.skipTest("C3 integration requires PostgreSQL 18")
        lab.install_lab(OLD, OLD_SHA)
        self.addCleanup(lab.remove_lab_fixture)
        self.store = lab.CutoverLab(a.LabTrust(KEY1, KEY2))

    def signed(self, auth=AUTH, id=1, **change):
        now = datetime.now(timezone.utc)
        e = replace(evidence(), observed_at=iso(now), **change)
        c = comment(e, auth, id)
        c["created_at"] = c["updated_at"] = iso(now)
        s = dict(epoch=1, nonce=f"supervisor-{id:04}", evidence=asdict(e))
        gh = dict(epoch=1, nonce=f"github-{id:04}", observed_at=iso(now),
                  evidence_digest=e.digest(), auth_id=auth, actor=g.OWNER,
                  triggering_actor=g.OWNER, main_sha=SHA, sha=SHA, comments=[c],
                  checks=[dict(name=n, head_sha=SHA, status="completed", conclusion="success")
                          for n in sorted(g.REQUIRED_CHECKS)])
        return s, gh

    def consume(self, auth=AUTH, id=1, pair=None, store=None):
        s, gh = pair or self.signed(auth, id)
        return (store or self.store).consume(
            auth_id=auth, sha=SHA,
            read_supervisor=lambda: a.seal_lab(KEY1, a.SUPERVISOR, "cutover", s),
            read_github=lambda: a.seal_lab(KEY2, a.GITHUB, "github", gh))

    def exit_proof(self, pid, **change):
        obs = dict(service=g.SERVICE, old_deployment=OLD, old_sha=OLD_SHA, epoch=1,
                   barrier_id=BARRIER, process_id=pid, observed_at=iso(datetime.now(timezone.utc)),
                   exit_observed=True)
        obs.update(change)
        return a.seal_lab(KEY1, a.SUPERVISOR, "exit", obs)

    def test_real_child_exit_and_persistent_barrier(self):
        # Actual harmless OS child; only the lab supervisor records observed exit.
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        pid = f"lab-process-{process.pid}"
        try:
            self.store.register_old(pid, OLD, OLD_SHA)
            self.store.freeze(BARRIER)
            with self.assertRaises(g.Hold):
                self.store.register_old("restart-001", OLD, OLD_SHA)
            self.assertIsNone(process.poll())
            with self.assertRaises(g.Hold):
                self.consume()
            with self.assertRaises(g.Hold):
                self.store.record_supervised_exit(self.exit_proof(pid, exit_observed=False))
            process.terminate()
            process.wait(timeout=10)
            self.assertIsNotNone(process.poll())
            self.store.record_supervised_exit(self.exit_proof(pid))
            with self.assertRaises(g.Hold):
                self.store.record_supervised_exit(self.exit_proof(pid))
            receipt = self.consume()
            connection.close()
            restarted = lab.CutoverLab(a.LabTrust(KEY1, KEY2))
            self.assertEqual(restarted.inspect(), ("consumed", 1, BARRIER, (), receipt))
            with self.assertRaises(g.Hold):
                restarted.register_old("restart-002", OLD, OLD_SHA)
            with self.assertRaises(g.Hold):
                self.consume(store=restarted)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait(timeout=10)

    def test_attestation_and_binding_fail_closed_without_consumption(self):
        self.store.freeze(BARRIER)
        for field, value in (("old_deployment", "dep-wrong"), ("barrier_id", "barrier-wrong"),
                             ("inventory_complete", False), ("old_restart_blocked", False),
                             ("unknown_paid_jobs", 1), ("unresolved_reservations", 1)):
            with self.subTest(field=field), self.assertRaises(g.Hold):
                self.consume(pair=self.signed(**{field: value}))
        for field, value in (("epoch", 2), ("main_sha", "c"*40), ("actor", "other"),
                             ("observed_at", iso(datetime.now(timezone.utc)-timedelta(minutes=6))),
                             ("evidence_digest", "c"*64), ("auth_id", "C3-LAB-OTHER")):
            s, gh = self.signed()
            gh[field] = value
            with self.subTest(field=field), self.assertRaises(g.Hold):
                self.consume(pair=(s, gh))
        s, gh = self.signed()
        gh["comments"].append(dict(gh["comments"][0], id=99, body=f"OWNER-AUTH-WORKER-REVOKE {AUTH}"))
        with self.assertRaises(g.Hold):
            self.consume(pair=(s, gh))
        s, gh = self.signed()
        with self.assertRaises(g.Hold):
            self.store.consume(auth_id=AUTH, sha=SHA,
                read_supervisor=lambda: a.seal_lab(KEY2, a.SUPERVISOR, "cutover", s),
                read_github=lambda: a.seal_lab(KEY2, a.GITHUB, "github", gh))
        self.assertEqual(self.store.inspect(), ("frozen", 1, BARRIER, (), None))
        self.assertEqual(self.consume().auth_id, AUTH)

    def test_concurrent_authorizations_exactly_one_durable_receipt(self):
        self.store.freeze(BARRIER)
        start = threading.Barrier(2)
        def run(auth, id):
            try:
                start.wait(timeout=10)
                return self.consume(auth, id)
            except g.Hold:
                return None
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(run, AUTH, 1)
            f2 = pool.submit(run, "C3-LAB-002", 2)
            result = [f1.result(timeout=20), f2.result(timeout=20)]
        self.assertEqual(sum(r is not None for r in result), 1)
        self.assertIn(self.store.inspect()[-1], result)
        with self.assertRaises(g.Hold):
            self.consume("C3-LAB-003", 3)
        with self.assertRaises(g.Hold):
            self.store.freeze("barrier-002")

    def test_freeze_registration_race(self):
        start = threading.Barrier(2)
        def register():
            try:
                start.wait(timeout=10)
                self.store.register_old("race-process", OLD, OLD_SHA)
                return True
            except g.Hold:
                return False
            finally:
                connections.close_all()
        def freeze():
            try:
                start.wait(timeout=10)
                self.store.freeze(BARRIER)
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            f1, f2 = pool.submit(register), pool.submit(freeze)
            registered = f1.result(timeout=20)
            f2.result(timeout=20)
        self.assertEqual(self.store.inspect()[3], ("race-process",) if registered else ())
        if registered:
            with self.assertRaises(g.Hold):
                self.consume()
            self.store.record_supervised_exit(self.exit_proof("race-process"))
        self.consume()
        with self.assertRaises(g.Hold):
            self.store.register_old("late-process", OLD, OLD_SHA)

    def test_transaction_rollback_and_immutable_receipt(self):
        self.store.freeze(BARRIER)
        # Inject failure after INSERT, before commit by failing construction of result.
        with patch.object(lab, "Receipt", side_effect=RuntimeError("synthetic crash")):
            with self.assertRaises(RuntimeError):
                self.consume()
        self.assertEqual(self.store.inspect(), ("frozen", 1, BARRIER, (), None))
        receipt = self.consume()
        for sql in ("UPDATE worker_cutover_lab.receipt SET auth_id='tamper'",
                    "DELETE FROM worker_cutover_lab.receipt", "TRUNCATE worker_cutover_lab.receipt"):
            with self.assertRaises(g.Hold):
                with lab._tx() as cur:
                    cur.execute(sql)
        self.assertEqual(self.store.inspect()[-1], receipt)

    def test_no_hosted_or_wrong_db_or_nested_use(self):
        with patch.dict(os.environ, {"RENDER_SERVICE_ID": g.SERVICE}):
            with self.assertRaises(g.Hold):
                self.store.inspect()
        with patch.dict(os.environ, {"VORNEQ_QUARANTINE_CI_DB_TEST_MODE": ""}):
            with self.assertRaises(g.Hold):
                self.store.inspect()
        from django.db import transaction
        with transaction.atomic():
            with self.assertRaises(g.Hold):
                self.store.inspect()
        self.assertEqual(self.store.inspect()[0], "open")
