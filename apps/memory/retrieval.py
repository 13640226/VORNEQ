"""Deterministic lexical retrieval (portable: SQLite and PostgreSQL).

Candidates: owner-bound, live (not trashed, not expired), user scope plus - only
when an owned conversation is given - that conversation's scope; any query token
contained in the normalized ``search_text``. Ranking (fully deterministic):
whole-token matches, then partial matches, then importance, then recency, then
id. No embeddings and no semantic claims.
"""
from django.db.models import Q
from django.utils import timezone

from . import normalize
from .models import MemoryRecord

CANDIDATE_LIMIT = 500
MAX_RESULTS = 20


def search_records(owner_pk, query, *, conversation=None, limit=10):
    terms = normalize.query_tokens(query)
    if not terms:
        return []
    limit = max(1, min(int(limit), MAX_RESULTS))
    now = timezone.now()
    scope = Q(scope=MemoryRecord.SCOPE_USER)
    if conversation is not None:
        if conversation.owner_id != owner_pk:
            return []
        scope |= Q(scope=MemoryRecord.SCOPE_CONVERSATION, conversation_id=conversation.pk)
    match = Q()
    for term in terms:
        match |= Q(search_text__contains=term)
    rows = list(MemoryRecord.objects.filter(owner_id=owner_pk, deleted_at__isnull=True)
                .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
                .filter(scope).filter(match)
                .order_by("-updated_at", "id")[:CANDIDATE_LIMIT])

    def rank(record):
        whole = sum(1 for t in terms if f" {t} " in record.search_text)
        partial = sum(1 for t in terms if t in record.search_text)
        return (-whole, -partial, -record.importance, -record.updated_at.timestamp(), str(record.id))

    rows.sort(key=rank)
    return rows[:limit]
