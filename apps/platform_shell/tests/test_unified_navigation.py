"""Unified shell capability links: guest, enabled, restricted and history-only."""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse


class UnifiedNavigationTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user(username="index-nav")

    def test_guest_never_gets_ai_navigation_links_on_public_surfaces(self):
        for name in ("home", "account_login", "account_signup", "marketplace:index", "search_page", "discover"):
            with self.subTest(page=name):
                response = self.client.get(reverse(name))
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, 'data-vq-nav-capability="ai.')
                self.assertNotContains(response, reverse("ai_core:chat") + "?lang=")

    @override_settings(VORNEQ_ENV="development", VORNEQ_AI_PHASE_B_ENABLED=False, VORNEQ_AI_PHASE_C_ENABLED=False,
                       VORNEQ_AI_CONVERSATIONS_ENABLED=False)
    def test_direct_chat_access_denied_when_disabled(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse("ai_core:chat")).status_code, 404)
        self.assertNotContains(self.client.get(reverse("home")), 'data-vq-nav-capability="ai.chat"')
        self.assertNotContains(self.client.get(reverse("marketplace:index")), 'data-vq-nav-capability="ai.chat"')

    @override_settings(VORNEQ_ENV="development")
    def test_enabled_and_history_only_match_across_shells(self):
        self.client.force_login(self.user)
        for enabled, history in ((True, False), (False, True), (False, False)):
            with self.subTest(enabled=enabled, history=history), \
                    patch("apps.ai_core.chat_page.is_chat_enabled", return_value=enabled), \
                    patch("apps.ai_core.chat_page.history_available_for", return_value=history):
                for name in ("home", "marketplace:index", "search_page", "discover"):
                    response = self.client.get(reverse(name))
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(b'data-vq-nav-capability="ai.chat"' in response.content, enabled)
                    self.assertEqual(b'data-vq-nav-capability="ai.chat_history"' in response.content, history)
