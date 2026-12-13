"""LAB-only durable correlation identity. Does not authorize provider dispatch.

Use existing product fields; refuse any preexisting binding instead of treating
it as a new attempt. Exact wire payload binding, independent receipts and
cross-database consistency are outside this module's qualification.
"""
import os
import uuid
from django.conf import settings
from django.db import transaction, DatabaseError
from apps.ai_core.models import AIConversation, AIMessage, AIChatRequestGuard

class BindingHold(RuntimeError):
    pass

def record_identity(*, actor_id, message_id, request_id, model):
    if (getattr(settings, "VORNEQ_ENV", None) != "development"
            or os.environ.get("VORNEQ_K_R1_LAB") != "SYNTHETIC_ONLY"
            or any(os.environ.get(k) for k in ("DATABASE_URL","AI_LEDGER_DATABASE_URL","VORNEQ_AI_LEDGER_DATABASE_URL","RENDER_SERVICE_ID","OPENAI_API_KEY"))):
        raise BindingHold("closed outside isolated fixture")
    if (type(actor_id) is not int or actor_id <= 0 or
            any(type(x) is not uuid.UUID or x.version != 4 for x in (message_id, request_id))
            or type(model) is not str or not model):
        raise BindingHold("invalid identity")
    try:
        with transaction.atomic(using="default", durable=True):
            guard = AIChatRequestGuard.objects.using("default").select_for_update().get(
                request_id=request_id, actor_id=actor_id, state="running")
            message = AIMessage.objects.using("default").select_for_update().get(
                pk=message_id, request_id=guard.request_id,
                role=AIMessage.ROLE_ASSISTANT, status=AIMessage.STATUS_PENDING)
            conversation = AIConversation.objects.using("default").select_for_update().get(
                pk=message.conversation_id, owner_id=actor_id, deleted_at__isnull=True)
            if (message.model != model or conversation.selected_model != model
                    or message.ledger_reservation_id is not None):
                raise BindingHold("identity unavailable or already recorded")
            count = AIMessage.objects.using("default").filter(pk=message_id,
                ledger_reservation_id__isnull=True, status=AIMessage.STATUS_PENDING).update(
                ledger_reservation_id=message_id)
            if count != 1:
                raise BindingHold("identity not recorded")
        return message_id
    except (DatabaseError, AIChatRequestGuard.DoesNotExist, AIMessage.DoesNotExist,
            AIConversation.DoesNotExist, RuntimeError) as exc:
        if isinstance(exc, BindingHold):
            raise
        raise BindingHold("durable identity unavailable") from None
