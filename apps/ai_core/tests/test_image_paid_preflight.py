"""Offline regression: the historical report never authorizes or performs I/O."""
import io
import json
import os
from unittest.mock import patch
from django.core.management import call_command
from django.test import SimpleTestCase, override_settings
from apps.ai_core.management.commands import inspect_image_paid_preflight as report

SHA = "a" * 40
ENV = {"RENDER_SERVICE_ID": "srv-dbm7dvc9v7es7393g70g", "RENDER_GIT_COMMIT": SHA}


@override_settings(VORNEQ_ENV="staging", DEBUG=False)
class ImagePaidPreflightTest(SimpleTestCase):
    def setUp(self):
        p = patch.dict(os.environ, ENV, clear=True)
        p.start()
        self.addCleanup(p.stop)
        for name in ("enabled", "paid_provider_enabled", "paid_worker_enabled"):
            q = patch.object(report.policy, name, side_effect=AssertionError("dynamic gate forbidden"))
            q.start()
            self.addCleanup(q.stop)

    @override_settings(VORNEQ_ENV="production")
    def test_production_never_queries_databases_or_claims_authorization(self):
        with patch.object(report.policy, "image_ledger_config", side_effect=AssertionError("must not inspect")) as config:
            r = report.collect_image_paid_preflight(SHA)
        config.assert_not_called()
        self.assertEqual(r["authorization"], "NO_GO")
        self.assertEqual(r["checks"], {"staging_runtime_identity": False})
        self.assertEqual(r["db_result"], "NOT_VERIFIED")

    @override_settings(VORNEQ_AI_IMAGE_ENABLED=False, VORNEQ_AI_IMAGE_PAID_CALLS_ENABLED=False,
                       VORNEQ_AI_IMAGE_PROVIDER="mock", VORNEQ_AI_IMAGE_AUTHORIZED_SHA="",
                       VORNEQ_AI_IMAGE_LEDGER_ID="", VORNEQ_AI_IMAGE_OWNER_AUTH="")
    def test_staging_reports_missing_dependencies_without_activation(self):
        r = report.collect_image_paid_preflight(SHA)
        self.assertEqual(r["authorization"], "NO_GO")
        self.assertFalse(r["checks"]["paid_calls_currently_enabled"])
        self.assertFalse(r["checks"]["distinct_image_ledger_configured"])
        self.assertEqual(r["ledger_result"], "NOT_VERIFIED")
        self.assertEqual(r["db_result"], "NOT_VERIFIED")

    def test_wrong_sha_or_missing_sha_is_denied(self):
        for sha in (None, "b" * 40, "", "a" * 39):
            with self.subTest(sha=sha):
                self.assertEqual(report.collect_image_paid_preflight(sha)["checks"],
                                 {"staging_runtime_identity": False})

    def test_wrong_service_is_denied(self):
        with patch.dict(os.environ, {"RENDER_SERVICE_ID": "srv-other"}):
            self.assertFalse(report.collect_image_paid_preflight(SHA)["checks"]["staging_runtime_identity"])

    @override_settings(DEBUG=True)
    def test_debug_is_denied(self):
        self.assertFalse(report.collect_image_paid_preflight(SHA)["checks"]["staging_runtime_identity"])

    def test_chat_key_is_not_image_key(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": "synthetic-chat-secret"}):
            r = report.collect_image_paid_preflight(SHA)
        self.assertFalse(r["checks"]["dedicated_image_key_present"])
        self.assertNotIn("synthetic-chat-secret", json.dumps(r))

    def test_image_key_value_is_never_emitted(self):
        with patch.dict(os.environ, {"VORNEQ_OPENAI_IMAGE_API_KEY": "synthetic-image-secret"}):
            r = report.collect_image_paid_preflight(SHA)
        self.assertTrue(r["checks"]["dedicated_image_key_present"])
        self.assertNotIn("synthetic-image-secret", json.dumps(r))

    def test_ledger_config_error_is_sanitized(self):
        with patch.object(report.policy, "image_ledger_config", side_effect=ValueError("synthetic-secret")):
            r = report.collect_image_paid_preflight(SHA)
        self.assertFalse(r["checks"]["distinct_image_ledger_configured"])
        self.assertNotIn("synthetic-secret", json.dumps(r))

    @override_settings(VORNEQ_AI_IMAGE_PAID_CALLS_ENABLED=True,
                       VORNEQ_AI_IMAGE_PAID_WORKER_ENABLED=True,
                       VORNEQ_AI_IMAGE_FOLLOW_OWNER_DEPLOYMENTS=True)
    def test_enabled_flags_still_no_go_and_no_live_evidence(self):
        r = report.collect_image_paid_preflight(SHA)
        self.assertTrue(r["checks"]["paid_calls_currently_enabled"])
        self.assertTrue(r["checks"]["paid_worker_currently_enabled"])
        self.assertEqual(r["authorization"], "NO_GO")
        for key in ("db_result", "ledger_result", "worker_result", "external_release_evidence"):
            self.assertEqual(r[key], "NOT_VERIFIED")

    def test_command_is_json_and_no_go(self):
        out = io.StringIO()
        call_command("inspect_image_paid_preflight", "--expected-sha", SHA, stdout=out)
        self.assertEqual(json.loads(out.getvalue())["authorization"], "NO_GO")
