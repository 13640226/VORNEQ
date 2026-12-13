"""Historical #630 regression, updated to the actual SHA-bound arm contract.
No SQL, network, production action, or real credential.
"""
from unittest import mock
from django.test import SimpleTestCase
from apps.core import c02_stage_c_runner as runner

AUDITED_SHA = "37b2ce05ae59f984fd9181aa25395d098d24879f"
OLD_RELEASE_SHA = "6cd03395bacbde762055076f4722555f097d612a"


def _env(approval_sha):
    return {
        "VORNEQ_ENV": "production",
        "RENDER_SERVICE_ID": runner.PRODUCTION_SERVICE_ID,
        "RENDER_GIT_COMMIT": AUDITED_SHA,
        "VORNEQ_C02_MIGRATION_AUTH": f"OWNER-AUTH-C02-MIGRATION-TEST-OLD @ {approval_sha}",
    }


class C02EvidenceAuthorizationRegressionTests(SimpleTestCase):
    def test_previous_sha_approval_does_not_transfer_to_current_source(self):
        env = _env(OLD_RELEASE_SHA)
        env[runner.PRODUCTION_ARM_MODE_KEY] = runner.PRODUCTION_ARM_MODE
        env[runner.PRODUCTION_ARM_SHA_KEY] = AUDITED_SHA
        self.assertTrue(runner.production_write_gate_open(env, AUDITED_SHA))
        with mock.patch.object(runner.owner_release, "verify_live_owner_release") as verify:
            with self.assertRaisesRegex(runner.RunnerRefused, "SHA-bound owner authorization missing"):
                runner.authorize("production", env, AUDITED_SHA, {}, AUDITED_SHA)
            verify.assert_not_called()

    def test_matching_documentary_inputs_cannot_bypass_disabled_prod_gate(self):
        env = _env(AUDITED_SHA)
        self.assertIs(runner.PRODUCTION_WRITE_ENABLED, False)
        with mock.patch.object(runner, "PRODUCTION_WRITE_ENABLED", True), \
                mock.patch.object(runner.owner_release, "verify_live_owner_release") as verify:
            with self.assertRaisesRegex(runner.RunnerRefused, "C02 OPEN"):
                runner.authorize("production", env, AUDITED_SHA, {}, AUDITED_SHA)
            verify.assert_not_called()

    def test_historical_arm_does_not_transfer(self):
        env = _env(AUDITED_SHA)
        env[runner.PRODUCTION_ARM_MODE_KEY] = runner.PRODUCTION_ARM_MODE
        env[runner.PRODUCTION_ARM_SHA_KEY] = OLD_RELEASE_SHA
        self.assertFalse(runner.production_write_gate_open(env, AUDITED_SHA))
        with mock.patch.object(runner.owner_release, "verify_live_owner_release") as verify:
            with self.assertRaisesRegex(runner.RunnerRefused, "C02 OPEN"):
                runner.authorize("production", env, AUDITED_SHA, {}, AUDITED_SHA)
            verify.assert_not_called()
