"""SEARCH-01: a search never ends in an empty page, and nothing leaves without a click."""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils.translation import override

from apps.ai_core.web_retrieval import RetrievalError, RetrievalRateLimited, WebEvidence
from apps.search import public_sources
from apps.search.services import UnifiedSearch

RETRIEVER = "apps.search.public_sources.default_retriever"
EMPTY = {"results": [], "total": 0, "page": 1, "total_pages": 1, "has_next": False, "has_previous": False}


def article(title="Sun", text="[SYNTHETIC] The Sun is the star at the centre of the Solar System. " * 5, key="1"):
    return WebEvidence(f"web:wikipedia:en:{key}", title, f"https://en.wikipedia.org/wiki/P{key}", "Wikipedia (en)",
                       text, "2026-12-24T12:00:00+00:00")


class Retriever:
    def __init__(self, items=(), error=None):
        self.items, self.error, self.calls = tuple(items), error, []

    def __call__(self):
        return self

    def search(self, query, language, limit=3):
        self.calls.append((query, language, limit))
        if self.error:
            raise self.error
        return self.items


@override_settings(VORNEQ_SEARCH_PUBLIC_SOURCES_ENABLED=True)
class PublicSourcesTests(TestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        empty = patch.object(UnifiedSearch, "search", return_value=dict(EMPTY))
        empty.start()
        self.addCleanup(empty.stop)
        language = override("en")
        language.__enter__()
        self.addCleanup(language.__exit__, None, None, None)

    def ask(self, retriever, q="sun", **extra):
        with patch(RETRIEVER, retriever):
            return self.client.post(reverse("search_public_sources"), {"q": q}, **extra)

    def test_ordinary_search_never_contacts_the_source(self):
        retriever = Retriever([article()])
        with patch(RETRIEVER, retriever):
            page = self.client.get(reverse("search_page"), {"q": "sun"})
            self.client.get(reverse("search_public_sources"))
        self.assertEqual(retriever.calls, [])
        self.assertContains(page, "Search public sources")
        self.assertContains(page, "Continue with “sun”")
        self.assertNotContains(self.client.get(reverse("search_page")), "Search public sources")

    def test_button_shows_sources_with_link_origin_and_licence(self):
        retriever = Retriever([article(), article("List of stars", key="2"), article("Sun (disambiguation)", key="3")])
        page = self.ask(retriever)
        self.assertEqual(retriever.calls, [("sun", "en", 3)])
        self.assertContains(page, 'href="https://en.wikipedia.org/wiki/P1"')
        self.assertContains(page, "Wikipedia (en)")
        self.assertContains(page, "CC BY-SA 4.0")
        self.assertContains(page, "VORNEQ has not checked them")
        self.assertNotContains(page, "/wiki/P2")
        self.assertNotContains(page, "/wiki/P3")
        self.assertIn("no-store", page["Cache-Control"])

    def test_page_that_only_mentions_the_word_is_not_a_result(self):
        """Recorded on staging, 2026-12-24."""
        def found(query, page_language, *pairs):
            cache.clear()
            items = [article(title, text, str(n)) for n, (title, text) in enumerate(pairs, 1)]
            with patch(RETRIEVER, Retriever(items)):
                return [item["title"] for item in public_sources.lookup(query, page_language)[1]]
        self.assertEqual(found(
            "خورشید", "fa",
            ("خورشید", "خورشید تنها ستارهٔ سامانهٔ خورشیدی است و در مرکز آن جای دارد."),
            ("منظومه شمسی", "منظومهٔ شمسی یا سامانهٔ خورشیدی سامانه‌ای گرانشی است که دربرگیرندهٔ یک ستاره است."),
            ("لادن مستوفی", "لادن مستوفی بازیگر اهل ایران است. " * 6 + "او در فیلم خورشید بازی کرد.")),
            ["خورشید", "منظومه شمسی"])
        filler = "Er wurde in einer kleinen Stadt geboren und lebte dort viele Jahre als Maler. " * 3
        self.assertEqual(found(
            "Regenbögen", "de",
            ("Regenbogen", "Der Regenbogen ist ein Phänomen am Himmel, das bei Regen und Sonne erscheint."),
            ("Hans Beispiel", filler + "Er malte Regenbögen.")), ["Regenbogen"])
        self.assertEqual(found(
            "Zelle", "de", ("Solarzelle", "Eine Solarzelle wandelt Licht direkt in elektrische Energie um.")), ["Solarzelle"])
        self.assertEqual(found(
            "Albert Einstein", "en",
            ("Albert Einstein", "Albert Einstein was a theoretical physicist known for relativity."),
            ("Albert, Prince Consort", "Prince Albert was the husband of Queen Victoria in the United Kingdom.")),
            ["Albert Einstein"])

    def test_article_text_is_escaped(self):
        page = self.ask(Retriever([article("<b>Sun</b>", "Sun <script>alert(1)</script> " * 4)]))
        self.assertNotContains(page, "<script>alert(1)")
        self.assertNotContains(page, "<b>Sun</b>")

    def test_same_search_is_answered_from_the_cache(self):
        retriever = Retriever([article()])
        self.ask(retriever)
        self.ask(retriever, q="  SUN ")
        self.assertEqual(len(retriever.calls), 1)

    def test_personal_data_never_leaves(self):
        retriever = Retriever([article()])
        self.assertContains(self.ask(retriever, q="someone@example.com sun"), "was not sent to Wikipedia")
        self.assertEqual(retriever.calls, [])

    def test_problems_are_named_and_keep_the_page(self):
        for error, text in ((RetrievalRateLimited("r"), "Too many searches"), (RetrievalError("e"), "could not be reached"),
                            (None, "No matching public article")):
            cache.clear()
            page = self.ask(Retriever(error=error))
            self.assertContains(page, text)
            self.assertContains(page, "Search public sources")

    def test_shared_limit_protects_the_chat(self):
        retriever = Retriever([article()])
        with patch.object(public_sources, "PER_MINUTE", 1), patch.object(public_sources, "datetime") as clock:
            clock.now.return_value.strftime.return_value = "202612241200"
            self.ask(retriever, q="sun")
            page = self.ask(retriever, q="moon")
        self.assertContains(page, "Too many searches")
        self.assertEqual(len(retriever.calls), 1)

    def test_csrf_is_required_and_switch_turns_it_off(self):
        strict = self.client_class(enforce_csrf_checks=True)
        self.assertEqual(strict.post(reverse("search_public_sources"), {"q": "sun"}).status_code, 403)
        with override_settings(VORNEQ_SEARCH_PUBLIC_SOURCES_ENABLED=False):
            self.assertEqual(self.ask(Retriever()).status_code, 404)
            self.assertNotContains(self.client.get(reverse("search_page"), {"q": "sun"}), "Search public sources")

    def test_language_of_the_words_decides(self):
        self.assertEqual(public_sources.query_language("خورشید", "de"), "fa")
        self.assertEqual(public_sources.query_language("Sonne", "de"), "de")
        self.assertEqual(public_sources.query_language("sun", "fa"), "en")

    def test_ai_step_depends_on_access(self):
        page = self.client.get(reverse("search_page"), {"q": "why sun"})
        self.assertContains(page, "Sign in to ask the AI")
        self.assertContains(page, "next=%2Fen%2Fsearch%2F%3Fq%3Dwhy%2Bsun")
        self.client.force_login(get_user_model().objects.create_user("reader"))
        self.assertNotContains(self.client.get(reverse("search_page"), {"q": "sun"}), "ask the AI")
        with patch("apps.ai_core.presentation.navigation_context", return_value={
                "phase_c_chat_enabled": True, "chat_destination": "/api/ai/v1/chat/"}):
            page = self.client.get(reverse("search_page"), {"q": "why sun?"})
        self.assertContains(page, 'href="/api/ai/v1/chat/?lang=en#ask=why%20sun%3F"')
