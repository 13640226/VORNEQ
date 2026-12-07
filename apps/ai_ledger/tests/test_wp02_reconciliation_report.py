"""WP-02 step 1: read-only ledger reconciliation report."""
import json
from io import StringIO
from unittest import skipUnless

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db.models import F
from django.test import TransactionTestCase, override_settings

from apps.ai_ledger.management.commands.ledger_reconciliation_report import build_report, snapshot_report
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
        self.assertIn("OPEN_RESERVED_DISPATCHED_OR_UNCERTAIN", code)
        self.assertEqual(report["environments"]["production"]["open_rows"], 1)
        self.assertTrue(report["accounts"][0]["consistent"])

    def test_uncertain_blocks_finalized_and_released_do_not(self):
        settle(do_reserve_explicit(), usage=None, outcome="timeout")        # UNCERTAIN
        report, _ = self.run_cmd()
        self.assertEqual(report["blockers"], ["OPEN_RESERVED_DISPATCHED_OR_UNCERTAIN"])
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
        first = build_report(LEDGER_ALIAS)["global_digest"]
        self.assertEqual(first, build_report(LEDGER_ALIAS)["global_digest"])
        BudgetReservation.objects.using(LEDGER_ALIAS).update(observed_micro=F("observed_micro") + 1)
        self.assertNotEqual(first, build_report(LEDGER_ALIAS)["global_digest"])

    def test_report_writes_nothing(self):
        settle(do_reserve_explicit(), usage=(100, 50), outcome="ok")
        before = list(BudgetAccount.objects.using(LEDGER_ALIAS).values())
        self.run_cmd()
        self.assertEqual(before, list(BudgetAccount.objects.using(LEDGER_ALIAS).values()))

    def test_snapshot_is_repeatable_read_read_only(self):
        report = snapshot_report(LEDGER_ALIAS)
        self.assertEqual(report["snapshot"], {"isolation": "repeatable read", "read_only": True})

    def test_per_environment_digests_are_independent(self):
        settle(do_reserve_explicit("staging"), usage=(100, 50), outcome="ok")
        settle(do_reserve_explicit("production"), usage=(100, 50), outcome="ok")
        before = build_report(LEDGER_ALIAS)["environments"]
        BudgetReservation.objects.using(LEDGER_ALIAS).filter(environment="staging").update(
            observed_micro=F("observed_micro") + 1)
        after = build_report(LEDGER_ALIAS)["environments"]
        self.assertNotEqual(before["staging"]["digest"], after["staging"]["digest"])
        self.assertEqual(before["production"]["digest"], after["production"]["digest"])

    def test_identity_fields_are_covered_by_digest(self):
        settle(do_reserve_explicit("production"), usage=(100, 50), outcome="ok")
        before = build_report(LEDGER_ALIAS)["environments"]["production"]["digest"]
        BudgetReservation.objects.using(LEDGER_ALIAS).update(actor_id=F("actor_id") + 1)
        self.assertNotEqual(before, build_report(LEDGER_ALIAS)["environments"]["production"]["digest"])

    def test_split_adds_up_and_allowance_is_reported_once(self):
        settle(do_reserve_explicit("staging"), usage=(100, 50), outcome="ok")
        settle(do_reserve_explicit("production"), usage=(300, 50), outcome="ok")
        acc = build_report(LEDGER_ALIAS)["accounts"][0]
        self.assertTrue(acc["split_conserved"])
        split = acc["split_by_environment"]
        self.assertEqual(split["staging"]["finalized_micro"] + split["production"]["finalized_micro"],
                         acc["stored"]["finalized_micro"])
        self.assertGreater(split["staging"]["finalized_micro"], 0)
        self.assertNotIn("total_allowance_micro", split["staging"])
        self.assertEqual(acc["shared_allowance_micro"],
                         BudgetAccount.objects.using(LEDGER_ALIAS).get().total_allowance_micro)

