"""VIS-01 + VIS-02: Index Workspace V10 contract (layout order, gates, scoping, privacy)."""
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone, translation

from config.tests.test_homepage_v3 import DEV_AI, NoProviderMixin

CSS = Path(settings.BASE_DIR) / "assets" / "css" / "index-workspace-v10.css"


def item(pk, title):
    return SimpleNamespace(pk=pk, title=title, updated_at=timezone.now())


class IndexV10Tests(NoProviderMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="vis02-synthetic", password="synthetic-only")

    def home(self, lang="en", **overrides):
        with translation.override(lang), override_settings(**overrides):
            response = self.client.get(reverse("home"))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_v10_root_and_preserved_hooks(self):
        html = self.home()
        self.assertIn('<div class="vq-ix10" data-vq-ai-workspace data-vq-index-v10>', html)
        self.assertIn('<body class="vq-shell-body vq-index-v10">', html)
        for hook in ("data-vq-composer", "data-vq-composer-input", "data-vq-composer-count",
                     "data-vq-example", 'id="vq-ix-question"', 'aria-describedby="vq-ix-search-limitation"'):
            self.assertIn(hook, html)
        self.assertEqual(html.count("<main"), 1)
        self.assertEqual(html.count("<h1"), 1)

    def test_section_order_puts_workspaces_before_personal_and_footer(self):
        self.client.force_login(self.user)
        html = self.home()
        order = [html.index(marker) for marker in (
            'id="vq-ix-title"', 'id="vq-ix-apps-title"', 'id="vq-ix10-continue-title"',
            'id="vq-ix-quick-title"', 'id="vq-ix-trust-title"')]
        self.assertEqual(order, sorted(order))

    def test_guest_gets_static_sign_in_hint_without_private_links(self):
        html = self.home(**DEV_AI)
        self.assertIn("vq-ix10-continue--guest", html)
        self.assertNotIn("vq-ix10-recent", html)
        for name in ("documents:list", "notes:list", "documents:create", "notes:create",
                     "platform_shell:personal_home", "ai_core:chat", "ai_core:image-studio"):
            self.assertNotIn(reverse(name), html)

    def test_three_ai_states_follow_server_gates(self):
        self.client.force_login(self.user)
        off = self.home()
        self.assertNotIn("data-vq-phase-c-link", off)
        self.assertNotIn("data-vq-history-link", off)
        self.assertIn("vq-ix10-ai--off", off)
        on = self.home(**DEV_AI)
        self.assertIn("data-vq-phase-c-link", on)
        self.assertNotIn("vq-ix10-ai--off", on)
        with patch("apps.ai_core.chat_page.history_available_for", return_value=True):
            history = self.home()
        self.assertIn("data-vq-history-link", history)
        self.assertNotIn("data-vq-phase-c-link", history)
        self.assertNotIn("vq-ix10-ai--off", history)

    def test_unavailable_entries_are_never_links(self):
        self.client.force_login(self.user)
        html = self.home()
        self.assertIsNone(re.search(r"<a\b[^>]*aria-disabled", html))
        for tag in re.findall(r"<(?:a|div) class=\"vq-ix10-app vq-ix10-app--off[^\"]*\"[^>]*>", html):
            self.assertTrue(tag.startswith("<div"))
            self.assertNotIn("href", tag)
        self.assertEqual(html.count('class="vq-ix10-group"'), 3)

    def test_recent_work_is_owner_service_output_and_escaped(self):
        self.client.force_login(self.user)
        with patch("apps.documents.services.DocumentService.personal_home_recent_documents",
                   return_value=[item(7, "<script>x</script> Plan")]), \
             patch("apps.notes.services.NoteService.list_notes", return_value=[item(9, "Notiz")]):
            html = self.home()
        self.assertIn(reverse("documents:detail", args=[7]), html)
        self.assertIn(reverse("notes:detail", args=[9]), html)
        self.assertIn("&lt;script&gt;x&lt;/script&gt; Plan", html)
        self.assertNotIn("<script>x</script>", html)

    def test_new_strings_translated_in_fa_and_de(self):
        for msg in ("Continue your work", "Intelligence", "Creation", "Workspace and marketplace",
                    "All documents", "All notes", "Sign in to see your recent documents and notes.",
                    "Search, discover, create and continue your work in one workspace."):
            for lang in ("fa", "de"):
                with translation.override(lang):
                    self.assertNotEqual(translation.gettext(msg), msg, (lang, msg))

    def test_css_is_scoped_and_does_not_redefine_global_tokens(self):
        css = CSS.read_text(encoding="utf-8")
        self.assertNotRegex(css, r"(^|\n)\s*:root|\[data-theme")
        self.assertNotRegex(css, r"(^|[\s{;])--(space|color|font|radius)-[a-z0-9-]+\s*:")
        self.assertNotRegex(css, r"@import|@font-face|url\(\s*['\"]?https?:|100vw")
        for value in ("prefers-reduced-motion", "forced-colors", "var(--vq-target)", "overflow-wrap: anywhere"):
            self.assertIn(value, css)

    def test_v12_b1_visible_search_label_and_warning_precede_ai_in_all_locales(self):
        from django.utils.html import escape

        statement = "Search retrieves existing records; it does not generate an AI answer."
        privacy = ("Your text opens the Search page. AI answers are not enabled yet. "
                   "Do not enter personal or confidential data.")
        for lang in ("en", "de", "fa"):
            with self.subTest(lang=lang), translation.override(lang):
                html = self.home(lang)
                form_start = html.index('<form class="vq-ix10-composer"')
                form_end = html.index("</form>", form_start)
                note_start = html.index('<p class="vq-ix10-note" id="vq-ix-search-limitation">')
                note_end = html.index("</p>", note_start)
                assist_start = html.index('<div class="vq-ix10-assist">', note_end)
                form = html[form_start:form_end]
                note = html[note_start:note_end]
                self.assertLess(form_end, note_start)
                self.assertLess(note_end, assist_start)
                self.assertEqual(html.count('id="vq-ix-search-limitation"'), 1)
                self.assertIn('aria-describedby="vq-ix-search-limitation"', form)
                self.assertIn('method="get"', form)
                self.assertIn(f'action="{reverse("search_page")}"', form)
                self.assertIn('maxlength="200"', form)
                label = translation.gettext("Search across VORNEQ")
                explanation = translation.gettext(statement)
                warning = translation.gettext(privacy)
                if lang != "en":
                    self.assertNotEqual(label, "Search across VORNEQ")
                    self.assertNotEqual(explanation, statement)
                    self.assertNotEqual(warning, privacy)
                self.assertIn(f'<label class="vq-ix10-search-label" for="vq-ix-question">{escape(label)}</label>', form)
                self.assertIn(f"<strong>{escape(explanation)}</strong>", note)
                self.assertIn(str(escape(warning)), note)
                self.assertNotIn(reverse("ai_core:chat"), html)

    def test_v12_b1_gate_specific_warning_and_separate_navigation(self):
        self.client.force_login(self.user)

        def verify(html, expected, absent, warning):
            form_start = html.index('<form class="vq-ix10-composer"')
            form_end = html.index("</form>", form_start)
            note_start = html.index('id="vq-ix-search-limitation"')
            note_end = html.index("</p>", note_start)
            assist_start = html.index('<div class="vq-ix10-assist">', note_end)
            assist_end = html.index("</section>", assist_start)
            self.assertLess(form_end, note_start)
            self.assertLess(note_end, assist_start)
            self.assertIn(warning, html[note_start:note_end])
            self.assertIn(expected, html[assist_start:assist_end])
            for marker in absent:
                self.assertNotIn(marker, html[form_start:assist_end])
            self.assertNotIn(reverse("ai_core:chat"), html[form_start:form_end])

        verify(self.home(), "vq-ix10-ai--off",
               ("data-vq-phase-c-link", "data-vq-history-link"),
               "AI answers are not enabled yet.")
        verify(self.home(**DEV_AI), "data-vq-phase-c-link",
               ("vq-ix10-ai--off", "data-vq-history-link"),
               "AI chat is a separate page; its answers are drafts")
        with patch("apps.ai_core.chat_page.history_available_for", return_value=True):
            verify(self.home(), "data-vq-history-link",
                   ("data-vq-phase-c-link", "vq-ix10-ai--off"),
                   "AI answers are not enabled yet.")

