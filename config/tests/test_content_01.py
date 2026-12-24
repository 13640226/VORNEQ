"""CONTENT-01: prepared articles arrive as complete drafts and never overwrite anything."""
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from apps.content.models import Article

KEYS = ("what-is-vorneq", "with-or-without-sources")
SLUGS = {f"{key}-{language}" for key in KEYS for language in ("fa", "de", "en")}


class ArticleDraftTests(TestCase):
    def load(self, *args):
        out = StringIO()
        call_command("import_article_drafts", *args, stdout=out)
        return out.getvalue()

    def test_creates_only_unpublished_drafts(self):
        self.assertIn("created=8", self.load())
        self.assertEqual(set(Article.objects.values_list("slug", flat=True)), SLUGS | {"impressum-de", "datenschutz-de"})
        self.assertFalse(Article.objects.filter(is_published=True).exists())
        for slug in SLUGS:
            self.assertEqual(self.client.get(f"/en/articles/{slug}/").status_code, 404)

    def test_dry_run_writes_nothing(self):
        self.assertIn("dry_run=8", self.load("--dry-run"))
        self.assertFalse(Article.objects.exists())

    def test_second_run_keeps_an_edited_article(self):
        self.load()
        Article.objects.filter(slug="what-is-vorneq-fa").update(content="edited", slug="renamed", is_published=True)
        self.assertIn("created=0", self.load())
        self.assertEqual(Article.objects.count(), 8)
        self.assertEqual(Article.objects.get(slug="renamed").content, "edited")

    def test_editor_reads_drafts_and_published_versions_are_linked(self):
        self.load()
        self.client.force_login(get_user_model().objects.create_superuser("editor"))
        self.assertContains(self.client.get("/fa/articles/what-is-vorneq-fa/"), "noindex,nofollow")
        self.client.logout()
        for article in Article.objects.filter(slug__in=SLUGS):
            article.is_published = True
            article.save()
        for slug in SLUGS:
            key, language = slug.rsplit("-", 1)
            response = self.client.get(f"/{language}/articles/{slug}/")
            self.assertNotContains(response, "**")
            self.assertContains(response, "<strong>")
            for other in ("fa", "de", "en"):
                self.assertContains(response, f"/{other}/articles/{key}-{other}/")
