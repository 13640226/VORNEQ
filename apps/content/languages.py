"""ARTICLES-01: language versions of articles, kept in ``editorial_metadata``.

``language`` is one of ``settings.LANGUAGES``; versions of the same article share
one ``translation_key``. Both are optional, so existing articles stay valid and no
database change is needed.
"""
from django.conf import settings
from django.db.models import Q, TextField
from django.db.models.fields.json import KeyTextTransform
from django.db.models.functions import Cast

RTL = {"fa"}


def language_of(article):
    code = (article.editorial_metadata or {}).get("language")
    return code if code in dict(settings.LANGUAGES) else ""


def translation_key_of(article):
    key = (article.editorial_metadata or {}).get("translation_key")
    return key if isinstance(key, str) else ""


def _text(key):
    # The cast makes comparisons plain text; without it SQLite parses the value as JSON.
    return Cast(KeyTextTransform(key, "editorial_metadata"), TextField())


def _keyed(queryset):
    return queryset.annotate(
        _language=_text("language"),
        _translation_key=_text("translation_key"),
    )


def versions_of(article, queryset):
    """``{language: article}`` for the versions in ``queryset``, always with the article itself."""
    versions, key = {}, translation_key_of(article)
    if key:
        for item in _keyed(queryset).filter(_translation_key=key).order_by("created_at", "pk"):
            if language_of(item):
                versions.setdefault(language_of(item), item)
    if language_of(article):
        versions[language_of(article)] = article
    return versions


def prefer_language(queryset, language):
    """Hide a version when ``queryset`` also holds the same article in ``language``."""
    here = _keyed(queryset).filter(_language=language).exclude(
        Q(_translation_key__isnull=True) | Q(_translation_key=""))
    # Hidden rows are named by primary key: excluding on a missing JSON key would
    # also drop articles without any language.
    hidden = _keyed(queryset).filter(
        _translation_key__in=here.order_by().values("_translation_key"),
    ).exclude(_language=language)
    return queryset.exclude(pk__in=hidden.order_by().values("pk"))
