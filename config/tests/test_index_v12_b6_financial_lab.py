"""HTTP integration tests: real session binding, bounded engine and fail-closed paths."""
import os
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings
from django.urls import NoReverseMatch, reverse
from django.utils import translation

from apps.core.models import Identity, UserIdentity
from apps.financial_research.lab_service import run_synthetic_fixture
from config.tests.test_homepage_v3 import NoProviderMixin
from qualification.financial_research_core.core import digest

LAB = "config.tests.financial_research_lab_urls"


class FinancialWorkspaceLabTests(NoProviderMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.user = User.objects.create_user(username="finance-lab-synthetic")
        cls.identity = Identity.objects.create(kind=Identity.Kind.HUMAN, display_name="Synthetic finance actor")
        UserIdentity.objects.create(user=cls.user, identity=cls.identity)
        cls.other = User.objects.create_user(username="finance-lab-other")
        cls.other_identity = Identity.objects.create(kind=Identity.Kind.HUMAN, display_name="Other synthetic actor")
        UserIdentity.objects.create(user=cls.other, identity=cls.other_identity)

    def setUp(self):
        super().setUp()
        env = dict(os.environ)
        env.pop("VORNEQ_AI_LEDGER_DATABASE_URL", None)
        p = patch.dict(os.environ, env, clear=True)
        p.start()
        self.addCleanup(p.stop)
        gate = override_settings(ROOT_URLCONF=LAB, VORNEQ_ENV="development",
                                 VORNEQ_FINANCIAL_RESEARCH_LAB_ENABLED=True,
                                 VORNEQ_FINANCIAL_RESEARCH_LAB_IDENTITY_ID=str(self.identity.pk))
        gate.enable()
        self.addCleanup(gate.disable)
        self.client.force_login(self.user)

    def url(self, lang="en"):
        with translation.override(lang):
            return reverse("financial_research:dashboard")

    def test_normal_product_urlconf_never_exposes_lab(self):
        with override_settings(ROOT_URLCONF="config.urls"):
            with self.assertRaises(NoReverseMatch):
                reverse("financial_research:dashboard")

    def test_guest_other_actor_and_spoof_denied(self):
        self.client.logout()
        with patch("apps.financial_research.lab_views.run_synthetic_fixture") as run:
            self.assertEqual(self.client.get(self.url()).status_code, 404)
            self.client.force_login(self.other)
            self.assertEqual(self.client.post(self.url(), {"scenario": "uptrend"},
                             HTTP_X_ACTOR_ID=str(self.identity.pk)).status_code, 404)
            run.assert_not_called()

    def test_disabled_gate_denies(self):
        with override_settings(VORNEQ_FINANCIAL_RESEARCH_LAB_ENABLED=False):
            self.assertEqual(self.client.get(self.url()).status_code, 404)
        with override_settings(VORNEQ_FINANCIAL_RESEARCH_LAB_ENABLED="true"):
            self.assertEqual(self.client.get(self.url()).status_code, 404)

    def test_hosted_environments_denied(self):
        for env in ("staging", "production", "unknown"):
            with self.subTest(env=env), override_settings(VORNEQ_ENV=env):
                self.assertEqual(self.client.get(self.url()).status_code, 404)
        for key in ("RENDER", "RENDER_SERVICE_ID", "VORNEQ_AI_LEDGER_DATABASE_URL"):
            with self.subTest(key=key), patch.dict(os.environ, {key: "synthetic"}):
                self.assertEqual(self.client.get(self.url()).status_code, 404)

    def test_missing_identity_denied(self):
        with override_settings(VORNEQ_FINANCIAL_RESEARCH_LAB_IDENTITY_ID="not-a-uuid"):
            self.assertEqual(self.client.get(self.url()).status_code, 404)
        UserIdentity.objects.filter(user=self.user).delete()
        self.assertEqual(self.client.get(self.url()).status_code, 404)

    def test_inactive_identity_denied(self):
        Identity.objects.filter(pk=self.identity.pk).update(is_active=False)
        self.assertEqual(self.client.get(self.url()).status_code, 404)

    def test_get_is_not_execution_and_localized(self):
        with patch("apps.financial_research.lab_views.run_synthetic_fixture") as run:
            for lang in ("en", "de", "fa"):
                response = self.client.get(self.url(lang))
                self.assertEqual(response.status_code, 200)
                self.assertIn("no-store", response["Cache-Control"])
                self.assertNotContains(response, "FIXTURE_PASS")
            run.assert_not_called()

    def test_post_actual_engine_oracle_and_replay(self):
        response = self.client.post(self.url(), {"scenario": "uptrend"})
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "FIXTURE_PASS")
        self.assertContains(response, "-0.20")
        self.assertContains(response, "PROCESS_REPLAY: PASS")
        self.assertContains(response, "OUT_OF_SAMPLE: NOT_TESTED")
        self.assertIn("no-store", response["Cache-Control"])

    def test_csrf_required_for_execution(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        with patch("apps.financial_research.lab_views.run_synthetic_fixture") as run:
            response = client.post(self.url(), {"scenario": "uptrend"})
            self.assertEqual(response.status_code, 403)
            run.assert_not_called()

    def test_csrf_valid_session_post(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = client.get(self.url())
        self.assertEqual(response.status_code, 200)
        token = client.cookies["csrftoken"].value
        response = client.post(self.url(), {"scenario": "constant", "csrfmiddlewaretoken": token})
        self.assertContains(response, "NO_ENTRY")

    def test_invalid_inputs_never_execute(self):
        with patch("apps.financial_research.lab_views.run_synthetic_fixture") as run:
            for data in ({}, {"scenario": "real"}, {"scenario": "uptrend", "capital": "100000"},
                         {"scenario": ["uptrend", "constant"]}, {"scenario": "uptrend", "actor": str(self.identity.pk)}):
                with self.subTest(data=data):
                    self.assertEqual(self.client.post(self.url(), data).status_code, 400)
            self.assertEqual(self.client.get(self.url()+"?scenario=uptrend").status_code, 400)
            self.assertEqual(self.client.put(self.url()).status_code, 405)
            run.assert_not_called()

    def test_engine_failure_is_generic_and_no_pass(self):
        with patch("apps.financial_research.lab_views.run_synthetic_fixture", side_effect=ValueError("private detail")):
            response = self.client.post(self.url(), {"scenario": "uptrend"})
        self.assertContains(response, "Laboratory run unavailable.", status_code=503)
        self.assertNotContains(response, "private detail", status_code=503)
        self.assertNotContains(response, "FIXTURE_PASS", status_code=503)

    def test_revocation_after_run_blocks_result(self):
        def revoke(scenario):
            value = run_synthetic_fixture(scenario)
            Identity.objects.filter(pk=self.identity.pk).update(is_active=False)
            return value
        with patch("apps.financial_research.lab_views.run_synthetic_fixture", side_effect=revoke):
            self.assertEqual(self.client.post(self.url(), {"scenario": "uptrend"}).status_code, 404)

    def test_content_and_execution_digests_are_bound(self):
        first = run_synthetic_fixture("uptrend")
        second = run_synthetic_fixture("uptrend")
        a, b = first["bundle"], second["bundle"]
        self.assertEqual(len(first["bars"]), 10)
        self.assertEqual(a["payload"]["validity"]["engineering"], "FIXTURE_PASS")
        self.assertEqual(a["payload"]["result_digest"], b["payload"]["result_digest"])
        self.assertNotEqual(a["execution_digest"], b["execution_digest"])
        self.assertEqual(a["execution_digest"], digest("execution-evidence/v1", a["payload"]))
