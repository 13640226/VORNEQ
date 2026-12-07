"""WP-02 step 1: read-only ledger reconciliation report."""
import json
from io import StringIO
from unittest import skipUnless

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import F
from django.test import TransactionTestCase, override_settings

from apps.ai_ledger.management.commands.ledger_reconciliation_report import build_report
from apps.ai_ledger.models import BudgetAccount, BudgetReservation
from apps.ai_ledger.service import release, settle
from apps.ai_ledger.tests import helpers as h
from apps.ai_ledger.tests.test_ledger_postgres import IS_PG, LEDGER_ALIAS, do_reserve_explicit


@skipUnless(IS_PG, "ledger requires PostgreSQL")
class ReconciliationReportTests(TransactionTestCase):
    databases = {"default", LEDGER_ALIAS}

    def setUp(self):
        override = override_settings(**h.ledger_settings())
        override.enable()
        self.addCleanup(override.disable)
        h.provision(5)

    def run_cmd(self):
        out = StringIO()
        try:
            call_command("ledger_reconciliation_report", stdout=out)
            code = 0
        except CommandError as exc:
            code = str(exc)
        return json.loads(out.getvalue()), code

    def test_empty_ledger_is_move_ready(self):
        report, code = self.run_cmd()
        self.assertEqual(code, 0)
        self.assertTrue(report["move_ready"])
        self.assertTrue(report["accounts"][0]["consistent"])

    def test_open_reservation_blocks_move(self):
        do_reserve_explicit()
        report, code = self.run_cmd()
        self.assertIn("OPEN_RESERVED_OR_UNCERTAIN", code)
        self.assertEqual(report["open_rows"], 1)
        self.assertTrue(report["accounts"][0]["consistent"])

    def test_uncertain_blocks_finalized_and_released_do_not(self):
        settle(do_reserve_explicit(), usage=None, outcome="timeout")        # UNCERTAIN
        report, _ = self.run_cmd()
        self.assertEqual(report["blockers"], ["OPEN_RESERVED_OR_UNCERTAIN"])
        BudgetReservation.objects.using(LEDGER_ALIAS).all().delete()
        BudgetAccount.objects.using(LEDGER_ALIAS).update(uncertain_micro=0)
        settle(do_reserve_explicit(), usage=(100, 50), outcome="ok")        # FINALIZED
        release(do_reserve_explicit(), reason="never_sent")                 # FINALIZED at 0
        report, code = self.run_cmd()
        self.assertEqual(code, 0)
        self.assertTrue(report["accounts"][0]["consistent"])

    def test_tampered_total_is_detected(self):
        settle(do_reserve_explicit(), usage=(100, 50), outcome="ok")
        BudgetAccount.objects.using(LEDGER_ALIAS).update(finalized_micro=F("finalized_micro") + 1)
        report, code = self.run_cmd()
        self.assertIn("ACCOUNT_TOTALS_MISMATCH", code)
        self.assertFalse(report["accounts"][0]["consistent"])

    def test_digest_is_stable_and_sensitive(self):
        settle(do_reserve_explicit(), usage=(100, 50), outcome="ok")
        first = build_report(LEDGER_ALIAS)["digest"]
        self.assertEqual(first, build_report(LEDGER_ALIAS)["digest"])
        BudgetReservation.objects.using(LEDGER_ALIAS).update(observed_micro=F("observed_micro") + 1)
        self.assertNotEqual(first, build_report(LEDGER_ALIAS)["digest"])

    def test_report_writes_nothing(self):
        settle(do_reserve_explicit(), usage=(100, 50), outcome="ok")
        before = list(BudgetAccount.objects.using(LEDGER_ALIAS).values())
        self.run_cmd()
        self.assertEqual(before, list(BudgetAccount.objects.using(LEDGER_ALIAS).values()))
