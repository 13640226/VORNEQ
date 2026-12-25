"""DISCOVER-01: starting topics on the discover pages."""
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse
from django.utils.translation import override

from apps.search.services import UnifiedSearch
from apps.search.topics import TOPIC_GROUPS

EMPTY = {"results": [], "total": 0, "page": 1, "total_pages": 1, "has_next": False, "has_previous": False}
FOUND = {**EMPTY, "total": 1, "results": [{"type": "article", "title": "Own article", "description": "",
                                          "url": "/x/", "published_at": None, "category": None, "media_type": None}]}


class DiscoverTopicsTests(TestCase):
    def page(self, name="discover", payload=EMPTY, language="en", **query):
        with patch.object(UnifiedSearch, "search", return_value=dict(payload)), override(language):
            return self.client.get(reverse(name), query)

    def test_both_pages_offer_every_topic_in_every_language(self):
        for language in ("en", "de", "fa"):
            for name in ("discover", "discover_knowledge"):
                page = self.page(name, language=language)
                with override(language):
                    for group, topics in TOPIC_GROUPS:
                        self.assertContains(page, str(group))
                        for topic in topics:
                            self.assertContains(page, f">{topic}</a>")

    def test_own_entries_come_first(self):
        html = self.page(payload=FOUND).content.decode()
        self.assertLess(html.index("Own article"), html.index("Start with a topic"))
        self.assertNotIn("no published entries", html)

    def test_a_search_or_filter_shows_its_own_answer(self):
        for query, message in (({"q": "sun"}, "No connected results found."),
                               ({"type": "article"}, "Nothing has been published here yet.")):
            page = self.page(**query)
            self.assertNotContains(page, "Start with a topic")
            self.assertContains(page, message)
            self.assertContains(page, "Open Search")

    def test_other_domains_are_unchanged(self):
        self.assertNotContains(self.page("discover_media"), "Start with a topic")
