"""MEMORY-01 service layer. Every query is owner-bound from the start.

Concurrency policy (one rule for every quota/consent path): each write runs in
one transaction that first locks the owner's MemoryConsent row
(SELECT ... FOR UPDATE on PostgreSQL). Quota, deduplication and consent
decisions are therefore serialized per owner. SQLite has no row locks; it
serializes writers on the whole database and reports conflicts as
OperationalError, which is retried a bounded number of times and otherwise
surfaces as MemoryBusy (HTTP 503) - never as a double write or a quota bypass.

Management (list/get/update metadata/delete/export) of one's OWN data stays
available after consent revocation. Creation, content changes, search and chat
context require a valid consent grant.
"""
from datetime import timedelta
import time

from django.db import IntegrityError, OperationalError, transaction
from django.db.models import Count, Q, Sum
from django.utils import timezone

from apps.ai_core.conversations import repository as conversations
from apps.ai_core.conversations.repository import ConversationNotFound

from . import audit, flags, normalize, policy, retrieval
from .models import MemoryConsent, MemoryRecord
from .policy import InvalidInput, MemoryServiceError

LOCK_ATTEMPTS = 3
EDITABLE = {"content", "tags", "importance"}


class MemoryNotFound(MemoryServiceError):
    code = "not_found"


class ConsentRequired(MemoryServiceError):
    code = "consent_required"


class DuplicateMemory(MemoryServiceError):
    code = "duplicate_memory"


class QuotaExceeded(MemoryServiceError):
    code = "quota_exceeded"


class RetrievalDisabled(MemoryServiceError):
    code = "retrieval_disabled"


class MemoryBusy(MemoryServiceError):
    code = "memory_busy"


def _pk(actor):
    if (actor is None or not getattr(actor, "is_authenticated", False)
            or not getattr(actor, "is_active", False) or not actor.pk):
        raise MemoryNotFound()
    return actor.pk


def _owned(owner_pk):
    return MemoryRecord.objects.filter(owner_id=owner_pk)


def _live(qs, now=None):
    now = now or timezone.now()
    return qs.filter(deleted_at__isnull=True).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))


def _retrying(work):
    for attempt in range(LOCK_ATTEMPTS):
        try:
            return work()
        except OperationalError as exc:
            if attempt == LOCK_ATTEMPTS - 1:
                raise MemoryBusy() from exc
            time.sleep(0.05 * (attempt + 1))
    raise MemoryBusy()


def _lock_consent(owner_pk):
    """Per-owner serialization point. Must run inside transaction.atomic()."""
    MemoryConsent.objects.get_or_create(user_id=owner_pk)
    return MemoryConsent.objects.select_for_update().get(user_id=owner_pk)


def _conversation(actor, conversation_id):
    try:
        return conversations.get_conversation(actor, conversation_id)
    except ConversationNotFound as exc:
        raise MemoryNotFound() from exc


def _purge_expired_locked(owner_pk, now):
    expired = _owned(owner_pk).filter(expires_at__isnull=False, expires_at__lte=now)
    count = expired.count()
    if count:
        expired.delete()
        audit.record("memory.records.purged", actor=audit.user_ref(owner_pk), target=audit.user_ref(owner_pk),
                     reason="EXPIRED", row_count=count)


def _check_quota(owner_pk, *, add_records, add_bytes):
    # Trashed rows still hold real content and therefore still count.
    usage = _owned(owner_pk).aggregate(n=Count("id"), b=Sum("stored_bytes"))
    if usage["n"] + add_records > flags.limit("max_records"):
        raise QuotaExceeded()
    if (usage["b"] or 0) + add_bytes > flags.limit("max_total_bytes"):
        raise QuotaExceeded()


def _duplicate(owner_pk, scope, conversation_id, digest, *, exclude=None):
    qs = _owned(owner_pk).filter(deleted_at__isnull=True, scope=scope, content_hash=digest,
                                 conversation_id=conversation_id)
    if exclude is not None:
        qs = qs.exclude(pk=exclude)
    return qs.exists()


def _save_guarded(record, owner_pk, **save_kwargs):
    """Insert/update in a savepoint; a unique violation is re-checked, not string-matched."""
    try:
        with transaction.atomic():
            record.save(**save_kwargs)
    except IntegrityError:
        if _duplicate(owner_pk, record.scope, record.conversation_id, record.content_hash,
                      exclude=None if save_kwargs.get("force_insert") else record.pk):
            raise DuplicateMemory()
        raise


def create_memory(actor, *, content, scope="user", conversation_id=None, tags=None, importance=5,
                  retention_days=None, source_ref=""):
    owner_pk = _pk(actor)
    scope = policy.scope(scope)
    clean, size = policy.content(content)
    tag_list = policy.tags(tags)
    importance = policy.importance(importance)
    days = policy.retention_days(retention_days)
    ref = policy.source_ref(source_ref)
    if scope == MemoryRecord.SCOPE_CONVERSATION and conversation_id is None:
        raise InvalidInput("conversation_required")
    if scope == MemoryRecord.SCOPE_USER and conversation_id is not None:
        raise InvalidInput("invalid_scope")
    digest = policy.content_hash(clean)
    charged = policy.stored_bytes(size, tag_list, ref)

    def work():
        with transaction.atomic():
            consent = _lock_consent(owner_pk)
            if not consent.is_valid_grant:
                raise ConsentRequired()
            conversation = _conversation(actor, conversation_id) if conversation_id is not None else None
            now = timezone.now()
            _purge_expired_locked(owner_pk, now)
            _check_quota(owner_pk, add_records=1, add_bytes=charged)
            conv_pk = conversation.pk if conversation else None
            if _duplicate(owner_pk, scope, conv_pk, digest):
                raise DuplicateMemory()
            record = MemoryRecord(owner_id=owner_pk, scope=scope, conversation=conversation, content=clean,
                                  content_hash=digest, search_text=normalize.search_text(clean), tags=tag_list,
                                  importance=importance, source_ref=ref, stored_bytes=charged,
                                  expires_at=now + timedelta(days=days) if days else None)
            _save_guarded(record, owner_pk, force_insert=True)
            audit.record("memory.record.created", actor=audit.user_ref(owner_pk), target=audit.memory_ref(record.pk),
                         reason="USER_CREATED", scope=scope)
            return record
    return _retrying(work)


def get_memory(actor, memory_id, *, include_deleted=False):
    owner_pk = _pk(actor)
    qs = _owned(owner_pk) if include_deleted else _live(_owned(owner_pk))
    try:
        return qs.get(pk=memory_id)
    except (MemoryRecord.DoesNotExist, ValueError, TypeError) as exc:
        raise MemoryNotFound() from exc


def list_memories(actor, *, scope=None, conversation_id=None, trash=False, limit=20, offset=0):
    owner_pk = _pk(actor)
    qs = _owned(owner_pk)
    qs = qs.filter(deleted_at__isnull=False) if trash else _live(qs)
    if conversation_id is not None:
        conversation = _conversation(actor, conversation_id)
        qs = qs.filter(scope=MemoryRecord.SCOPE_CONVERSATION, conversation_id=conversation.pk)
    elif scope is not None:
        qs = qs.filter(scope=policy.scope(scope))
    total = qs.count()
    items = list(qs.order_by("-updated_at", "id")[offset:offset + limit])
    return items, total


def update_memory(actor, memory_id, changes):
    owner_pk = _pk(actor)
    if not isinstance(changes, dict) or not changes or set(changes) - EDITABLE:
        raise InvalidInput("invalid_fields")
    new_content = policy.content(changes["content"]) if "content" in changes else None
    new_tags = policy.tags(changes["tags"]) if "tags" in changes else None
    new_importance = policy.importance(changes["importance"]) if "importance" in changes else None

    def work():
        with transaction.atomic():
            consent = _lock_consent(owner_pk)
            if new_content is not None and not consent.is_valid_grant:
                raise ConsentRequired()
            try:
                record = _live(_owned(owner_pk)).select_for_update().get(pk=memory_id)
            except (MemoryRecord.DoesNotExist, ValueError, TypeError) as exc:
                raise MemoryNotFound() from exc
            content_changed = False
            if new_content is not None and new_content[0] != record.content:
                record.content = new_content[0]
                record.content_hash = policy.content_hash(record.content)
                record.search_text = normalize.search_text(record.content)
                content_changed = True
            if new_tags is not None:
                record.tags = new_tags
            if new_importance is not None:
                record.importance = new_importance
            size = len(record.content.encode("utf-8"))
            charged = policy.stored_bytes(size, record.tags, record.source_ref)
            _check_quota(owner_pk, add_records=0, add_bytes=charged - record.stored_bytes)
            record.stored_bytes = charged
            if content_changed and _duplicate(owner_pk, record.scope, record.conversation_id, record.content_hash,
                                              exclude=record.pk):
                raise DuplicateMemory()
            _save_guarded(record, owner_pk)
            audit.record("memory.record.changed", actor=audit.user_ref(owner_pk), target=audit.memory_ref(record.pk),
                         reason="USER_UPDATED", content_changed=content_changed)
            return record
    return _retrying(work)


def delete_memory(actor, memory_id, *, permanent=False):
    """Trash (default) or permanently delete the row. Never blocked by consent state."""
    owner_pk = _pk(actor)

    def work():
        with transaction.atomic():
            _lock_consent(owner_pk)
            qs = _owned(owner_pk) if permanent else _owned(owner_pk).filter(deleted_at__isnull=True)
            try:
                record = qs.select_for_update().get(pk=memory_id)
            except (MemoryRecord.DoesNotExist, ValueError, TypeError) as exc:
                raise MemoryNotFound() from exc
            record_id = record.pk
            if permanent:
                record.delete()  # the row itself; no tombstone keeps content
                reason = "USER_PERMANENT_DELETE"
            else:
                record.deleted_at = timezone.now()
                record.save(update_fields=["deleted_at", "updated_at"])
                reason = "USER_TRASHED"
            audit.record("memory.record.deleted", actor=audit.user_ref(owner_pk), target=audit.memory_ref(record_id),
                         reason=reason, permanent=permanent)
    _retrying(work)


def restore_memory(actor, memory_id):
    """Take a record out of the trash. Like every management action it needs no consent;
    without consent the restored record is still not used in search or chat."""
    owner_pk = _pk(actor)

    def work():
        with transaction.atomic():
            _lock_consent(owner_pk)
            now = timezone.now()
            try:
                record = (_owned(owner_pk).filter(deleted_at__isnull=False)
                          .filter(Q(expires_at__isnull=True) | Q(expires_at__gt=now))
                          .select_for_update().get(pk=memory_id))
            except (MemoryRecord.DoesNotExist, ValueError, TypeError) as exc:
                raise MemoryNotFound() from exc
            if _duplicate(owner_pk, record.scope, record.conversation_id, record.content_hash, exclude=record.pk):
                raise DuplicateMemory()
            record.deleted_at = None
            _save_guarded(record, owner_pk, update_fields=["deleted_at", "updated_at"])
            audit.record("memory.record.changed", actor=audit.user_ref(owner_pk), target=audit.memory_ref(record.pk),
                         reason="USER_RESTORED", content_changed=False)
            return record
    return _retrying(work)


def delete_all(actor):
    owner_pk = _pk(actor)

    def work():
        with transaction.atomic():
            _lock_consent(owner_pk)
            qs = _owned(owner_pk)
            count = qs.count()
            if count:
                qs.delete()
            audit.record("memory.records.purged", actor=audit.user_ref(owner_pk), target=audit.user_ref(owner_pk),
                         reason="USER_DELETE_ALL", row_count=count)
            return count
    return _retrying(work)


def consent_status(actor):
    owner_pk = _pk(actor)
    consent = MemoryConsent.objects.filter(user_id=owner_pk).first()
    if consent is None:
        return {"state": MemoryConsent.NOT_GRANTED, "policy_version": 0,
                "current_policy_version": MemoryConsent.POLICY_VERSION, "granted_at": None, "revoked_at": None}
    return {"state": consent.state, "policy_version": consent.policy_version,
            "current_policy_version": MemoryConsent.POLICY_VERSION,
            "granted_at": consent.granted_at.isoformat() if consent.granted_at else None,
            "revoked_at": consent.revoked_at.isoformat() if consent.revoked_at else None}


def set_consent(actor, *, grant):
    if grant is not True and grant is not False:
        raise InvalidInput("invalid_consent")
    owner_pk = _pk(actor)

    def work():
        with transaction.atomic():
            consent = _lock_consent(owner_pk)
            now = timezone.now()
            if grant:
                consent.state, consent.policy_version, consent.granted_at = (
                    MemoryConsent.GRANTED, MemoryConsent.POLICY_VERSION, now)
                event, reason = "memory.consent.granted", "USER_GRANTED"
            else:
                consent.state, consent.revoked_at = MemoryConsent.REVOKED, now
                event, reason = "memory.consent.revoked", "USER_REVOKED"
            consent.save()
            audit.record(event, actor=audit.user_ref(owner_pk), target=audit.user_ref(owner_pk),
                         reason=reason, policy_version=consent.policy_version)
    _retrying(work)
    return consent_status(actor)


def search_memories(actor, query, *, conversation_id=None, limit=10):
    owner_pk = _pk(actor)
    if not flags.retrieval_enabled():
        raise RetrievalDisabled()
    consent = MemoryConsent.objects.filter(user_id=owner_pk).first()
    if consent is None or not consent.is_valid_grant:
        raise ConsentRequired()
    conversation = _conversation(actor, conversation_id) if conversation_id is not None else None
    return retrieval.search_records(owner_pk, query, conversation=conversation, limit=limit)


def export_memories(actor):
    owner_pk = _pk(actor)
    with transaction.atomic():
        rows = [serialize(r) for r in _owned(owner_pk).order_by("created_at", "id")]
        audit.record("memory.export.succeeded", actor=audit.user_ref(owner_pk), target=audit.user_ref(owner_pk),
                     reason="USER_EXPORT", row_count=len(rows))
    return {"format": "vorneq-memory-export", "version": 1, "consent": consent_status(actor), "memories": rows}


def purge(*, now=None, dry_run=False):
    """Retention: hard-delete expired rows and trash past its retention window.

    Independent of feature flags: retention must keep working when memory is off.
    """
    now = now or timezone.now()
    cutoff = now - timedelta(days=flags.limit("trash_days"))
    system = {"type": "system", "identifier": "memory_purge"}
    store = {"type": "memory_store", "identifier": "all"}
    counts = {}
    with transaction.atomic():
        for reason, qs in (("EXPIRED", MemoryRecord.objects.filter(expires_at__isnull=False, expires_at__lte=now)),
                           ("TRASH_RETENTION", MemoryRecord.objects.filter(deleted_at__isnull=False,
                                                                            deleted_at__lt=cutoff)
                            .exclude(expires_at__isnull=False, expires_at__lte=now))):
            count = qs.count()
            if count and not dry_run:
                qs.delete()
                audit.record("memory.records.purged", actor=system, target=store, reason=reason, row_count=count)
            counts[reason] = count
    return counts


def serialize(record):
    return {
        "id": str(record.id), "scope": record.scope,
        "conversation_id": str(record.conversation_id) if record.conversation_id else None,
        "content": record.content, "tags": list(record.tags), "importance": record.importance,
        "source": {"type": record.source_type, "ref": record.source_ref},
        "created_at": record.created_at.isoformat(), "updated_at": record.updated_at.isoformat(),
        "expires_at": record.expires_at.isoformat() if record.expires_at else None,
        "deleted_at": record.deleted_at.isoformat() if record.deleted_at else None,
    }
