"""PRIVACY-01: closed registration, retention of sign-in records, legal texts."""
from datetime import timedelta
from io import StringIO
from unittest import mock
from uuid import uuid4

from axes.models import AccessAttempt, AccessLog
from django.contrib.auth import get_user_model
from django.contrib.sessions.models import Session
from django.core.management import CommandError, call_command
from django.db import DatabaseError
from django.test import TestCase, override_settings
from django.utils import timezone
from django.utils.translation import override

from apps.content.admin import ArticleForm
from apps.content.legal import LEGAL_KEYS, placeholders
from apps.content.models import Article
from apps.content.rendering import render_article
from apps.search.services import ArticleAdapter


class SignupTests(TestCase):
    word = uuid4().hex
    data = {"username": "new", "email": "new@example.org", "password1": word, "password2": word}

    @override_settings(VORNEQ_SIGNUP_OPEN=False)
    def test_closed_signup_creates_no_account(self):
        for response in (self.client.get("/de/accounts/signup/"), self.client.post("/de/accounts/signup/", self.data)):
            self.assertTemplateUsed(response, "account/signup_closed.html")
        self.assertFalse(get_user_model().objects.exists())
        self.assertNotContains(self.client.get("/de/accounts/login/"), "/accounts/signup/")
        self.assertNotContains(self.client.get("/de/"), 'vq-ix-tone-2" href="/de/accounts/signup/"')

    @override_settings(VORNEQ_SIGNUP_OPEN=False)
    def test_existing_account_still_signs_in(self):
        get_user_model().objects.create_user("old", "old@example.org", self.word)
        self.assertTrue(self.client.login(request=self.client.get("/de/accounts/login/").wsgi_request,
                                          username="old", password=self.word))

    @override_settings(VORNEQ_SIGNUP_OPEN=True)
    def test_open_signup_shows_the_form(self):
        self.assertTemplateUsed(self.client.get("/de/accounts/signup/"), "account/signup.html")
        self.assertContains(self.client.get("/de/accounts/login/"), "/accounts/signup/")


class PurgeTests(TestCase):
    def setUp(self):
        for model in (AccessAttempt, AccessLog):
            for name, days in (("old", 91), ("new", 89)):
                extra = {"failures_since_start": 1} if model is AccessAttempt else {}
                row = model.objects.create(username=name, ip_address="192.0.2.1", user_agent="t", **extra)
                model.objects.filter(pk=row.pk).update(attempt_time=timezone.now() - timedelta(days=days))
        for key, days in (("a", -1), ("b", 1)):
            Session.objects.create(session_key=key, session_data="", expire_date=timezone.now() + timedelta(days=days))

    def run_purge(self, *args):
        out = StringIO()
        call_command("privacy_purge", *args, stdout=out)
        return out.getvalue()

    def test_deletes_only_what_is_due(self):
        output = self.run_purge()
        self.assertIn("sign_in_records=2", output)
        self.assertIn("sessions=1", output)
        self.assertNotIn("192.0.2.1", output)
        self.assertEqual(set(AccessAttempt.objects.values_list("username", flat=True)), {"new"})
        self.assertEqual(set(AccessLog.objects.values_list("username", flat=True)), {"new"})
        self.assertEqual(list(Session.objects.values_list("session_key", flat=True)), ["b"])

    def memories(self):
        from apps.memory.models import MemoryRecord
        from apps.memory.policy import content_hash
        owner = get_user_model().objects.create_user("memory-owner")
        now = timezone.now()
        for content, extra in (("trash", {"deleted_at": now - timedelta(days=31)}),
                               ("expired", {"expires_at": now - timedelta(minutes=1)}),
                               ("both", {"deleted_at": now - timedelta(days=31), "expires_at": now - timedelta(days=1)}),
                               ("fresh trash", {"deleted_at": now - timedelta(days=1)}),
                               ("keep", {})):
            MemoryRecord.objects.create(owner=owner, content=content, content_hash=content_hash(content), **extra)
        return MemoryRecord.objects

    def test_memories_are_deleted_even_while_the_feature_is_off(self):
        rows = self.memories()
        with override_settings(VORNEQ_MEMORY_ENABLED=False):
            self.assertIn("PRIVACY_PURGE_DRY_RUN memories=3", self.run_purge("--dry-run"))
            self.assertEqual(rows.count(), 5)
            output = self.run_purge()
        self.assertIn("PRIVACY_PURGE memories=3", output)
        self.assertNotIn("trash", output)
        self.assertEqual(set(rows.values_list("content", flat=True)), {"fresh trash", "keep"})

    def test_the_log_names_the_running_code(self):
        with mock.patch.dict("os.environ", {"RENDER_GIT_COMMIT": "c" * 40, "VORNEQ_RELEASE": ""}):
            self.assertEqual(self.run_purge("--dry-run").splitlines()[0], "PRIVACY_PURGE release=" + "c" * 40)

    def test_dry_run_deletes_nothing(self):
        self.assertIn("DRY_RUN sign_in_records=2", self.run_purge("--dry-run"))
        self.assertEqual((AccessAttempt.objects.count(), AccessLog.objects.count(), Session.objects.count()), (2, 2, 2))

    def test_a_failing_step_is_reported_and_the_others_run(self):
        with mock.patch("apps.core.management.commands.privacy_purge.purge_expired", side_effect=DatabaseError):
            with self.assertRaisesMessage(CommandError, "conversations"):
                self.run_purge()
        self.assertEqual(AccessLog.objects.count(), 1)


class LegalTextTests(TestCase):
    def setUp(self):
        call_command("import_article_drafts", stdout=StringIO())

    def article(self, key):
        return Article.objects.get(slug=f"{key}-de")

    def publish(self, key):
        article = self.article(key)
        article.content, article.is_published = "Vollständiger Text", True
        article.save()

    def test_unpublished_texts_are_hidden_everywhere(self):
        for key in LEGAL_KEYS:
            self.assertEqual(self.client.get(f"/de/{key}/").status_code, 404)
        self.assertNotContains(self.client.get("/de/"), "vq-legal")

    @override_settings(VORNEQ_LEGAL_LINKS_ENABLED=True)
    def test_published_texts_are_linked_and_open_in_every_language(self):
        for key in LEGAL_KEYS:
            self.publish(key)
        for path in ("/de/", "/fa/search/", "/en/accounts/signup/"):
            response = self.client.get(path)
            for key in LEGAL_KEYS:
                self.assertContains(response, f'href="{path[:4]}{key}/"')
        with self.assertNumQueries(0):
            self.client.get("/de/")
        response = self.client.get("/fa/impressum/", follow=True)
        self.assertEqual(response.redirect_chain, [("/fa/articles/impressum-de/", 302)])
        self.assertContains(response, "Vollständiger Text")

    def test_only_editors_open_the_draft(self):
        self.client.force_login(get_user_model().objects.create_superuser("editor"))
        self.assertContains(self.client.get("/de/impressum/", follow=True), "noindex,nofollow")

    def test_legal_texts_are_not_search_entries(self):
        self.publish("impressum")
        with override("de"):
            self.assertFalse(ArticleAdapter().get_queryset("", {}).exists())

    def form(self, key, **changes):
        article = self.article(key)
        data = {"title": article.title, "slug": article.slug, "summary": article.summary, "content": article.content,
                "category": article.category_id, "language": "de", "translation_key": key, "is_published": "on"}
        return ArticleForm({**data, **changes}, instance=article)

    def test_open_points_block_publishing(self):
        for key in LEGAL_KEYS:
            self.assertTrue(placeholders(self.article(key).content), key)
            self.assertIn("is_published", self.form(key).errors)
            self.assertFalse(self.form(key, content="Fertig, siehe [Render](https://render.com/dpa).").errors)
            self.assertFalse(self.form(key, is_published="").errors)

    def test_address_keeps_its_lines(self):
        self.assertEqual(render_article("Name\\\nStraße <b>\\\nOrt"), "<p>Name<br>Straße &lt;b&gt;<br>Ort</p>")
