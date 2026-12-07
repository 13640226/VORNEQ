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
        # The stale pin no longer matters: the deployed (tested main) SHA is the release.
        with patch.dict(os.environ, _env()), patch.object(proof, "tested_main_commit", return_value="VERIFIED"), \
                patch.object(diag, "verify_network", return_value=True):
            self.assertTrue(proof.release_allowed("staging", OTHER))
            self.assertEqual(diag._release_reason("staging", OTHER, False, lambda: None,
                                                  trust=proof.trusts_render_deployment()), "VERIFIED")
        with patch.dict(os.environ, _env()):  # offline diagnostics never read GitHub
            self.assertEqual(diag._release_reason("staging", OTHER, False, lambda: None, trust=True),
                             "NOT_VERIFIED")

    @override_settings(VORNEQ_AI_CHAT_TRUST_RENDER_DEPLOYMENT=True)
    def test_identity_still_enforced(self):
        stub = patch.object(proof, "tested_main_commit", return_value="VERIFIED")
        stub.start()
        self.addCleanup(stub.stop)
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


def _run(name, number=10, attempt=1, status="completed", conclusion="success", event="push"):
    return {"name": name, "head_sha": LIVE, "head_branch": "main", "event": event,
            "status": status, "conclusion": conclusion, "run_number": number, "run_attempt": attempt}


@override_settings(VORNEQ_ENV="staging", DEBUG=False, VORNEQ_AI_CHAT_TRUST_RENDER_DEPLOYMENT=True)
class TestedMainCommitTests(SimpleTestCase):
    """Trust mode must not enable Chat for an untested or non-main commit."""

    def setUp(self):
        proof._tested_cache.clear()
        self.addCleanup(proof._tested_cache.clear)

    def _github(self, compare_status="ahead", runs=None):
        if runs is None:
            runs = [_run(n) for n in proof.REQUIRED_MAIN_WORKFLOWS]

        def fake_get(path, token):
            if path.startswith("/compare/"):
                return {"status": compare_status}
            return {"workflow_runs": runs}
        return patch.object(proof, "_get", side_effect=fake_get)

    def _allowed(self):
        env = dict(_env(), VORNEQ_AI_DEPLOY_READ_TOKEN="t")
        with patch.dict(os.environ, env):
            return proof.release_allowed("staging", "")

    def test_tested_main_commit_enables_chat(self):
        with self._github():
            self.assertTrue(self._allowed())

    def test_branch_commit_not_on_main_refused(self):
        for status in ("behind", "diverged"):
            proof._tested_cache.clear()
            with self.subTest(status=status), self._github(compare_status=status):
                self.assertFalse(self._allowed())

    def test_red_or_missing_ci_refused(self):
        red = [_run("CI", conclusion="failure"), _run("Security Audit")]
        only_ci = red[1:]
        for runs in (red, only_ci, []):
            proof._tested_cache.clear()
            with self._github(runs=runs):
                self.assertFalse(self._allowed())

    def test_pull_request_run_does_not_count(self):
        runs = [_run(n, event="pull_request") for n in proof.REQUIRED_MAIN_WORKFLOWS]
        with self._github(runs=runs):
            self.assertFalse(self._allowed())

    def test_missing_token_or_network_error_fails_closed(self):
        with patch.dict(os.environ, _env()), patch.dict(os.environ, {"VORNEQ_AI_DEPLOY_READ_TOKEN": ""}):
            self.assertFalse(proof.release_allowed("staging", ""))
        with patch.object(proof, "_get", side_effect=OSError("down")):
            self.assertFalse(self._allowed())

    def test_positive_result_cached_negative_retried(self):
        with self._github() as get:
            self.assertTrue(self._allowed())
            self.assertTrue(self._allowed())
            self.assertEqual(get.call_count, 2)  # compare + runs, once

    def test_positive_cache_expires(self):
        with self._github() as get, patch.object(proof.time, "monotonic") as clock:
            clock.return_value = 1000.0
            self.assertTrue(self._allowed())
            clock.return_value = 1000.0 + proof.TESTED_POSITIVE_TTL_SECONDS - 1
            self.assertTrue(self._allowed())
            self.assertEqual(get.call_count, 2)
            clock.return_value = 1000.0 + proof.TESTED_POSITIVE_TTL_SECONDS + 1
            self.assertTrue(self._allowed())
            self.assertEqual(get.call_count, 4)  # re-verified after TTL

    def test_later_red_rerun_closes_chat_after_ttl(self):
        with patch.object(proof.time, "monotonic", return_value=1000.0):
            with self._github():
                self.assertTrue(self._allowed())
        red = [_run(n, conclusion="failure") for n in proof.REQUIRED_MAIN_WORKFLOWS]
        with patch.object(proof.time, "monotonic", return_value=1000.0 + proof.TESTED_POSITIVE_TTL_SECONDS + 1):
            with self._github(runs=red):
                self.assertFalse(self._allowed())

    def test_newer_failed_run_beats_older_green_run(self):
        runs = [_run("CI", number=10), _run("CI", number=11, conclusion="failure"), _run("Security Audit")]
        with self._github(runs=runs):
            self.assertFalse(self._allowed())

    def test_newer_failed_attempt_of_same_run_beats_green_attempt(self):
        runs = [_run("CI", attempt=1), _run("CI", attempt=2, conclusion="failure"), _run("Security Audit")]
        with self._github(runs=runs):
            self.assertFalse(self._allowed())

    def test_newer_unfinished_or_cancelled_run_refused(self):
        for latest in (_run("CI", number=11, status="in_progress", conclusion=None),
                       _run("CI", number=11, conclusion="cancelled")):
            proof._tested_cache.clear()
            with self.subTest(latest=latest["status"] + str(latest["conclusion"])), \
                    self._github(runs=[_run("CI", number=10), latest, _run("Security Audit")]):
                self.assertFalse(self._allowed())

    def test_newer_green_run_after_old_failure_is_accepted(self):
        runs = [_run("CI", number=10, conclusion="failure"), _run("CI", number=11), _run("Security Audit")]
        with self._github(runs=runs):
            self.assertTrue(self._allowed())

    def test_malformed_run_number_fails_closed(self):
        bad = dict(_run("CI"), run_number="11")
        with self._github(runs=[bad, _run("Security Audit")]):
            self.assertFalse(self._allowed())
