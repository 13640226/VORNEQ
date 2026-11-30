"""Readiness and independent-journal restore tests; no live provider."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import os
import shutil
import sqlite3
import threading
import uuid
from unittest import TestCase, skipUnless
from unittest.mock import patch

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from django.db import connections, transaction
from django.test import TransactionTestCase, override_settings

from apps.ai_core.providers.exceptions import ProviderUnavailable
from apps.ai_ledger import anchored_https_lab as anchored, bound_ledger as ledger
from apps.ai_ledger import claude_readiness as readiness, lab_https_authorization as auth
from apps.ai_ledger import restore_witness_lab as restore
from apps.ai_ledger.tests import test_ai_10_03e_lab_https as helpers


class PublicReadinessTests(TestCase):
    def test_snapshot_and_quote_never_authorize(self):
        p = readiness.PUBLIC_PRICING
        self.assertEqual((p.input_micro_per_mtok,p.output_micro_per_mtok),(2_000_000,10_000_000))
        self.assertEqual(readiness.base_price_estimate_micro(8192,128),17664)
        self.assertFalse(p.paid_authorized)
        status = readiness.status()
        self.assertFalse(status["production_ready"])
        self.assertFalse(status["paid_authorized"])
        self.assertFalse(status["project_privacy_verified"])
        self.assertIn("INDEPENDENT_OPERATIONAL_ANCHOR_UNPROVISIONED",status["blockers"])
        self.assertEqual(status["standard_api_retention_days"],30)
        self.assertTrue(status["retention_exceptions_apply"])

    def test_invalid_quote_bounds(self):
        for args in ((True,1),(1,False),(0,1),(1,128001),(999999,2),(-1,4)):
            with self.assertRaises(ValueError):
                readiness.base_price_estimate_micro(*args)


@skipUnless(helpers.IS_PG,"disposable PostgreSQL required")
@override_settings(VORNEQ_ENV="development", VORNEQ_AI_LEDGER_ENABLED=False,
                   VORNEQ_AI_EMERGENCY_STOP=False)
class RestoreWitnessTests(TransactionTestCase):
    databases = {"default", ledger.LEDGER_ALIAS}
    server = helpers.LabHttpsTests.server
    grant = helpers.LabHttpsTests.grant
    state = helpers.LabHttpsTests.state

    def setUp(self):
        helpers.LabHttpsTests.setUp(self)
        env = patch.dict(os.environ, {"VORNEQ_PROVIDER_RESTORE_WITNESS_LAB":restore.MODE})
        env.start()
        self.addCleanup(env.stop)
        self.wkey = Ed25519PrivateKey.generate()
        self.identity = restore.Identity(uuid.uuid4(),self.account.id,self.amount*2,
                                         self.wkey.public_key().public_bytes_raw())
        witness_dir,anchor_dir = self.dir/"witness",self.dir/"anchor"
        witness_dir.mkdir()
        anchor_dir.mkdir()
        self.wp = witness_dir/"provider-witness.sqlite3"
        self.ap = anchor_dir/"provider-anchor.sqlite3"
        self.witness = restore.RestoreWitness.bootstrap(self.wp,self.ap,self.identity,self.wkey)

    def send(self,srv,grant=None,**kw):
        g = grant or self.grant(srv)
        args = dict(witness=self.witness,grant=g,signature=self.authority.sign(auth.payload(g)),
                    authority_key=self.public,certificate=self.pem,cancel=threading.Event(),
                    idle_ms=1000,total_ms=3000)
        args.update(kw)
        return anchored.dispatch(self.plan,**args)

    def next_reservation(self):
        self.kw["request_id"] = uuid.uuid4()
        self.receipt = ledger.reserve(self.plan,**self.kw)

    def snapshot(self):
        # Actual PostgreSQL data snapshot and reconstruction in disposable DB.
        # This models a pre-dispatch database restore, not pg_restore of a full
        # production cluster. The independent files are outside both DBs.
        ledger._fixture_guard()
        with connections[ledger.LEDGER_ALIAS].cursor() as cur:
            cur.execute("CREATE TEMP TABLE restore_lab_account AS SELECT * FROM ai_ledger_providerbudgetaccount")
            cur.execute("CREATE TEMP TABLE restore_lab_receipt AS SELECT * FROM ai_ledger_providerboundreservation")

    def restore_snapshot(self):
        ledger._fixture_guard()
        with transaction.atomic(using=ledger.LEDGER_ALIAS):
            with connections[ledger.LEDGER_ALIAS].cursor() as cur:
                cur.execute("TRUNCATE ai_ledger_providerboundreservation, ai_ledger_providerbudgetaccount")
                cur.execute("INSERT INTO ai_ledger_providerbudgetaccount SELECT * FROM restore_lab_account")
                cur.execute("INSERT INTO ai_ledger_providerboundreservation SELECT * FROM restore_lab_receipt")
                cur.execute("DROP TABLE restore_lab_account,restore_lab_receipt")

    def test_success_and_reopen_no_plaintext(self):
        srv = self.server()
        self.assertEqual(self.send(srv).usage,(15,4))
        self.state("finalized",finalized=31)
        reopened = restore.RestoreWitness(self.wp,self.ap,self.identity,self.wkey)
        _,pending,spent,finished = reopened.inspect()
        self.assertIsNone(pending)
        self.assertEqual(spent,self.amount)
        self.assertEqual(finished[str(self.kw["request_id"])][-2:],["finalized",31])
        for path in (self.wp,self.ap):
            self.assertNotIn(self.plan.body,path.read_bytes())
            self.assertNotIn("سلام".encode(),path.read_bytes())
        with self.assertRaises(ledger.BindingRefused):
            self.send(srv,witness=reopened)
        self.assertEqual(len(srv.requests),1)

    def test_real_postgres_snapshot_restore_same_and_new_uuid(self):
        srv = self.server()
        self.snapshot()
        self.send(srv)
        self.restore_snapshot()
        self.state("reserved")
        with self.assertRaises(ledger.BindingRefused):
            self.send(srv)
        self.next_reservation()
        with self.assertRaisesRegex(ledger.BindingRefused,"restore or receipt divergence"):
            self.send(srv)
        self.assertEqual(len(srv.requests),1)
        self.assertEqual(self.witness.inspect()[2],self.amount)

    def test_one_journal_rollback_with_database_restore(self):
        srv = self.server()
        old = self.dir/"old-anchor.sqlite3"
        shutil.copyfile(self.ap,old)
        self.snapshot()
        self.send(srv)
        self.restore_snapshot()
        shutil.copyfile(old,self.ap)
        with self.assertRaisesRegex(ledger.BindingRefused,"diverged"):
            self.send(srv)
        self.assertEqual(len(srv.requests),1)

    def test_missing_and_wrong_identity(self):
        srv = self.server()
        wrong = replace(self.identity,journal_id=uuid.uuid4())
        with self.assertRaises(ledger.BindingRefused):
            self.send(srv,witness=restore.RestoreWitness(self.wp,self.ap,wrong,self.wkey))
        self.ap.unlink()
        with self.assertRaises(ledger.BindingRefused):
            self.send(srv)
        self.assertFalse(self.ap.exists())
        self.assertEqual(srv.requests,[])

    def test_append_only_and_signature_tamper(self):
        srv = self.server()
        with sqlite3.connect(self.wp) as db:
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("DELETE FROM checkpoint")
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE checkpoint SET sig=?",(b"0"*64,))
        # Simulate hostile file writer with both stores modified: signature fails.
        for path in (self.wp,self.ap):
            with sqlite3.connect(path) as db:
                db.execute("DROP TRIGGER no_update")
                db.execute("UPDATE checkpoint SET sig=?",(b"0"*64,))
        with self.assertRaises(ledger.BindingRefused):
            self.send(srv)
        self.assertEqual(srv.requests,[])

    def test_full_reserve_cap_never_recredited(self):
        srv = self.server()
        self.send(srv)
        self.next_reservation()
        self.send(srv)
        self.assertEqual(self.witness.inspect()[2],self.amount*2)
        self.next_reservation()
        with self.assertRaisesRegex(ledger.BindingRefused,"slot unavailable"):
            self.send(srv)
        self.assertEqual(len(srv.requests),2)

    def test_failure_sealed_uncertain(self):
        srv = self.server("redirect")
        with self.assertRaises(ProviderUnavailable):
            self.send(srv)
        self.state("uncertain",uncertain=self.amount)
        _,pending,spent,finished = self.witness.inspect()
        self.assertIsNone(pending)
        self.assertEqual(spent,self.amount)
        self.assertEqual(finished[str(self.kw["request_id"])][-2:],["uncertain",None])

    def test_crash_before_io_burns_pending_slot(self):
        srv = self.server()
        with patch("apps.ai_ledger.anchored_https_lab.transport.dispatch_lab",
                   side_effect=RuntimeError("fixture crash")):
            with self.assertRaises(ledger.BindingRefused):
                self.send(srv)
        self.assertIsNotNone(self.witness.inspect()[1])
        self.state("reserved")
        with self.assertRaises(ledger.BindingRefused):
            self.send(srv)
        self.next_reservation()
        with self.assertRaises(ledger.BindingRefused):
            self.send(srv)
        self.assertEqual(srv.requests,[])

    def test_concurrent_replay(self):
        srv = self.server()
        grant = self.grant(srv)
        barrier = threading.Barrier(2)
        def run(_):
            connections.close_all()
            try:
                barrier.wait(timeout=10)
                try:
                    self.send(srv,grant)
                    return "ok"
                except ledger.BindingRefused:
                    return "refused"
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(run,range(2)))
        self.assertCountEqual(outcomes,["ok","refused"])
        self.assertEqual(len(srv.requests),1)
        self.assertIsNone(self.witness.inspect()[1])

    def test_guard_closes_hosted_and_missing_flag(self):
        srv = self.server()
        with override_settings(VORNEQ_ENV="production"):
            with self.assertRaises(ledger.BindingRefused):
                self.send(srv)
        with patch.dict(os.environ,{"VORNEQ_PROVIDER_RESTORE_WITNESS_LAB":""}):
            with self.assertRaises(ledger.BindingRefused):
                self.send(srv)
        self.assertEqual(srv.requests,[])
        self.state("reserved")
