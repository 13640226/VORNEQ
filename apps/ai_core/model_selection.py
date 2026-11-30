"""Conversation model pins: metadata and validation, never payment authority.

Only the already-configured OpenAI text path may be pinned. Claude and mocks
are inventory-only. Blank is the legacy server-managed mode.
"""
import os
import re

from django.conf import settings

from .provider_registry import Capability, RegistryError
from .provider_resolution import resolve
from .providers.claude_offline import MODEL_ID as CLAUDE_MODEL
from .providers.exceptions import ProviderUnavailable
from .staging_policy import hosted_runtime

MODEL_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,99}\Z", re.ASCII)


class ModelSelectionRefused(ValueError):
    pass


def enabled():
    return getattr(settings, "VORNEQ_AI_MODEL_SELECTION_ENABLED", False) is True


def configured_model():
    value = os.environ.get("VORNEQ_AI_PHASE_B_MODEL", "")
    return value if (MODEL_ID.fullmatch(value) and value not in (CLAUDE_MODEL, "compact", "detailed")) else ""


def configured_allowed(actor, model):
    # The catalog is only a precheck, not the actual paid-call boundary.
    from .views_conversations import may_start, _may_ask
    from apps.ai_ledger.service import ledger_enabled
    env = settings.VORNEQ_ENV
    if (not getattr(settings, "VORNEQ_AI_CONVERSATIONS_ENABLED", False)
            or not model or model != configured_model() or not (may_start(actor) and _may_ask(actor))):
        return False
    if env == "development" and hosted_runtime():
        return False
    try:
        resolve(Capability.TEXT_GENERATION, actor=actor, environment=env,
                model_id=model, provider_id="openai-text",
                ledger_bound=ledger_enabled() if env in ("staging", "production") else False)
    except RegistryError:
        return False
    return True


def validate_new(actor, model):
    if type(model) is not str or (model and not MODEL_ID.fullmatch(model)):
        raise ModelSelectionRefused("invalid model selection")
    if not model:
        return ""
    if not enabled() or not configured_allowed(actor, model):
        raise ModelSelectionRefused("model selection unavailable")
    return model


def require_dispatch_model(actor, pinned, actual):
    """Enforce an immutable pin even after selector feature flag is disabled.

    The caller passes the very same model string used to construct the existing
    provider. Never fall back on configuration drift; no new paid path.
    """
    if pinned and (pinned != actual or not configured_allowed(actor, pinned)):
        raise ProviderUnavailable("conversation model unavailable")


def inventory(actor):
    model = configured_model()
    choices = [{
        "provider_id": "server", "model_id": "", "display_name": "Automatic",
        "status": "server_managed", "selectable": True, "capabilities": ["text"],
    }]
    if model:
        from .streaming import enabled as streaming_enabled
        allowed = configured_allowed(actor, model)
        choices.append({
            "provider_id": "openai-text", "model_id": model, "display_name": model,
            "status": ("development_only" if settings.VORNEQ_ENV == "development" else "configured")
                      if allowed else "unavailable",
            "selectable": allowed, "capabilities": ["text"] + (["validated_streaming"] if allowed and streaming_enabled() else []),
        })
    choices.extend([
        {"provider_id": "anthropic-text", "model_id": CLAUDE_MODEL,
         "display_name": "Claude Sonnet 5.5", "status": "lab_only",
         "selectable": False, "capabilities": ["fixture_text", "fixture_streaming"]},
        {"provider_id": "mock-text-a", "model_id": "compact", "display_name": "Mock Compact",
         "status": "lab_only", "selectable": False, "capabilities": ["fixture_text"]},
        {"provider_id": "mock-text-b", "model_id": "detailed", "display_name": "Mock Detailed",
         "status": "lab_only", "selectable": False, "capabilities": ["fixture_text"]},
    ])
    from .chat_input_budget import global_budget
    budget = global_budget() if model and choices[1]["provider_id"] == "openai-text" and choices[1]["selectable"] else None
    return {"models": choices, "paid_authorized": False, "selection_scope": "new_conversation",
            "effective_input_limits": ({"question_chars": budget.question_chars,
                                        "question_utf8_bytes": budget.question_utf8_bytes} if budget else None)}


LABELS = {
    "en": {"title": "Model", "automatic": "Automatic · server-managed", "configured": "Configured · existing policy",
           "development_only": "Development · no paid calls", "unavailable": "Unavailable",
           "lab_only": "Lab only · unavailable", "hint": "Choose for a new conversation. Existing selections are fixed; availability and spending checks still apply.",
           "changed": "The selected model is no longer available. Start a new conversation; no automatic switch.",
           "stored": "Saved model", "text": "Text", "validated_streaming": "Validated streaming",
           "fixture_text": "Fixture text", "fixture_streaming": "Fixture streaming"},
    "de": {"title": "Modell", "automatic": "Automatisch · servergesteuert", "configured": "Konfiguriert · bestehende Richtlinie",
           "development_only": "Entwicklung · keine kostenpflichtigen Aufrufe", "unavailable": "Nicht verfügbar",
           "lab_only": "Nur Labor · nicht verfügbar", "hint": "Für ein neues Gespräch wählen. Gespeicherte Auswahlen bleiben fest; Verfügbarkeits- und Kostenkontrollen gelten weiterhin.",
           "changed": "Das gewählte Modell ist nicht mehr verfügbar. Neues Gespräch starten; kein automatischer Wechsel.",
           "stored": "Gespeichertes Modell", "text": "Text", "validated_streaming": "Validiertes Streaming",
           "fixture_text": "Test-Text", "fixture_streaming": "Test-Streaming"},
    "fa": {"title": "مدل", "automatic": "خودکار · تنظیم سرور", "configured": "تنظیم‌شده · تابع سیاست فعلی",
           "development_only": "توسعه · بدون درخواست پولی", "unavailable": "در دسترس نیست",
           "lab_only": "فقط آزمایشگاه · غیرفعال", "hint": "برای گفت‌وگوی جدید انتخاب کنید. انتخاب ذخیره‌شده ثابت است؛ کنترل دسترسی و هزینه همچنان برقرار است.",
           "changed": "مدل انتخاب‌شده دیگر در دسترس نیست. گفت‌وگوی جدید آغاز کنید؛ تغییر خودکار مدل انجام نمی‌شود.",
           "stored": "مدل ذخیره‌شده", "text": "متن", "validated_streaming": "پخش جریانی اعتبارسنجی‌شده",
           "fixture_text": "متن آزمایشگاهی", "fixture_streaming": "پخش جریانی آزمایشگاهی"},
}


def localized_inventory(actor, language):
    labels = LABELS.get(language, LABELS["en"])
    data = inventory(actor)
    for choice in data["models"]:
        status = choice["status"]
        choice["label"] = (labels["automatic"] if not choice["model_id"] else
                           choice["display_name"] + " · " + labels[status])
        choice["capability_labels"] = [labels[c] for c in choice["capabilities"]]
    return data, labels
