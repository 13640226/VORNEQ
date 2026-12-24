"""PRIVACY-01: legal notice and privacy policy, kept as articles with fixed translation groups.

The texts live in the database, never with real contact details in this public
repository. A page and its links exist only once an editor has published the text.
"""
import re

from django.core.cache import cache

from apps.content.languages import _keyed, versions_of
from apps.content.models import Article

LEGAL_KEYS = ("impressum", "datenschutz")
LINKS_CACHE_KEY = "content:legal-links:v1"
LINKS_CACHE_SECONDS = 60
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


def published_legal_keys():
    """Keys with a published text, cached briefly because every page asks for them."""
    try:
        keys = cache.get(LINKS_CACHE_KEY)
    except Exception:  # noqa: BLE001 - an unavailable cache must not hide legal links
        keys = None
    if keys is None:
        found = set(legal_articles(Article.objects.filter(is_published=True)).values_list("_translation_key", flat=True))
        keys = [key for key in LEGAL_KEYS if key in found]
        try:
            cache.set(LINKS_CACHE_KEY, keys, LINKS_CACHE_SECONDS)
        except Exception:  # noqa: BLE001
            pass
    return keys


def forget_links():
    try:
        cache.delete(LINKS_CACHE_KEY)
    except Exception:  # noqa: BLE001
        pass
