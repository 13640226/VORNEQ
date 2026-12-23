"""Staging chat UI access regression: no provider calls or real secrets."""
import os
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.ai_core.tests.test_ai_staging_trial import STAGING_SETTINGS, TEST_ENV


@override_settings(**STAGING_SETTINGS)
class StagingOwnerChatUITests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_superuser(
            username="staging-ui-owner", email="owner@example.invalid",
            password="synthetic-test-only",
        )
        cls.other = get_user_model().objects.create_user(
            username="staging-ui-other", password="synthetic-test-only",
        )

    def setUp(self):
        self.url = reverse("ai_core:chat")
        env = patch.dict(os.environ, TEST_ENV)
        env.start()
        self.addCleanup(env.stop)
        allow = override_settings(VORNEQ_AI_STAGING_ALLOWED_USER_IDS=str(self.owner.pk))
        allow.enable()
        self.addCleanup(allow.disable)

    def test_owner_can_open_staging_chat_without_provider_request(self):
        self.client.force_login(self.owner)
        with patch("apps.ai_core.views_phase_b.OpenAIResponsesProvider") as provider:
            response = self.client.get(self.url + "?lang=fa")
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Authorized staging trial")
        self.assertContains(response, 'class="vq-shell-body vq-chat-page"')
        self.assertContains(response, "data-vq-timeout=")
        self.assertContains(response, reverse("ai_core:ask-grounded"))
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIn("noindex", response["X-Robots-Tag"])
        provider.assert_not_called()

    def test_anonymous_denied(self):
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_other_user_denied(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_trial_disabled_denied(self):
        self.client.force_login(self.owner)
        with override_settings(VORNEQ_AI_STAGING_TRIAL_ENABLED=False):
            self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_sha_mismatch_denied(self):
        self.client.force_login(self.owner)
        with patch.dict(os.environ, {"RENDER_GIT_COMMIT": "f" * 40}):
            self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_production_denied_even_with_staging_flags(self):
        self.client.force_login(self.owner)
        with override_settings(VORNEQ_ENV="production"):
            self.assertEqual(self.client.get(self.url).status_code, 404)

    def test_chat_static_assets_define_language_and_citation_guards(self):
        """Offline source-contract checks; no browser, provider or network."""
        from pathlib import Path
        from django.conf import settings
        js = (Path(settings.BASE_DIR) / "assets/js/phase-c-chat.js").read_text(encoding="utf-8")
        css = (Path(settings.BASE_DIR) / "assets/css/phase-c-chat.css").read_text(encoding="utf-8")
        self.assertIn("function questionLanguage(question)", js)
        self.assertIn("language: questionLanguage(question)", js)
        self.assertIn("entry.dir = textDirection", js)
        self.assertIn("controller.abort(), 95000", js)  # V7-02.1: Serverfenster < 100 s
        self.assertIn("candidate.origin === window.location.origin", js)
        self.assertIn('link.textContent = titleText', js)
        self.assertIn("vq-chat__sources", css)

    def test_mobile_header_and_validated_citation_rendering_contract(self):
        """Chat-only responsive rules, escaped source evidence, and timeout UX."""
        from pathlib import Path
        from django.conf import settings
        base = Path(settings.BASE_DIR)
        nav = (base / "templates/shell/app_base.html").read_text(encoding="utf-8")
        css = (base / "assets/css/phase-c-chat.css").read_text(encoding="utf-8")
        js = (base / "assets/js/phase-c-chat.js").read_text(encoding="utf-8")
        self.assertIn('<body class="vq-shell-body {% block body_class %}{% endblock %}">', nav)
        self.assertIn(".vq-chat-page .vq-main", css)
        self.assertIn("position: static;", css)
        self.assertIn("grid-template-columns: minmax(180px, 240px) minmax(0, 1fr)", css)
        self.assertIn("min-height: var(--vq-target);", css)
        self.assertIn("--vq-target: 44px;", (base / "assets/css/shell.css").read_text(encoding="utf-8"))
        self.assertIn("scroll-margin-block-start:", css)
        # CHAT-UI-03: on phones the conversation gets the space of the bottom navigation.
        self.assertIn("height: calc(100dvh - var(--vq-header-h));", css)
        self.assertIn(".vq-chat-page .vq-bottomnav { display: none; }", css)
        self.assertRegex(css, r"(?s)\.vq-chat__thread\s*\{[^}]*overflow-y: auto")
        self.assertRegex(css, r"(?s)\.vq-chat__form\s*\{[^}]*position: static;")
        self.assertIn(".vq-chat__quote", css)
        self.assertIn('quote.textContent = source.evidence_quote;', js)
        self.assertIn("source.evidence_quote.length <= 300", js)
        self.assertIn('form.setAttribute("aria-busy", "true")', js)
        self.assertIn('form.removeAttribute("aria-busy")', js)
        self.assertIn('if (completed && answerBubble) input.value = "";', js)
        self.assertIn('error.name === "AbortError"', js)
        self.assertNotIn("innerHTML", js)
