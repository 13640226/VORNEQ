"""INDEX-13: home page layout, honest example, search metadata and scoped CSS."""
import re
from pathlib import Path
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import translation
from django.utils.html import escape

from config.tests.test_homepage_v3 import DEV_AI, NoProviderMixin

QUOTE = "Recorded source and time context associated with public evidence."
CSS = Path(settings.BASE_DIR) / "assets/css/index-13.css"


class Index13Tests(NoProviderMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="index-13")

    def get(self, name="home", lang="en"):
        with translation.override(lang):
            return self.client.get(reverse(name)).content.decode()

    def test_example_is_labelled_and_its_quote_is_on_the_linked_page(self):
        for lang in ("en", "de", "fa"):
            with self.subTest(lang=lang):
                html = self.get(lang=lang)
                figure = html[html.index("<figure"):html.index("</figure>")]
                with translation.override(lang):
                    quote, url = escape(translation.gettext(QUOTE)), reverse("orientation")
                    label = escape(translation.gettext("Example: the two kinds of answers in AI chat"))
                self.assertIn(label, figure)
                self.assertIn(f"<blockquote>{quote}</blockquote>", figure)
                self.assertEqual(re.findall(r'href="([^"]+)"', figure), [url])
                self.assertIn(quote, self.get("orientation", lang))

    def test_signed_in_users_get_their_work_instead_of_the_example(self):
        self.client.force_login(self.user)
        html = self.get()
        self.assertNotIn("data-vq-answer-example", html)
        self.assertLess(html.index("data-vq-personal-workspace"), html.index('id="vq-apps"'))

    def test_history_card_does_not_deny_an_enabled_chat(self):
        from apps.ai_core.chat_strings import chat_labels
        self.client.force_login(self.user)
        with override_settings(**DEV_AI), \
                patch("apps.ai_core.chat_page.history_available_for", return_value=True), \
                patch("apps.ai_core.views_global.global_ai_available", return_value=True):
            html = self.get()
        self.assertIn("data-vq-phase-c-link", html)
        self.assertIn("Your saved conversations.", html)
        self.assertNotIn(str(escape(chat_labels("en")["history_only"])), html)

    def test_search_engines_get_absolute_language_urls(self):
        html = self.get(lang="de")
        self.assertIn('<link rel="canonical" href="http://testserver/de/">', html)
        for code in ("fa", "de", "en"):
            self.assertIn(f'hreflang="{code}" href="http://testserver/{code}/"', html)

    def test_new_strings_are_translated(self):
        for lang in ("de", "fa"):
            po = (Path(settings.BASE_DIR) / f"locale/{lang}/LC_MESSAGES/django.po").read_text(encoding="utf-8")
            pairs = re.findall(r'INDEX-13\)\nmsgid "(.+)"\nmsgstr "(.*)"', po)
            self.assertGreaterEqual(len(pairs), 18)
            for msgid, msgstr in pairs:
                self.assertTrue(msgstr and msgstr != msgid, msgid)


class Index13CssTests(SimpleTestCase):
    def test_css_is_scoped_and_token_based(self):
        css = re.sub(r"/\*.*?\*/", "", CSS.read_text(encoding="utf-8"), flags=re.S)
        for selector in re.findall(r"([^{}]+)\{", css):
            if not selector.strip().startswith("@"):
                for item in re.sub(r"\([^()]*\)", "", selector).split(","):
                    self.assertIn(".vq-ix13", item)
        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,8}\b|url\(|@import|@font-face|:root|100vw")
