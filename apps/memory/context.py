"""Memory -> chat context adapter (MEMORY-01).

Returns bounded, untrusted data items for ONE chat turn, or an empty tuple.
The items are data for the request payload (like ``prior_turns``), never
system/developer instructions. They grant nothing: tool calls, network access,
provider/model selection, budgets and authorization stay server-side decisions
that never read memory content. No absolute protection against model-level
prompt injection is claimed.

Flag OFF => returns () WITHOUT any database query (no table access at all).
NOTE (MEMORY-01 scope): this adapter is not yet wired into the chat pipeline;
wiring, input-token reservation and the end-to-end chat tests follow in a
separate PR (see docs/ai/MEMORY_01_DESIGN.md).
"""
from apps.ai_core.sanitization import UnsafePrompt, screen_and_redact

from . import flags, retrieval
from .models import MemoryConsent

DEFAULT_MAX_CHARS = 1500
DEFAULT_MAX_ITEMS = 5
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
    items, used = [], 0
    for record in retrieval.search_records(actor.pk, question, conversation=conversation, limit=max_items):
        try:
            text = screen_and_redact(record.content[:ITEM_LIMIT], limit=ITEM_LIMIT)
        except UnsafePrompt:
            continue
        if not text:
            continue
        if used + len(text) > max_chars:
            break
        items.append({"type": "untrusted_user_memory", "scope": record.scope, "content": text})
        used += len(text)
    return tuple(items)
