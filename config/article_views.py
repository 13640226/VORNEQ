"""ARTICLES-01: public page of one article, with its language versions."""
from django.conf import settings
from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.translation import get_language, override
from django.views.decorators.http import require_safe

from apps.content.languages import RTL, language_of, versions_of
from apps.content.legal import find_legal
from apps.content.models import Article
from apps.content.rendering import render_article
from apps.core.benchmark_visibility import public_articles


def article_path(article, language=None):
    """Address of an article, by default in its own language."""
    with override(language or language_of(article) or settings.LANGUAGE_CODE):
        return reverse("article_detail", args=[article.slug])


def published_articles():
    return public_articles(Article.objects.filter(is_published=True))


@require_safe
def article_detail(request, slug):
    published = published_articles().select_related("category")
    article, draft = published.filter(slug=slug).first(), False
    if article is None and request.user.is_staff and request.user.has_perm("content.view_article"):
        # Editors read a draft on the real page before it is published.
        article = Article.objects.filter(slug=slug, is_published=False).select_related("category").first()
        draft = article is not None
    if article is None:
        raise Http404("article not found")

    language, own = get_language(), language_of(article)
    versions = versions_of(article, published)
    if not draft and own != language and language in versions:
        return redirect(article_path(versions[language], language))

    names = dict(settings.LANGUAGES)
    links = [{"code": code, "name": names[code], "path": article_path(versions[code], code),
              "current": code == own} for code in names if code in versions]
    from apps.ai_core.presentation import navigation_context
    response = render(request, "articles/detail.html", {
        **navigation_context(request),
        "article": article,
        "article_html": render_article(article.content),
        "article_language": own,
        "article_direction": "rtl" if (own or language) in RTL else "ltr",
        "other_language": names[own] if own and own != language else "",
        "versions": links,
        "canonical": request.build_absolute_uri(article_path(article)),
        "alternates": [{**link, "url": request.build_absolute_uri(link["path"])} for link in links],
        "draft": draft,
    })
    if draft:
        response["Cache-Control"] = "private, no-store"
    return response


@require_safe
def legal_page(request, key):
    """Stable address of a legal text; it leads to the published article."""
    article = find_legal(key, published_articles(), get_language())
    if article is None and request.user.is_staff and request.user.has_perm("content.view_article"):
        article = find_legal(key, Article.objects.all(), get_language())
    if article is None:
        raise Http404("legal text not published")
    return redirect(article_path(article, get_language()))
