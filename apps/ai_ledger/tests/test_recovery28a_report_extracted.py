"""Report-only coverage extracted from PR #820; no local-mode or write-path tests."""
import os
import uuid
from unittest import skipUnless
from unittest.mock import patch

from django.test import TransactionTestCase, override_settings

from apps.ai_ledger.management.commands.ledger_reconciliation_report import build_report
from apps.ai_ledger.models import (ExternalUsageRecord, ProviderBoundReservation,
                                   ProviderBudgetAccount, ProviderTariff)
from apps.ai_ledger.tests import helpers as h
from apps.ai_ledger.tests.test_ledger_postgres import IS_PG, LEDGER_ALIAS


@skipUnless(IS_PG, "ledger requires PostgreSQL")
class ReportHardeningTests(TransactionTestCase):
    databases = {"default", LEDGER_ALIAS}

    def setUp(self):
        override = override_settings(**h.ledger_settings())
        override.enable()
        self.addCleanup(override.disable)
        self.account = h.provision(5)

    def test_missing_tables_reported_before_any_query(self):
        report = build_report("default")          # shared mode: no ledger tables in default
        self.assertEqual(report["blockers"], ["LEDGER_TABLES_MISSING"])
        self.assertIn("ai_ledger_budgetreservation", report["tables_missing"])

    def test_external_usage_is_in_global_digest(self):
        rec = ExternalUsageRecord.objects.using(LEDGER_ALIAS).create(account=self.account, amount_micro=5,
                                                                    note="manual")
        before = build_report(LEDGER_ALIAS)["global_digest"]
        ExternalUsageRecord.objects.using(LEDGER_ALIAS).filter(pk=rec.pk).update(amount_micro=6)
        self.assertNotEqual(before, build_report(LEDGER_ALIAS)["global_digest"])
        ExternalUsageRecord.objects.using(LEDGER_ALIAS).filter(pk=rec.pk).update(amount_micro=5, note="other")
        self.assertNotEqual(before, build_report(LEDGER_ALIAS)["global_digest"])

    @override_settings(VORNEQ_ENV="development", VORNEQ_AI_EMERGENCY_STOP=False, VORNEQ_AI_LEDGER_ENABLED=False)
    def test_provider_bound_unknown_environment_holds(self):
        # A real provider-bound reservation in "development" (allowed by its CHECK,
        # but neither staging nor production): the split cannot be conserved.
        from apps.ai_ledger import bound_ledger
        from apps.ai_core.providers import claude_offline as codec
        tariff = ProviderTariff.objects.using(LEDGER_ALIAS).create(
            id=uuid.uuid4(), provider_id=codec.PROVIDER_ID, model_id=codec.MODEL_ID, version="v1",
            input_price_micro_per_mtok=1_000_000, output_price_micro_per_mtok=4_000_000,
            max_input_tokens=codec.MAX_USAGE_INPUT, max_output_tokens=codec.OUTPUT_TOKENS,
            evidence_ref="fixture:synthetic")
        acc = ProviderBudgetAccount.objects.using(LEDGER_ALIAS).create(
            id=uuid.uuid4(), provider_id=codec.PROVIDER_ID, model_id=codec.MODEL_ID, active_tariff=tariff,
            total_allowance_micro=10**9, safety_reserve_micro=0, emergency_stop=False)
        plan = codec.prepare(model_id=codec.MODEL_ID, question="hi", language="en")
        with patch.dict(os.environ, {"VORNEQ_QUARANTINE_CI_DB_TEST_MODE": "DISPOSABLE_DJANGO_TEST_ONLY"}):
            bound_ledger.reserve(plan, account_id=acc.id, request_id=uuid.uuid4(), actor_id=7)
        self.assertEqual(ProviderBoundReservation.objects.using(LEDGER_ALIAS).get().environment, "development")
        report = build_report(LEDGER_ALIAS)
        self.assertIn("ENVIRONMENT_SPLIT_NOT_CONSERVED", report["blockers"])
        self.assertEqual(report["rows_with_unknown_environment"], 1)
