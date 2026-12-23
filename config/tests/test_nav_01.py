"""NAV-01: grouped main navigation; gates, palette source and current page stay intact."""
import re

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation

from config.tests.test_homepage_v3 import DEV_AI, NoProviderMixin


class GroupedNavigationTests(NoProviderMixin, TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = get_user_model().objects.create_user(username="nav-01")

    def side(self, name="home", lang="en"):
        with translation.override(lang):
            html = self.client.get(reverse(name)).content.decode()
        start = html.index('<nav id="vq-sidebar"')
        return html, html[start:html.index("</nav>", start)]

    def groups(self, side):
        return re.findall(r'class="vq-nav__label" id="vq-nav-([a-z]+)"', side)

    def test_guest_sees_only_public_groups(self):
        _html, side = self.side()
        self.assertEqual(self.groups(side), ["explore"])
        for name in ("documents:list", "notes:list", "profile", "account_logout", "platform_shell:personal_home"):
            self.assertNotIn(reverse(name), side)

    def test_signed_in_groups_order_and_no_duplicates(self):
        self.client.force_login(self.user)
        with override_settings(**DEV_AI):
            _html, side = self.side()
        self.assertEqual(self.groups(side), ["explore", "work", "account"])
        hrefs = re.findall(r'<a class="vq-nav__link" href="([^"?]+)', side)
        self.assertEqual(hrefs[:3], [reverse("home"), reverse("ai_core:chat"), reverse("search_page")])
        self.assertEqual(hrefs[-1], reverse("account_logout"))
        self.assertEqual(len(hrefs), len(set(hrefs)))
        self.assertLessEqual(side.index("vq-nav-work"), side.index(reverse("documents:list")))

    def test_every_list_is_named_and_every_icon_exists(self):
        self.client.force_login(self.user)
        html, side = self.side()
        for name in re.findall(r'<ul class="vq-nav" aria-labelledby="([^"]+)"', side):
            self.assertEqual(html.count(f'id="{name}"'), 1)
        for icon in set(re.findall(r'href="#(vq-i-[a-z]+)"', side)):
            self.assertIn(f'<symbol id="{icon}"', html)

    def test_labels_are_translated(self):
        self.client.force_login(self.user)
        for lang, labels in (("de", ("Erkunden", "Meine Arbeit", "Konto")), ("fa", ("کاوش", "کارهای من", "حساب کاربری"))):
            _html, side = self.side(lang=lang)
            self.assertEqual(re.findall(r'class="vq-nav__label"[^>]*>([^<]+)<', side), list(labels))

    def test_section_is_marked_once(self):
        self.client.force_login(self.user)
        for name in ("marketplace:index", "profile", "search_page", "home"):
            with self.subTest(name=name):
                _html, side = self.side(name)
                self.assertEqual(side.count('aria-current="page"'), 1)
                self.assertRegex(side, rf'href="{re.escape(reverse(name))}"[^>]*aria-current="page"')
