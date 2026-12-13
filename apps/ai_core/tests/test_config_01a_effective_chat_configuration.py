"""CONFIG-01A: the effective Chat configuration is observational and secret-free.

SimpleTestCase forbids database access, so every test here also proves the
section performs no database read or write.
"""
import json
import os
from io import StringIO
from unittest.mock import patch

from django.contrib.auth.models import AnonymousUser
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings

from apps.ai_core import chat_page
from apps.ai_core import deploy_authorization as proof
from apps.ai_core import release_diagnostics as diag
from apps.core.management.commands import audit_runtime

SHA = "a" * 40
SECRET = "SECRET_VALUE_MUST_NOT_LEAK"

DEV_READY = dict(
    VORNEQ_ENV="development", DEBUG=True, VORNEQ_AI_EMERGENCY_STOP=False,
    VORNEQ_GLOBAL_AI_ENABLED=True, VORNEQ_AI_PHASE_B_ENABLED=True,
    VORNEQ_AI_CONVERSATIONS_ENABLED=True, VORNEQ_AI_FEEDBACK_ENABLED=True,
    VORNEQ_AI_CHAT_STREAMING_ENABLED=True, VORNEQ_AI_GENERAL_KNOWLEDGE_ENABLED=True,
)
STAGING = dict(
    VORNEQ_ENV="staging", DEBUG=False, VORNEQ_AI_EMERGENCY_STOP=False,
    VORNEQ_AI_STAGING_TRIAL_ENABLED=True, VORNEQ_AI_CORE_ENABLED=True,
    VORNEQ_AI_PHASE_B_ENABLED=True, VORNEQ_GLOBAL_AI_ENABLED=True,
    VORNEQ_AI_STAGING_UNMETERED=True, VORNEQ_AI_STAGING_APPROVED_MODEL="gpt-test-model",
    VORNEQ_AI_STAGING_OWNER_AUTH="OWNER-AUTH-AI-STAGING-PRIVATE-001",
    VORNEQ_AI_STAGING_ALLOWED_USER_IDS="123456",
    VORNEQ_AI_CHAT_FOLLOW_OWNER_DEPLOYMENTS=False, VORNEQ_AI_STAGING_AUTHORIZED_SHA=SHA,
    VORNEQ_AI_CONVERSATIONS_ENABLED=True,
)
STAGING_ENV = {
    "RENDER": "true", "RENDER_GIT_COMMIT": SHA, "RENDER_SERVICE_ID": proof.SERVICES["staging"],
    "OPENAI_API_KEY": SECRET, "VORNEQ_AI_PHASE_B_MODEL": "gpt-test-model",
}
PRODUCTION = dict(
    VORNEQ_ENV="production", DEBUG=False, VORNEQ_AI_EMERGENCY_STOP=False,
    VORNEQ_GLOBAL_AI_PRODUCTION_ENABLED=True, VORNEQ_AI_CHAT_RECOVERY_PRODUCTION_ENABLED=True,
    VORNEQ_AI_PRODUCTION_APPROVED_MODEL="gpt-test-model",
    VORNEQ_AI_PRODUCTION_OWNER_AUTH="OWNER-AUTH-AI-PRODUCTION-PRIVATE-001",
    VORNEQ_AI_PRODUCTION_AUTHORIZED_SHA=SHA, VORNEQ_AI_CHAT_FOLLOW_OWNER_DEPLOYMENTS=False,
    VORNEQ_AI_LEDGER_ENABLED=False,
)
PRODUCTION_ENV = dict(STAGING_ENV, RENDER_SERVICE_ID=proof.SERVICES["production"])


def no_network():
    """Any GitHub evidence read fails the test instead of leaving the sandbox."""
    return patch.object(proof, "_verified_release",
                        side_effect=AssertionError("network-bound release evidence"))


def report(env=None):
    with patch.dict(os.environ, env or {}, clear=True), no_network():
        return diag.chat_configuration()


class DevelopmentTests(SimpleTestCase):
    @override_settings(VORNEQ_ENV="development", VORNEQ_GLOBAL_AI_ENABLED=False,
                       VORNEQ_AI_PHASE_B_ENABLED=False, VORNEQ_AI_CONVERSATIONS_ENABLED=False,
                       VORNEQ_AI_EMERGENCY_STOP=False)
    def test_default_is_blocked_with_explicit_legacy_reason(self):
        data = report()
        self.assertEqual(data["effective_chat_availability"], "BLOCKED")
        self.assertEqual(data["blocking_reasons"], ["GLOBAL_AI_DISABLED", "PHASE_B_DISABLED"])
        self.assertTrue(data["limits"]["legacy_fallback"])
        self.assertEqual(data["limits"]["input_character_limit"], 200)
        self.assertEqual(data["limits"]["input_byte_limit"], 2048)
        self.assertIn("input_budget_missing", data["limits"]["legacy_fallback_reasons"])
        self.assertEqual(data["components"]["conversations"]["status"], "DISABLED")
        self.assertEqual(data["authorization"]["release"], "NOT_APPLICABLE")

    @override_settings(**DEV_READY)
    def test_ready_matches_runtime_gate_and_enables_dependents(self):
        from apps.ai_core.views_global import global_ai_available
        data = report()
        self.assertTrue(global_ai_available())
        self.assertEqual(data["effective_chat_availability"], "CONFIGURATION_READY")
        self.assertEqual(data["blocking_reasons"], [])
        for name in ("core", "conversations", "history", "feedback", "streaming",
                     "general_knowledge", "web_retrieval"):
            self.assertEqual(data["components"][name]["status"], "ENABLED", name)
        # A ready configuration still verifies nobody and nothing paid.
        for key in ("actor", "provider", "schema"):
            self.assertEqual(data["authorization"][key], "NOT_VERIFIED")

    @override_settings(**dict(DEV_READY, VORNEQ_AI_CONVERSATIONS_ENABLED=False,
                              VORNEQ_AI_CHAT_JOBS_ENABLED=True))
    def test_streaming_requires_conversations_and_worker_health_is_unverified(self):
        data = report()
        self.assertEqual(data["components"]["streaming"]["status"], "BLOCKED")
        self.assertIn("CONVERSATIONS_DISABLED", data["components"]["streaming"]["reasons"])
        self.assertEqual(data["components"]["chat_jobs"]["worker_health"], "NOT_VERIFIED")
        self.assertIsInstance(data["limits"]["pipeline_output_tokens"], int)

    @override_settings(**dict(DEV_READY, VORNEQ_AI_EMERGENCY_STOP=True))
    def test_emergency_stop_dominates(self):
        data = report()
        self.assertEqual(data["effective_chat_availability"], "BLOCKED")
        self.assertIn("EMERGENCY_STOP_ACTIVE", data["blocking_reasons"])
        self.assertEqual(data["components"]["emergency_stop"]["status"], "ACTIVE")
        for name in ("core", "streaming", "general_knowledge", "web_retrieval"):
            self.assertEqual(data["components"][name]["status"], "BLOCKED", name)

    @override_settings(**DEV_READY)
    def test_hosted_runtime_cannot_use_development_path(self):
        data = report({"RENDER_SERVICE_ID": "srv-any"})
        self.assertTrue(data["environment_runtime_mismatch"])
        self.assertEqual(data["runtime"], "HOSTED")
        self.assertIn("HOSTED_RUNTIME_REFUSED", data["blocking_reasons"])
        self.assertEqual(data["components"]["history"]["status"], "BLOCKED")
        self.assertEqual(data["components"]["file_intake"]["status"], "DISABLED")

    @override_settings(**dict(DEV_READY, VORNEQ_GLOBAL_AI_ENABLED=False))
    def test_history_is_not_blocked_by_paid_chat(self):
        data = report()
        self.assertEqual(data["effective_chat_availability"], "BLOCKED")
        self.assertEqual(data["components"]["history"]["status"], "ENABLED")
        self.assertEqual(data["components"]["feedback"]["status"], "ENABLED")
        self.assertEqual(data["components"]["streaming"]["status"], "BLOCKED")

    @override_settings(**dict(DEV_READY, VORNEQ_GLOBAL_AI_PROVIDERS=("unknown",)))
    def test_invalid_retrieval_provider_fails_closed(self):
        web = report()["components"]["web_retrieval"]
        self.assertEqual(web["status"], "BLOCKED")
        self.assertEqual(web["reasons"], ["INVALID_PROVIDER_CONFIGURATION"])
        self.assertEqual(web["providers"], [])

    @override_settings(**dict(DEV_READY, VORNEQ_GLOBAL_AI_ENABLED=False))
    def test_policy_drift_is_reported_as_blocked(self):
        with patch("apps.ai_core.views_global.global_ai_available", return_value=True):
            data = report()
        self.assertEqual(data["effective_chat_availability"], "BLOCKED")
        self.assertIn("DIAGNOSTIC_POLICY_DRIFT", data["blocking_reasons"])

    @override_settings(**DEV_READY)
    def test_unknown_environment_is_blocked(self):
        with self.settings(VORNEQ_ENV="qa"):
            data = report()
        self.assertEqual(data["environment"], "INVALID")
        self.assertEqual(data["effective_chat_availability"], "BLOCKED")
        self.assertEqual(data["blocking_reasons"], ["INVALID_ENVIRONMENT"])


class HostedTests(SimpleTestCase):
    @override_settings(**STAGING)
    def test_staging_ready_agrees_with_trial_policy(self):
        from apps.ai_core.staging_policy import trial_enabled
        data = report(STAGING_ENV)
        with patch.dict(os.environ, STAGING_ENV, clear=True):
            self.assertTrue(trial_enabled())
        self.assertEqual(data["effective_chat_availability"], "CONFIGURATION_READY")
        self.assertEqual(data["authorization"]["release"], "VERIFIED")
        self.assertEqual(data["authorization"]["paid_actor_policy"], "STAFF_SUPERUSER_ALLOWLIST")

    @override_settings(**dict(STAGING, VORNEQ_AI_CHAT_FOLLOW_OWNER_DEPLOYMENTS=True))
    def test_official_mode_never_calls_network_bound_policy(self):
        with patch("apps.ai_core.views_global.global_ai_available",
                   side_effect=AssertionError("network-bound policy")):
            data = report(STAGING_ENV)
        self.assertEqual(data["effective_chat_availability"], "NOT_VERIFIED")
        self.assertEqual(data["authorization"]["release"], "NOT_VERIFIED")
        self.assertEqual(data["components"]["streaming"]["status"], "DISABLED")

    @override_settings(**STAGING)
    def test_staging_settings_on_production_service_are_refused(self):
        data = report(dict(STAGING_ENV, RENDER_SERVICE_ID=proof.SERVICES["production"]))
        self.assertEqual(data["effective_chat_availability"], "BLOCKED")
        self.assertIn("WRONG_SERVICE", data["blocking_reasons"])

    @override_settings(**PRODUCTION)
    def test_production_without_ledger_is_blocked(self):
        data = report(PRODUCTION_ENV)
        self.assertEqual(data["effective_chat_availability"], "BLOCKED")
        self.assertIn("LEDGER_CONFIG_INVALID", data["blocking_reasons"])
        self.assertEqual(data["components"]["ledger"]["status"], "DISABLED")

    @override_settings(**PRODUCTION)
    def test_production_settings_on_staging_service_are_refused(self):
        data = report(dict(PRODUCTION_ENV, RENDER_SERVICE_ID=proof.SERVICES["staging"]))
        self.assertIn("WRONG_SERVICE", data["blocking_reasons"])

    @override_settings(**dict(STAGING, VORNEQ_AI_EMERGENCY_STOP=True))
    def test_emergency_stop_dominates_hosted(self):
        data = report(STAGING_ENV)
        self.assertEqual(data["effective_chat_availability"], "BLOCKED")
        self.assertIn("EMERGENCY_STOP_ACTIVE", data["blocking_reasons"])


class SecrecyAndReuseTests(SimpleTestCase):
    @override_settings(**dict(STAGING, VORNEQ_AI_CHAT_BUDGET_MODEL=SECRET,
                              VORNEQ_AI_CONVERSATIONS_ALLOWED_USER_IDS="424242"))
    def test_report_is_secret_free(self):
        env = dict(STAGING_ENV, VORNEQ_AI_PHASE_B_MODEL=SECRET,
                   VORNEQ_AI_LEDGER_DATABASE_URL="postgres://user:" + SECRET + "@db/x",
                   VORNEQ_AI_DEPLOY_READ_TOKEN=SECRET, VORNEQ_AI_CHAT_INPUT_TOKEN_BUDGET=SECRET)
        text = json.dumps(report(env))
        for needle in (SECRET, "424242", SHA, "OWNER-AUTH", "gpt-test-model", "srv-"):
            self.assertNotIn(needle, text)

    @override_settings(**DEV_READY)
    def test_existing_reports_share_one_section(self):
        out = StringIO()
        with patch.dict(os.environ, {}, clear=True):
            call_command("ai_gateway_report", "--json", stdout=out)
            gateway = json.loads(out.getvalue())["chat_configuration"]
            runtime = audit_runtime.configuration("development")["chat_configuration"]
            direct = diag.chat_configuration()
        self.assertEqual(gateway, direct)
        self.assertEqual(runtime, direct)


class HistoryGateRefactorTests(SimpleTestCase):
    """history_available_for keeps its exact truth table after extracting the runtime part."""

    def test_truth_table_unchanged(self):
        class Actor:
            is_authenticated = True
            is_active = True
            pk = 7
        cases = []
        for flag in (False, True):
            for allowed in (False, True):
                for env, hosted, service, debug in (
                        ("development", None, None, True),
                        ("development", "srv-x", None, True),
                        ("staging", None, proof.SERVICES["staging"], False),
                        ("staging", None, proof.SERVICES["staging"], True),
                        ("production", None, proof.SERVICES["production"], False),
                        ("production", None, proof.SERVICES["staging"], False)):
                    cases.append((flag, allowed, env, hosted, service, debug))
        for flag, allowed, env, hosted, service, debug in cases:
            environ = {k: v for k, v in (("RENDER_SERVICE_ID", service or hosted),) if v}
            with self.subTest(flag=flag, allowed=allowed, env=env, hosted=hosted, debug=debug), \
                    self.settings(VORNEQ_ENV=env, DEBUG=debug, VORNEQ_AI_CONVERSATIONS_ENABLED=flag), \
                    patch.dict(os.environ, environ, clear=True), \
                    patch("apps.ai_core.views_conversations.may_start", return_value=allowed):
                runtime = (not (service or hosted)) if env == "development" else (
                    debug is False and service == proof.SERVICES[env])
                expected = flag and allowed and runtime
                self.assertIs(chat_page.history_available_for(Actor()), expected)
        self.assertFalse(chat_page.history_available_for(AnonymousUser()))
