"""Native HTTP regression for the V2 brand link, not an AT conformance test."""
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from config.tests.test_homepage_v3 import NoProviderMixin
from config.tests.test_index_v11_1b import Tree


class BrandAccessibleNameTests(NoProviderMixin, TestCase):
    def assert_brand_on_page(self, route):
        for language in ("en", "de", "fa"):
            with self.subTest(route=route, language=language), translation.override(language):
                response = self.client.get(reverse(route), HTTP_ACCEPT_LANGUAGE=language)
                self.assertEqual(response.status_code, 200)
                tree = Tree(response.content.decode(response.charset))
                roots = [attrs for tag, attrs, _ in tree.nodes if tag == "html"]
                self.assertEqual(len(roots), 1)
                self.assertEqual(roots[0].get("lang"), language)
                self.assertEqual(roots[0].get("dir"), "rtl" if language == "fa" else "ltr")
                links = [
                    attrs for tag, attrs, _ in tree.nodes
                    if tag == "a" and "vq-brand" in attrs.get("class", "").split()
                ]
                self.assertEqual(len(links), 1)
                link = links[0]
                self.assertEqual(link.get("href"), reverse("home"))
                self.assertEqual(link.get("aria-label"), "VORNEQ")
                self.assertNotEqual(link.get("aria-hidden"), "true")
                self.assertNotEqual(link.get("tabindex"), "-1")
                self.assertNotIn("aria-labelledby", link)
                children = [
                    (tag, attrs) for tag, attrs, parents in tree.nodes
                    if any(parent_tag == "a" and parent_attrs is link
                           for parent_tag, parent_attrs in parents)
                ]
                symbols = [
                    attrs for tag, attrs in children if tag == "img"
                    and "vq-brand__symbol" in attrs.get("class", "").split()
                ]
                self.assertEqual(len(symbols), 1)
                self.assertEqual(symbols[0].get("alt"), "")
                self.assertEqual(symbols[0].get("aria-hidden"), "true")

    def test_home_brand_name_in_three_locales(self):
        self.assert_brand_on_page("home")

    def test_discover_brand_name_in_three_locales(self):
        self.assert_brand_on_page("discover")
