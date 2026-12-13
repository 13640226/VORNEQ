"""RECOVERY-28A: synthetic native PostgreSQL negative controls."""
import uuid
from io import StringIO
from unittest import skipUnless
from unittest.mock import patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import connections, transaction
from django.test import TransactionTestCase, override_settings

from apps.ai_ledger.management.commands.ledger_reconciliation_report import (
    REQUIRED_TABLES, snapshot_report,
)
from apps.ai_ledger.models import BudgetAccount, BudgetReservation, ExternalUsageRecord, ProviderTariff
from apps.ai_ledger.tests import helpers as h
from apps.ai_ledger.tests.test_ledger_postgres import IS_PG, LEDGER_ALIAS, do_reserve_explicit
from apps.ai_ledger.service import settle


@skipUnless(IS_PG, "native PostgreSQL required")
class Recovery28AReportTests(TransactionTestCase):
    databases = {"default", LEDGER_ALIAS}

    def setUp(self):
        override = override_settings(**h.ledger_settings())
        override.enable()
        self.addCleanup(override.disable)
        self.acc = h.provision(5)

    def report(self):
        return snapshot_report(LEDGER_ALIAS)

    def assert_hold(self, blocker):
        result = self.report()
        self.assertFalse(result["move_ready"])
        self.assertIn(blocker, result["blockers"])

    def test_exact_identity_clean_account(self):
        self.assertTrue(self.report()["move_ready"])

    def test_empty_accounts_hold(self):
        BudgetAccount.objects.using(LEDGER_ALIAS).all().delete()
        self.assert_hold("LEDGER_ACCOUNTS_EMPTY")

    def test_unexpected_account_hold(self):
        h.provision(5, ledger_id=h.OTHER_LEDGER_ID)
        self.assert_hold("LEDGER_ACCOUNT_IDENTITY_MISMATCH")

    @override_settings(VORNEQ_AI_LEDGER_ID="")
    def test_missing_expected_account_hold(self):
        self.assert_hold("LEDGER_ACCOUNT_IDENTITY_MISMATCH")

    @override_settings(VORNEQ_AI_LEDGER_DB_NAME="not_the_test_database")
    def test_wrong_db_identity_hold(self):
        with self.assertRaisesMessage(CommandError, "LEDGER_DATABASE_IDENTITY_MISMATCH"):
            self.report()

    def test_wrong_alias_hold(self):
        with self.assertRaisesMessage(CommandError, "LEDGER_TARGET_NOT_CONFIGURED"):
            snapshot_report("default")

    def test_nested_snapshot_hold(self):
        with transaction.atomic(using=LEDGER_ALIAS):
            with self.assertRaisesMessage(CommandError, "LEDGER_TOP_LEVEL_SNAPSHOT_REQUIRED"):
                self.report()

    def test_each_financial_table_missing_hold(self):
        introspection = connections[LEDGER_ALIAS].introspection
        tables = introspection.table_names()
        for name in REQUIRED_TABLES:
            with self.subTest(table=name), patch.object(
                    introspection, "table_names", return_value=[t for t in tables if t != name]):
                report = self.report()
                self.assertFalse(report["move_ready"])
                self.assertIn(name, report["tables_missing"])

    def test_external_usage_not_covered_hold(self):
        ExternalUsageRecord.objects.using(LEDGER_ALIAS).create(
            account=self.acc, amount_micro=1, note="synthetic")
        self.assert_hold("EXTERNAL_USAGE_NOT_COVERED")

    def test_cap_exceeded_hold(self):
        BudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.acc.pk).update(
            consumed_before_micro=self.acc.total_allowance_micro)
        self.assert_hold("LEDGER_CAP_EXCEEDED")

    def test_invalid_finalized_observation_hold(self):
        settle(do_reserve_explicit(), usage=(100, 50), outcome="ok")
        BudgetReservation.objects.using(LEDGER_ALIAS).update(observed_micro=None)
        self.assert_hold("INVALID_FINALIZED_OBSERVATION")

    def test_malformed_allocation_hold(self):
        ExternalUsageRecord.objects.using(LEDGER_ALIAS).create(
            account=self.acc, amount_micro=1, note="allocation:bad")
        self.assert_hold("ALLOCATION_INTEGRITY_MISMATCH")

    def test_digest_binds_account_policy(self):
        before = self.report()["global_digest"]
        BudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.acc.pk).update(emergency_stop=True)
        self.assertNotEqual(before, self.report()["global_digest"])

    def test_command_exit_hold(self):
        BudgetAccount.objects.using(LEDGER_ALIAS).all().delete()
        with self.assertRaisesMessage(CommandError, "LEDGER_NOT_MOVE_READY"):
            call_command("ledger_reconciliation_report", stdout=StringIO())

    def test_actual_missing_image_table_hold(self):
        # Disposable test database only; restore the original name even on error.
        with connections[LEDGER_ALIAS].cursor() as cur:
            cur.execute("ALTER TABLE ai_ledger_productionimageusage RENAME TO r28a_missing_image")
        try:
            self.assert_hold("LEDGER_TABLES_MISSING")
        finally:
            with connections[LEDGER_ALIAS].cursor() as cur:
                cur.execute("ALTER TABLE r28a_missing_image RENAME TO ai_ledger_productionimageusage")

    def test_provider_tariff_inventory_hold(self):
        ProviderTariff.objects.using(LEDGER_ALIAS).create(
            id=uuid.uuid4(), provider_id="synthetic", model_id="synthetic",
            version="v1", input_price_micro_per_mtok=1,
            output_price_micro_per_mtok=1, max_input_tokens=10,
            max_output_tokens=10, evidence_ref="fixture:synthetic")
        self.assert_hold("PROVIDER_BOUND_INVENTORY_NOT_EMPTY")

    def test_unexpected_financial_table_hold(self):
        with connections[LEDGER_ALIAS].cursor() as cur:
            cur.execute("CREATE TABLE ai_ledger_r28a_unknown (id integer)")
        try:
            self.assert_hold("LEDGER_UNEXPECTED_TABLES")
        finally:
            with connections[LEDGER_ALIAS].cursor() as cur:
                cur.execute("DROP TABLE ai_ledger_r28a_unknown")

    def test_deadline_hold(self):
        with patch("apps.ai_ledger.management.commands.ledger_reconciliation_report.monotonic",
                   side_effect=[100.0, 131.0]):
            with self.assertRaisesMessage(CommandError, "LEDGER_SNAPSHOT_DEADLINE_EXCEEDED"):
                self.report()

    def test_allocated_environment_reenabled_hold(self):
        BudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.acc.pk).update(
            allowed_environments="staging")
        ExternalUsageRecord.objects.using(LEDGER_ALIAS).create(
            account=self.acc, amount_micro=1, note=f"allocation:production:{uuid.uuid4()}")
        self.assertTrue(self.report()["move_ready"])
        BudgetAccount.objects.using(LEDGER_ALIAS).filter(pk=self.acc.pk).update(
            allowed_environments="staging,production")
        self.assert_hold("ALLOCATION_INTEGRITY_MISMATCH")
