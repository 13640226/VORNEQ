"""SEARCH-01: on request, look the search words up in Wikipedia.

Runs only when a visitor presses the button, never with an ordinary search. The server asks
the same fixed hosts as the chat; the visitor's name, session and address are not passed on.
No model is called and nothing is stored except the public result, briefly, in the cache.
"""
from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime, timezone

from django.conf import settings
from django.core.cache import cache

from apps.ai_core.retrieval_registry import default_retriever
from apps.ai_core.sanitization import UnsafePrompt, screen_and_redact
from apps.ai_core.web_retrieval import RetrievalError, RetrievalRateLimited, clean_text

_log = logging.getLogger(__name__)

MAX_ITEMS = 3
MAX_DESCRIPTION = 220
CACHE_SECONDS = 600
# One shared limit: no visitor is counted or recognised. Wikimedia allows this server about
# 200 requests per minute; the chat must always keep most of them.
PER_MINUTE = 40
_PERSIAN = re.compile(r"[\u0600-\u06FF]")
_NO_ARTICLE = re.compile(r"(?i)^(liste\b|lists? of\b|فهرست\s)|\((begriffsklärung|disambiguation|ابهام[\u200c\s]?زدایی)\)")


def enabled() -> bool:
    return getattr(settings, "VORNEQ_SEARCH_PUBLIC_SOURCES_ENABLED", False) is True


def query_language(query: str, page_language: str) -> str:
    if _PERSIAN.search(query):
        return "fa"
    code = (page_language or "")[:2]
    return code if code in ("de", "en") else "en"


def _within_limit() -> bool:
    minute = datetime.now(timezone.utc).strftime("%Y%m%d%H%M")
    key = f"search-public:minute:{minute}"
    cache.add(key, 0, timeout=80)
    return cache.incr(key) <= PER_MINUTE


def lookup(query: str, page_language: str) -> tuple[str, list[dict]]:
    """``(outcome, items)``: found | none | personal | busy | unavailable. Never raises."""
    from apps.ai_core.sources_first import subject
    query = " ".join(str(query).split())[:200]
    if not enabled() or not query:
        return "unavailable", []
    language = query_language(query, page_language)
    try:
        # The whole text, before keywords are cut out of it.
        if "[REDACTED_" in screen_and_redact(query, limit=1000):
            return "personal", []
    except UnsafePrompt:
        return "none", []
    key = "search-public:" + hashlib.sha256(f"{language}\n{query.casefold()}".encode()).hexdigest()
    try:
        items = cache.get(key)
        if items is None:
            if not _within_limit():
                return "busy", []
            found = default_retriever().search(subject(query, language), language, limit=MAX_ITEMS)
            items = [_item(evidence, language) for evidence in found if not _NO_ARTICLE.search(evidence.title)]
            cache.set(key, items, timeout=CACHE_SECONDS)
    except RetrievalRateLimited:
        return "busy", []
    except (RetrievalError, ValueError):
        return "unavailable", []
    except Exception:  # cache down: fail closed, the normal search stays usable
        _log.warning("search_public_sources outcome=backend_error")
        return "unavailable", []
    return ("found", items) if items else ("none", [])


def _item(evidence, language):
    text = clean_text(evidence.excerpt, MAX_DESCRIPTION)
    return {"title": evidence.title, "url": evidence.url, "publisher": evidence.publisher, "language": language,
            "direction": "rtl" if language == "fa" else "ltr",
            "description": text + (" …" if len(text) < len(evidence.excerpt) else "")}
