"""Memory -> chat context adapter (MEMORY-01, wired into the chat by MEMORY-01B).

Returns bounded, untrusted data items for ONE chat turn, or an empty tuple.
The items are data for the request payload (like ``prior_turns``), never
system/developer instructions. They grant nothing: tool calls, network access,
provider/model selection, budgets and authorization stay server-side decisions
that never read memory content. No absolute protection against model-level
prompt injection is claimed.

Flag OFF => returns () WITHOUT any database query (no table access at all).
Selection: up to ``PINNED_ITEMS`` important records first (preferences rarely
share a word with the question), then lexical matches. At most ``ITEM_LIMIT``
characters of a record are used; an item that is unsafe or does not fit into the
remaining space is skipped.

Caller: apps.ai_core.conversations.context.request_turns.
"""
from apps.ai_core.sanitization import UnsafePrompt, screen_and_redact

from . import flags, retrieval
from .models import MemoryConsent

DEFAULT_MAX_CHARS = 1500
DEFAULT_MAX_ITEMS = 5
PINNED_ITEMS = 3
ITEM_LIMIT = 1000


def memory_context(actor, conversation, question, *, max_chars=DEFAULT_MAX_CHARS, max_items=DEFAULT_MAX_ITEMS):
    if not flags.context_enabled():
        return ()
    if (actor is None or not getattr(actor, "is_authenticated", False) or not getattr(actor, "is_active", False)
            or conversation is None or conversation.owner_id != actor.pk or conversation.deleted_at is not None):
        return ()
    if type(max_chars) is not int or type(max_items) is not int or max_chars <= 0 or max_items <= 0:
        return ()
    consent = MemoryConsent.objects.filter(user_id=actor.pk).first()
    if consent is None or not consent.is_valid_grant:
        return ()
    items, used, seen = [], 0, set()
    records = (retrieval.pinned_records(actor.pk, conversation=conversation, limit=PINNED_ITEMS)
               + retrieval.search_records(actor.pk, question, conversation=conversation,
                                          limit=max_items + PINNED_ITEMS))
    for record in records:
        if len(items) >= max_items:
            break
        if record.pk in seen:
            continue
        seen.add(record.pk)
        try:
            # Screen the whole record first: a cut could hide a secret from the filter.
            text = screen_and_redact(record.content, limit=len(record.content))[:ITEM_LIMIT]
        except UnsafePrompt:
            continue
        if not text:
            continue
        if used + len(text) > max_chars:
            continue
        items.append({"type": "untrusted_user_memory", "scope": record.scope, "content": text})
        used += len(text)
    return tuple(items)
