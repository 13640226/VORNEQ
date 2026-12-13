"""RECOVERY-28D exact history, durable booking and command admission tests."""
import json
import subprocess
import sys
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from io import StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections
from django.db.models import F
from django.test import TransactionTestCase

from apps.ai_ledger import router
from apps.ai_ledger.management.commands.ledger_rollback_to_shared import Command
from apps.ai_ledger.models import BudgetAccount, BudgetReservation, ExternalUsageRecord
from apps.ai_ledger.tests import helpers as h
from apps.ai_ledger.tests import recovery28c_transfer_lab as transfer
from apps.ai_ledger.tests import recovery28d_rollback_lab as lab
from apps.ai_ledger.tests.test_ledger_postgres import IS_PG, LEDGER_ALIAS
from apps.ai_ledger.tests.test_recovery28c_transfer import TransferFixture


@skipUnless(IS_PG, "native PostgreSQL rollback qualification required")
class Recovery28DRollbackTests(TransferFixture, TransactionTestCase):
    def setUp(self):
        super().setUp()
        with connections[LEDGER_ALIAS].cursor() as cur:
            cur.execute(f"CREATE TABLE {lab.ROLLBACK} (transfer_id uuid PRIMARY KEY, "
                        "digest text NOT NULL CHECK(length(digest)=64), payload jsonb NOT NULL, "
                        "amount_micro bigint NOT NULL CHECK(amount_micro>=0))")
        self.addCleanup(self.drop_journal, LEDGER_ALIAS, lab.ROLLBACK)
        self.success(self.child())
        self.rollback_request = {key: value for key, value in self.request.items() if key != "allowance"}

    def posting(self, amount=123):
        account = BudgetAccount.objects.using("default").get()
        row = BudgetReservation.objects.using("default").create(
            id=uuid.uuid4(), account=account, environment="production", service_id="fixture",
            git_sha=h.SHA, actor_id=7, reserved_micro=amount, observed_micro=amount,
            status=BudgetReservation.FINALIZED, outcome="fixture")
        BudgetAccount.objects.using("default").filter(pk=account.pk).update(finalized_micro=F("finalized_micro")+amount)
        return row

    def rollback_child(self, crash=None, request=None):
        data = {"source": self.cfg[LEDGER_ALIAS], "destination": self.cfg["default"],
                "request": self.rollback_request if request is None else request, "crash": crash}
        return subprocess.run([sys.executable, "-m", "apps.ai_ledger.tests.recovery28d_rollback_lab"],
                              input=json.dumps(data), text=True, capture_output=True, timeout=40, check=False)

    def verify_booking(self, amount=None):
        self.src.refresh_from_db(using=LEDGER_ALIAS)
        self.assertTrue(self.src.emergency_stop)
        self.assertEqual(self.src.allowed_environments, "")
        self.assertTrue(BudgetAccount.objects.using("default").get().emergency_stop)
        self.assertEqual(self.src.finalized_micro, 300)
        self.assertEqual(BudgetReservation.objects.using(LEDGER_ALIAS).count(), 1)
        self.assertEqual(self.src.consumed_before_micro, amount or 0)
        markers = list(ExternalUsageRecord.objects.using(LEDGER_ALIAS).values_list("note", "amount_micro"))
        want = [("allocation:production:" + self.request["destination"], 5000)]
        if amount:
            want.append(("rollback:production:" + self.request["destination"], amount))
        self.assertCountEqual(markers, want)
        with connections[LEDGER_ALIAS].cursor() as cur:
            cur.execute(f"SELECT amount_micro FROM {lab.ROLLBACK}")
            self.assertEqual(cur.fetchall(), [] if amount is None else [(amount,)])

    def outcome(self, result, state, amount):
        self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
        self.assertTrue(result.stdout.startswith("ROLLBACK "))
        data = json.loads(result.stdout[len("ROLLBACK "):])
        self.assertEqual((data["state"], data["amount_micro"]), (state, amount))
        self.assertTrue(data["accounts_frozen"] and data["allocation_retained"])
        self.verify_booking(amount)
        return data["digest"]

    def test_exact_delta_and_idempotent_replay(self):
        self.posting(123)
        self.posting(77)
        self.assertEqual(self.outcome(self.rollback_child(), "booked", 200),
                         self.outcome(self.rollback_child(), "already_booked", 200))

    def test_zero_delta_is_durably_receipted(self):
        self.assertEqual(self.outcome(self.rollback_child(), "booked", 0),
                         self.outcome(self.rollback_child(), "already_booked", 0))

    def test_same_id_changed_baseline_refused(self):
        BudgetReservation.objects.using("default").update(actor_id=999)
        self.hold(self.rollback_child(), "ROLLBACK_BASELINE_HISTORY")
        self.verify_booking()

    def test_missing_baseline_refused(self):
        BudgetReservation.objects.using("default").all().delete()
        BudgetAccount.objects.using("default").update(finalized_micro=0)
        self.hold(self.rollback_child(), "ROLLBACK_BASELINE_HISTORY")
        self.verify_booking()

    def test_source_history_drift_refused(self):
        BudgetReservation.objects.using(LEDGER_ALIAS).update(actor_id=999)
        self.hold(self.rollback_child(), "ROLLBACK_SOURCE_HISTORY")
        self.verify_booking()

    def test_same_amount_changed_posting_after_booking_refused(self):
        row = self.posting()
        self.outcome(self.rollback_child(), "booked", 123)
        BudgetReservation.objects.using("default").filter(pk=row.pk).update(actor_id=888)
        self.hold(self.rollback_child(), "ROLLBACK_RECEIPT_CONFLICT")
        self.verify_booking(123)

    def test_lost_destination_receipt_refused(self):
        with connections["default"].cursor() as cur:
            cur.execute(f"DELETE FROM {transfer.RECEIPT}")
        self.hold(self.rollback_child(), "ROLLBACK_DESTINATION_RECEIPT")
        self.verify_booking()

    def test_changed_transfer_identity_refused(self):
        self.hold(self.rollback_child(request={**self.rollback_request, "transfer": str(uuid.uuid4())}),
                  "ROLLBACK_TRANSFER_BINDING")
        self.verify_booking()

    def test_open_posting_refused(self):
        row = self.posting()
        BudgetReservation.objects.using("default").filter(pk=row.pk).update(status=BudgetReservation.RESERVED)
        self.hold(self.rollback_child(), "ROLLBACK_LOCAL_ROW_SHAPE")
        self.verify_booking()

    def test_over_budget_refused(self):
        self.posting(5000)
        self.hold(self.rollback_child(), "ROLLBACK_LOCAL_CONSERVATION")
        self.verify_booking()

    def test_crash_before_commit_retries_once(self):
        self.posting()
        self.assertEqual(self.rollback_child(crash="before_source_commit").returncode, 73)
        self.verify_booking()
        self.outcome(self.rollback_child(), "booked", 123)
        self.outcome(self.rollback_child(), "already_booked", 123)

    def test_crash_after_commit_recovers_receipt(self):
        self.posting()
        self.assertEqual(self.rollback_child(crash="after_source_commit").returncode, 73)
        self.verify_booking(123)
        self.outcome(self.rollback_child(), "already_booked", 123)

    def test_two_processes_book_once(self):
        self.posting()
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(self.rollback_child) for _ in range(2)]
            results = [future.result(timeout=45) for future in futures]
        decoded = []
        for result in results:
            self.assertEqual(result.returncode, 0, result.stderr + result.stdout)
            decoded.append(json.loads(result.stdout[len("ROLLBACK "):]))
        self.assertCountEqual([row["state"] for row in decoded], ["booked", "already_booked"])
        self.assertEqual(decoded[0]["digest"], decoded[1]["digest"])
        self.verify_booking(123)

    def product_rollback(self, confirm=True, include_transfer=True, cutover="c1"):
        out = StringIO()
        args = ["--environment", "production", "--source-ledger-id", self.request["source"],
                "--local-ledger-id", self.request["destination"], "--cutover-id", cutover]
        if include_transfer:
            args += ["--transfer-id", self.request["transfer"]]
        if confirm:
            args += ["--confirm"]
        with patch.object(router, "LEDGER_ALIAS", "default"):
            call_command("ledger_rollback_to_shared", *args, stdout=out)
        return json.loads(out.getvalue().strip()[len("LEDGER_ROLLBACK_FROZEN "):])

    @contextmanager
    def synthetic_authority(self, request):
        transfer.process_guard()
        with closing(transfer.connect(self.cfg[LEDGER_ALIAS], lab.SOURCE_DB)) as src:
            with closing(transfer.connect(self.cfg["default"], lab.DEST_DB)) as dst:
                yield src, dst, lab

    def test_product_command_denies_unqualified_authority(self):
        with self.assertRaisesMessage(CommandError, "HOLD_DURABLE_TRANSFER_ID_REQUIRED"):
            self.product_rollback(include_transfer=False)
        for confirm in (True, False):
            with self.assertRaisesMessage(CommandError, "HOLD_DURABLE_ROLLBACK_AUTHORITY_NOT_QUALIFIED"):
                self.product_rollback(confirm=confirm)
        self.verify_booking()

    def test_product_command_plan_book_replay(self):
        self.posting()
        with patch.object(Command, "durable_authority", side_effect=self.synthetic_authority):
            planned = self.product_rollback(confirm=False)
            self.assertEqual((planned["state"], planned["amount_micro"]), ("planned", 123))
            self.verify_booking()
            booked = self.product_rollback()
            replay = self.product_rollback(cutover="different")
        self.assertEqual((booked["state"], replay["state"]), ("booked", "already_booked"))
        self.assertEqual(planned["digest"], booked["digest"])
        self.assertEqual(booked["digest"], replay["digest"])
        self.verify_booking(123)
