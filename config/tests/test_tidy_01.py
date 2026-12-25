"""TIDY-01: internal report, one page frame, closed areas and honest empty states."""
from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation

LANGUAGES = ("en", "de", "fa")


class Tidy01Tests(TestCase):
    def get(self, name, lang="en", query=""):
        with translation.override(lang):
            return self.client.get(reverse(name) + query)

    def test_hosted_report_is_for_staff_only(self):
        users = get_user_model().objects
        for env in ("staging", "production"):
            with self.subTest(env=env), override_settings(VORNEQ_ENV=env):
                self.client.logout()
                self.assertEqual(self.get("platform_report").status_code, 404)
                self.client.force_login(users.get_or_create(username="tidy-reader")[0])
                self.assertEqual(self.get("platform_report").status_code, 404)
                self.client.force_login(users.get_or_create(username="tidy-staff", is_staff=True)[0])
                response = self.get("platform_report")
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response["Cache-Control"], "private, no-store")
                self.assertEqual(response["X-Robots-Tag"], "noindex, nofollow")

    def test_public_record_pages_use_the_app_shell(self):
        for name in ("orientation", "inspect_entry"):
            for lang in LANGUAGES:
                with self.subTest(page=name, lang=lang):
                    html = self.get(name, lang).content.decode()
                    with translation.override(lang):
                        discover = reverse("discover")
                    self.assertIn('class="vq-header"', html)
                    self.assertIn(f'href="{discover}" aria-current="page"', html)
                    self.assertNotIn("standalone-nav", html)
                    self.assertEqual(html.count("<main"), 1)
                    self.assertEqual(html.count("<h1"), 1)

    def test_old_header_discover_entry_opens_discover(self):
        from django.template.loader import render_to_string
        from django.test import RequestFactory
        from django.contrib.auth.models import AnonymousUser
        request = RequestFactory().get("/de/")
        request.user = AnonymousUser()
        with translation.override("de"):
            html = render_to_string("base.html", request=request)
            menu = html[html.index("standalone-nav__list"):html.index("standalone-nav__actions")]
            self.assertIn(f'href="{reverse("discover")}"', menu)
            self.assertNotIn(f'href="{reverse("home")}"', menu)

    def test_closed_areas_are_collapsed_and_never_links(self):
        for lang, title in (("en", "Not open yet"), ("de", "Noch nicht offen"), ("fa", "هنوز باز نیست")):
            with self.subTest(lang=lang):
                html = self.get("home", lang).content.decode()
                closed = html[html.index('<details class="vq-ix13-closed"'):]
                closed = closed[:closed.index("</details>")]
                self.assertIn(title, closed)
                self.assertNotIn("<a ", closed)
                self.assertNotIn(" open", closed[:closed.index(">")])
                apps = html[html.index('id="vq-apps"'):html.index('<details class="vq-ix13-closed"')]
                self.assertNotIn("vq-ix10-app--off", apps)
                self.assertNotIn("?type=libraryitem", apps)

    def test_marketplace_does_not_invite_new_creators_while_registration_is_closed(self):
        invite = "The marketplace is open for its first creators."
        with override_settings(VORNEQ_SIGNUP_OPEN=False):
            response = self.get("marketplace:index")
            self.assertNotContains(response, invite)
            self.assertContains(response, "New registrations are closed at the moment.")
        with override_settings(VORNEQ_SIGNUP_OPEN=True):
            self.assertContains(self.get("marketplace:index"), invite)

    def test_empty_filter_and_empty_search_say_different_things(self):
        self.assertContains(self.get("discover_knowledge", query="?type=libraryitem"), "Nothing has been published here yet.")
        self.assertContains(self.get("discover_knowledge", query="?q=zzzz"), "No connected results found.")
