"""ai_ledger change-model: guarded model/price change of the existing text account.

Synthetic ids and prices only; no provider, no network. Ledger paths need PostgreSQL.
"""
import json
import threading
import uuid
from io import StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections, transaction
from django.test import SimpleTestCase, TransactionTestCase, override_settings

from apps.ai_ledger.management.commands import ai_ledger as command
from apps.ai_ledger.models import BudgetAccount, BudgetReservation, ExternalUsageRecord
from apps.ai_ledger.service import (
    EmergencyStop, LedgerUnavailable, ledger_configuration, reserve_with_config, settle, worst_case_cost_micro,
)
from apps.ai_ledger.tests import helpers as h
from apps.ai_ledger.tests.test_ledger_postgres import IS_PG, LEDGER_ALIAS

NEW = "synthetic-model-2"
OPTIONS = {"confirm_ledger_id": str(h.LEDGER_ID), "expect_model": h.MODEL,
           "expect_input_usd_per_mtok": "1", "expect_output_usd_per_mtok": "4",
           "model": NEW, "input_usd_per_mtok": "2", "output_usd_per_mtok": "10",
           "note": "SYNTHETIC price page 2026-12-23"}


def run(action="change-model", **changes):
    out = StringIO()
    options = {**OPTIONS, **changes} if action == "change-model" else {"confirm_ledger_id": str(h.LEDGER_ID)}
    call_command("ai_ledger", action, stdout=out, **options)
    return out.getvalue()


def reserve(model):
    return reserve_with_config(
        ledger_configuration(), environment="production", service_id=h.runtime()["RENDER_SERVICE_ID"],
        git_sha=h.SHA, actor_id=1, model=model, input_bytes=h.INPUT_BYTES, max_output_tokens=h.MAX_OUT)


class ChangeModelArgumentTests(SimpleTestCase):
    """Invalid input is refused before any ledger access (SimpleTestCase forbids queries)."""

    def setUp(self):
        # Fixed valid name: the SQLite test alias has a path, which the ledger rejects.
        override = override_settings(**{**h.ledger_settings(), "VORNEQ_AI_LEDGER_DB_NAME": "synthetic_ledger"})
        override.enable()
        self.addCleanup(override.disable)

    def refuse(self, message, **changes):
        with self.subTest(**changes), self.assertRaisesMessage(CommandError, message):
            run(**changes)

    def test_confirmation_is_required(self):
        self.refuse("--confirm-ledger-id", confirm_ledger_id=None)
        self.refuse("--confirm-ledger-id", confirm_ledger_id=str(uuid.uuid4()))

    def test_model_ids_are_validated(self):
        for value in (None, "", " ", "a b", "-x", "x\n", "m" * 101, "m;drop"):
            self.refuse("--model requires", model=value)
            self.refuse("--expect-model requires", expect_model=value)

    def test_prices_must_be_present_positive_finite_and_plausible(self):
        for value in (None, "", "abc", "0", "-1", "NaN", "Infinity", "1000.01"):
            for option in ("input_usd_per_mtok", "output_usd_per_mtok",
                           "expect_input_usd_per_mtok", "expect_output_usd_per_mtok"):
                self.refuse("--" + option.replace("_", "-"), **{option: value})

    def test_note_is_required_and_bounded(self):
        for value in ("", "  \n ", "x" * 201):
            self.refuse("--note", note=value)

    def test_identical_values_are_refused(self):
        self.refuse("nothing to change", model=h.MODEL, input_usd_per_mtok="1.0", output_usd_per_mtok="4.00")

    def test_apply_is_rejected_for_every_other_action(self):
        for action in ("status", "stop", "resume", "provision", "record-external"):
            with self.subTest(action=action), self.assertRaisesMessage(CommandError, "--apply"):
                call_command("ai_ledger", action, apply=True, confirm_ledger_id=str(h.LEDGER_ID))

    def test_price_is_rounded_up_to_whole_micro_usd(self):
        self.assertEqual(command._price("0.1000001", "--x"), 100_001)


@skipUnless(IS_PG, "shared ledger requires PostgreSQL")
class ChangeModelLedgerTests(TransactionTestCase):
    databases = {"default", LEDGER_ALIAS}

    def setUp(self):
        override = override_settings(**h.ledger_settings())
        override.enable()
        self.addCleanup(override.disable)
        self.accounts = BudgetAccount.objects.using(LEDGER_ALIAS)
        self.reservations = BudgetReservation.objects.using(LEDGER_ALIAS)
        self.account = h.provision(5, consumed_before_micro=7, extra=1_000_000, emergency_stop=True)

    def row(self):
        return self.accounts.filter(pk=self.account.pk).values().get()

    def assertRefused(self, message, **changes):
        before = self.row()
        for apply in (False, True):
            with self.subTest(apply=apply), self.assertRaisesMessage(CommandError, message):
                run(apply=apply, **changes)
        self.assertEqual(self.row(), before)

    def test_default_is_a_dry_run_without_any_write(self):
        before = self.row()
        output = run()
        self.assertEqual(self.row(), before)
        self.assertIn('"applied": false', output)
        self.assertIn(f"model_id={h.MODEL}\n", output)

    def test_apply_changes_only_model_and_prices_and_keeps_the_stop(self):
        before = self.row()
        with self.assertLogs(command.__name__, "WARNING") as logs:
            output = run(apply=True)
        after = self.row()
        changed = {key for key in before if before[key] != after[key]} - {"updated_at"}
        self.assertEqual(changed, {"model_id", "input_price_micro_per_mtok", "output_price_micro_per_mtok"})
        self.assertEqual((after["model_id"], after["input_price_micro_per_mtok"],
                          after["output_price_micro_per_mtok"]), (NEW, 2_000_000, 10_000_000))
        self.assertTrue(after["emergency_stop"])
        self.assertFalse(ExternalUsageRecord.objects.using(LEDGER_ALIAS).exists())
        record = json.loads(output.split("model_change=", 1)[1])
        self.assertEqual((record["applied"], record["from"]["model_id"], record["to"]["model_id"], record["note"]),
                         (True, h.MODEL, NEW, OPTIONS["note"]))
        self.assertNotIn(str(h.LEDGER_ID), output + "".join(logs.output))

    def test_price_only_change_is_supported(self):
        run(apply=True, model=h.MODEL)
        self.assertEqual((self.row()["model_id"], self.row()["output_price_micro_per_mtok"]), (h.MODEL, 10_000_000))

    def test_running_ledger_is_refused(self):
        self.accounts.update(emergency_stop=False)
        self.assertRefused("emergency stop")

    def test_unexpected_current_values_are_refused(self):
        self.assertRefused("differ", expect_model="another-model")
        self.assertRefused("differ", expect_input_usd_per_mtok="3")
        self.assertRefused("differ", expect_output_usd_per_mtok="3")

    def test_repeating_an_applied_change_is_refused(self):
        run(apply=True)
        self.assertRefused("differ")

    def test_open_reservations_are_refused_until_settled(self):
        self.accounts.update(emergency_stop=False)
        reservation = reserve(h.MODEL)
        run("stop")
        self.assertRefused("open reservations")
        settle(reservation, usage=(100, 10), outcome="ok")
        history = list(self.reservations.values())
        finalized = self.row()["finalized_micro"]
        self.assertGreater(finalized, 0)
        run(apply=True)
        self.assertEqual(list(self.reservations.values()), history)
        self.assertEqual(self.row()["finalized_micro"], finalized)

    def test_counter_and_rows_are_checked_independently(self):
        self.accounts.update(reserved_micro=1)
        self.assertRefused("open reservations")
        self.accounts.update(reserved_micro=0)
        self.reservations.create(id=uuid.uuid4(), account=self.account, environment="staging", service_id="s",
                                 git_sha=h.SHA, actor_id=1, reserved_micro=1)
        self.assertRefused("open reservations")

    def test_uncertain_usage_stays_charged_and_does_not_block(self):
        self.accounts.update(uncertain_micro=123)
        run(apply=True)
        self.assertEqual(self.row()["uncertain_micro"], 123)

    def test_after_resume_only_the_new_model_is_admitted_at_the_new_price(self):
        run(apply=True)
        with self.assertRaises(EmergencyStop):
            reserve(NEW)
        run("resume")
        with self.assertRaises(LedgerUnavailable):
            reserve(h.MODEL)
        self.assertFalse(self.reservations.exists())
        reservation = reserve(NEW)
        self.assertEqual(reservation.amount_micro, worst_case_cost_micro(
            input_bytes=h.INPUT_BYTES, max_output_tokens=h.MAX_OUT, input_price=2_000_000, output_price=10_000_000))
        self.assertEqual((reservation.input_price, reservation.output_price), (2_000_000, 10_000_000))

    def test_other_accounts_are_untouched(self):
        other = h.provision(1, ledger_id=h.OTHER_LEDGER_ID, emergency_stop=True)
        before = self.accounts.filter(pk=other.pk).values().get()
        run(apply=True)
        self.assertEqual(self.accounts.filter(pk=other.pk).values().get(), before)

    def test_failure_after_the_update_rolls_back(self):
        before = self.row()
        with patch.object(BudgetAccount, "refresh_from_db", side_effect=RuntimeError("synthetic")), \
                self.assertRaises(RuntimeError):
            run(apply=True)
        self.assertEqual(self.row(), before)

    def test_change_waits_for_a_transaction_holding_the_account_lock(self):
        """A reservation committed first is seen: the change is refused, not interleaved."""
        errors, started = [], threading.Event()

        def change():
            started.set()
            try:
                run(apply=True)
            except CommandError as exc:
                errors.append(str(exc))
            finally:
                connections.close_all()

        worker = threading.Thread(target=change)
        with transaction.atomic(using=LEDGER_ALIAS):
            self.accounts.select_for_update().get(pk=self.account.pk)
            worker.start()
            started.wait(10)
            worker.join(0.5)
            self.assertTrue(worker.is_alive())
            self.accounts.filter(pk=self.account.pk).update(reserved_micro=5)
        worker.join(20)
        self.assertFalse(worker.is_alive())
        self.assertEqual(errors, ["open reservations exist; reconcile them first"])
        self.assertEqual(self.row()["model_id"], h.MODEL)

    def test_status_reports_the_prices(self):
        output = run("status")
        self.assertIn(f"input_price_micro_per_mtok={h.IN_PRICE}\n", output)
        self.assertIn(f"output_price_micro_per_mtok={h.OUT_PRICE}\n", output)
