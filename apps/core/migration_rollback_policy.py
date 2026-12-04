"""Conservative, read-only legacy release compatibility assessment.

This is NOT release authorization. Call only with an independently established
cutover barrier. An observation can become stale as soon as writes resume.
Never use a failure or a missing table as permission to downgrade.
"""
from django.db import DatabaseError, connections
from django.db.models import Q

from apps.ai_core.models import AIConversation, AIConversationAttachment, AIImageJob, AIChatJob
from apps.memory.models import MemoryConsent, MemoryRecord

LEASE_EVIDENCE = (
    Q(fencing_token__gt=0) | ~Q(worker_id="") | ~Q(ledger_state="none")
    | Q(claimed_at__isnull=False) | Q(dispatch_intent_at__isnull=False)
    | Q(heartbeat_at__isnull=False) | Q(lease_until__isnull=False)
)


def legacy_rollback_blockers(*, alias="default"):
    """Return blocker codes, without exposing user data or mutating state.

    Only the application database is assessed. The shared ledger, actual
    worker drain, authorization, and artifact identity require separate proof.
    No empty result constitutes GO or permission to reverse a migration.
    """
    if alias != "default":
        return ("APPLICATION_ALIAS_REQUIRED",)
    try:
        # Check table presence through the actual bound connection.
        tables = set(connections[alias].introspection.table_names())
        models = (AIConversation, AIConversationAttachment, AIImageJob,
                  AIChatJob, MemoryConsent, MemoryRecord)
        if not {m._meta.db_table for m in models} <= tables:
            return ("SCHEMA_NOT_VERIFIED",)
        checks = (
            ("MODEL_PINS_PRESENT", AIConversation.objects.using(alias).exclude(selected_model="")),
            ("ATTACHMENTS_PRESENT", AIConversationAttachment.objects.using(alias).all()),
            ("MEMORY_CONSENT_PRESENT", MemoryConsent.objects.using(alias).all()),
            ("MEMORY_RECORDS_PRESENT", MemoryRecord.objects.using(alias).all()),
            ("IMAGE_LEASE_EVIDENCE_PRESENT", AIImageJob.objects.using(alias).filter(LEASE_EVIDENCE)),
            ("IMAGE_WORK_NOT_QUIESCENT", AIImageJob.objects.using(alias).filter(status__in=("queued", "running", "uncertain"))),
            ("CHAT_WORK_NOT_QUIESCENT", AIChatJob.objects.using(alias).filter(status__in=(*AIChatJob.ACTIVE, "uncertain"))),
        )
        return tuple(code for code, qs in checks if qs.exists())
    except DatabaseError:
        return ("SCHEMA_OR_DATABASE_NOT_VERIFIED",)
