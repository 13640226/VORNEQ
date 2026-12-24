"""PRIVACY-01: legal notice and privacy policy, kept as articles with fixed translation groups.

The texts live in the database, never with real contact details in this public
repository. A page opens only once an editor has published the text; the links on
all pages are switched on separately with VORNEQ_LEGAL_LINKS_ENABLED.
"""
import re

from django.conf import settings
from django.urls import reverse
from django.utils.translation import gettext

from apps.content.languages import _keyed, versions_of
from apps.content.models import Article

LEGAL_KEYS = ("impressum", "datenschutz")
# [open point] is a placeholder, [text](address) is a link.
_PLACEHOLDER = re.compile(r"\[[^\[\]\n]+\](?!\()")


def placeholders(*texts):
    return [match for text in texts for match in _PLACEHOLDER.findall(text or "")]


def legal_articles(queryset):
    return _keyed(queryset).filter(_translation_key__in=LEGAL_KEYS)


def without_legal(queryset):
    """Legal texts have their own links and are not search or discover entries."""
    return queryset.exclude(pk__in=legal_articles(Article.objects.all()).order_by().values("pk"))


def find_legal(key, queryset, language):
    """The version in ``language``, else German (the binding text), else any."""
    versions = versions_of(Article(editorial_metadata={"translation_key": key}), queryset)
    return versions.get(language) or versions.get("de") or next(iter(versions.values()), None)


def legal_links():
    """Links shown on every page; a setting decides, so rendering needs no query."""
    if not settings.VORNEQ_LEGAL_LINKS_ENABLED:
        return []
    names = {"impressum": gettext("Legal notice"), "datenschutz": gettext("Privacy policy")}
    return [{"key": key, "name": names[key], "url": reverse("legal_page", args=[key])} for key in LEGAL_KEYS]
