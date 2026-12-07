"""WP-01B: Chat release follows the owner's Render deployment; configurable staging budget."""
import os
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings

from apps.ai_core import deploy_authorization as proof
from apps.ai_core import release_diagnostics as diag
from apps.ai_core import staging_policy

LIVE = "b" * 40
OTHER = "c" * 40


def _env(service="staging", sha=LIVE):
    return {"RENDER_SERVICE_ID": proof.SERVICES[service], "RENDER_GIT_COMMIT": sha}


@override_settings(VORNEQ_ENV="staging", DEBUG=False)
class TrustRenderDeploymentTests(SimpleTestCase):
    def test_default_keeps_legacy_pin(self):
        with patch.dict(os.environ, _env()):
            self.assertFalse(proof.release_allowed("staging", OTHER))
            self.assertTrue(proof.release_allowed("staging", LIVE))
            self.assertEqual(diag._release_reason("staging", OTHER, False, None), "LEGACY_SHA_MISMATCH")

    @override_settings(VORNEQ_AI_CHAT_TRUST_RENDER_DEPLOYMENT=True)
    def test_new_deploy_does_not_relock_chat(self):
        # The stale pin no longer matters: the deployed SHA is the release.
        with patch.dict(os.environ, _env()):
            self.assertTrue(proof.release_allowed("staging", OTHER))
            self.assertEqual(diag._release_reason("staging", OTHER, False, None,
                                                  trust=proof.trusts_render_deployment()), "VERIFIED")

    @override_settings(VORNEQ_AI_CHAT_TRUST_RENDER_DEPLOYMENT=True)
    def test_identity_still_enforced(self):
        with patch.dict(os.environ, _env(service="production")):
            self.assertFalse(proof.release_allowed("staging", ""))
        with patch.dict(os.environ, _env(sha="not-a-sha")):
            self.assertFalse(proof.release_allowed("staging", ""))
        with override_settings(DEBUG=True), patch.dict(os.environ, _env()):
            self.assertFalse(proof.release_allowed("staging", ""))
        with override_settings(VORNEQ_ENV="production"), patch.dict(os.environ, _env()):
            self.assertFalse(proof.release_allowed("staging", ""))

    @override_settings(VORNEQ_AI_CHAT_TRUST_RENDER_DEPLOYMENT="true")
    def test_only_real_boolean_enables_trust(self):
        self.assertFalse(proof.trusts_render_deployment())

    @override_settings(VORNEQ_AI_CHAT_TRUST_RENDER_DEPLOYMENT=True, VORNEQ_AI_IMAGE_PROVIDER="openai",
                       VORNEQ_AI_IMAGE_FOLLOW_OWNER_DEPLOYMENTS=False)
    def test_paid_image_release_unaffected(self):
        with patch.dict(os.environ, _env()):
            self.assertFalse(proof.image_release_allowed(OTHER))


class StagingBudgetConfigTests(SimpleTestCase):
    def _valid(self, requests, reserve, cap):
        with override_settings(VORNEQ_AI_STAGING_MAX_DAILY_REQUESTS=requests,
                               VORNEQ_AI_STAGING_RESERVE_MICROUSD=reserve,
                               VORNEQ_AI_STAGING_DAILY_CAP_MICROUSD=cap):
            return staging_policy.budget_config_valid()

    def test_owner_trial_budget_is_now_allowed(self):
        # Owner proposal: 50 requests/day, 5 USD/day (0.10 USD worst case per request).
        self.assertTrue(self._valid(50, 100_000, 5_000_000))

    def test_previous_tiny_budget_still_valid(self):
        self.assertTrue(self._valid(5, 50_000, 250_000))

    def test_safety_maxima_still_enforced(self):
        self.assertFalse(self._valid(1_001, 1_000, 50_000_000))
        self.assertFalse(self._valid(1, 1_000_001, 50_000_000))
        self.assertFalse(self._valid(1, 1_000, 50_000_001))

    def test_cap_must_cover_all_reservations(self):
        self.assertFalse(self._valid(50, 100_000, 4_999_999))

    def test_non_int_or_missing_fails_closed(self):
        self.assertFalse(self._valid(0, 100_000, 5_000_000))
        self.assertFalse(self._valid("50", 100_000, 5_000_000))
        self.assertFalse(self._valid(50, 100_000.0, 5_000_000))
