"""RECOVERY-01B: synthetic model/budget reconciliation only.

No live environment, database, network, provider call or tariff provisioning.
Public rate scenarios are dated arithmetic fixtures, not runtime configuration.
"""
import os
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from apps.ai_core import model_limits as ml, model_selection
from apps.ai_core.providers.exceptions import ProviderUnavailable
from apps.ai_ledger.service import worst_case_cost_micro


CONFIG = dict(
    VORNEQ_ENV="development",
    VORNEQ_AI_CHAT_INPUT_TOKEN_BUDGET="120000",
    VORNEQ_AI_CHAT_BUDGET_MODEL="recovery-01b-fixture",
    VORNEQ_AI_CHAT_MODEL_CONTEXT_TOKENS="400000",
    VORNEQ_AI_CHAT_OUTPUT_TOKEN_BUDGET="16000",
)


@override_settings(**CONFIG)
class ModelReconciliationTests(SimpleTestCase):
    def test_budget_model_mismatch_reverts_to_legacy(self):
        with patch.dict(os.environ, {"VORNEQ_AI_PHASE_B_MODEL": "different-fixture"}):
            result = ml.chat_limits()
        self.assertEqual(result.source, ml.SOURCE_LEGACY)
        self.assertIn("budget_model_mismatch", result.conflicts)

    def test_public_context_larger_than_policy_cap_is_not_silently_admitted(self):
        with patch.dict(os.environ, {"VORNEQ_AI_PHASE_B_MODEL": "recovery-01b-fixture"}):
            self.assertTrue(ml.chat_limits().extended)
            with override_settings(VORNEQ_AI_CHAT_MODEL_CONTEXT_TOKENS="1050000"):
                result = ml.chat_limits()
        self.assertEqual(result.source, ml.SOURCE_LEGACY)
        self.assertIn("context_window_invalid", result.conflicts)

    def test_immutable_pin_does_not_follow_new_model(self):
        with patch.object(model_selection, "configured_allowed", return_value=True) as allowed:
            with self.assertRaises(ProviderUnavailable):
                model_selection.require_dispatch_model(object(), "old-fixture", "new-fixture")
            allowed.assert_not_called()
            model_selection.require_dispatch_model(object(), "", "new-fixture")
            allowed.assert_not_called()


class TariffReconciliationTests(SimpleTestCase):
    def test_short_standard_fixture_reservation(self):
        self.assertEqual(worst_case_cost_micro(input_bytes=1000, max_output_tokens=2048,
                                              input_price=1000000, output_price=5000000), 16550)

    def test_fast_regional_fixture_requires_higher_reservation(self):
        low = worst_case_cost_micro(input_bytes=1000, max_output_tokens=2048,
                                   input_price=1000000, output_price=5000000)
        high = worst_case_cost_micro(input_bytes=1000, max_output_tokens=2048,
                                    input_price=2200000, output_price=11000000)
        self.assertEqual(high, 36410)
        self.assertGreater(high, low)

    def test_long_context_rate_scenario_not_covered_by_short_rate(self):
        short = worst_case_cost_micro(input_bytes=273000, max_output_tokens=2048,
                                     input_price=2200000, output_price=11000000)
        long = worst_case_cost_micro(input_bytes=273000, max_output_tokens=2048,
                                    input_price=4400000, output_price=16500000)
        self.assertEqual(long, 1554740)
        self.assertGreater(long, short)
