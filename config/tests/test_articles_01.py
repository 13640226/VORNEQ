"""ARTICLES-01: article page, language versions, search links and sitemap."""
from xml.etree import ElementTree

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.utils.translation import override

from apps.content.admin import ArticleForm
from apps.content.models import Article, Category
from apps.content.rendering import render_article
from apps.search.services import ArticleAdapter


class RenderingTests(SimpleTestCase):
    def test_supported_blocks(self):
        html = render_article(
            "Intro **bold**\nsame paragraph\n\n## Head\n### Sub\n- one\n- two\n\n| A | B |\n| --- | --- |\n| 1 | 2 |")
        self.assertIn("<p>Intro <strong>bold</strong> same paragraph</p>", html)
        self.assertIn("<h2>Head</h2>", html)
        self.assertIn("<h3>Sub</h3>", html)
        self.assertIn("<ul><li>one</li><li>two</li></ul>", html)
        self.assertIn('<th scope="col">A</th>', html)
        self.assertIn("<tr><td>1</td><td>2</td></tr>", html)

    def test_html_is_never_passed_through(self):
        html = render_article('<script>x</script> **<b>** [<i>](https://a.example/"onclick="x)\n\n## <img src=x>\n| <u> |')
        for tag in ("<script", "<b>", "<i>", "<img", "<u>", '"onclick'):
            self.assertNotIn(tag, html)

    def test_only_safe_links(self):
        self.assertIn('<a href="https://a.example/x">t</a>', render_article("[t](https://a.example/x)"))
        self.assertIn('<a href="/de/search/">t</a>', render_article("[t](/de/search/)"))
        for bad in ("javascript:alert", "//evil.example", "http://a.example", "/\\evil.example", "data:x"):
            self.assertNotIn("<a ", render_article(f"[t]({bad})"), bad)


class ArticlePageTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(name="Guide")

    def article(self, slug, language="", key="", published=True, **values):
        metadata = {name: value for name, value in (("language", language), ("translation_key", key)) if value}
        return Article.objects.create(**{
            "title": f"T-{slug}", "slug": slug, "summary": f"S-{slug}", "content": f"C-{slug} VORNEQ",
            "category": self.category, "is_published": published, "editorial_metadata": metadata, **values})

    def group(self):
        return [self.article(f"what-{code}", code, "what") for code in ("fa", "de", "en")]

    def test_page_shows_the_article_with_its_versions(self):
        self.group()
        response = self.client.get("/de/articles/what-de/")
        self.assertContains(response, "C-what-de")
        self.assertContains(response, '<link rel="canonical" href="http://testserver/de/articles/what-de/">')
        for code in ("fa", "de", "en"):
            self.assertContains(response, f'hreflang="{code}" href="http://testserver/{code}/articles/what-{code}/"')
        self.assertContains(self.client.get("/fa/articles/what-fa/"), 'lang="fa" dir="rtl"')

    def test_other_language_leads_to_the_matching_version(self):
        self.group()
        self.assertRedirects(self.client.get("/fa/articles/what-de/"), "/fa/articles/what-fa/")

    def test_missing_translation_shows_the_original_with_a_note(self):
        self.article("only-de", "de", "only")
        response = self.client.get("/fa/articles/only-de/")
        self.assertContains(response, 'lang="de" dir="ltr"')
        self.assertContains(response, 'class="article-page__note"')
        self.assertContains(response, 'href="http://testserver/de/articles/only-de/"')

    def test_article_without_language_works(self):
        self.article("plain")
        response = self.client.get("/en/articles/plain/")
        self.assertContains(response, "C-plain")
        self.assertNotContains(response, "article-page__note")

    def test_draft_and_benchmark_articles_stay_hidden(self):
        self.article("draft", published=False)
        seed = self.article("seed")
        seed.editorial_metadata = {"benchmark_seed": True}
        seed.save()
        for slug in ("draft", "seed", "missing"):
            self.assertEqual(self.client.get(f"/en/articles/{slug}/").status_code, 404, slug)

    def test_unpublished_version_is_not_linked(self):
        self.article("a-de", "de", "a")
        self.article("a-fa", "fa", "a", published=False)
        self.assertNotContains(self.client.get("/de/articles/a-de/"), "a-fa")
        self.assertEqual(self.client.get("/fa/articles/a-de/").status_code, 200)

    def test_only_editors_preview_a_draft(self):
        self.article("draft", published=False)
        users = get_user_model().objects
        self.client.force_login(users.create_user("reader"))
        self.assertEqual(self.client.get("/en/articles/draft/").status_code, 404)
        self.client.force_login(users.create_superuser("editor"))
        response = self.client.get("/en/articles/draft/")
        self.assertContains(response, "noindex,nofollow")
        self.assertNotContains(response, 'rel="canonical"')
        self.assertEqual(response["Cache-Control"], "private, no-store")

    def found(self, language, query=""):
        with override(language):
            adapter = ArticleAdapter()
            return {(a.slug, adapter.serialize(a, language=language).url) for a in adapter.get_queryset(query, {})}

    def test_search_shows_one_entry_in_the_readers_language(self):
        self.group()
        self.article("only-de", "de", "only")
        self.article("plain")
        self.assertEqual(self.found("fa", "VORNEQ"), {
            ("what-fa", "/fa/articles/what-fa/"), ("only-de", "/fa/articles/only-de/"),
            ("plain", "/fa/articles/plain/")})

    def test_a_match_in_another_language_is_still_found(self):
        self.group()
        self.assertEqual(self.found("fa", "C-what-de"), {("what-de", "/fa/articles/what-de/")})

    def test_search_page_links_the_article(self):
        self.article("plain")
        self.assertContains(self.client.get("/en/search/?q=T-plain"), 'href="/en/articles/plain/"')

    def test_sitemap_is_valid_and_lists_published_articles(self):
        self.group()
        self.article("draft", published=False)
        root = ElementTree.fromstring(self.client.get("/sitemap.xml").content)
        self.assertEqual((root.text or "").strip(), "")
        places = {node.text for node in root.iter("{http://www.sitemaps.org/schemas/sitemap/0.9}loc")}
        self.assertIn("http://testserver/fa/articles/what-fa/", places)
        self.assertIn("http://testserver/de/", places)
        self.assertFalse([place for place in places if "draft" in place])

    def test_robots_has_real_lines(self):
        self.assertEqual(self.client.get("/robots.txt").content.decode().splitlines(),
                         ["User-agent: *", "Allow: /", "Sitemap: http://testserver/sitemap.xml"])

    def form(self, instance=None, **values):
        return ArticleForm({"title": "N", "slug": "n", "summary": "s", "content": "c",
                            "category": self.category.pk, **values}, instance=instance)

    def test_admin_form_stores_language_and_keeps_other_metadata(self):
        article = self.article("n")
        article.editorial_metadata = {"index": 1}
        article.save()
        form = self.form(article, language="de", translation_key="what")
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().editorial_metadata, {"index": 1, "language": "de", "translation_key": "what"})

    def test_admin_form_refuses_a_second_version_and_a_group_without_language(self):
        self.group()
        self.assertIn("language", self.form(language="de", translation_key="what").errors)
        self.assertIn("language", self.form(translation_key="what").errors)
        self.assertFalse(self.form(language="de", translation_key="new").errors)

    def test_admin_pages_open(self):
        article = self.group()[0]
        self.client.force_login(get_user_model().objects.create_superuser("editor"))
        self.assertContains(self.client.get(f"/en/admin/content/article/{article.pk}/change/"),
                            'href="/en/articles/what-fa/"')
        self.assertEqual(self.client.get("/en/admin/content/article/").status_code, 200)
