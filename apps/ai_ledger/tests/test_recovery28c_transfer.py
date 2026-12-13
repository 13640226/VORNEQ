"""Native cross-database process-crash controls, disposable CI only."""
import json
import os
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from io import StringIO
from unittest.mock import patch
from unittest import skipUnless

from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections
from django.test import TransactionTestCase, override_settings

from apps.ai_ledger import router
from apps.ai_ledger.management.commands.ledger_copy_to_local import Command
from apps.ai_ledger.models import BudgetAccount, BudgetReservation, ExternalUsageRecord
from apps.ai_ledger.service import settle
from apps.ai_ledger.tests import helpers as h
from apps.ai_ledger.tests import recovery28c_transfer_lab as lab
from apps.ai_ledger.tests.test_ledger_postgres import IS_PG, LEDGER_ALIAS, do_reserve_explicit
from apps.ai_ledger.tests.test_wp02_local_ledger import LocalTablesMixin


class TransferFixture(LocalTablesMixin):
    databases = {"default", LEDGER_ALIAS}

    def setUp(self):
        lab.process_guard()
        self.assertEqual(settings.VORNEQ_ENV, "development")
        self.assertFalse(settings.VORNEQ_AI_LEDGER_ENABLED)
        self.assertEqual(LEDGER_ALIAS, "ai_ledger")
        self.cfg = {}
        for alias, expected in ((LEDGER_ALIAS, lab.SOURCE_DB), ("default", lab.DEST_DB)):
            cfg = connections[alias].settings_dict
            self.assertEqual((cfg["HOST"], cfg["NAME"], cfg["USER"]), ("postgres", expected, "vorneq"))
            self.assertEqual(str(cfg.get("PORT") or 5432), "5432")
            # Verify actual identity and durability before any DDL.
            with connections[alias].cursor() as cur:
                cur.execute("SELECT current_database(), session_user, current_user, "
                            "current_setting('fsync'), current_setting('synchronous_commit'), "
                            "pg_is_in_recovery(), host(inet_server_addr()), "
                            "current_setting('server_version_num'), "
                            "(SELECT rolsuper FROM pg_roles WHERE rolname=current_user)")
                db, session, role, fsync, sync, replica, address, version, superuser = cur.fetchone()
            self.assertEqual((db, session, role, fsync, sync, replica),
                             (expected, "vorneq", "vorneq", "on", "on", False))
            self.assertTrue(superuser)
            self.assertIn(int(version) // 10000, (16, 18))
            ip = lab.ipaddress.ip_address(address)
            self.assertTrue(ip.is_private and not ip.is_loopback)
            self.cfg[alias] = {k: cfg[k] for k in ("HOST", "NAME", "USER", "PASSWORD", "PORT")}
        self.create_local_tables()
        for alias, table, ddl in (
            (LEDGER_ALIAS, lab.INTENT,
             "transfer_id uuid PRIMARY KEY, source_ledger uuid NOT NULL, environment text NOT NULL, "
             "destination_ledger uuid UNIQUE NOT NULL, digest text NOT NULL CHECK(length(digest)=64), "
             "payload jsonb NOT NULL, state text NOT NULL CHECK(state IN ('prepared','completed')), "
             "UNIQUE(source_ledger,environment)"),
            ("default", lab.RECEIPT,
             "transfer_id uuid PRIMARY KEY, digest text NOT NULL CHECK(length(digest)=64), "
             "destination_ledger uuid UNIQUE NOT NULL")):
            with connections[alias].cursor() as cur:
                cur.execute(f"CREATE TABLE {table} ({ddl})")
            self.addCleanup(self.drop_journal, alias, table)
        with override_settings(**h.ledger_settings()):
            self.src = h.provision(5)
            self.assertEqual(settle(do_reserve_explicit(), usage=(100, 50), outcome="synthetic"),
                             "finalized")
        BudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.src.pk).update(
            emergency_stop=True, allowed_environments="")
        self.request = dict(transfer=str(uuid.uuid4()), source=str(self.src.ledger_id),
                            destination=str(uuid.uuid4()), environment="production", allowance=5000)

    @staticmethod
    def drop_journal(alias, table):
        with connections[alias].cursor() as cur:
            cur.execute(f"DROP TABLE {table}")

    def child(self, crash=None, request=None):
        data = {"source": self.cfg[LEDGER_ALIAS], "destination": self.cfg["default"],
                "request": self.request if request is None else request, "crash": crash}
        # Synthetic CI credentials via stdin only; never in argv or output.
        return subprocess.run([sys.executable, "-m", "apps.ai_ledger.tests.recovery28c_transfer_lab"],
                              input=json.dumps(data), text=True, capture_output=True, timeout=40,
                              check=False)

    def state(self):
        with connections[LEDGER_ALIAS].cursor() as cur:
            cur.execute(f"SELECT state,digest FROM {lab.INTENT}")
            intent = cur.fetchall()
        with connections["default"].cursor() as cur:
            cur.execute(f"SELECT digest FROM {lab.RECEIPT}")
            receipt = cur.fetchall()
        return intent, receipt

    def assert_shape(self, intent_state, destination):
        intents, receipts = self.state()
        self.assertEqual([row[0] for row in intents], [] if intent_state is None else [intent_state])
        self.assertEqual(len(receipts), int(destination))
        markers = list(ExternalUsageRecord.objects.using(LEDGER_ALIAS).values_list("note", "amount_micro"))
        self.assertEqual(markers, [] if intent_state is None else [
            ("allocation:production:" + self.request["destination"], self.request["allowance"])])
        self.src.refresh_from_db(using=LEDGER_ALIAS)
        self.assertEqual((self.src.emergency_stop, self.src.allowed_environments,
                          self.src.finalized_micro, self.src.reserved_micro), (True, "", 300, 0))
        self.assertEqual(BudgetReservation.objects.using(LEDGER_ALIAS).count(), 1)
        self.assertEqual(BudgetAccount.objects.using("default").count(), int(destination))
        self.assertEqual(BudgetReservation.objects.using("default").count(), int(destination))
        if destination:
            self.assertEqual(receipts[0][0], intents[0][1])
            account = BudgetAccount.objects.using("default").get()
            self.assertEqual(str(account.ledger_id), self.request["destination"])
            self.assertEqual((account.total_allowance_micro, account.finalized_micro,
                              account.reserved_micro, account.emergency_stop), (5000, 300, 0, True))
            self.assertEqual(BudgetReservation.objects.using("default").get().observed_micro, 300)

    def success(self, result):
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertRegex(result.stdout.strip(), r"^COMPLETED [0-9a-f]{64}$")
        self.assert_shape("completed", True)
        return result.stdout.strip()

    def hold(self, result, reason):
        self.assertEqual(result.returncode, 2, result.stderr + result.stdout)
        self.assertEqual(result.stdout.strip(), "HOLD " + reason)


@skipUnless(IS_PG, "native PostgreSQL process-crash qualification required")
class Recovery28CTransferTests(TransferFixture, TransactionTestCase):
    def recover(self, point, intent_state, destination):
        first = self.child(crash=point)
        self.assertEqual(first.returncode, 73, first.stderr + first.stdout)
        self.assert_shape(intent_state, destination)
        # New OS process, new independent PostgreSQL connections; no in-memory state.
        first_receipt = self.success(self.child())
        self.assertEqual(self.success(self.child()), first_receipt)

    def test_crash_before_source_commit(self):
        self.recover("before_source_commit", None, False)

    def test_crash_after_source_commit(self):
        self.recover("after_source_commit", "prepared", False)

    def test_crash_before_destination_commit(self):
        self.recover("before_destination_commit", "prepared", False)

    def test_crash_after_destination_commit(self):
        self.recover("after_destination_commit", "prepared", True)

    def test_crash_before_ack_commit(self):
        self.recover("before_ack_commit", "prepared", True)

    def test_crash_after_ack_commit(self):
        self.recover("after_ack_commit", "completed", True)

    def test_changed_request_after_preparation_denied(self):
        self.assertEqual(self.child(crash="after_source_commit").returncode, 73)
        for key, val in (("transfer", str(uuid.uuid4())), ("destination", str(uuid.uuid4())),
                         ("allowance", 5001)):
            with self.subTest(key=key):
                self.hold(self.child(request={**self.request, key: val}), "INTENT_BINDING_OR_SOURCE_DRIFT")
                self.assert_shape("prepared", False)
        self.success(self.child())

    def test_source_history_drift_after_preparation_denied(self):
        self.assertEqual(self.child(crash="after_source_commit").returncode, 73)
        BudgetReservation.objects.using(LEDGER_ALIAS).update(actor_id=999)
        self.hold(self.child(), "INTENT_BINDING_OR_SOURCE_DRIFT")
        self.assert_shape("prepared", False)

    def test_destination_history_drift_after_commit_denied(self):
        self.assertEqual(self.child(crash="after_destination_commit").returncode, 73)
        BudgetReservation.objects.using("default").update(actor_id=999)
        self.hold(self.child(), "DESTINATION_HISTORY_DRIFT")
        self.assert_shape("prepared", True)

    def test_missing_completed_receipt_never_recreates(self):
        self.success(self.child())
        with connections["default"].cursor() as cur:
            cur.execute(f"DELETE FROM {lab.RECEIPT}")
        self.hold(self.child(), "COMPLETED_RECEIPT_MISSING")
        self.assertEqual(self.state()[0][0][0], "completed")
        self.assertEqual(BudgetReservation.objects.using("default").count(), 1)

    def test_destination_collision_keeps_source_frozen_and_allocated(self):
        self.assertEqual(self.child(crash="after_source_commit").returncode, 73)
        BudgetAccount.objects.using("default").create(
            ledger_id=uuid.uuid4(), total_allowance_micro=1, model_id=h.MODEL,
            input_price_micro_per_mtok=h.IN_PRICE, output_price_micro_per_mtok=h.OUT_PRICE,
            emergency_stop=True, allowed_environments="")
        self.hold(self.child(), "DESTINATION_COLLISION")
        self.assertEqual(self.state()[0][0][0], "prepared")
        self.assertEqual(self.state()[1], [])
        self.assertEqual(ExternalUsageRecord.objects.using(LEDGER_ALIAS).count(), 1)
        self.assertEqual(BudgetAccount.objects.using("default").count(), 1)

    def test_two_processes_same_intent_exactly_one_copy(self):
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self.child) for _ in range(2)]
            results = [future.result(timeout=45) for future in futures]
        self.assertEqual(self.success(results[0]), self.success(results[1]))

    def test_over_budget_never_creates_intent_or_allocation(self):
        self.hold(self.child(request={**self.request, "allowance": 10**12}), "SOURCE_CAP")
        self.assert_shape(None, False)

    def test_unbound_allocation_denied(self):
        ExternalUsageRecord.objects.using(LEDGER_ALIAS).create(
            account=self.src, amount_micro=5000,
            note="allocation:production:" + self.request["destination"])
        self.hold(self.child(), "UNBOUND_SOURCE_ALLOCATION")
        self.assertEqual(self.state(), ([], []))
        self.assertFalse(BudgetAccount.objects.using("default").exists())

    def product_copy(self, request=None, include_transfer_id=True):
        request = self.request if request is None else request
        out = StringIO()
        args = ["--confirm", "--environment", request["environment"],
                "--source-ledger-id", request["source"], "--ledger-id", request["destination"],
                "--allowance-micro", str(request["allowance"])]
        if include_transfer_id:
            args += ["--transfer-id", request["transfer"]]
        with patch.object(router, "LEDGER_ALIAS", "default"):
            call_command("ledger_copy_to_local", *args, stdout=out)
        return out.getvalue().strip()

    @contextmanager
    def synthetic_authority(self, request):
        lab.process_guard()
        with closing(lab.connect(self.cfg[LEDGER_ALIAS], lab.SOURCE_DB)) as src:
            with closing(lab.connect(self.cfg["default"], lab.DEST_DB)) as dst:
                yield src, dst, lab

    def test_product_confirm_without_transfer_identity_denied(self):
        with self.assertRaisesMessage(CommandError, "HOLD_DURABLE_TRANSFER_ID_REQUIRED"):
            self.product_copy(include_transfer_id=False)
        self.assert_shape(None, False)

    def test_product_confirm_without_qualified_authority_denied(self):
        with self.assertRaisesMessage(CommandError, "HOLD_DURABLE_TRANSFER_AUTHORITY_NOT_QUALIFIED"):
            self.product_copy()
        self.assert_shape(None, False)

    def test_product_command_recovers_and_replays_committed_destination(self):
        self.assertEqual(self.child(crash="after_destination_commit").returncode, 73)
        self.assert_shape("prepared", True)
        with patch.object(Command, "durable_authority", side_effect=self.synthetic_authority):
            first = self.product_copy()
            self.assertRegex(first, r"^LEDGER_TRANSFER_COMPLETED_FROZEN [0-9a-f]{64}$")
            self.assert_shape("completed", True)
            self.assertEqual(self.product_copy(), first)
        self.assert_shape("completed", True)

    def test_product_command_refuses_changed_intent(self):
        self.assertEqual(self.child(crash="after_source_commit").returncode, 73)
        with patch.object(Command, "durable_authority", side_effect=self.synthetic_authority):
            with self.assertRaisesMessage(CommandError, "INTENT_BINDING_OR_SOURCE_DRIFT"):
                self.product_copy(request={**self.request, "allowance": 5001})
        self.assert_shape("prepared", False)
