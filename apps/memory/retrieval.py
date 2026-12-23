"""Deterministic lexical retrieval (portable: SQLite and PostgreSQL).

Candidates: owner-bound, live (not trashed, not expired), user scope plus - only
when an owned conversation is given - that conversation's scope; any query token
contained in the normalized ``search_text``. Ranking (fully deterministic):
whole-token matches, then partial matches, then importance, then recency, then
id. No embeddings and no semantic claims.

A preference such as "answer briefly" shares no word with the questions it is
meant for. ``pinned_records`` therefore returns records with an importance of at
least ``PINNED_IMPORTANCE`` without any query match.
"""
from django.db.models import Q
from django.utils import timezone

from . import normalize
from .models import MemoryRecord

CANDIDATE_LIMIT = 500
MAX_RESULTS = 20
PINNED_IMPORTANCE = 8


def _visible(owner_pk, conversation):
    """Live records of the owner: user scope plus this owned conversation's scope."""
    scope = Q(scope=MemoryRecord.SCOPE_USER)
    if conversation is not None:
        if conversation.owner_id != owner_pk:
            return None
        scope |= Q(scope=MemoryRecord.SCOPE_CONVERSATION, conversation_id=conversation.pk)
    return (MemoryRecord.objects.filter(owner_id=owner_pk, deleted_at__isnull=True)
            .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now()))
            .filter(scope))


def pinned_records(owner_pk, *, conversation=None, limit=3):
    visible = _visible(owner_pk, conversation)
    if visible is None:
        return []
    return list(visible.filter(importance__gte=PINNED_IMPORTANCE)
                .order_by("-importance", "-updated_at", "id")[:max(1, min(int(limit), MAX_RESULTS))])


def search_records(owner_pk, query, *, conversation=None, limit=10):
    terms = normalize.query_tokens(query)
    if not terms:
        return []
    limit = max(1, min(int(limit), MAX_RESULTS))
    visible = _visible(owner_pk, conversation)
    if visible is None:
        return []
    match = Q()
    for term in terms:
        match |= Q(search_text__contains=term)
    rows = list(visible.filter(match)
                .order_by("-updated_at", "id")[:CANDIDATE_LIMIT])

    def rank(record):
        whole = sum(1 for t in terms if f" {t} " in record.search_text)
        partial = sum(1 for t in terms if t in record.search_text)
        return (-whole, -partial, -record.importance, -record.updated_at.timestamp(), str(record.id))

    rows.sort(key=rank)
    return rows[:limit]
