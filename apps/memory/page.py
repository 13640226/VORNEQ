"""MEMORY-02: page to view and control one's own saved notes (/memory/).

The page contains no note content. The browser loads and changes notes only through
the owner-bound JSON API (apps.memory.views), which enforces consent, limits, rate
limits and CSRF. VORNEQ_MEMORY_ENABLED off: 404, and no navigation link.
"""
from django.contrib.auth.decorators import login_required
from django.http import Http404
from django.shortcuts import render
from django.utils.translation import get_language
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from . import flags
from .context import ITEM_LIMIT, PINNED_ITEMS
from .page_strings import page_labels
from .retrieval import PINNED_IMPORTANCE

DEFAULT_IMPORTANCE = 5
PAGE_SIZE = 20


@never_cache
@require_GET
def memory_page(request):
    if not flags.enabled():
        raise Http404("memory disabled")
    return _page(request)


@login_required
def _page(request):
    labels = page_labels(get_language(), always=PINNED_ITEMS, days=flags.limit("trash_days"))
    response = render(request, "memory/memory.html", {
        "labels": labels,
        "script_labels": labels["script"],
        "used_in_chat": flags.context_enabled(),
        "note_limit": ITEM_LIMIT,
        "always_importance": PINNED_IMPORTANCE,
        "default_importance": DEFAULT_IMPORTANCE,
        "page_size": PAGE_SIZE,
    })
    response["X-Robots-Tag"] = "noindex, nofollow"
    return response
