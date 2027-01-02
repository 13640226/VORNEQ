"""All conversation queries. Every function requires the owner.

There is deliberately no function that loads a conversation by ID alone:
foreign or unknown IDs are indistinguishable (ConversationNotFound -> HTTP 404).
"""
from __future__ import annotations

from django.db import models
from django.db.models import F, Q, Value
from django.db.models.functions import Cast
import uuid

from apps.ai_core.models import AIConversation, AIMessage, AIConversationAttachment

MAX_PAGE = 100


class ConversationNotFound(Exception):
    pass


def _owned(owner):
    if owner is None or not getattr(owner, "is_authenticated", False) or not owner.pk:
        raise ConversationNotFound("no authenticated owner")
    return AIConversation.objects.filter(owner_id=owner.pk)


def list_conversations(owner, *, archived=False, trash=False, query="", limit=50, offset=0):
    qs = _owned(owner)
    if trash:
        qs = qs.filter(deleted_at__isnull=False)
    else:
        qs = qs.filter(deleted_at__isnull=True, archived_at__isnull=not archived)
    query = (query or "").strip()[:100]
    if query:
        matching = AIMessage.objects.filter(conversation__owner_id=owner.pk,
                                            content__icontains=query).values("conversation_id")
        qs = qs.filter(Q(title__icontains=query) | Q(id__in=matching))
    limit = max(1, min(int(limit), MAX_PAGE))
    offset = max(0, int(offset))
    return list(qs.order_by("-last_message_at", "-created_at")[offset:offset + limit])


def get_conversation(owner, conversation_id, *, include_deleted=False, for_update=False):
    qs = _owned(owner)
    if not include_deleted:
        qs = qs.filter(deleted_at__isnull=True)
    if for_update:
        qs = qs.select_for_update()
    try:
        return qs.get(pk=conversation_id)
    except (AIConversation.DoesNotExist, ValueError, TypeError) as exc:
        raise ConversationNotFound("conversation not found") from exc


def owned_conversations(owner):
    """The owner's conversations outside the trash, archived ones included."""
    return _owned(owner).filter(deleted_at__isnull=True)


def owned_messages(owner, conversation_ids):
    """Messages of the owner's conversations outside the trash, in reading order."""
    return AIMessage.objects.filter(
        conversation__in=owned_conversations(owner).filter(pk__in=conversation_ids),
    ).order_by("conversation_id", "sequence")


def owned_attachment_counts(owner, conversation_ids):
    """{id: number of attached files} of the same conversations."""
    return dict(AIConversationAttachment.objects.filter(
        conversation__in=owned_conversations(owner).filter(pk__in=conversation_ids),
    ).values_list("conversation_id").annotate(models.Count("pk")).order_by())


def owned_titles(owner, conversation_ids):
    """{id as text: title} of the owner's conversations outside the trash."""
    return {str(pk): title for pk, title in
            owned_conversations(owner).filter(pk__in=conversation_ids).values_list("pk", "title")}


def list_messages(owner, conversation_id, *, after_sequence=0, limit=MAX_PAGE, include_deleted=False):
    conversation = get_conversation(owner, conversation_id, include_deleted=include_deleted)
    limit = max(1, min(int(limit), 1000))
    return conversation, list(conversation.messages.filter(sequence__gt=max(0, int(after_sequence)))
                              .order_by("sequence")[:limit])


def count_live(owner):
    return _owned(owner).count()


def export_rows(owner, conversation_id, *, include_feedback, max_data_rows):
    """One owner-scoped SQL statement and one MVCC snapshot.

    Return at most the header, max_data_rows and one overflow sentinel row.
    The caller must refuse rather than emit any partial export.

    The UNION branches are independent (no message x attachment multiplication).
    Explicitly typed nulls keep PostgreSQL and SQLite union column types aligned.
    The existing list/detail and intake admission limits remain unchanged.
    """
    owned = _owned(owner)
    try:
        conversation_id = uuid.UUID(str(conversation_id))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ConversationNotFound("conversation not found") from exc
    owned = owned.filter(pk=conversation_id)
    fields = {
        "x_kind": models.IntegerField(),
        "x_id": models.UUIDField(),
        "x_created": models.DateTimeField(),
        "x_title": models.CharField(max_length=120),
        "x_language": models.CharField(max_length=2),
        "x_selected_model": models.CharField(max_length=100),
        "x_sequence": models.IntegerField(),
        "x_role": models.CharField(max_length=10),
        "x_content": models.TextField(),
        "x_status": models.CharField(max_length=24),
        "x_error_code": models.CharField(max_length=40),
        "x_payload": models.JSONField(),
        "x_request_id": models.UUIDField(),
        "x_model": models.CharField(max_length=100),
        "x_http_status": models.IntegerField(),
        "x_finalized_at": models.DateTimeField(),
        "x_rating": models.CharField(max_length=7),
        "x_filename": models.CharField(max_length=160),
        "x_mime_type": models.CharField(max_length=120),
        "x_byte_size": models.IntegerField(),
        "x_sha256": models.CharField(max_length=64),
        "x_extraction_kind": models.CharField(max_length=20),
    }

    def project(qs, kind, mapping):
        expressions = {
            name: (Value(kind, output_field=field) if name == "x_kind"
                   else F(mapping[name]) if name in mapping
                   else Cast(Value(None), output_field=field))
            for name, field in fields.items()
        }
        return qs.order_by().annotate(**expressions).values(*fields)

    conversations = project(owned, 0, {
        "x_id": "id", "x_created": "created_at", "x_title": "title",
        "x_language": "language", "x_selected_model": "selected_model",
    })
    messages = project(AIMessage.objects.filter(conversation_id__in=owned.values("pk")), 1, {
        "x_id": "id", "x_created": "created_at", "x_sequence": "sequence",
        "x_role": "role", "x_content": "content", "x_status": "status",
        "x_error_code": "error_code", "x_payload": "citations",
        "x_request_id": "request_id", "x_model": "model",
        "x_http_status": "http_status", "x_finalized_at": "finalized_at",
        **({"x_rating": "feedback__rating"} if include_feedback else {}),
    })
    attachments = project(AIConversationAttachment.objects.filter(
        conversation_id__in=owned.values("pk")), 2, {
        "x_id": "id", "x_created": "created_at", "x_filename": "filename",
        "x_mime_type": "mime_type", "x_byte_size": "byte_size",
        "x_sha256": "sha256", "x_extraction_kind": "extraction_kind",
        "x_payload": "sections",
    })
    rows = conversations.union(messages, attachments, all=True).order_by(
        "x_kind", "x_sequence", "x_created", "x_id")
    # A SQL result bound limits transferred rows, not planner work or sort memory.
    yield from rows[:max_data_rows + 2].iterator(chunk_size=128)
